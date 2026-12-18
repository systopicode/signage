"""Offline R1 setup tests. No network, root, package manager or disks."""
import base64
import socket
import threading
import os
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("setup_r1", HERE / "setup-r1.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
DEB = b"fixture"
DIGEST = hashlib.sha256(DEB).hexdigest()


class Setup(unittest.TestCase):
    def test_updater_matches_deb(self):
        control = (HERE / "debian/control").read_text().splitlines()
        version = next(line.split()[1] for line in control if line.startswith("Version:"))
        self.assertEqual(app.DEB, f"fluxo-r1_{version}_arm64.deb")
        self.assertIn(f"version='{version}'", (HERE / "install-r1.sh").read_text().splitlines())

    def test_remember_player_pins_initial_key_and_rejects_replacement(self):
        with tempfile.TemporaryDirectory() as work, patch.object(Path, "home", return_value=Path(work)), \
                patch.object(app.subprocess,"check_output") as lookup:
            lookup.return_value="192.168.2.5 ssh-ed25519 first"
            app.remember_player("fluxo-1002","192.168.2.5")
            app.remember_player("fluxo-1002","192.168.2.5")
            lookup.return_value="192.168.2.5 ssh-ed25519 other"
            self.assertRaises(ValueError, app.remember_player, "fluxo-1002","192.168.2.5")
            self.assertEqual(app.player_pin("fluxo-1002").read_text(), "fluxo-1002 ssh-ed25519 first\n")

    def test_via_server_requires_ids_pin_and_verified_session_before_upload(self):
        with tempfile.TemporaryDirectory() as work, patch.object(Path, "home", return_value=Path(work)), \
                patch.object(app, "identity_path", return_value=Path(work)/"id"), \
                patch.object(app.subprocess,"run") as run, patch.object(app, "checked_package") as package, \
                patch.object(app, "open_config") as update:
            for server, player in (("1001","1002"), ("1001","1001"), ("1001;","1002"), ("1001","192.168.2.5")):
                self.assertRaises(ValueError, app.via_server,server,player,"update")
            run.assert_not_called()
            pin = app.player_pin("fluxo-1002")
            pin.parent.mkdir(parents=True)
            pin.write_text("fluxo-1002 ssh-ed25519 test")
            run.return_value.returncode=255
            self.assertRaises(ValueError,app.via_server,"1001","1002","update")
            package.assert_not_called()
            update.assert_not_called()
            run.return_value.returncode=12
            with self.assertRaisesRegex(ValueError, "PLAYER erreicht"):
                app.via_server("1001","1002","check")
            run.return_value.returncode=0
            app.via_server("fluxo-1001","1002","update")
            opts,target,user,deb=update.call_args.args
            self.assertEqual(target,"fluxo-1002@fluxo-1002")
            self.assertIn("-oHostKeyAlias=fluxo-1002",opts)
            self.assertIn("-oStrictHostKeyChecking=yes",opts)
            self.assertTrue(update.call_args.kwargs["update_only"])
            self.assertTrue(any(x.endswith("player_maintenance.py fluxo-1001 1002") for x in opts))
            update.reset_mock()
            with patch.object(app,"project_key",return_value="a"*64) as key:
                app.via_server("1001","1002","check")
                self.assertEqual(key.call_count,2)
                self.assertEqual(key.call_args.args[1:],("fluxo-1001","fluxo-1001"))
            with patch.object(app,"project_key",side_effect=["a"*64,"b"*64]):
                self.assertRaisesRegex(ValueError,"unterschiedliche Projektschlüssel",app.via_server,"1001","1002","check")
            self.assertIn("dpkg-query",run.call_args.args[0][-1])
            update.assert_not_called()
            app.via_server("1001","1002","shell")
            self.assertEqual(run.call_args.args[0][-2:],["-t",target])

    def test_site_setup_takes_key_only_from_verified_server(self):
        for key in ("a"*64, "0"*64, "invalid"):
            with patch("builtins.input", side_effect=["n", "192.168.11.2", "fluxo-1002", "fluxo-1001", "", "j"]), \
                    patch.object(app, "maintenance_ssh", return_value=["ssh"]), \
                    patch.object(app.ssl, "PEM_cert_to_DER_cert", return_value=b"fixture"), \
                    patch.object(app.subprocess, "check_output", side_effect=["fluxo-1001\ncert", key]) as read, \
                    patch.object(app.subprocess, "run") as run:
                if key != "a"*64:
                    self.assertRaises(ValueError, app.certificates, True)
                    run.assert_not_called()
                    continue
                app.certificates(True)
                command = read.call_args.args[0]
                self.assertIn("StrictHostKeyChecking=yes", command)
                self.assertIn("fluxo-1001", command)
                self.assertIn("/etc/fluxo-approval.pub", command[-1])
                self.assertEqual(shlex.split(run.call_args.args[0][-1])[-1], key)

    def test_site_pin_never_replaces_existing_project(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            script = (HERE / "install-cert.sh").read_text().split("project=/etc/", 1)[1].split('cat > "$work/', 1)[0]
            script = ("set -eu\nwork=$(mktemp -d)\ntrap 'rm -rf -- \"$work\"' EXIT\nproject=/etc/" + script)
            script = script.replace("/etc/", shlex.quote(work) + "/")
            def attempt(key):
                return subprocess.run(["bash", "-c", script, "cert", "signed", "profile", key],
                                      text=True, capture_output=True, timeout=5).returncode
            target = folder / "fluxo-approval.pub"
            self.assertNotEqual(attempt("0"*64), 0)
            self.assertNotEqual(attempt("bad"), 0)
            self.assertFalse(target.exists())
            self.assertEqual(attempt("a"*64), 0)
            self.assertEqual(attempt("a"*64), 0)
            self.assertNotEqual(attempt("b"*64), 0)
            self.assertEqual(target.read_text(), "a"*64)
            self.assertEqual(target.stat().st_mode & 0o777, 0o644)
            target.chmod(0o666)
            self.assertNotEqual(attempt("a"*64), 0)
            target.chmod(0o644)
            target.rename(folder / "original")
            target.symlink_to(folder / "original")
            self.assertNotEqual(attempt("a"*64), 0)

    def test_wrong_project_stops_before_pairing(self):
        for key in ["0"*64, "invalid", "b"*64]:
            with patch.object(app, "identity", return_value="fluxo-1002"), \
                    patch("builtins.input", side_effect=["192.168.11.2", "fluxo-1001"]), \
                    patch.object(app.subprocess,"check_output",side_effect=["a"*64, key]), \
                    patch.object(app.subprocess,"run") as run, self.assertRaises(ValueError):
                app.pair_cms()
            run.assert_not_called()

    def test_credentials_require_terminal(self):
        for reader, writer in ((False, True), (True, False)):
            with patch.object(app.sys.stdin, "isatty", return_value=reader), \
                    patch.object(app.sys.stdout, "isatty", return_value=writer), \
                    patch("builtins.input", side_effect=AssertionError), self.assertRaises(ValueError):
                app.guided(DEB)

    def test_proposal_and_cancel_restore_screen(self):
        for answer in ("j", KeyboardInterrupt):
            with patch.object(app.sys, "stdout", io.StringIO()) as output, \
                    patch("builtins.input", side_effect=["", answer]), \
                    patch.object(app.secrets, "choice", return_value="a"), \
                    patch.object(app.secrets, "randbelow", return_value=12345), \
                    patch.object(app.subprocess, "run", side_effect=AssertionError):
                if answer == "j":
                    password, record, web = app.choose_credentials("fluxo-0098")
                    self.assertNotEqual(web,record)
                    self.assertEqual(password, "aaaaa-aaaaa-aaaaa-aaaaa")
                    self.assertEqual(record, app.certificate.pin_record(b"00012345", bytes.fromhex(record[:32])))
                else:
                    with self.assertRaises(KeyboardInterrupt):
                        app.choose_credentials("fluxo-0098")
                screen = output.getvalue().split("1049h")[-1]
                self.assertIn("Wartungspasswort", screen)
                self.assertIn("00012345", screen)
                self.assertNotIn("Root", screen)
                self.assertTrue(screen.endswith("\033[?1049l"))

    def setUp(self):
        tty = patch.object(app.sys.stdout, "isatty", return_value=False)
        tty.start()
        self.addCleanup(tty.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for folder in ("etc", "run", "proc/device-tree", "sys/block/mmcblk1/device", "boot",
                       "home/signage", "var/lib", "boot/dtb/rockchip/overlay", "etc/systemd/system"):
            (self.root / folder).mkdir(parents=True, exist_ok=True)
        for name, value in {
            "etc/armbian-release": "BOARD=youyeetoo-r1-v3\n",
            "etc/os-release": "VERSION_CODENAME=trixie\n",
            "proc/device-tree/compatible": "youyeetoo,r1\0rockchip,rk3588\0",
            "home/signage/.Xauthority": "fixture",
            "boot/armbianEnv.txt": "rootdev=UUID=fixture\nextraargs=cma=256M\n",
            "boot/dtb/rockchip/overlay/rockchip-rk3588-panthor-gpu.dtbo": "fixture",
            "sys/block/mmcblk1/device/type": "SD",
            "r1.known_hosts": "fixture",
        }.items():
            (self.root / name).write_text(value)
        # Only the test copy sees fixtures. Never give the production script a path override.
        script = (HERE / "install-r1.sh").read_text()
        for prefix in ("var", "etc", "sys", "run", "boot", "proc", "home"):
            script = script.replace("/" + prefix + "/", str(self.root) + "/" + prefix + "/")
        script = script.replace("/usr/share/plymouth",str(self.root)+"/plymouth").replace("/usr/lib/*/plymouth",str(self.root)+"/lib/*/plymouth")
        script = script.replace("export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C", STUBS)
        (self.root / "install-r1.sh").write_text(script)
        self.log = self.root / "log"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", "test.key",
                        "-outpubkey", "fluxo-r1-release.pub"], check=True, cwd=self.root)
        (self.root/app.DEB).write_bytes(DEB)
        subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", "test.key",
                        "-in", app.DEB, "-out", app.DEB+".sig"], check=True, cwd=self.root)
        (self.root/"etc/fluxo-r1-release.pub").write_bytes((self.root/"fluxo-r1-release.pub").read_bytes())

    def simulate(self, mode="reference", url="", **env):
        with patch.object(app, "HERE", self.root), patch.object(app, "PACKAGE_HASH", DIGEST), \
                patch.object(app.subprocess, "check_output",
                             return_value="256 SHA256:QRRuOp35ow9ky+oQ49okEZSyMELCx3m8IBilqm2EcBY"), \
                patch.object(app.subprocess, "run") as call:
            call.return_value.returncode = 0
            app.install(mode, app.REFERENCE, "root", DEB, url)
            ssh = call.call_args.args[0]
            self.assertIn("StrictHostKeyChecking=" + ("ask" if mode == "emmc" else "yes"), ssh)
            args = shlex.split(ssh[-1])
        self.assertEqual(args[:2], ["/bin/bash", "-c"])
        self.assertIn("function dpkg", args[2])
        self.assertEqual(base64.b64decode(args[6]), DEB)
        self.log.write_text("")
        return subprocess.run(args, cwd=self.root, timeout=5, capture_output=True, text=True,
                              env=dict(PATH=os.environ["PATH"], LOG=str(self.log), **env))

    def test_cert_config_has_no_flash_or_unpinned_connection(self):
        for option in ("5", "6"):
            answers = [option, "n", app.REFERENCE, "setup"]
            if option == "5":
                answers.extend(("fluxo-1001", "", "j"))
            with patch("builtins.input", side_effect=answers), patch("sys.argv", ["setup-r1.py"]), \
                    patch.object(app, "checked_package", side_effect=AssertionError), \
                    patch.object(app.subprocess, "check_output",
                                 side_effect=["fluxo-1001\n-----BEGIN CERTIFICATE-----\nYQ==\n-----END CERTIFICATE-----", "a"*64]), \
                    patch.object(app.subprocess, "run") as call:
                call.return_value.returncode = 0
                app.main()
            call.assert_called_once()
            ssh = call.call_args.args[0]
            self.assertIn("StrictHostKeyChecking=yes", ssh)
            if option == "5":
                self.assertIn("ClearAllForwardings=yes", ssh)
                self.assertEqual(shlex.split(ssh[-1])[-1], "a"*64)
                profile = json.loads(base64.b64decode(shlex.split(ssh[-1])[-2]))
                self.assertEqual(profile["host"], "fluxo-1001.local")
                self.assertEqual(profile["sha256"], hashlib.sha256(b"a").hexdigest())
            else:
                self.assertIn("ExitOnForwardFailure=yes", ssh)
                self.assertIn("127.0.0.1:18765:127.0.0.1:18765", ssh)
                self.assertIn("-u signage ", ssh[-1])

    def test_ssh_access_rolls_back_and_checks_without_reload(self):
        drop = self.root / "player.conf"
        script = (HERE / "secure-access.sh").read_text()
        script = (script.replace("/etc/ssh/sshd_config.d/00-fluxo-player.conf", str(drop))
                  .replace("/usr/sbin/sshd", "test_sshd").replace("cat /proc/sys/kernel/random/boot_id","echo boot"))
        stubs = """

function id { if [ "$1" = -u ]; then echo 0; else echo sudo; fi; }
function hostname { echo fluxo-0098; }
function passwd { if [ "$2" = root ]; then echo root L; else echo user P; fi; }
function systemctl { echo "$*" >> "$LOG"; }
function test_sshd {
    [ "$1" = -T ] || return 0
    awk '{print tolower($0)}' "$config"
    echo 'disableforwarding no'
    if [ -n "$EXTRA" ]; then echo "$EXTRA"; fi
}
"""
        def run(mode="", extra=""):
            return subprocess.run(["/bin/bash", "-c", stubs + script, "fixture", "fluxo-0098", mode],
                env=dict(PATH=os.environ["PATH"],LOG=str(self.log),SUDO_USER="fluxo-0098",EXTRA=extra),
                timeout=5,capture_output=True,text=True,cwd=self.root)
        for extra in ("allowusers other","permitopen any","allowagentforwarding yes"):
            self.assertNotEqual(run(extra=extra).returncode,0)
            self.assertFalse(drop.exists())
        result = run()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn("boot",result.stdout)
        before = self.log.read_text()
        self.assertEqual(run("check").returncode,0)
        self.assertNotEqual(run("check", "permitopen any").returncode,0)
        self.assertEqual(self.log.read_text(),before)
        self.assertTrue(drop.exists())

    def test_handover(self):
        self.log.touch()
        user = "fluxo-0098"
        helper = self.root / "certificate.py"
        helper.write_text("fixture")
        (self.root / "etc/fluxo-r1-pin").write_text("private-fixture")
        (self.root / "sys/block/mmcblk0/device").mkdir(parents=True)
        (self.root / "sys/block/mmcblk0/device/type").write_text("MMC")
        (self.root / "secure-access.sh").write_text('test "$1" = fluxo-0098 && test "$2" = check')
        script = self.root / "install-r1.sh"
        script.write_text(script.read_text().replace("/usr/bin/python3 -BI", "true")
                          .replace("/usr/local/lib/fluxo-r1-certificate.py", str(helper)))
        with patch.object(app, "HERE", self.root), patch.object(app, "PACKAGE_HASH", DIGEST):
            args = shlex.split(app.handover_command(DEB,user,app.REFERENCE))
        for failure in ("", "NO_START", "CHANGED", "RESTARTS", "NO_EMMC"):
            result = subprocess.run(args,cwd=self.root,timeout=5,capture_output=True,text=True,
                env=dict(PATH=os.environ["PATH"],LOG=str(self.log),VERIFY="1",**({failure:"1"} if failure else {})))
            self.assertEqual(result.returncode == 0, not failure, result.stderr)
            self.assertEqual("Geräteübergabe" in result.stdout, not failure)
            self.assertNotIn("private-fixture",result.stdout)
            self.assertEqual(self.log.read_text(),"")
            if not failure:
                for value in (user,"Insel 02",app.REFERENCE,"SHA256:fixture","0.1.32"):
                    self.assertIn(value,result.stdout)

    def test_url_saved_and_preserved(self):
        url = "https://example.org/03/?v=2&lang=de"
        for arg in (url, ""):
            result = self.simulate(url=arg)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((self.root/"etc/fluxo-r1-start-url").read_text().strip(), url)

    def test_compositor_install_failure_keeps_player_running(self):
        result = self.simulate(MISSING_PICOM="1", APT_FAILURE="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.log.read_text().splitlines(), ["apt"])
        self.assertIn("picom", result.stderr)

    def test_existing(self):
        for _ in range(2):
            run = self.simulate()
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(self.log.read_text().splitlines(), ["install", "stop", "restart"])
            self.assertCountEqual((self.root / 'etc/fluxo-r1.sha256').read_text().splitlines(),
                                  [DIGEST + '  /usr/lib/fluxo-r1/' + f for f in ('player.sh','fluxo.png')])
            check = self.root / 'etc/systemd/system/fluxo-r1.service.d/10-integrity.conf'
            self.assertIn('ExecStartPre=-/usr/bin/sha256sum --strict -c', check.read_text())

    def test_start_address(self):
        answers = ["file:///tmp/no", "http://example.org", "https://a:b@example.org",
                   "https://example.org:65536", "https://bad host/", "https://example.org/insel_03/?lang=de&mode=1"]
        with patch("builtins.input", side_effect=answers):
            self.assertEqual(app.start_page(), answers[-1])
        with patch("builtins.input", return_value=""):
            self.assertEqual(app.start_page(keep=True), "")

    def test_browser_opens_only_local_link_once(self):
        link = b"http://127.0.0.1:18765/#" + b"x"*43
        with tempfile.TemporaryFile() as f, patch.object(app.sys, "stdout"), patch.object(app.subprocess,"run") as call:
            f.write(link.replace(b"127.0.0.1", b"elsewhere") + b"\n" + b" "*4000 + link + b"\r\n" + link + b"\n")
            f.seek(0)
            app.relay_config(f)
            call.assert_called_once_with(["/usr/bin/osascript", "-"], input=b'open location "' + link + b'"\n')

    def test_update_menu(self):
        with patch("builtins.input", side_effect=["U", app.REFERENCE, "fluxo-1002", "https://example.org/insel_03/"]), \
                patch("sys.argv", ["setup-r1.py"]), patch.object(app, "checked_package") as pkg, \
                patch.object(app, "identity_path", return_value=self.root/"fixture"), \
                patch.object(app, "PACKAGE_HASH", DIGEST), patch.object(app.subprocess, "run") as call:
            for name in ("certificate.py", "install-cert.sh"):
                (self.root/name).write_bytes((HERE/name).read_bytes())
            self.enterContext(patch.object(app, "HERE", self.root))
            pkg.return_value.read_bytes.return_value = DEB
            call.return_value.returncode = 0
            app.main()
            call.assert_called_once()
            ssh = call.call_args.args[0]
            self.assertIn("StrictHostKeyChecking=yes", ssh)
            self.assertIn("127.0.0.1:18765:127.0.0.1:18765", ssh)
            self.assertEqual(shlex.split(ssh[-1])[-1], "https://example.org/insel_03/")
            script = shlex.split(ssh[-1])[3]
            self.assertIn("fluxo-r1 update", script)
            self.assertIn("fluxo-r1 verify", script)
            self.assertIn(app.INSTALL_CONFIG, script)
            self.assertNotIn("reboot", script)
            self.assertIn("runuser -u signage", script)

    def test_certificate_recovery_after_update(self):
        unit = self.root / "fluxo-r1-cert.service"
        unit.touch()
        script = app.INSTALL_CONFIG.replace("/usr/local/lib/", str(self.root)+"/").replace(
            "/usr/lib/fluxo-r1/", str(self.root)+"/").replace("/etc/systemd/system/", str(self.root)+"/")
        (self.root/"certificate.py").write_text("pass")
        for state, expected in (("active","restart"), ("failed","restart"), ("inactive",""), ("disabled","")):
            result = subprocess.run(["bash","-ec", """
function sha256sum { true; }
function sync { test -s "$2"; }
function sleep { true; }
function systemctl {
    case "$1" in
      is-active) test "$STATE" = active ;;
      is-failed) test "$STATE" = failed || test "$STATE" = disabled ;;
      is-enabled) test "$STATE" != disabled ;;
      restart) STATE=active; echo restart ;;
    esac
}
""" + script], capture_output=True, text=True, env=dict(os.environ,STATE=state))
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(result.stdout.strip(),expected)

    def test_update_without_tunnel(self):
        with patch.object(app,"HERE",self.root), patch.object(app,"PACKAGE_HASH",DIGEST), patch.object(app.subprocess,"run") as call:
            app.open_config(["ssh"],"fluxo-1002@192.168.2.4","fluxo-1002",DEB,update_only=True)
            call.assert_called_once()
            args=call.call_args.args[0]
            self.assertNotIn("-L",args)
            self.assertIn("fluxo-r1 verify",args[-1])
            self.assertNotIn("runuser -u signage -- /usr/bin/python3 -BI",args[-1])

    def test_remote_comparison_cannot_restart_or_install(self):
        with patch.object(app,"HERE",self.root), patch.object(app,"PACKAGE_HASH",DIGEST), \
                patch.object(app,"mac_maintenance",return_value=True) as touch:
            app.open_config(["ssh"],"fluxo-1002@fluxo-1002","fluxo-1002",DEB,update_only=True,verify_only=True)
            launch = shlex.split(touch.call_args.args[2])
            self.assertIn("fluxo-r1 verify", launch[3])
            self.assertNotIn("fluxo-r1 update", launch[3])
            self.assertNotIn("systemctl", launch[3])

    def running_update(self, **env):
        runtime = self.root/"run/fluxo-r1"
        runtime.mkdir()
        with socket.socket(socket.AF_UNIX) as sock, socket.socket(socket.AF_UNIX) as config:
            config.bind(str(runtime/"config.sock"))
            sock.bind(str(runtime/"cursor.sock"))
            def serve(server, cursor):
                with server.accept()[0] as connection:
                    if cursor:
                        connection.recv(1)
                        connection.sendall(b"0")
                    else:
                        connection.sendall(b"http://127.0.0.1:18765/#" + b"x"*43 + b"\n")
            for server in (sock, config):
                server.listen()
                threading.Thread(target=serve, args=(server,server is sock), daemon=True).start()
            return self.simulate("update", **env)

    def test_update_existing_only(self):
        self.assertNotEqual(self.simulate("update").returncode, 0)
        self.assertEqual(self.log.read_text(), "")
        (self.root/"etc/fluxo-r1-pin").touch()
        dropin = self.root/"etc/systemd/system/fluxo-r1.service.d"
        dropin.mkdir()
        (dropin/"emmc.conf").touch()
        result = self.running_update(PREVIOUS="1", OFFLINE="1")
        self.assertTrue(Path(str(self.log)+".synced").exists())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.log.read_text().splitlines(), ["install", "stop", "restart"])
        self.assertFalse((self.root/"boot/armbianEnv.txt.before-fluxo").exists())
        # Missing config socket on an active USB service must roll back both services.
        usb_unit = self.root / "etc/systemd/system/fluxo-usb-input.service"
        usb_unit.touch()
        result = self.simulate("update", VERIFY="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("USB-Eingabesteuerung", result.stderr)
        self.assertEqual(self.log.read_text().splitlines().count("restart"), 4, result.stderr)
        usb_unit.unlink()
        result = self.simulate("update", VERIFY="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.log.read_text().splitlines().count("install"), 2, result.stderr)

    def test_legacy_start_failure(self):
        (self.root/"etc/fluxo-r1-pin").write_text("fixture")
        dropin=self.root/"etc/systemd/system/fluxo-r1-preview.service.d"
        dropin.mkdir()
        (dropin/"emmc.conf").touch()
        (dropin.parent/"fluxo-r1-preview.timer").write_text("[Timer]\nOnBootSec=15s\n")
        result=self.simulate("update",PREVIOUS="1")
        self.assertNotEqual(result.returncode,0)
        self.assertIn("PLAYER Config",result.stderr)
        self.assertIn("enable --now fluxo-r1-preview.timer",self.log.read_text(),result.stderr)
        self.assertFalse((dropin.parent/"fluxo-r1.service.d/emmc.conf").exists())
        self.assertEqual((self.root/"etc/fluxo-r1-pin").read_text(),"fixture")

    def test_refusals(self):
        for env in ({"BROKEN": "1"}, {"NO_SCREEN": "1"}, {"NEWER": "1"}):
            self.assertNotEqual(self.simulate(**env).returncode, 0)
            self.assertEqual(self.log.read_text(), "")
        (self.root / "etc/armbian-release").write_text("BOARD=nanopi\n")
        self.assertNotEqual(self.simulate().returncode, 0)
        self.assertEqual(self.log.read_text(), "")

    def test_refuse_sd(self):
        (self.root / "sys/block/mmcblk1/device/type").write_text("SD")
        result = self.simulate("emmc")
        self.assertIn("eMMC", result.stderr)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.log.read_text(), "")

    def test_verify_only(self):
        for changed in ("", "1"):
            result = self.simulate("verify", VERIFY="1", CHANGED=changed)
            self.assertEqual(result.returncode == 0, not changed, result.stderr)
            self.assertEqual(self.log.read_text(), "")

    def test_ubuntu(self):
        os_release = self.root / "etc/os-release"
        os_release.write_text("ID=ubuntu\nVERSION_CODENAME=resolute\n")
        self.test_emmc()
        unavailable = self.simulate("emmc", NO_NATIVE="1")
        self.assertNotEqual(unavailable.returncode, 0)
        self.assertNotIn("install", self.log.read_text())
        os_release.write_text("ID=ubuntu\nVERSION_CODENAME=noble\n")
        self.assertNotEqual(self.simulate("emmc").returncode, 0)
        self.assertEqual(self.log.read_text(), "")

    def test_emmc(self):
        (self.root / "sys/block/mmcblk1/device/type").write_text("MMC")
        (self.root / "home/signage/.Xauthority").unlink()
        (self.root / "home/signage").rmdir()
        for _ in range(2):
            run = self.simulate("emmc")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("enable fluxo-r1.timer", self.log.read_text())
            params = (self.root / "boot/armbianEnv.txt").read_text()
            self.assertEqual(params.count("panthor-gpu"), 1)
            self.assertEqual(params.count("quiet"), 1)
            self.assertIn("extraargs=cma=256M quiet systemd.show_status=false vt.global_cursor_default=0", params)
            self.assertNotIn("quiet", (self.root / "boot/armbianEnv.txt.before-fluxo").read_text())
            self.assertIn("xwallpaper --zoom", (self.root / "etc/X11/Xsession.d/45fluxo-background").read_text())

    def test_plymouth(self):
        (self.root / "sys/block/mmcblk1/device/type").write_text("MMC")
        (self.root / "home/signage/.Xauthority").unlink()
        (self.root / "home/signage").rmdir()
        plugin=self.root/"lib/test/plymouth"
        plugin.mkdir(parents=True)
        (plugin/"script.so").touch()
        (self.root/("boot/initrd.img-"+os.uname().release)).touch()
        for _ in range(2):
            run=self.simulate("emmc")
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn("-R fluxo",self.log.read_text())
            self.assertEqual((self.root/"boot/armbianEnv.txt").read_text().count(" splash"),1)
            self.assertTrue((self.root/"plymouth/themes/fluxo/fluxo.script").is_file())

    def native_boot(self):
        boot = self.root / "boot"
        (self.root / "sys/block/mmcblk1/device/type").write_text("MMC")
        (self.root / "etc/os-release").write_text("ID=ubuntu\nVERSION_CODENAME=resolute\n")
        (boot / "boot.cmd").write_text("splash plymouth.ignore-serial-consoles")
        (boot / "armbianEnv.txt").write_text("bootlogo=false\nextraargs=cma=256M\n")
        (boot / ("initrd.img-" + os.uname().release)).write_bytes(b"old")
        (boot / ("uInitrd-" + os.uname().release)).write_bytes(b"header" + b"old")
        (boot / "uInitrd").symlink_to("uInitrd-" + os.uname().release)
        hook = self.root / "etc/initramfs/post-update.d/99-uboot"
        hook.parent.mkdir(parents=True)
        hook.touch(mode=0o755)
        plugin = self.root / "lib/test/plymouth"
        plugin.mkdir(parents=True)
        (plugin / "script.so").touch()
        return boot

    def test_native_logo_update(self):
        boot = self.native_boot()
        (self.root/"etc/fluxo-r1-pin").touch()
        dropin = self.root/"etc/systemd/system/fluxo-r1.service.d"
        dropin.mkdir()
        (dropin/"emmc.conf").touch()
        (boot/"boot.cmd").write_text(
            'splash plymouth.ignore-serial-consoles\nsetenv serialcon "ttyS2"\n'
            'if test "${console}" = "display"; then setenv consoleargs "console=tty1"; fi\n'
            'if test "${console}" = "serial"; then setenv consoleargs "console=${serialcon},1500000"; fi\n')
        (boot/"armbianEnv.txt").write_text("console=both\nbootlogo=false\nextraargs=cma=256M\n")
        result = self.running_update(VERIFY="1", UBUNTU="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--set default.plymouth", self.log.read_text())
        params = (boot/"armbianEnv.txt").read_text()
        self.assertEqual(params.count("bootlogo=true"),1)
        self.assertIn("console=serial\n",params)
        script = (self.root/"plymouth/themes/fluxo/fluxo.script").read_text()
        self.assertIn("Window.GetHeight() > size", script)
        self.assertIn("(Window.GetWidth() - size) / 2", script)
        self.assertIn("(Window.GetHeight() - size) / 2", script)
        self.assertNotIn(" splash",params)
        self.assertIn("cma=256M quiet",params)
        self.assertEqual(next(boot.glob("fluxo-start.*/armbianEnv.txt")).read_text(),"console=both\nbootlogo=false\nextraargs=cma=256M\n")

    def test_existing_theme_migrates_boot_status_without_rebuilding(self):
        boot = self.native_boot()
        (self.root/"etc/fluxo-r1-pin").touch()
        dropin = self.root/"etc/systemd/system/fluxo-r1.service.d"
        dropin.mkdir()
        (dropin/"emmc.conf").touch()
        theme = self.root/"plymouth/themes/fluxo"
        theme.mkdir(parents=True)
        (theme/"fluxo.png").write_bytes(DEB)
        (theme/"fluxo.plymouth").touch()
        current=(HERE/"install-r1.sh").read_text().split("<<'SCRIPT'\n",1)[1].split("\nSCRIPT\n",1)[0]
        (theme/"fluxo.script").write_text(current+"\n")
        (theme.parent/"default.plymouth").symlink_to(theme/"fluxo.plymouth")
        old = ("console=both\nbootlogo=true\noverlays=panthor-gpu\n"
               "extraargs=cma=256M quiet systemd.show_status=error vt.global_cursor_default=0\n")
        env = boot/"armbianEnv.txt"
        env.write_text(old)
        result = self.running_update(VERIFY="1", UBUNTU="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(env.read_text(),old.replace("=error","=false"))
        self.assertEqual((boot/"armbianEnv.txt.before-fluxo").read_text(),old)
        self.assertEqual((boot/"uInitrd").read_bytes(),b"headerold")
        self.assertNotIn("--set default.plymouth", self.log.read_text())

    def test_incomplete_boot_logo_restores_images(self):
        boot = self.native_boot()
        (self.root / "home/signage/.Xauthority").unlink()
        (self.root / "home/signage").rmdir()
        script = self.root/"plymouth/themes/fluxo/fluxo.script"
        script.parent.mkdir(parents=True)
        script.write_text("previous logo")
        result = self.simulate("emmc", UBUNTU="1", NO_LOGO="1")
        self.assertEqual(script.read_text(), "previous logo")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Startlogo fehlt",result.stderr)
        self.assertEqual((boot / "uInitrd").read_bytes(),b"headerold")
        self.assertEqual((boot / ("initrd.img-" + os.uname().release)).read_bytes(),b"old")
        self.assertIn("bootlogo=false",(boot/"armbianEnv.txt").read_text())

    def test_reject_signature_and_changed_pin(self):
        signature = self.root/(app.DEB+".sig")
        original = signature.read_bytes()
        signature.write_bytes(bytes(64))
        self.assertNotEqual(self.simulate().returncode, 0)
        self.assertNotIn("install", self.log.read_text())
        signature.write_bytes(original)
        (self.root/"etc/fluxo-r1-release.pub").write_bytes(b"other")
        self.assertNotEqual(self.simulate().returncode, 0)
        self.assertNotIn("install", self.log.read_text())

    def test_invalid_address_and_package(self):
        for address in ("127.0.0.1", "8.8.8.8", "192.168.10.217 -o"):
            with self.assertRaises(ValueError):
                app.target(address)
        with self.assertRaises(ValueError):
            app.flash_r1.check(self.root / "install-r1.sh", DIGEST)


STUBS = r"""

function id {
    case "$*" in
        -u) echo 0;;
        '-u signage') echo 1001;;
        '-Gn signage') echo signage;;
        *) [ -d home/signage ];;
    esac
}
function plymouth-set-default-theme { echo "$*" >> "$LOG"; }
function plymouth { true; }
function update-alternatives { echo "$*" >> "$LOG"; }
function update-initramfs {
    printf new > "$initrd"
    printf "%064dnew" 0 > "$uboot"
}
function lsinitramfs {
    echo usr/lib/fixture/plymouth/script.so
    echo usr/share/plymouth/themes/fluxo/fluxo.plymouth
    echo usr/share/plymouth/themes/fluxo/fluxo.script
    if [ -z "${NO_LOGO:-}" ]; then echo usr/share/plymouth/themes/fluxo/fluxo.png; fi
}
if [ -n "${UBUNTU:-}" ]; then unset -f plymouth-set-default-theme; fi
function dpkg {
    case "$1" in
        --print-architecture) echo arm64;;
        --compare-versions) [ "$2" != 9 ];;
        --dry-run) true;;
        -i) echo install >> "$LOG";;
        *) exit 99;;
    esac
}
function dpkg-deb {
    if [ "$1" = -x ]; then
        mkdir -p "$3/usr/lib/fluxo-r1"
        printf fixture > "$3/usr/lib/fluxo-r1/player.sh"
        printf fixture > "$3/usr/lib/fluxo-r1/fluxo.png"
        return
    fi
    case "$3" in
        Package) echo fluxo-r1;;
        Version) echo '0.1.32';;
        Architecture) echo arm64;;
    esac
}
function dpkg-query {
    if [ -n "${PREVIOUS:-}" ]; then echo '0.1.0~preview2'; return; fi
    if [ -n "${VERIFY:-}" ]; then echo '0.1.32'; else [ -z "${NEWER:-}" ] || echo 9; fi
}
function diff { [ -z "${CHANGED:-}" ]; }
function sha256sum {
    if [ "$1" = --status ]; then [ -z "${BROKEN:-}" ] && shasum -a 256 -c -
    else shasum -a 256 "$@"; fi
}
function flock { true; }
function sync { touch "$LOG.synced"; }
function runuser { [ -z "${NO_SCREEN:-}" ] && echo 'HDMI-1 connected primary 1920x1080+0+0'; }
function curl { [ -z "${OFFLINE:-}" ]; }
function systemctl {
    case "$1" in
        is-enabled) true;;
        is-active) [ "$3" != fluxo-player ] && [ -z "${NO_START:-}" ];;
        show) case "$3" in User) echo signage;; Transient) echo yes;; NRestarts) echo "${RESTARTS:-0}";; esac;;
        stop|restart) echo "$1" >> "$LOG";;
        disable|enable|set-default) echo "$*" >> "$LOG";;
        daemon-reload) true;;
        *) exit 99;;
    esac
}
function sleep { true; }
function lsblk { echo mmcblk1; }
function findmnt {
    if [ "$1" = -rno ] && [ -z "${NO_EMMC:-}" ]; then echo /dev/mmcblk0p1; else echo 179:1; fi
}
function hostnamectl { echo 'Insel 02'; }
function ssh-keygen { echo '256 SHA256:fixture'; }
function apt-cache { [ -z "${NO_NATIVE:-}" ] && echo "Package: $3"; }
function xinput { true; }
function picom { true; }
if [ -n "${MISSING_PICOM:-}" ]; then unset -f picom; fi
function apt-get { echo apt >> "$LOG"; [ -z "${APT_FAILURE:-}" ]; }
function useradd { mkdir home/signage; }
function passwd { echo 'signage L'; }
function install {
    if [ "$1" = -m ]; then cp "$3" "$4"; else mkdir -p "${!#}"; fi
}
"""

if __name__ == "__main__":
    unittest.main()
