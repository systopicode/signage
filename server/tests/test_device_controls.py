"""Offline checks for site control and bounded denial logging."""
import unittest
from unittest.mock import patch

from fluxo import maintenance, player_settings


class Controls(unittest.TestCase):
    def test_only_current_capabilities(self):
        for action in ("play", "reload", "scrollOn", "scrollOff"):
            self.assertFalse(maintenance.supported({}, action, {}))
            self.assertTrue(maintenance.supported({"playbackControls": True}, action, {}))
            self.assertFalse(maintenance.supported({"playbackControls": True}, action, {"url": "untrusted"}))
        self.assertFalse(maintenance.supported({"playbackControls": True}, "other", {}))
        self.assertTrue(maintenance.supported({}, "screenshot", {}))
        state = {"playbackControls": True}
        self.assertTrue(maintenance.supported(state, "label", {"name": "Insel 03"}))
        for name in ("", "x" * 81, "a\nb", None):
            self.assertFalse(maintenance.supported(state, "label", {"name": name}))
        modes = {"displayModes": [{"key": "1920x1080:60000"}]}
        request = {"mode": "1920x1080:60000"}
        self.assertTrue(maintenance.supported(modes, "display", request))
        self.assertFalse(maintenance.supported({}, "display", request))
        self.assertFalse(maintenance.supported(modes, "display", {"mode": "unknown"}))
        self.assertFalse(maintenance.supported(modes, "display", dict(request, rotation="1")))
        modes["displayRotation"] = 0
        self.assertTrue(maintenance.supported(modes, "display", dict(request, rotation="1")))
        self.assertFalse(maintenance.supported(modes, "display", dict(request, rotation="8")))

    def test_pointer_requires_reported_control(self):
        for action in ("pointerOn", "pointerOff"):
            state = {"playbackControls": True}
            self.assertFalse(maintenance.supported(state, action, {}))
            state["pointerVisible"] = False
            self.assertTrue(maintenance.supported(state, action, {}))
            self.assertFalse(maintenance.supported(state, action, {"mode": "auto"}))
            self.assertTrue(maintenance.routine(dict(action=action, parameters={}), state))

    def test_routine_scope(self):
        for action in ("screenshot", "startDemo", "endDemo", "play", "reload", "scrollOn", "scrollOff"):
            self.assertTrue(maintenance.routine(dict(action=action, parameters={}), {}))
            self.assertFalse(maintenance.routine(dict(action=action, parameters={"url":"unexpected"}), {}))
        for action in ("label", "url", "usb"):
            self.assertFalse(maintenance.routine(dict(action=action, parameters={}), {}))
        turn = dict(action="display", parameters=dict(rotation="1", mode="auto"))
        self.assertFalse(maintenance.routine(turn, {}))
        live = {"displayModes":[{"key":"1920x1080:60000"}],"displayRotation":0}
        self.assertTrue(maintenance.routine(turn, live))
        for params in ({"mode":"1920x1080:60000"}, {"mode":"1920x1080:60000","rotation":"3"}):
            self.assertTrue(maintenance.routine(dict(turn, parameters=params), live))
        for params in ({"mode":"unknown"}, {"mode":"auto","rotation":"4"}, {"mode":"auto","url":"other"}):
            self.assertFalse(maintenance.routine(dict(turn, parameters=params), live))
        self.assertFalse(maintenance.routine(turn, {"preferredDisplayMode":"1920x1080:60000"}))

    def test_denial_budget(self):
        log = player_settings.DenialLog()
        with patch.object(player_settings.time, "monotonic", return_value=0) as clock, patch.object(
                player_settings.logging, "warning") as warning:
            log.record("bad\\ninput", 403)
            self.assertEqual(warning.call_args.args[1], "unknown")
            for n in range(50):
                log.record(f"192.0.2.{n}", 401)
            self.assertEqual(warning.call_count, 12)
            clock.return_value = 60
            log.record("2001:db8::1", 429)
            self.assertEqual(warning.call_count, 13)
            self.assertEqual(warning.call_args.args[1:], ("2001:db8::1", 429))
