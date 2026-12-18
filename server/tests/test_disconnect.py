import io
import json
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

from fluxo import cms, disconnect, host, maintenance, server_config


class DisconnectTest(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = base / "connection"
        self.folder.mkdir()
        self.enterContext(patch.multiple(host, CMS_CONFIG=base/"legacy.json",
                                         CMS_PAIRED_CONFIG=self.folder/"agent.json", CMS_SITE=base/"site"))
        self.config = dict(hub="https://cms.example/signage/hub/v1/", key="a"*32)
        host.CMS_CONFIG.write_text(json.dumps(self.config))
        self.request = dict(operation="disconnect", connection=cms.connection_status()["connection"])
        self.run = self.enterContext(patch.object(host, "run"))
        self.child = self.enterContext(patch.object(disconnect.subprocess, "run", side_effect=lambda *a, **k: disconnect.revoke()))
        self.http = self.enterContext(patch.object(cms.urllib.request, "build_opener")).return_value.open
        self.status = b'{"protocol":1,"server":{"id":7}}'
        self.http.side_effect = [io.BytesIO(self.status), io.BytesIO(b'{"disconnected":true}')]

    def test_cms_removal_bound_to_current_connection(self):
        order = "a"*32
        self.child.side_effect = lambda cmd, **kw: disconnect.revoke(*cmd[cmd.index("--revoke")+1:])
        with self.assertRaises(cms.PairingError):
            disconnect.disconnect(dict(self.request, remove="invalid"))
        self.http.assert_not_called()
        self.assertEqual(disconnect.disconnect(dict(self.request, remove=order)), {"connected": False})
        self.assertEqual(json.loads(self.http.call_args.args[0].data), {"disconnect": True, "remove": order})
        self.assertFalse(host.CMS_CONFIG.exists())

    def test_disconnect_and_repair(self):
        host.CMS_SITE.mkdir()
        current = host.CMS_SITE / "current.json"
        current.write_text('{"version":8}')
        maintenance.grant_path().write_text("{}")
        maintenance.control_path().write_text("{}")
        self.assertEqual(disconnect.disconnect(self.request), {"connected": False})
        self.assertFalse(maintenance.grant_path().exists())
        self.assertFalse(maintenance.control_path().exists())
        self.assertIsNone(cms.registered_config())
        self.assertEqual(current.read_text(), '{"version":8}')
        self.assertEqual(self.child.call_args.kwargs["user"], "fluxo-cms")
        link = self.config["hub"] + "#7-123456789012"
        with self.assertRaises(cms.PairingError):
            cms.pair_browser(link.replace("#7", "#8"))
        with self.assertRaises(cms.PairingError):
            cms.pair_browser(link.replace("cms.example", "other.example"))
        self.http.side_effect = [io.BytesIO(json.dumps(dict(protocol=1, server=dict(id=7),key="b"*32)).encode())]
        cms.pair_browser(link)
        with self.assertRaises(cms.PairingError):
            disconnect.disconnect(self.request)
        with self.assertRaises(cms.PairingError):
            cms.pair_browser(link)
        self.assertEqual(self.http.call_count, 3)

    def test_browser_connection_lost_reply(self):
        host.CMS_CONFIG.rename(host.CMS_PAIRED_CONFIG)
        self.request["connection"] = cms.connection_status()["connection"]
        self.http.side_effect = [io.BytesIO(self.status), TimeoutError(), HTTPError("",403,"",{},None)]
        with self.assertRaises(TimeoutError):
            disconnect.disconnect(self.request)
        self.assertTrue(host.CMS_PAIRED_CONFIG.exists())
        self.run.assert_called_with("systemctl", "start", "--no-block", host.CMS_UNIT, capture=True, timeout=5)
        disconnect.disconnect(self.request)
        self.assertFalse(host.CMS_PAIRED_CONFIG.exists())

    def test_unconfirmed_refusal(self):
        self.http.side_effect = HTTPError("",403,"",{},None)
        with self.assertRaises(HTTPError):
            disconnect.disconnect(self.request)
        self.assertTrue(host.CMS_CONFIG.exists())

    def test_password_origin_and_session(self):
        app = server_config.ServerConfig("fixture")
        self.assertEqual(server_config.LIFETIME, 600)
        app.sessions["expired"] = 0
        app.sessions["valid"] = float("inf")
        url = SimpleNamespace(path=host.CONFIG_URL_PATH+"cms",query="",fragment="")
        def post(password, session="valid", origin="https://local"):
            headers = Message()
            data = json.dumps(dict(self.request,password=password)).encode()
            headers["Host"] = "local"
            headers["Origin"] = origin
            headers["Cookie"] = server_config.COOKIE+"="+session
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(data))
            request = SimpleNamespace(headers=headers,command="POST",rfile=io.BytesIO(data),reply=lambda status,*args: status)
            return app.serve(request,url)
        with patch.object(app, "cms_helper", return_value=200) as helper:
            self.assertEqual(post("fixture",origin="https://foreign"),403)
            self.assertEqual(post("fixture",session="expired"),401)
            self.assertEqual(post("wrong"),403)
            self.assertEqual(post("fixture"),429)
            helper.assert_not_called()
            app.next_attempt = 0
            self.assertEqual(post("fixture"),200)
            self.assertEqual(helper.call_args.args[1], self.request)

        with patch.object(server_config.ServerConfig, "cms_helper", return_value=200) as helper:
            for endpoint, fields in [("cms", {"link": "https://example.invalid/#fixture"}),
                                     ("cms-maintenance", {"operation": "maintenance-on", "player": "1002"})]:
                self.request = fields
                url.path = host.CONFIG_URL_PATH + endpoint
                self.assertEqual(post(None), 403)
                self.assertEqual(post("wrong"), 403)
                self.assertEqual(post("fixture"), 429)
                helper.assert_not_called()
                app.next_attempt = 0
                self.assertEqual(post("fixture"), 200)
                self.assertNotIn("password", helper.call_args.args[1])
                helper.reset_mock()
            self.request = {"operation": "maintenance-off"}
            self.assertEqual(post(None), 200)
            self.assertEqual(helper.call_args.args[1], self.request)

    def test_project_fingerprint(self):
        import hashlib
        from fluxo import approval
        with patch.object(approval, "PUBLIC", self.folder / "public.key") as key:
            self.assertEqual(approval.project_fingerprint(), "missing")
            for value in ("0"*64, "invalid"):
                key.write_text(value)
                self.assertEqual(approval.project_fingerprint(), "missing")
            key.write_text("ab"*32 + "\n")
            self.assertEqual(approval.project_fingerprint(), hashlib.sha256(bytes.fromhex("ab"*32)).hexdigest())
