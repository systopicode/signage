"""Loopback NanoPi protocol and player checks with disposable keys."""
import hashlib
import http.client
from pathlib import Path
import select
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

server=Path(__file__).resolve().parents[2]/"server"
sys.path.extend([str(server),str(server/"fluxo")])
import site_link
from fluxo import player_admin,maintenance


class Claims(unittest.TestCase):
    def test_signed_order_scope(self):
        now = int(time.time())
        row = dict(action="screenshot", id="a"*32, server=1, grant="b"*32, parameters={}, issued=now, expires=now+35)
        with patch.object(site_link.http.client,"HTTPSConnection") as conn, \
                patch.object(site_link.approval,"verify") as verify:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b"{}"
            verify.return_value = row
            self.assertEqual(site_link.Link.claim(Mock(),"nonce"), row)
            for change in (dict(server=0),dict(grant=""),dict(parameters=[]),dict(id=None),
                           dict(issued=now+2,expires=now+1),dict(expires=now+42)):
                verify.return_value = dict(row,**change)
                with self.assertRaises(ValueError):
                    site_link.Link.claim(Mock(),"nonce")


class Pairing(unittest.TestCase):
    def setUp(self):
        self.player=Mock(local=None,pairing=None,demo=False,link=None,settings={},label="Insel",integrity="Package verified at startup")
        self.player.trial.previous=None
        self.player.write.side_effect=lambda **changes:self.player.settings.update(changes)
        self.player.browser.capture.return_value=b"\xff\xd8image\xff\xd9"
        self.order=dict(id="a"*32,device="1002",expires=int(time.time())+30,action="screenshot",parameters={})

    def test_config_session(self):
        link = Mock(config_session=None)
        auth = site_link.certificate
        player = self.player
        player.failures = player.retry_at = 0
        player.record = auth.pin_record(b"123456")
        password = b"fixture-pass-phrase"
        player.web_record = auth.web_record(password)
        player.status.return_value = {"managed": True}
        player.action.return_value = {}
        self.enterContext(patch.object(auth, "config_status", return_value={}))
        def send(action, session="", data=b"1"):
            return site_link.SiteConfig(action, session, data).process(link, player)[0]
        self.assertEqual(send("login", data=b"654321"), 403)
        self.assertEqual(send("login", data=b"123456"), 200)
        token = link.config_session.session
        self.assertEqual(send("demo", "wrong"), 403)
        self.assertEqual(send("demo", token), 200)
        self.assertEqual(send("save", token), 403)
        self.assertEqual(send("unlock", token, password), 200)
        self.assertEqual(send("save", token), 403)
        self.assertEqual(send("save", link.config_session.session), 200)
        self.assertEqual(send("login", data=b"123456"), 200)
        token = link.config_session.session
        self.assertEqual(send("save", token), 403)
        link.config_session.deadline = 0
        self.assertEqual(send("demo", token), 403)

    def test_pending_blocks_remote_screenshot(self):
        self.player.pairing=object()
        with self.assertRaises(ValueError):
            site_link.apply_order(self.player,self.order,"1002")
        self.player.browser.capture.assert_not_called()

    def test_missing_project_never_advertises_control(self):
        with patch.object(site_link.approval,"project_fingerprint",return_value="missing"), patch.object(site_link.display,"read",side_effect=ValueError):
            health=site_link.health(self.player,"1002","k")
            self.assertFalse(health["siteMaintenance"])
            self.assertFalse(health["playbackControls"])
            self.assertEqual(health["projectFingerprint"],"missing")

    def test_factory_activation(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            pin = site_link.identity(folder, "fluxo-1003")
            self.assertEqual(pin, site_link.identity(folder, "fluxo-1003"))
            der = ssl.PEM_cert_to_DER_cert((folder/"player.crt").read_text())
            with (patch.object(site_link, "profile", return_value=folder),
                  patch.object(site_link.socket, "gethostname", return_value="fluxo-1003"),
                  patch.object(site_link.certificate, "site", return_value=("ca","fluxo-1001.local",pin)),
                  patch.object(site_link.certificate, "installed", return_value=True),
                  patch.object(site_link.certificate, "nss", return_value=Mock(stdout=der)),
                  patch.object(site_link, "route", return_value=("172.27.73.3","172.27.73.1")),
                  patch.object(site_link, "exchange", return_value={"assigned":False}) as exchange):
                self.assertFalse(site_link.requested("f"*32))
                self.assertFalse((folder/"enabled").exists())
                exchange.return_value={"assigned":True}
                self.assertTrue(site_link.requested("f"*32))
                self.assertEqual(exchange.call_args.args[0].fingerprint, pin)
                self.assertRegex((folder/"enabled").read_text(), "fx-[a-f0-9]{28}")
                self.assertEqual((folder/"ca.der").read_bytes(),der)

    def test_pointer_orders(self):
        from unittest.mock import patch
        with patch.object(site_link.certificate, "cursor", side_effect=lambda data: data == b"1") as cursor:
            for i, action in enumerate(("pointerOn", "pointerOff")):
                order = self.order | dict(action=action, id=f"{i:032x}")
                site_link.apply_order(self.player, order, "1002")
                self.player.browser.set_cursor.assert_called_with(i == 0)
                with self.assertRaises(ValueError):
                    site_link.apply_order(self.player, order, "1002")
            self.player.pairing = object()
            with self.assertRaises(ValueError):
                site_link.apply_order(self.player, self.order | dict(action="pointerOn"), "1002")
            self.assertEqual(self.player.browser.set_cursor.call_count, 2)

    def test_orders(self):
        for changes in ({"expires":0},{"device":"1003"},{"action":"unknown"},{"expires":time.time()+300}):
            self.player.settings.clear()
            with self.assertRaises(ValueError):
                site_link.apply_order(self.player,self.order|changes,"1002")
        self.player.settings.clear()
        for i,action in enumerate(("label","startDemo","endDemo","scrollOff","scrollOn","reload","play","screenshot")):
            order=self.order|dict(action=action,id=f"{i:032x}",parameters={"name":"Test"} if i==0 else {})
            site_link.apply_order(self.player,order,"1002")
            with self.assertRaises(ValueError):
                site_link.apply_order(self.player,order,"1002")
        self.assertEqual(self.player.settings["label"],"Test")
        self.assertTrue(self.player.settings["scroll"])
        self.player.browser.capture.assert_called_once()

    def test_monitor_metadata(self):
        block = bytearray(128)
        block[:12] = bytes.fromhex("00ffffffffffff004c2d3a08")
        block[17:25] = bytes([22,1,3,128,52,32,120,42])
        block[54:62] = bytes.fromhex("283c80a070b02340")
        block[90:108] = bytes.fromhex("000000fc00")+b"SMS24A450\n   "
        block[108:126] = bytes.fromhex("000000ff00")+b"PRIVATE00001 "
        block[127] = -sum(block) % 256
        self.assertEqual(site_link.display.monitor_info(block), dict(vendor="SAM", monitor="SMS24A450",
            product="083A", dimensions="52 x 32 cm", year="2012", preferred="1920 x 1200 px"))
        block[21] ^= 1
        self.assertEqual(site_link.display.monitor_info(block), {})
        self.assertEqual(site_link.display.monitor_info(block[:8]), {})

    def test_tls(self):
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        subprocess.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1",
                        "-nodes","-subj","/CN=fixture","-keyout","key","-out","cert"],cwd=folder,
                       stderr=subprocess.PIPE,check=True)
        digest=hashlib.sha256(ssl.PEM_cert_to_DER_cert((folder/"cert").read_text())).hexdigest()
        tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(folder/"cert",folder/"key")
        key="fx-"+"a"*28
        link=site_link.Link(("127.0.0.1",0),"127.0.0.1","fixture","1002",key,tls,None)
        for obj in (link.reader,link.writer,link):
            self.addCleanup(obj.close if obj is not link else obj.server_close)
        self.enterContext(patch.object(player_admin,"PORT",link.server_port))
        self.enterContext(patch.object(site_link,"SOFTWARE_VERSION","0.1.21"))
        screen=dict(mode="1920x1080@59.94",rotation="normal",modes={"1920x1080":["59.94"]})
        self.enterContext(patch.object(site_link.display,"read",return_value=screen))
        self.enterContext(patch.object(site_link.display,"hardware",return_value={
            "monitor":"SMS24A450", "serial":"private", "board":"<invalid>"}))
        threading.Thread(target=link.serve_forever,daemon=True).start()
        self.addCleanup(link.shutdown)
        link.pairing=True
        pending=player_admin.probe("127.0.0.1",digest)
        self.assertTrue(pending["registration_pending"])
        self.assertNotIn("managed_key",pending)
        link.pairing=False
        def run():
            for _ in range(2):
                if select.select([link.reader],[],[],5)[0]:
                    link.dispatch(self.player)
        worker=threading.Thread(target=run,daemon=True)
        worker.start()
        self.assertIsNone(player_admin.probe("127.0.0.1","0"*64))
        player=player_admin.probe("127.0.0.1",digest)
        self.assertEqual(player["managed_key"],key)
        self.assertEqual((player["softwareVersion"],player["softwarePackage"]),("0.1.21","DEB"))
        self.assertEqual(player["screenshot_key_hash"],hashlib.sha256(key.encode()).hexdigest())
        self.assertEqual(player["hardware"],{"monitor":"SMS24A450"})
        self.assertEqual(player["display_modes"][0]["millihertz"],59940)
        self.assertTrue(maintenance.supported(site_link.health(self.player,"1002",key),"display",{"mode":"1920x1080:59940"}))
        link.claim=Mock(return_value=self.order)
        connection=player_admin.pinned_connection("127.0.0.1",3)
        self.addCleanup(connection.close)
        self.assertTrue(player_admin.connect_verified(connection,digest))
        connection.request("POST","/config/site-maintenance","ticket="+"b"*64,{"X-Fluxo-Maintenance":"1"})
        response=connection.getresponse()
        self.assertEqual(response.status,200)
        self.assertEqual(response.read(),self.player.browser.capture.return_value)
        connection.request("GET", "/config/")
        self.assertEqual(connection.getresponse().read(), b'{"config":"fluxo-r1"}')
        connection.request("POST", "/config/device-login", b"123456")
        self.assertEqual(connection.getresponse().status, 403)
        worker.join(3)
        self.assertFalse(worker.is_alive())


if __name__=="__main__":
    unittest.main()
