import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fluxo import usb_policy as policy

HASH = "A"*43+"="
def device(number, interfaces, action="block"):
    return (f'{number}: {action} id abcd:1234 serial "" name "USB storage" hash "{HASH}" '
            f'via-port "2-1.3" with-interface {interfaces} with-connect-type "hotplug"\n')


class UsbPolicy(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(policy, CONFIG=base/"config", DROPIN=base/"service", RULES=base/"rules"))
        policy.RULES.write_text("block\n")
        policy.CONFIG.write_text(policy.DAEMON)
        policy.DROPIN.write_text(policy.SERVICE)
        self.calls = []
        self.inventory = device(13, "08:06:50")
        def fake(*args):
            self.calls.append(args)
            if args[1] == "list-devices":
                return self.inventory
        self.enterContext(patch.object(policy, "run", side_effect=fake))

    def test_cli_selects_port_only_on_player(self):
        report = device(3,"03:00:00")+device(5,"08:06:50")
        with patch("builtins.input", return_value="3") as ask:
            self.assertEqual(policy.choose(report, False), [])
            ask.assert_not_called()
            self.assertEqual(policy.choose(report, True), ["3"])
            ask.assert_called_once()
        with self.assertRaises(ValueError):
            policy.rules(report, ["5"])

    def test_select_only_explicit_inputs(self):
        report = device(2,"09:00:00")+device(3,"03:00:00")+device(4,"03:01:01")
        self.assertEqual(policy.rules(report, []), "block\n")
        self.assertEqual(policy.rules(report, ["3"]), f'allow hash "{HASH}" via-port "2-1.3"\nblock\n')
        for mixed in ["02:06:00","08:06:50","{ 03:01:01 08:06:50 }"]:
            with self.assertRaises(ValueError):
                policy.rules(device(5,mixed),["5"])

    def test_timeout_precedes_access_and_cleanup(self):
        with policy.storage():
            self.assertIn("--on-active=115s",self.calls[1])
            self.assertEqual(self.calls[2],(policy.GUARD,"allow-device","13"))
        self.assertEqual(self.calls[-2],(policy.GUARD,"block-device","13"))

    def test_failure_closes(self):
        with self.assertRaises(ValueError):
            with policy.storage():
                raise ValueError("write failed")
        self.assertEqual(self.calls[-2],(policy.GUARD,"block-device","13"))

    def test_reject_ambiguous_mixed_and_missing_policy(self):
        for report in ["",self.inventory + device(14,"08:06:50"),
                       device(13,"{ 08:06:50 03:01:01 }"),device(13,"08:06:50","allow")]:
            self.inventory = report
            with self.assertRaises(ValueError), policy.storage():
                self.fail()
        policy.CONFIG.unlink()
        with self.assertRaises(ValueError), policy.storage():
            self.fail()
        self.assertTrue(all(call[1]=="list-devices" for call in self.calls))
