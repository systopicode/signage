"""Disposable R1 setup tests. Never call SSH or change host accounts."""
import importlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock, MagicMock

import first_boot as board

app = importlib.import_module("setup-r1")
USER = "fluxo-0098"
BOOT = b"11223344-0000-0000-0000-000000000001"
NEW = BOOT[:-1] + b"2"
RECORD = "a"*32 + ":" + "b"*64
WEB = "c"*32 + ":" + "d"*64
ADMIN = "a"*23
KEY = "ssh-ed25519 "+"B"*68


class Guided(unittest.TestCase):
    def setUp(self):
        key_path = patch.object(app, "identity_path", return_value=Path("/fixture/id_ed25519"))
        key_path.start()
        self.addCleanup(key_path.stop)
        for target, options in [
            ("sys.stdin.isatty", dict(return_value=True)),
            ("sys.stdout", dict(new=io.StringIO())),
        ]:
            item = patch(target, **options)
            item.start()
            self.addCleanup(item.stop)
        app.sys.stdout.isatty = lambda: True

    def test_identity(self):
        with patch("builtins.input", side_effect=["", "１234", "12", "00123", ";exit", "0098"]):
            self.assertEqual(app.identity(), USER)
        with patch("builtins.input", return_value=USER):
            self.assertEqual(app.identity(), USER)

    def test_unique_active_address(self):
        lease = "{\nname=youyeetoo-r1-v3\nip_address=192.168.2.4\nlease=4102444800\n}"
        with patch.object(Path, "read_text", return_value=lease):
            self.assertEqual(app.suggest_address(USER), "192.168.2.4")
        for text in (lease.replace("4102444800","0"), lease+lease.replace(".4", ".5"),
                     lease.replace("192.168", "123.100"), lease.replace("youyeetoo-r1-v3", "nanopi")):
            with patch.object(Path, "read_text", return_value=text):
                self.assertEqual(app.suggest_address(USER), "")

    def test_wait_for_lan(self):
        with patch.object(app, "suggest_address", return_value=app.REFERENCE), \
                patch.object(app.socket,"create_connection", side_effect=[OSError(),MagicMock()]) as dial, \
                patch.object(app.time, "sleep"):
            self.assertEqual(app.wait_for_address(USER),app.REFERENCE)
            self.assertEqual(dial.call_count,2)
        with patch.object(app,"wait_for_address",side_effect=["",app.REFERENCE]), \
                patch("builtins.input",side_effect=["","invalid",""]):
            self.assertEqual(app.player_address(USER),app.REFERENCE)

    def test_reboot_requires_fresh_boot_and_success(self):
        for state in (0,1):
            with patch.object(app.time,"sleep"), patch.object(app.subprocess,"run",side_effect=[
                    Mock(returncode=255,stderr=b"Connection refused"), Mock(returncode=0,stdout=BOOT),
                    Mock(returncode=0,stdout=NEW), Mock(returncode=state)]) as run:
                args = (["ssh"],"fixture", BOOT, "check", b"fixture")
                if state:
                    with self.assertRaises(ValueError):
                        app.after_reboot(*args)
                else:
                    app.after_reboot(*args)
                for call in run.call_args_list[:-1]:
                    self.assertNotIn("input",call.kwargs)
                self.assertEqual(run.call_args.kwargs["input"],b"fixture")

    def test_untrusted_or_missing_boot_stops_check(self):
        for result in (Mock(returncode=0,stdout=b""), Mock(returncode=255,stderr=b"Host key verification failed.")):
            with patch.object(app.time,"sleep"), patch.object(app.subprocess,"run",return_value=result) as run, \
                    self.assertRaises(ValueError):
                app.after_reboot(["ssh"],"fixture",BOOT,"check",b"fixture")
            self.assertEqual(run.call_count,1)
            self.assertNotIn("input",run.call_args.kwargs)

    def test_declined(self):
        with patch("builtins.input", side_effect=["0098", "", "", "", "n"]), \
                patch.object(app, "public_key", return_value=KEY), \
                patch.object(app, "wait_for_address", return_value=app.REFERENCE), \
                patch.object(app.subprocess, "run", side_effect=AssertionError):
            app.guided(b"fixture")

    def test_keys_and_passwords_only_on_input(self):
        with patch.object(app, "choose_credentials", return_value=(ADMIN,RECORD,WEB)), \
                patch.object(app.subprocess, "run") as call:
            call.return_value.returncode = 0
            call.return_value.stdout = BOOT
            admin = app.first_login(app.REFERENCE, USER, "Insel", KEY)
            with patch.object(app, "install_args", return_value=["script","sha","pkg"]), \
                    patch.object(app,"after_reboot") as finish, patch.object(app,"remember_player") as remember:
                app.finish_setup(app.REFERENCE, USER, b"fixture", admin)
            remember.assert_called_once_with(USER, app.REFERENCE)
            self.assertEqual(finish.call_args.args[2], BOOT)
            self.assertIn("handover",finish.call_args.args[3])
            self.assertEqual(len(call.call_args_list),4)
            probe, apply, secure, install = call.call_args_list
            command = install.args[0][-1]
            self.assertLess(command.index("fluxo-r1 verify"), command.index("cp /usr/lib/fluxo-r1/certificate.py"))
            self.assertIn("StrictHostKeyChecking=yes", apply.args[0])
            self.assertEqual(json.loads(apply.kwargs["input"]),[ADMIN,KEY,"Insel",RECORD,WEB])
            for c in [secure,install]:
                self.assertIn("PreferredAuthentications=publickey", c.args[0])
                self.assertEqual(c.kwargs["input"],(ADMIN+"\n").encode())
                self.assertIn("-T",c.args[0])
            for c in call.call_args_list:
                for secret in (ADMIN,RECORD):
                    self.assertNotIn(secret, str(c.args))
                    self.assertNotIn(secret, app.sys.stdout.getvalue())
            self.assertIn("PermitRootLogin no", secure.args[0][-1])
            self.assertNotIn("passwd -l root", secure.args[0][-1])
            self.assertIn("passwd -l root", install.args[0][-1])
            self.assertIn("verify", install.args[0][-1])
            self.assertIn("reboot", install.args[0][-1])

    def test_refusals(self):
        with patch("builtins.input", side_effect=["", "n"]), self.assertRaises(ValueError):
            app.choose_credentials(USER)
        with patch.object(app.subprocess, "run", return_value=Mock(returncode=1)) as call:
            with self.assertRaises(ValueError):
                app.first_login(app.REFERENCE, USER, "Insel", KEY)
            self.assertNotIn("input",call.call_args.kwargs)
            with self.assertRaises(ValueError):
                app.finish_setup(app.REFERENCE, USER, b"fixture", ADMIN)
            self.assertEqual(call.call_count,2)

    def test_custom(self):
        with patch("builtins.input", side_effect=["e","j"]), \
                patch.object(app.getpass, "getpass", side_effect=["short",ADMIN,"oops",ADMIN,ADMIN,
                             "001", "１２３４５６", "123456","654321","012345","012345"]):
            password, record, web = app.choose_credentials(USER)
            self.assertEqual(password, ADMIN)
            self.assertEqual(record, app.certificate.pin_record(b"012345", bytes.fromhex(record[:32])))
            self.assertNotIn(ADMIN, app.sys.stdout.getvalue())
            self.assertNotIn("012345", app.sys.stdout.getvalue())

    def test_provision_only_saves_verifier(self):
        with tempfile.TemporaryDirectory() as work, patch.object(board,"PIN_FILE", Path(work)/"pin"), \
                patch.object(board, "first_login") as login, patch.object(board.subprocess,"run", return_value=Mock(returncode=0)), \
                patch.object(board,"output",side_effect=["sudo","root P", USER+" P",USER]):
            board.provision(USER, [ADMIN,KEY,"",RECORD,WEB])
            login.assert_called_once_with(USER, ADMIN)
            self.assertEqual(board.PIN_FILE.read_text(), RECORD)
            self.assertEqual(board.PIN_FILE.with_name("fluxo-r1-web").read_text(), WEB)
            self.assertEqual(board.PIN_FILE.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(SystemExit):
                board.provision(USER, [ADMIN,KEY,"",RECORD,WEB])

    def test_resume_preserves_passwords(self):
        with patch("builtins.input", side_effect=["0098","","","j"]), \
                patch.object(app, "public_key", return_value=KEY), \
                patch.object(app, "wait_for_address", return_value=app.REFERENCE), \
                patch.object(app.getpass, "getpass", return_value=ADMIN), \
                patch.object(app, "first_login", side_effect=AssertionError), \
                patch.object(app, "finish_setup") as finish:
            app.guided(b"fixture", resume=True)
            finish.assert_called_once_with(app.REFERENCE, USER, b"fixture", ADMIN, "")

    def test_tty_with_separate_input_pipe(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            login, marker = folder/"login", folder/"pending"
            marker.touch()
            login.write_text('''tty -s && [[ "$PRESET_USER_NAME" == fluxo-0098 ]] || exit 1
[[ ${#PRESET_ROOT_PASSWORD} = 64 ]] || exit 4
[[ "$PRESET_ROOT_PASSWORD" != "$PRESET_USER_PASSWORD" ]] || exit 2
if env | grep -q '^PRESET_'; then exit 3; fi
while read -r -t 0 _; do read -r _; done
unlink "$(dirname "$3")/pending"
''')
            with patch.object(board,"LOGIN",login),patch.object(board,"MARKER",marker):
                board.first_login(USER,ADMIN)
                self.assertFalse(marker.exists())

    def test_bad_input_never_reaches_native_setup(self):
        for row in ([ADMIN,KEY,"","123456"], [ADMIN,"invalid","",RECORD], ["\n"+ADMIN,KEY,"",RECORD]):
            with patch.object(board, "first_login", side_effect=AssertionError), self.assertRaises(SystemExit):
                board.provision(USER,row)


if __name__=="__main__":
    unittest.main()
