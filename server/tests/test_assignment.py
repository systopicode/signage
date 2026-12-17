"""Factory key, signed orders, isolated LAN claim and CMS handover."""
import importlib
import json
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fluxo import assignment, enrollment, host, player_admin, release

office = importlib.import_module("assign-screen")
Agent = runpy.run_path(str(Path(__file__).resolve().parents[1]/"agent/signage-agent.py"))["Agent"]
SITE = host.Site("1001","Test","","eth0","eth1","isoliert","172.27.73.1/24")


class Factory(unittest.TestCase):
    def setUp(self):
        self.base = base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(host,CONFIG=base,load_site=lambda:SITE))
        self.enterContext(patch.object(player_admin,"REGISTRY",base/"registry"))
        self.enterContext(patch.object(enrollment,"STATE",base/"state"))
        self.enterContext(patch.object(assignment,"root_pin",return_value="d"*64))
        self.enterContext(patch.object(release,"OPENSSL",shutil.which("openssl")))
        self.enterContext(patch("fluxo.lan_access.withdraw_for_player"))
        for key in ("factory","release"):
            pub = base/"factory.pub" if key=="factory" else release.release_key()
            subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",base/key],check=True)
            subprocess.run(["openssl","pkey","-in",base/key,"-pubout","-out",pub],check=True)
        self.assertRaises(ValueError,assignment.trust,SimpleNamespace(public_key=release.release_key()))
        assignment.trust(SimpleNamespace(public_key=base/"factory.pub"))
        self.first = office.order("1001","d"*64,"1002","a"*64)
        self.request = dict(device="1002",screen="poll",address="172.27.73.76",fingerprint="a"*64)

    def test_setup_usb_choices(self):
        from fluxo import cli, usb
        from unittest.mock import Mock
        for answers, failures, expected, calls in (
            (["nein"], [], True, 0), (["ja","nein"], [], True, 0),
            (["ja","ja"], [None], True, 1),
            (["ja","ja","nein"], [ValueError("drive missing")], False, 1),
            (["ja","ja","ja","ja"], [OSError("full"),None], True, 2),
        ):
            with self.subTest(answers=answers), patch.object(cli, "ask", side_effect=answers), \
                    patch.object(usb.usb_policy,"configured",return_value=True), \
                    patch.object(usb,"export",side_effect=failures) as export:
                self.assertEqual(cli.setup_certificate(SITE,None),expected)
                self.assertEqual(export.call_count,calls)
        policy = Mock(GUARD=str(self.base/"guard"))
        policy.configured.return_value = False
        for path in (policy.CONFIG,policy.DROPIN,policy.RULES):
            path.exists.return_value=False
        with patch.object(usb,"usb_policy",policy), patch.object(cli,"ask",return_value="ja"), \
                patch.object(host,"run") as apt, patch.object(usb,"export") as export:
            self.assertTrue(cli.setup_certificate(SITE,None))
            self.assertIn("usbguard",apt.call_args.args)
            policy.configure.assert_called_once_with(False)
            export.assert_called_once()
            policy.CONFIG.exists.return_value=True
            self.assertFalse(cli.setup_certificate(SITE,None))
            self.assertEqual(export.call_count,1)

    def test_button_export_never_formats(self):
        import contextlib, ssl
        from fluxo import usb
        medium = self.base/"media"
        medium.mkdir()
        pem = ssl.DER_cert_to_PEM_cert(b"fixture").encode()
        modes = []
        def mount(command,*args):
            if command == "mount":
                modes.append(args[args.index("-o")+1])
                if modes[-1].startswith("remount,"):
                    return
                folder.symlink_to(medium)
            if command == "umount":
                folder.unlink()
                folder.mkdir()
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(usb.usb_policy, "storage", contextlib.nullcontext))
            original = tempfile.mkdtemp
            folder = self.base/"mount"
            stack.enter_context(patch.multiple(usb,
                locked=lambda *_: contextlib.nullcontext(), export_led=contextlib.nullcontext,
                block_devices=lambda: [], usb_partitions=lambda _: [dict(fstype="vfat")],
                block_device=lambda _: Path("/dev/fixture"), verify_fat32=lambda _: None,
                prepare_usb=lambda *_: self.fail("unexpected format")))
            stack.enter_context(patch.object(usb.tempfile, "mkdtemp", wraps=tempfile.mkdtemp,
                side_effect=lambda *a, **k: str(folder) if k.get("dir")=="/run" else original(*a, **k)))
            stack.enter_context(patch.multiple(host, public_ca=lambda:pem, run=mount))
            (medium/"preserve").write_bytes(b"untouched")
            usb.export()
            self.assertEqual((medium/SITE.ca_filename).read_bytes(), pem)
            usb.export()  # Reusing a drive with the identical certificate is safe.
            (medium/SITE.ca_filename).write_bytes(b"other")
            with self.assertRaises(ValueError):
                usb.export()
            self.assertEqual([x.split(",")[0] for x in modes], ["ro","remount","ro","ro"])
            self.assertEqual(modes[1], "remount,rw,nodev,nosuid,noexec")
            self.assertEqual((medium/SITE.ca_filename).read_bytes(), b"other")
            self.assertEqual((medium/"preserve").read_bytes(),b"untouched")
            self.assertEqual(len(list(medium.iterdir())), 2)

    def test_export_read_is_bounded_and_rejects_links(self):
        from fluxo import usb
        source = self.base / "oversize.crt"
        source.write_bytes(b"a" * 8192)
        self.assertEqual(len(usb.read_export(source)), 4097)
        link = self.base / "linked.crt"
        link.symlink_to(source)
        with self.assertRaises(OSError):
            usb.read_export(link)

    def issue(self, row, key="factory"):
        path = self.base/"assignment.json"
        sig = office.sign("openssl",self.base/key,path,row)
        return SimpleNamespace(order=path,signature=sig)

    def claim(self, **args):
        with patch.object(subprocess,"run"):
            return enrollment.process(SITE,self.request|args)["assigned"]

    def test_provision(self):
        import hashlib
        self.assertRaises(ValueError, assignment.provision)
        assignment.authority().unlink()
        release.release_key().unlink()
        assignment.provision()
        assignment.provision()
        self.assertEqual(hashlib.sha256(assignment.authority().read_bytes()).hexdigest(),
                         "93a52d91a0b5a48e9d881727d9c33f75b8f119fedc536692392d9386e2fb0e18")
        self.assertRaises(ValueError, release.trust_key, assignment.authority())

    def test_bad_orders(self):
        self.assertRaises(ValueError,self.claim)
        self.assertRaises(ValueError,assignment.install,self.issue(self.first,"release"))
        altered = self.issue(self.first)
        altered.order.write_bytes(altered.order.read_bytes()+b" ")
        self.assertRaises(ValueError,assignment.install,altered)
        for changes in (dict(ca="0"*64),dict(server="1003"),dict(device="1001"),dict(retire="bad")):
            self.assertRaises(ValueError,assignment.install,self.issue(self.first|changes))
        self.assertFalse(assignment.records())

    def test_replacement(self):
        self.assertEqual(assignment.install(self.issue(self.first)),0)
        self.assertRaises(ValueError,self.claim,fingerprint="b"*64)
        self.assertRaises(ValueError,self.claim,device="1003")
        self.assertRaises(ValueError,self.claim,address="192.0.2.1")
        self.assertRaises(ValueError,enrollment.process,SITE,self.request,cms=True)
        self.assertRaises(ValueError,enrollment.process,SITE,dict(device="1002",address=self.request["address"],fingerprint="a"*64))
        self.assertTrue(self.claim())
        self.assertTrue(self.claim())
        new = office.order("1001","d"*64,"1003","b"*64,"1002")
        self.assertRaises(ValueError,assignment.install,self.issue(new|dict(retire="1999")))
        self.assertEqual(assignment.install(self.issue(new)),0)
        self.assertFalse((player_admin.REGISTRY/self.request["address"]).exists())
        self.assertRaises(ValueError,self.claim)
        self.assertRaises(ValueError,assignment.install,self.issue(self.first))
        self.assertTrue(self.claim(device="1003",fingerprint="b"*64,address="172.27.73.92"))
        key = "fx-"+"c"*28
        with patch.object(player_admin,"probe",return_value=dict(id="1003",label="Insel",managed_key=key)):
            managed, playback = Agent.managed_players({"player_admin":player_admin.players(SITE)}, {})
            self.assertEqual(managed[key]["id"],"1003")
            self.assertTrue(playback[key]["online"])
        with patch.object(player_admin,"probe",return_value=dict(id="1002",managed_key=key)):
            self.assertEqual(player_admin.players(SITE),[])

    def test_move_after_dhcp_change(self):
        assignment.install(self.issue(self.first))
        self.assertTrue(self.claim())
        old, new = self.request["address"], "172.27.73.77"
        lease = dict(dhcp=True, address=new, label="fluxo-1002")
        managed = dict(address=new, id="1002", managed_key="fx-"+"a"*28)
        def local(request):
            return enrollment.process(SITE,request,local_status=True)
        def health(address,pin):
            self.assertEqual(pin,self.first["pin"])
            return managed if address==new else None
        with patch.object(enrollment,"call",side_effect=local) as call, \
                patch.object(player_admin,"probe",side_effect=health), \
                patch("fluxo.lan_access.withdraw_for_player") as withdraw:
            self.assertFalse(assignment.rediscover(SITE,[lease],[(managed,self.first["pin"])],30))
            self.assertFalse(assignment.rediscover(SITE,[lease,lease|dict(address="172.27.73.78")],[],30))
            self.assertFalse(assignment.rediscover(SITE,[lease|dict(dhcp=False)],[],30))
            call.assert_not_called()
            self.assertTrue(assignment.rediscover(SITE,[lease,lease|dict(address=old)],[],30))
            withdraw.assert_called_once_with(SITE,new)
            verified = player_admin.players(SITE)
            self.assertEqual(verified,[managed])
            report = dict(player_admin=verified,lan_mode="isoliert",device_id="1001",lan_devices=[lease])
            self.assertFalse(Agent.player_hints(report))
            self.assertIn(managed["managed_key"],Agent.managed_players(report,{})[0])
        self.assertFalse((player_admin.REGISTRY/old).exists())
        self.assertEqual((player_admin.REGISTRY/new).read_text().strip(),self.first["pin"])
        self.assertEqual(assignment.records()["1002"],self.first)

    def test_relocation_requires_verified_identity_and_free_address(self):
        assignment.install(self.issue(self.first))
        new = "172.27.73.77"
        req = dict(device="1002",address=new,screen="relocate")
        def move():
            return enrollment.process(SITE,req,local_status=True)
        self.assertRaises(ValueError,move)  # discovery cannot create a registration
        self.assertTrue(self.claim())
        self.assertRaises(ValueError,enrollment.process,SITE,req)
        self.assertRaises(ValueError,enrollment.process,SITE,req,cms=True)
        current = player_admin.REGISTRY/self.request["address"]
        target = player_admin.REGISTRY/new
        valid = dict(id="1002",managed_key="fx-"+"a"*28)
        for previous, candidate in [(valid,valid),(None,None),(None,dict(id="1002")),
                                    (None,valid|dict(id="1003"))]:
            with patch.object(player_admin,"probe",side_effect=[previous,candidate]):
                self.assertRaises(ValueError,move)
        with patch.object(player_admin,"probe",side_effect=[None,valid]), \
                patch("fluxo.lan_access.withdraw_for_player",side_effect=OSError):
            self.assertRaises(OSError,move)
        self.assertFalse(target.exists())
        target.write_text("b"*64)
        self.assertRaises(ValueError,move)
        self.assertEqual(target.read_text(),"b"*64)
        self.assertEqual(current.read_text().strip(),self.first["pin"])

    def test_returning_player_poll_after_change(self):
        assignment.install(self.issue(self.first))
        self.assertTrue(self.claim())
        new = "172.27.73.77"
        with patch.object(player_admin,"probe",return_value=None):
            self.assertRaises(ValueError,self.claim,address=new,fingerprint="b"*64)
            self.assertTrue(self.claim(address=new))
            self.assertTrue(self.claim(address=new))
        self.assertFalse((player_admin.REGISTRY/self.request["address"]).exists())
        self.assertEqual((player_admin.REGISTRY/new).read_text().strip(),self.first["pin"])

    def test_existing_site(self):
        assignment.authority().unlink()
        player_admin.REGISTRY.mkdir(exist_ok=True)
        (player_admin.REGISTRY/self.request["address"]).write_text(self.request["fingerprint"])
        args = SimpleNamespace(public_key=self.base/"factory.pub",adopt=True)
        with patch.object(player_admin,"probe",return_value=None):
            self.assertRaises(ValueError, assignment.trust,args)
        self.assertFalse(assignment.enabled())
        with patch.object(player_admin,"probe",return_value=dict(id="1002",managed_key="fx-"+"f"*28)):
            self.assertEqual(assignment.trust(args),0)
            self.assertEqual(len(player_admin.players(SITE)),1)
        self.assertTrue(self.claim())
