"""Hardware-independent playback and RandR checks on disposable settings."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import sys

sys.path.append(str(Path(__file__).resolve().parents[2]/"server/fluxo"))
import controller
import display
import certificate


class TrialTests(unittest.TestCase):
    def test_pinned_mode_rotation_and_local_preview(self):
        player = controller.Player.__new__(controller.Player)
        player.pairing = None
        player.local = session = Mock()
        player.trial = Mock()
        player.last = b"playback"
        self.assertEqual(player.action(session, "/screenshot", b""), b"playback")
        with patch.object(display, "read", return_value={"mode":"1920x1200@59.95"}):
            player.action(session, "/output", b'{"mode":"current","rotation":"right"}')
        player.trial.change.assert_called_once_with("1920x1200@59.95", "right")


    def test_approval_closes_screen_and_returns_to_playback(self):
        with tempfile.TemporaryDirectory() as work, patch.object(controller.site_link, "profile", return_value=Path(work)):
            player = controller.Player.__new__(controller.Player)
            player.screen = Path(work)/"code.html"
            player.screen.touch()
            player.play = Mock()
            player.local = True
            player.retry_link = None
            pending = player.pairing = Mock(approved=True, key="fixture")
            player.connection(5)
            self.assertIsNone(player.pairing)
            self.assertFalse((Path(work)/"code.html").exists())
            self.assertFalse(pending.pairing)
            player.play.assert_called_once_with()

    def test_pairing_poll_recovers_after_cable_change(self):
        import subprocess
        import threading
        player = controller.Player.__new__(controller.Player)
        player.invite = threading.Event()
        player.invite_id = "a"*32
        with patch.object(controller.site_link, "requested", side_effect=[
                subprocess.CalledProcessError(2, "ip"), ValueError("Wrong LAN"), True]):
            for started in (False, False, True):
                player.polling = True
                player.poll_invite()
                self.assertFalse(player.polling)
                self.assertEqual(player.invite.is_set(), started)

    def test_code_only_on_screen(self):
        import os
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as work, patch.dict(os.environ, HOME=work,RUNTIME_DIRECTORY=work), \
                patch.object(controller,"integrity",return_value="fixture"), \
                patch.object(certificate,"START_URL",Path(__file__).parent/"start-url"), \
                patch.object(controller.site_link,"begin",return_value=(SimpleNamespace(
                    device="1002",expires=500,approved=False),"01234567")), \
                patch.object(controller.site_link,"close_pending"):
            browser=Mock(menu=False,unreachable=False)
            player=controller.Player(browser,"seed")
            player.last=b"old"
            self.assertEqual(player.action(None,"/enroll",b""),{"ok":True})
            location=player.screen
            self.assertIn("0123 4567",location.read_text())
            self.assertEqual(location.stat().st_mode & 0o777,0o600)
            self.assertIsNone(player.last)
            self.assertRaises(ValueError,player.action,None,"/screenshot",b"")
            self.assertRaises(ValueError,player.action,None,"/enroll",b"")
            browser.capture.assert_not_called()
            player.connection(411)
            self.assertFalse(location.exists())
            player.connection(501)
            self.assertIsNone(player.pairing)

    def test_portrait_rotation(self):
        import portrait
        self.assertEqual(portrait.transform("right",False),"rotate-270")
        self.assertEqual(portrait.transform("left",False),"rotate-90")
        self.assertIsNone(portrait.transform("right",True))
        self.assertIsNone(portrait.transform("normal",False))
        panel = "HDMI-1 connected 2560x1440+0+0 (normal right)\n   2560x1440 59.95*"
        with patch.object(display,"offset",1), patch.object(display,"run",return_value=panel) as run:
            self.assertEqual(display.apply("2560x1440@59.95","right")["rotation"],"right")
            run.assert_any_call("xrandr","--output","HDMI-1","--mode","2560x1440","--rate","59.95","--rotate","normal")


    def test_weston_launch_and_recovery(self):
        import portrait
        import os
        args = ["chromium", "--kiosk", "--window-size=2560,1440"]
        mode = "2560x1440@59.95"
        with tempfile.TemporaryDirectory() as work, patch.dict(os.environ,
                HOME=work, RUNTIME_DIRECTORY=work, XDG_RUNTIME_DIR=work,
                FLUXO_PORTRAIT="weston"), patch.object(display,"offset",0):
            settings = Path(work)/".config/fluxo-r1/settings.json"
            settings.parent.mkdir(parents=True)
            settings.write_text('{"display":["2560x1440@59.95","right"]}')
            with patch.object(display,"read",return_value=dict(hdmi=True,rotation="right",mode=mode)), \
                 patch.object(display,"apply",return_value=dict(mode=mode)) as apply, \
                 patch.object(display,"run") as query, patch.object(portrait.subprocess,"Popen") as start, \
                 patch.object(Path,"is_socket",return_value=True), patch.object(portrait.time,"sleep"):
                query.return_value = "Touch mode: direct"
                self.assertEqual(portrait.prepare(args),args)
                apply.assert_not_called()
                start.assert_not_called()
                query.return_value = "Screen 0: minimum 8 x 8, current 2560 x 1440, maximum 8192 x 8192"
                for error in (FileNotFoundError(), None):
                    start.side_effect = error
                    start.return_value.poll.return_value = 1
                    self.assertEqual(portrait.prepare(args),args)
                    apply.assert_called_with(mode,"right")
                    self.assertEqual(display.offset,0)
                start.return_value.poll.return_value = None
                flags = portrait.prepare(args)
                self.assertIn("--ozone-platform=wayland",flags)
                self.assertIn("--window-size=1440,2560",flags)
                self.assertNotIn("--window-size=2560,1440",flags)
                self.assertIn("--kiosk",flags)
                self.assertIn("transform=rotate-270",(Path(work)/"weston.ini").read_text())
                self.assertEqual(display.offset,1)
                apply.assert_called_with(mode,"normal")

    def test_hdmi_timing(self):
        self.assertEqual(display.timing("fluxo-1920x1080@60"),
            "133.320 1920 1928 1960 2000 1080 1097 1105 1111 +hsync -vsync".split())
        for invalid in ("0x900@60","1920x1080@nan","100x100@50","8192x8192@60",
                        "1920x1080@60;id","1920x1080@241","1920x1080@59.9999"):
            with self.assertRaises(ValueError):
                display.timing("fluxo-"+invalid)

    def test_custom_signal_and_cleanup(self):
        name = "fluxo-1537x768@59.94"
        active = "1920x1080"
        registered = False
        def fake(*args):
            nonlocal active, registered
            if args[1] == "--current":
                return ("HDMI-1 connected primary 1920x1080+0+0 (normal left)\n"
                        + "   1920x1080 60.00" + ("*" if active != name else "") + "\n"
                        + (f"   {name} 59.94" + ("*" if active == name else "") if registered else ""))
            if args[1] == "--addmode":
                registered = True
            if args[1] == "--output":
                active = args[4]
            if args[1] == "--delmode":
                registered = False
            return ""
        with patch.object(display,"run",side_effect=fake) as run:
            trial=display.Trial()
            self.assertEqual(trial.change(name,"normal")["mode"],name)
            run.assert_any_call("xrandr","--newmode",name,*display.timing(name))
            trial.restore()
            self.assertFalse(registered)
            self.assertEqual(active,"1920x1080")
            run.assert_any_call("xrandr","--rmmode",name)
            def reject(*args):
                if args[1] == "--output" and name in args:
                    raise display.subprocess.CalledProcessError(1,args)
                return fake(*args)
            run.side_effect=reject
            with self.assertRaisesRegex(ValueError,"rejected"):
                trial.change(name,"normal")
            self.assertFalse(registered)
            self.assertEqual(active,"1920x1080")

    def test_connector_modes(self):
        info = """Screen 0: minimum 8 x 8, current 2560 x 1440, maximum 8192 x 8192
