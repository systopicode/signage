"""Isolated test registry. No system devices, routes or credentials are changed."""
from dataclasses import replace
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fluxo import enrollment as pair, host, player_admin

SITE = host.Site("1001", "Test", "", "eth0", "eth1", "isoliert", "172.27.73.1/24")
START = dict(device="1002", address="172.27.73.76", fingerprint="a"*64)


class Pairing(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(pair, STATE=path/"private", PUBLIC=path/"public"))
        self.enterContext(patch.object(player_admin,"REGISTRY",path/"registry"))
        self.withdraw = self.enterContext(patch("fluxo.lan_access.withdraw_for_player"))
        self.probe = self.enterContext(patch.object(player_admin,"probe",return_value={
            "id":"1002","managed_key":"fx-"+"a"*28}))

    def issue(self):
        code = pair.process(SITE, START)["code"]
        token = pair.pending()["1002"]
        self.assertRegex(code, "^[0-9]{8}$")
        self.assertNotIn("proof", pair.PUBLIC.read_text())
        self.assertNotIn(START["address"], pair.PUBLIC.read_text())
        return dict(device="1002", id=token, proof=pair.proof(token, code))

    def test_single_use_and_registration(self):
        order = self.issue()
        self.assertTrue(pair.process(SITE,order,cms=True)["ok"])
        self.withdraw.assert_called_once_with(SITE,START["address"])
        self.assertEqual((player_admin.REGISTRY/START["address"]).read_text().strip(),START["fingerprint"])
        self.assertRaises(ValueError,pair.process,SITE,order,cms=True)
        self.assertRaises(ValueError,pair.process,SITE,START)
        self.assertEqual(pair.pending(),{})

    def test_attempts_and_expiry(self):
        order = self.issue()
        for _ in range(5):
            self.assertRaises(ValueError,pair.process,SITE,order|dict(proof="0"*64))
        self.assertRaises(ValueError,pair.process,SITE,order)
        order = self.issue()
        with patch("time.monotonic",return_value=pair.time.monotonic()+301):
            self.assertRaises(ValueError,pair.process,SITE,order)
        self.probe.assert_not_called()

    def test_wrong_identity_or_lan(self):
        self.assertRaises(ValueError,pair.process,SITE,START,cms=True)
        self.assertRaises(ValueError,pair.process,replace(SITE,mode="kundennetz"),START)
        for ip in ("127.0.0.1","172.27.73.1","192.0.2.1"):
            self.assertRaises(ValueError,pair.process,SITE,START|dict(address=ip))
        for invalid in (None, {"id":"1010", "managed_key":"other"}, {"id":"1002"}):
            self.probe.return_value = invalid
            self.assertRaises(ValueError,pair.process,SITE,self.issue())
        self.withdraw.assert_not_called()

    def test_no_replacement_during_confirmation(self):
        order = self.issue()
        player_admin.REGISTRY.mkdir()
        target = player_admin.REGISTRY/START["address"]
        target.write_text("b"*64)
        self.assertRaises(ValueError,pair.process,SITE,order)
        self.assertEqual(target.read_text(),"b"*64)

    def test_existing_identity_at_another_address(self):
        order = self.issue()
        with patch.object(player_admin, "players", return_value=[dict(id="1002", address="172.27.73.99")]):
            self.assertRaises(ValueError, pair.process, SITE, order)
        self.withdraw.assert_not_called()

    def test_player_request_and_status(self):
        import http.client
        import http.server
        import json
        import threading
        import time
        from fluxo.player_settings import SettingsHandler
        server = self.enterContext(http.server.HTTPServer(("127.0.0.1", 0), SettingsHandler))
        server.network = None
        self.enterContext(patch.object(pair, "call", side_effect=lambda data: pair.process(SITE, data)))
        routes = pair.STATE.with_name("routes")
        self.enterContext(patch.object(host, "PLAYER_SETTINGS_ROUTES", routes))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)

        def post(data, **headers):
            client = http.client.HTTPConnection(*server.server_address, timeout=3)
            try:
                client.request("POST", "/.well-known/fluxo-enroll", json.dumps(data), {
                    "Content-Type":"application/json", "X-Fluxo-LAN-Peer":START["address"],
                    "X-Fluxo-Enroll":"1", **headers})
                response = client.getresponse()
                body = response.read()
                return response.status, json.loads(body) if response.status == 200 else {}
            finally:
                client.close()

        self.assertNotEqual(post(START, Origin="https://invalid.example")[0], 200)
        self.assertEqual(post(None)[0], 403)
        status, result = post(START)
        self.assertEqual(status, 200)
        self.probe.return_value = dict(id="1002", registration_pending=True)
        self.assertTrue(pair.confirm("1002", result["code"])["ok"])
        self.assertRaises(ValueError, pair.confirm, "1002", result["code"])
        routes.write_text(json.dumps(dict(updated_at=time.time(), routes={"1002":START})))
        self.assertEqual(post(START|dict(check=True)), (200, {"ok":True}))
        self.assertEqual(post(START|dict(check=True, fingerprint="0"*64)), (200, {"ok":False}))
