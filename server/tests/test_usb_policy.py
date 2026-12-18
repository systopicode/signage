import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fluxo import usb_policy as policy, usb_controls
from unittest.mock import Mock
import time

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

    def test_usbguard_startup(self):
        error = policy.subprocess.CalledProcessError(1, "usbguard")
        with patch.object(policy.time, "sleep") as pause:
            policy.run.side_effect = [error, self.inventory]
            self.assertEqual(policy.ready_inventory(), self.inventory)
            pause.assert_called_once_with(0.25)
            policy.run.side_effect = error
            with patch.object(policy.time, "monotonic", side_effect=[0, 10]):
                with self.assertRaises(policy.subprocess.CalledProcessError):
                    policy.ready_inventory()

    def test_local_usb_attachment(self):
        controls = usb_controls.Controls(policy, Mock(), "SERVER", "1001")
        self.inventory += device(4, "03:01:01") + device(5, "{ 03:01:01 08:06:50 }")
        row, = controls.local(None)
        order = dict(operation=usb_controls.ALLOW, instance=row["instance"])
        with self.assertRaises(ValueError):
            controls.local(dict(order, port="2-1.3"))
        self.assertTrue(controls.local(order))
        self.assertEqual(self.calls[-1], (policy.GUARD, "allow-device", "4"))
        self.inventory = device(4, "03:01:01", "allow")
        with self.assertRaises(ValueError):
            controls.local(order)
        self.assertTrue(controls.local(dict(order, operation=usb_controls.BLOCK)))
        self.assertEqual(self.calls[-1], (policy.GUARD, "block-device", "4"))
        self.inventory = device(6, "03:01:01")
        with self.assertRaises(ValueError):
            controls.local(order)
        with self.assertRaises(ValueError):
            usb_controls.Controls(policy, Mock(), "PLAYER", "1002").local(order)

    def test_only_main_player_process_can_decide(self):
        with patch.object(Path, "stat", return_value=Mock(st_uid=42)), \
             patch.object(usb_controls.subprocess, "check_output", return_value="500"):
            self.assertTrue(usb_controls.player_controller(500,42))
            self.assertFalse(usb_controls.player_controller(501,42))
            self.assertFalse(usb_controls.player_controller(500,41))
            self.assertFalse(usb_controls.player_controller(500,0))

    def test_player_hub(self):
        def hub(interfaces, action="block"):
            return device(7, interfaces, action).replace("abcd:1234","1a40:0201").replace("2-1.3","6-1")
        authority = Mock()
        controls = usb_controls.Controls(policy, authority, "PLAYER", "1003")
        self.inventory = hub("{ 09:00:01 08:06:50 }")
        self.assertEqual(controls.handle(None), [])
        self.inventory = hub("09:00:01")
        self.assertEqual(usb_controls.Controls(policy, authority, "SERVER", "1001").handle(None), [])
        row, = controls.handle(None)
        self.assertEqual(row["operation"],usb_controls.ALLOW_HUB)
        cmd = dict(purpose="signage.maintenance", action="signage.manage", id="a"*32,
                   expires=int(time.time())+15, parameters=dict(row,operation=usb_controls.ALLOW))
        authority.verify.return_value = cmd
        with self.assertRaises(ValueError):
            controls.handle({})
        cmd["parameters"] = row
        self.assertTrue(controls.handle({}))
        self.assertEqual(self.calls[-1], (policy.GUARD,"allow-device","7"))
        self.inventory = hub("09:00:01","allow") + device(8,"03:01:02")
        parent, mouse = controls.handle(None)
        self.assertEqual(parent["operation"],usb_controls.BLOCK_HUB)
        self.assertEqual(mouse["operation"],usb_controls.ALLOW)

    def test_signed_usb_attachment(self):
        authority = Mock()
        controls = usb_controls.Controls(policy, authority, "PLAYER", "1003")
        self.inventory += (device(1, "{ 03:01:01 08:06:50 }")+device(2, "09:00:00")
                           +device(3, "03:01:01","allow")+device(4, "03:01:02"))
        row, = controls.handle(None)
        self.assertEqual(row["operation"], usb_controls.ALLOW)
        cmd = dict(purpose="signage.maintenance", action="signage.manage", id="a"*32,
                   expires=int(time.time())+30, parameters=row)
        for params in ({"role":"SERVER"},{"port":"2-2"},{"model":"ffff:ffff"},
                       {"operation":usb_controls.BLOCK},{"instance":"a"*64}):
            authority.verify.return_value = dict(cmd,parameters=dict(row,**params))
            with self.assertRaises(ValueError):
                controls.handle({})
        authority.verify.return_value = cmd
        self.inventory = device(5, "03:01:02")
        with self.assertRaises(ValueError):
            controls.handle({})
        self.assertTrue(all(call[1]=="list-devices" for call in self.calls))
        self.inventory = device(4, "03:01:02")
        self.assertTrue(controls.handle({}))
        authority.verify.assert_called_with({}, "1003")
        self.assertEqual(self.calls[-1],(policy.GUARD,"allow-device","4"))
        with self.assertRaises(ValueError):
            controls.handle({})
        self.inventory = device(4, "03:01:02", "allow")
        block, = controls.handle(None)
        self.assertEqual(block["operation"], usb_controls.BLOCK)
        authority.verify.return_value = dict(cmd,id="b"*32,parameters=block)
        self.assertTrue(controls.handle({}))
        self.assertEqual(self.calls[-1],(policy.GUARD,"block-device","4"))
        self.assertEqual(controls.handle(None), [])
        self.assertEqual(policy.RULES.read_text(),"block\n")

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
