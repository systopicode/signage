from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import fluxo_touch as t


class Touch(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.home = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(t, "HOME", self.home))
        stack.enter_context(patch.object(t, "enabled", return_value=True))
        self.pin = stack.enter_context(patch.object(t, "pin", return_value=(
            "fluxo-1001-"+"a"*64, "test-key", "fluxo-1001", "192.0.2.1", "22", "id")))
        stack.enter_context(patch.object(t.sys.stdin, "isatty", return_value=True))
        stack.enter_context(patch.object(t.getpass, "getpass", return_value="dummy-password"))
        self.vault = stack.enter_context(patch.object(t, "vault", side_effect=lambda op,n,d:
            b"sealed" if op=="seal" else b"dummy-password"))
        self.run_cmd = stack.enter_context(patch.object(t.sp, "run"))

    def test_setup_and_update(self):
        opts = ["ssh"]
        self.assertTrue(t.maintenance(opts, "fluxo-1001", None))
        item, = self.home.glob("*.box")
        self.assertEqual(item.read_bytes(), b"sealed")
        self.assertEqual(item.stat().st_mode & 0o777, 0o600)
        self.assertTrue(t.maintenance(opts, "fluxo-1001", "cd test && sudo run"))
        self.assertEqual(self.vault.call_args.args[0], "open")
        for call in self.run_cmd.call_args_list:
            args = call.args[0]
            self.assertNotIn("dummy-password", str(args))
            self.assertIn("-oStrictHostKeyChecking=yes", args)
            self.assertIn("-T", args)
            self.assertEqual(call.kwargs["input"], b"dummy-password\n")
        self.assertEqual(args[-1], "cd test && sudo -k -S -p '' -- run")

    def test_player_update_preserves_explicit_maintenance_transport(self):
        proxy = "-oProxyCommand=/usr/bin/ssh -T fluxo-1001 /usr/bin/python3 -BI /fixture/player_maintenance.py fluxo-1001 1002"
        config = "user fluxo-1002\nhostname fluxo-1002\nport 22\nidentityfile id\nuserknownhostsfile hosts"
        with patch.object(t, "pin", self.original), patch.object(t.sp,"check_output", side_effect=[config,"fluxo-1002 ssh-ed25519 pin"]):
            self.assertTrue(t.maintenance(["ssh",proxy],"fluxo-1002@fluxo-1002","sudo test"))
        for call in self.run_cmd.call_args_list:
            self.assertIn(proxy,call.args[0])
            self.assertIn("-oHostKeyAlias=fluxo-1002",call.args[0])

    def test_failed_setup(self):
        self.run_cmd.side_effect = t.sp.CalledProcessError(1, ["ssh"])
        with self.assertRaises(t.sp.CalledProcessError):
            t.maintenance(["ssh"], "fluxo-1001", None)
        self.assertFalse(list(self.home.glob("*.box")))

    def test_cancel(self):
        self.vault.side_effect = ValueError()
        with self.assertRaises(ValueError):
            t.maintenance(["ssh"], "fluxo-1001", "sudo test")
        self.run_cmd.assert_not_called()

    def test_missing_pin(self):
        self.pin.side_effect = ValueError()
        self.assertFalse(t.maintenance(["ssh"], "fluxo-1001", "sudo test"))
        self.vault.assert_not_called()

    def test_key_change(self):
        with patch.object(t, "pin", self.original), patch.object(t.sp, "check_output",
                side_effect=["user fluxo-1001\nhostname 192.0.2.1\nport 22\nidentityfile id\nuserknownhostsfile hosts", "ip ssh-ed25519 key1",
                             "user fluxo-1001\nhostname 192.0.2.1\nport 22\nidentityfile id\nuserknownhostsfile hosts", "ip ssh-ed25519 key2"]):
            self.assertNotEqual(t.pin(["ssh"], "fluxo-1001")[0], t.pin(["ssh"], "fluxo-1001")[0])

    original = staticmethod(t.pin)


if __name__ == "__main__":
    unittest.main()
