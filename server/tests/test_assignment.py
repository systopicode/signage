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

    def test_button_export_never_formats(self):
        import contextlib, hashlib, ssl
        from fluxo import usb
        medium = self.base/"media"
        medium.mkdir()
        pem = ssl.DER_cert_to_PEM_cert(b"fixture").encode()
        digest = hashlib.sha256(b"fixture").hexdigest()
        with patch("os.path.ismount", return_value=True):
            office.prepare_cert(medium, SITE.name, digest, "openssl", self.base/"factory")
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
            stack.enter_context(patch.multiple(usb, CERT_OPENSSL=shutil.which("openssl"),
                CERT_KEY=(self.base/"factory.pub").read_bytes(),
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
            (medium/SITE.ca_filename).unlink()
            (medium/"fluxo-cert.sig").write_bytes(b"x"*64)
            with self.assertRaises(subprocess.CalledProcessError):
                usb.export()
            self.assertEqual([x.split(",")[0] for x in modes], ["ro","remount","ro"])
            self.assertEqual(modes[1], "remount,rw,nodev,nosuid,noexec")
            self.assertFalse((medium/SITE.ca_filename).exists())
            self.assertEqual((medium/"preserve").read_bytes(),b"untouched")

    def test_cert_media(self):
        from fluxo import usb
        player = runpy.run_path(str(Path(__file__).resolve().parents[2]/"player/r1/certificate.py"))
        verify = player["verify_medium"]
        self.assertEqual(player["CERT_KEY"], usb.CERT_KEY)
        key = (self.base/"factory.pub").read_bytes()
        with patch("os.path.ismount", return_value=True):
            office.prepare_cert(self.base, SITE.name, "d"*64, "openssl", self.base/"factory")
            with self.assertRaises(FileExistsError):
                office.prepare_cert(self.base, SITE.name, "d"*64, "openssl", self.base/"factory")
        for check in [usb.verify_medium, verify]:
            with patch.dict(check.__globals__, CERT_OPENSSL=shutil.which("openssl"), CERT_KEY=key):
                check(self.base, SITE.name, "d"*64)
                for name, digest in [("fluxo-1002","d"*64), (SITE.name, "e"*64)]:
                    with self.assertRaises(subprocess.CalledProcessError):
                        check(self.base, name, digest)
        proof = self.base/"fluxo-cert.sig"
        proof.write_bytes(proof.read_bytes()+b"x")
        for check in [usb.verify_medium, verify]:
            with self.assertRaises(ValueError):
                check(self.base, SITE.name, "d"*64)
            with self.assertRaises(FileNotFoundError):
                check(self.base/"missing", SITE.name, "d"*64)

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
