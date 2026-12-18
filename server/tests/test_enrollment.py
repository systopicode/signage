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
        self.enterContext(patch.multiple(pair, READY=path/"ready", STATE=path/"private", PUBLIC=path/"public"))
        self.enterContext(patch.object(player_admin,"REGISTRY",path/"registry"))
        self.refresh = self.enterContext(patch.object(pair.subprocess, "run"))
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

    def test_display_request(self):
        poll = dict(device="1002",screen="poll",address=START["address"],id="f"*32)
        start = dict(device="1002",screen="start",id="f"*32)
        self.assertRaises(ValueError,pair.process,SITE,start)
        self.assertFalse(pair.process(SITE,poll)["start"])
        self.assertRaises(ValueError,pair.process,SITE,start | dict(id="e"*32))
        self.assertTrue(pair.process(SITE,start,cms=True)["ok"])
        self.assertTrue(pair.process(SITE,poll)["start"])
        self.assertFalse(pair.process(SITE,poll)["start"])
        self.assertRaises(ValueError,pair.process,SITE,start)
        self.assertFalse(pair.pending())
        self.assertFalse(player_admin.REGISTRY.exists())

    def test_disconnect_only_verified_pin_and_prevent_auto_enrollment(self):
        import json
        from fluxo import approval, assignment
        registry = player_admin.REGISTRY
        registry.mkdir(exist_ok=True)
        path = registry / START["address"]
        path.write_text("a"*64)
        assignments = registry / ".assignments"
        assignments.write_text(json.dumps({"1002": {"pin": "a"*64}}))
        request = dict(device="1002", disconnect={})
        params = dict(role="SERVER", operation="Remove and disconnect PLAYER", player="1002", fingerprint="b"*64)
        with patch.object(approval, "verify", return_value=dict(action="signage.remove", parameters=params)):
            with self.assertRaises(ValueError):
                pair.process(SITE, request, cms=True)
            self.assertTrue(path.exists())
            params["fingerprint"] = "a"*64
            self.assertTrue(pair.process(SITE, request, cms=True)["ok"])
            self.assertFalse(path.exists())
            self.assertTrue(assignment.records()["1002"]["disconnected"])
            with self.assertRaises(ValueError):
                assignment.claim(SITE, START)

    def test_connect_keeps_existing_display_code_private(self):
        import json
        import time
        from types import SimpleNamespace
        from urllib.parse import urlsplit
        from fluxo.server_config import COOKIE, ServerConfig
        config = ServerConfig("fixture")
        url = urlsplit(host.CONFIG_URL_PATH + "enroll")
        headers = {"Host":"fixture", "Origin":"https://fixture"}
        request = SimpleNamespace(command="POST", headers=headers, reply=lambda *args: args)
        confirmation = self.issue()
        with patch("fluxo.server_config.json_input", return_value={"device":"1002","start":True}), patch.object(pair, "call") as call:
            self.assertEqual(config.serve(request,url)[0],401)
            config.sessions["fixture"] = time.monotonic()+60
            headers["Cookie"] = COOKIE+"=fixture"
            status, data, *_ = config.serve(request,url)
            self.assertEqual(status,200)
            self.assertEqual(json.loads(data), {"ok":True,"pending":True})
            call.assert_not_called()
        self.assertTrue(pair.process(SITE,confirmation,cms=True)["ok"])

    def test_single_use_and_registration(self):
        order = self.issue()
        self.assertTrue(pair.process(SITE,order,cms=True)["ok"])
        self.refresh.assert_called_once()
        self.withdraw.assert_called_once_with(SITE,START["address"])
        self.assertEqual((player_admin.REGISTRY/START["address"]).read_text().strip(),START["fingerprint"])
        self.assertRaises(ValueError,pair.process,SITE,order,cms=True)
        self.assertRaises(ValueError,pair.process,SITE,START)
        self.assertEqual(pair.pending(),{})

    def test_two_minute_window(self):
        with patch("time.monotonic", return_value=1000):
            order = self.issue()
        with patch("time.monotonic", return_value=1014):
            self.assertRaises(ValueError, pair.process, SITE, START)
        with patch("time.monotonic", return_value=1119):
            self.assertIn("1002", pair.pending())
        with patch("time.monotonic", return_value=1120):
            self.assertFalse(pair.pending())
            self.assertRaises(ValueError, pair.process, SITE, order)
        self.refresh.assert_not_called()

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
                    "X-Fluxo-Enroll":"1", "X-Fluxo-TLS-Pin":START["fingerprint"], **headers})
                response = client.getresponse()
                body = response.read()
                return response.status, json.loads(body) if response.status == 200 else {}
            finally:
                client.close()

        self.assertNotEqual(post(START, Origin="https://invalid.example")[0], 200)
        self.assertEqual(post(None)[0], 403)
        self.assertEqual(post(START, **{"X-Fluxo-TLS-Pin":""})[0], 403)
        poll = START | dict(poll="f"*32, check=True)
        self.assertEqual(post(poll), (200, {"start":False}))
        self.assertEqual(pair.ready(), {"1002":"f"*32})
        request = dict(screen="start",device="1002",id="f"*32)
        self.assertTrue(pair.process(SITE,request,cms=True)["ok"])
        self.assertEqual(post(poll), (200, {"start":True}))
        self.assertEqual(post(poll), (200, {"start":False}))
        self.assertEqual(pair.pending(), {})
        status, result = post(START)
        self.assertEqual(status, 200)
        self.probe.return_value = dict(id="1002", registration_pending=True)
        self.assertTrue(pair.confirm("1002", result["code"])["ok"])
        self.assertRaises(ValueError, pair.confirm, "1002", result["code"])
        routes.write_text(json.dumps(dict(updated_at=time.time(), routes={"1002":START})))
        self.assertEqual(post(START|dict(check=True)), (200, {"ok":True}))
        self.assertEqual(post(START|dict(check=True, fingerprint="0"*64))[0], 403)