HDMI-1 connected primary 2560x1440+0+0 (normal left inverted right x axis y axis)
   2560x1440     59.95*+  50.00
   1920x1080     60.00
HDMI-2 disconnected
"""
        with patch.object(display, "run", return_value=info) as call:
            mode = display.read()
            self.assertEqual(mode["mode"],"2560x1440@59.95")
            self.assertEqual(mode["modes"]["2560x1440"], ["59.95","50.00"])
            with self.assertRaises(ValueError):
                display.apply("2560x1440@144","normal")
            self.assertEqual(call.call_count,2)

    def test_unrotated_without_rotation_list(self):
        with patch.object(display, "run", return_value="screen connected 1024x768+0+0 0mm x 0mm\n   1024x768   0.00*"):
            self.assertEqual(display.read()["rotation"],"normal")

    def test_restore_unconfirmed_and_failed(self):
        active = dict(mode="1920x1080@60",rotation="normal")
        proposed = dict(mode="1920x1080@60",rotation="right")
        with patch.object(display,"read",return_value=active), patch.object(display,"apply",return_value=proposed) as change:
            trial=display.Trial()
            trial.change(proposed["mode"],"right")
            trial.restore()
            change.assert_called_with(active["mode"],"normal")
            with self.assertRaises(ValueError):
                trial.change(proposed["mode"],"left")
            change.assert_called_with(active["mode"],"normal")

    def test_hdmi_confirmation_expiry_and_restart(self):
        old = dict(mode="1920x1080@60.00", rotation="normal")
        new = dict(mode="fluxo-1536x768@59.94", rate="59.94", rotation="normal")
        body = b'{"mode":"fluxo-1536x768@59.94","rotation":"normal"}'
        with tempfile.TemporaryDirectory() as work, patch.object(Path,"home",return_value=Path(work)), \
                patch.object(controller,"integrity",return_value="fixture"), \
                patch.object(certificate,"START_URL",Path(__file__).parent/"start-url"), \
                patch.object(display,"read",return_value=old) as read, \
                patch.object(display,"apply",return_value=new) as apply:
            browser = Mock(menu=False)
            player = controller.Player(browser,"seed")
            player.action(self,"/output",body)
            with self.assertRaises(ValueError):
                player.action(object(),"/keep",b"")
            with patch.object(display.time,"monotonic",return_value=player.trial.until), \
                    patch.object(controller.select,"select",side_effect=EOFError):
                with self.assertRaises(ValueError):
                    player.action(self,"/keep",b"")
                with self.assertRaises(EOFError):
                    player.serve(Path(work)/"control")
            apply.assert_called_with(old["mode"],"normal")
            self.assertFalse(player.path.exists())
            player.action(self,"/output",body)
            read.return_value = new
            player.action(self,"/keep",b"")
            apply.reset_mock()
            read.return_value = old
            controller.Player(browser,"seed")
            apply.assert_called_once_with(new["mode"],"normal")

    def test_disconnected_site_keeps_retry_until_page_is_ready(self):
        with tempfile.TemporaryDirectory() as work, patch.object(Path, "home", return_value=Path(work)), \
                patch.object(controller, "integrity", return_value="fixture"), \
                patch.object(controller.site_link, "ROOT", Path(work)), \
                patch.object(controller.site_link, "connect", side_effect=[
                    OSError(), OSError(), OSError(), Mock(url="https://example.org/player/")]) as connect:
            (Path(work)/"enabled").touch()
            browser = Mock(unreachable=False, retry=False, candidate=None)
            browser.finish_retry.return_value = False
            player = controller.Player(browser, "seed")
            self.assertTrue(browser.show.call_args.args[0].endswith("/offline.html"))
            player.connection(player.retry_link)
            self.assertEqual(connect.call_count, 2)
            for attempt in (3, 4):
                browser.retry = True
                player.connection(1)
                self.assertFalse(browser.retry)
                self.assertEqual(connect.call_count, attempt)
            browser.start_retry.assert_called_once_with("https://example.org/player/", True, 1)
            browser.finish_retry.return_value = True
            player.connection(2)
            self.assertIsNone(player.retry_page)
            self.assertIsNone(player.retry_link)
            self.assertEqual(browser.show.call_count, 1)

    def test_wait_for_setup_and_retry_only_failed_navigation(self):
        with tempfile.TemporaryDirectory() as work, patch.object(Path, "home", return_value=Path(work)), \
                patch.object(controller, "integrity", return_value="fixture"), \
                patch.object(certificate, "START_URL", Path(work)/"start-url"):
            certificate.START_URL.write_text("")
            browser = Mock(unreachable=False, retry=False, candidate=None)
            browser.finish_retry.return_value = False
            player = controller.Player(browser, "seed")
            player.default = certificate.START_URL
            player.play()
            self.assertTrue(browser.show.call_args.args[0].endswith("/welcome.html"))
            browser.reset_mock()
            player.connection(1)
            browser.show.assert_not_called()
            player.settings["url"] = "https://example.org/"
            browser.unreachable = True
            player.connection(2)
            self.assertTrue(browser.show.call_args.args[0].endswith("/offline.html"))
            player.connection(16)
            self.assertEqual(browser.show.call_count, 1)
            player.local = object()
            player.connection(18)
            self.assertEqual(browser.show.call_count, 1)
            player.local = None
            player.connection(20)
            browser.start_retry.assert_called_once_with("https://example.org/", True, 20)
            browser.candidate = object()
            browser.retry = True
            player.connection(21)
            self.assertEqual(browser.start_retry.call_count, 1)
            browser.candidate = None
            browser.retry = True
            player.connection(22)
            self.assertEqual(browser.start_retry.call_count, 2)
            browser.finish_retry.return_value = True
            player.connection(23)
            self.assertIsNone(player.retry_page)
            self.assertEqual(browser.show.call_count, 1)

    def test_saved_settings(self):
        with tempfile.TemporaryDirectory() as work, patch.object(Path,"home",return_value=Path(work)), \
                patch.object(controller,"integrity",return_value="fixture"), \
                patch.object(certificate,"START_URL",Path(__file__).parent/"start-url"):
            browser=Mock()
            player=controller.Player(browser,"seed")
            with self.assertRaises(ValueError):
                player.action(self,"/save",b'{"url":"file:///tmp/x","label":"","scroll":true,"pin":""}')
            player.action(self,"/scroll",b"0")
            player.action(self,"/save",b'{"url":"https://example.org/3","label":"Test","scroll":true,"pin":"00012345"}')
            self.assertNotIn("00012345",player.path.read_text())
            self.assertEqual(player.path.stat().st_mode & 0o777,0o600)
            restarted=controller.Player(browser,"seed")
            self.assertEqual(restarted.record, player.record)
            self.assertNotEqual(restarted.record,"seed")
            browser.show.assert_called_with("https://example.org/3",False)
            with self.assertRaises(ValueError):
                restarted.action(self,"/scroll",b'{"url":"https://example.org/4"}')
            self.assertTrue(restarted.action(self,"/scroll",b"1"))
            self.assertEqual(restarted.settings,{**player.settings, "scroll":True})
            self.assertEqual(controller.Player(browser,"seed").settings,restarted.settings)


if __name__ == "__main__":
    unittest.main()
