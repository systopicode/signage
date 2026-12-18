"""Offline R1 certificate checks using a temporary profile, never a real kiosk database."""
import hashlib
import importlib
import http.client
import threading
import json
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import certificate as cert


class Certificates(unittest.TestCase):
    def test_pin_session(self):
        pin = b"00012345"
        record = cert.pin_record(pin)
        self.assertNotEqual(record, cert.pin_record(pin))
        with cert.ConfigServer(0, record) as server, patch.object(cert, "install", return_value="OK") as install, \
                patch.object(cert, "SITE", Path(__file__).parent / "absent-fixture.json"):
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            def request(path, key, body=pin, origin=None):
                connection = http.client.HTTPConnection(*server.server_address, timeout=4)
                connection.request("POST", path, body, {"Authorization":"Bearer "+key,
                    "Content-Type":"application/octet-stream", "Origin":origin or f"http://127.0.0.1:{server.server_port}"})
                response = connection.getresponse()
                result = response.status, response.read()
                connection.close()
                return result
            try:
                token = server.token
                self.assertEqual(request("/login", token, origin="https://invalid.local")[0], 403)
                self.assertEqual(request("/login", "bad")[0], 403)
                self.assertEqual(request("/certificate", token)[0], 403)
                for i in range(5):
                    self.assertEqual(request("/login", token, b"678901")[0], 429 if i == 4 else 403)
                self.assertEqual(request("/login", token)[0], 429)
                server.retry_at = 0
                status, data = request("/login", token)
                self.assertEqual(status, 200)
                self.assertNotIn("host", json.loads(data))
                session = json.loads(data)["session"]
                self.assertNotEqual(token, session)
                self.assertNotIn("url",json.loads(data))
                for path in ("/save","/output","/enroll","/keep","/restore"):
                    self.assertEqual(request(path, session)[0],403)
                self.assertEqual(request("/screenshot", session)[0], 503)
                self.assertEqual(request("/output", session, b'{"mode":"current","rotation":"left"}')[0], 503)
                self.assertEqual(request("/output", session, b'{"mode":"auto","rotation":"left"}')[0], 503)
                self.assertEqual(request("/output", session, b'{"mode":"fluxo-1024x768@60","rotation":"left"}')[0], 403)
                with patch.object(cert, "cursor", return_value=False) as pointer:
                    self.assertEqual(request("/cursor",session,b"0"),(200,b"false"))
                    pointer.assert_called_once_with(b"0")
                self.assertEqual(request("/demo",session)[0],503)  # No playback in this fixture.
                self.assertEqual(request("/certificate",session)[0],409)
                install.assert_not_called()
                password=b"only-test-fixture-123"
                self.assertEqual(request("/unlock",session,password)[0],403)
                server.web_record=cert.web_record(password)
                self.assertEqual(request("/unlock",session)[0],403)
                self.assertEqual(request("/unlock",session,password)[0],429)
                server.retry_at=0
                code, admin=request("/unlock",session,password)
                self.assertEqual(code,200)
                self.assertEqual(request("/save",session)[0],403)
                session=json.loads(admin)["session"]
                self.assertLessEqual(server.admin_until-cert.time.monotonic(),600)
                with patch.object(cert, "cursor", return_value=True) as change:
                    self.assertEqual(request("/cursor", token, b"1")[0], 403)
                    self.assertEqual(request("/cursor", session, b"1", "https://invalid.local")[0], 403)
                    self.assertEqual(request("/cursor", session, b"01")[0], 400)
                    change.assert_not_called()
                    self.assertEqual(request("/cursor", session, b"1"), (200, b"true"))
                    change.assert_called_once_with(b"1")
                    change.side_effect = OSError()
                    self.assertEqual(request("/cursor", session, b"0")[0], 503)
                self.assertEqual(request("/login", token)[0], 403)
                self.assertEqual(request("/certificate", token)[0], 403)
                self.assertEqual(request("/certificate", session)[0], 409)
                install.assert_not_called()
                with patch.object(cert, "SITE", Path(__file__)):
                    server.admin_until = 0
                    self.assertEqual(request("/save", session)[0], 403)
                    self.assertEqual(request("/certificate", session, b"fixture")[0], 200)
                    self.assertEqual(request("/logout", session)[0], 200)
                    self.assertEqual(request("/status", session)[0], 403)
                install.assert_called_once_with(b"fixture")
            finally:
                server.shutdown()
                thread.join()

    def test_cursor_survives_restarts_and_balances_hide_show(self):
        controller = importlib.import_module("hide-cursor").CursorServer
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp, patch.object(cert, "CURSOR_SOCKET", Path(tmp)/"s"):
            marker = Path(tmp)/"settings"/"visible"
            calls = []
            refreshed = []
            for actions in ((b"?", b"!", b"1", b"1"), (b"?", b"!", b"0", b"0"), (b"?",)):
                with controller(cert.CURSOR_SOCKET, marker, calls.append, lambda: refreshed.append(True)) as service:
                    thread = threading.Thread(target=service.serve_forever, args=(.01,), daemon=True)
                    thread.start()
                    try:
                        for cmd in actions:
                            self.assertEqual(cert.cursor(cmd), marker.exists())
                    finally:
                        service.shutdown()
                        thread.join()
            self.assertEqual(calls, [False, True, False, False])
            self.assertEqual(refreshed, [True])

    def test_button(self):
        for sequence, expected in [
            ([1, 1, 4095], 0), ([4095, 1, 1, 4095, 4095], 1),
            ([4095, 1, 290, 4095], 0), ([4095] + [4]*20 + [4095], 0),
        ]:
            button = cert.Button()
            self.assertEqual(sum(button.pressed(raw, n/10) for n, raw in enumerate(sequence)), expected)

    def test_usb_selection(self):
        part = dict(type="part", path="/dev/sdb1", fstype="vfat", label="FLUXO", mountpoints=[None])
        usb = dict(type="disk", tran="usb", children=[part])
        self.assertEqual(cert.usb_device([usb]), "/dev/sdb1")
        self.assertEqual(cert.usb_device([dict(usb, children=[dict(part, label="other")])]), "/dev/sdb1")
        for disks in ([], [usb, usb], [dict(usb, tran="mmc")], [dict(usb, children=[part, part])],
                      [dict(usb, children=[dict(part, mountpoints=["/mounted"])])]):
            self.assertIsNone(cert.usb_device(disks))

    def test_usb_reads_only_expected_ca_and_drops_privileges(self):
        disks = {"blockdevices": [{"type":"disk", "tran":"usb", "children":[
            {"type":"part", "path":"/dev/sdb1", "fstype":"vfat", "label":"fluxo", "mountpoints":[None]}]}]}
        filename = "fluxo-1001-ca.crt"
        calls = []
        def simulate(args, **kw):
            calls.append(args[0])
            if args[0] == "mount":
                self.assertIn("ro,nosuid,nodev,noexec", args)
                if valid:
                    (Path(args[-1]) / filename).write_bytes(b"fixture")
                else:
                    (Path(args[-1]) / filename).symlink_to("other")
            elif args[0] == "umount":
                (Path(args[-1]) / filename).unlink()
            else:
                self.assertEqual(args[:4], ["runuser", "-u", "signage", "--"])
                self.assertEqual(kw["input"], b"fixture")
                self.assertEqual(args[-1], "import")

        with tempfile.TemporaryDirectory() as work:
            for valid in (True, False):
                calls.clear()
                mountpoint = Path(work) / "usb"
                mountpoint.mkdir()
                with patch.object(cert, "site", return_value=(filename, "", "")), \
                        patch.object(cert.tempfile, "mkdtemp", return_value=str(mountpoint)), \
                        patch.object(cert.subprocess, "check_output", return_value=json.dumps(disks)), \
                        patch.object(cert.subprocess, "run", side_effect=simulate):
                    if valid:
                        cert.from_usb()
                        self.assertEqual(calls, ["mount", "umount", "runuser"])
                    else:
                        with self.assertRaises(OSError):
                            cert.from_usb()
                        self.assertEqual(calls, ["mount", "umount"])
                self.assertFalse(mountpoint.exists())

    def test_deny_unapproved_data(self):
        for data in (b"", b"not a CA", b"-----BEGIN PRIVATE KEY-----", b"x"*4097):
            with self.assertRaises(ValueError):
                cert.verify(data, "fluxo-1001.local", "a"*64)

    @unittest.skipUnless(shutil.which("certutil") and shutil.which("openssl"), "requires NSS and OpenSSL")
    def test_isolated_kiosk_db(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            path = folder / 'ca.pem'
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                            '-subj','/CN=Fixture','-addext','basicConstraints=critical,CA:TRUE',
                            '-keyout',str(folder/'key'),'-out',str(path)], check=True, capture_output=True)
            der = ssl.PEM_cert_to_DER_cert(path.read_text())
            profile = folder/'profile'
            profile.write_text(json.dumps(dict(name='fluxo-1001', host='fluxo-1001.local',
                                               sha256=hashlib.sha256(der).hexdigest())))
            with (patch.object(cert, 'SITE', profile), patch.object(Path, 'home', return_value=folder),
                  patch.object(cert.http.client, 'HTTPSConnection') as tls):
                response = tls.return_value.getresponse.return_value
                response.status = 302
                with self.assertRaises(ValueError):
                    cert.install(der)
                self.assertFalse((folder/'.pki').exists())
                profile.write_text(json.dumps(dict(name='fluxo-1001',host='fluxo-1001.local',
                    sha256=hashlib.sha256(der).hexdigest(),workshopCA=path.read_text())))
                tls.reset_mock()
                with self.assertRaises(ValueError):
                    cert.install(der,workshop=True)
                self.assertIn('Imported',cert.install(path.read_bytes(),workshop=True))
                tls.assert_not_called()
                response.status = 200
                response.read.return_value = b'ok'
                self.assertIn('Already imported', cert.install(der))
                for invalid in (path.read_bytes() * 2, path.read_bytes() + b"extra", b"key" + der):
                    with self.assertRaises(ValueError):
                        cert.install(invalid)
                digest = hashlib.sha256(der).hexdigest()
                cert.nss(cert.kiosk_db(), "-M", "-n", "Fluxo " + digest, "-t", ",,")
                with self.assertRaisesRegex(ValueError, "does not trust"):
                    cert.install(der)


if __name__ == "__main__":
    unittest.main()
