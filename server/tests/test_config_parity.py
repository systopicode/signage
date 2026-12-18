"""Flag new named web controls or actions until their CMS path has been reviewed."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
PANELS = ROOT / "panels/admin/015_signage/010_devices"
PAGES = {
    "SERVER": "server/status.html",
    "Linux": "player/r1/config.html",
    "Android": "player/app/src/main/java/systems/fluxo/player/PlayerWeb.kt",
}

# Group the UI attributes by their CMS action. Local exceptions are documented in EINRICHTUNG.
COVERAGE = {
    "SERVER": {
        "Allow USB input": "usb-refresh usb-form instance",
        "Save SERVER name": "device-name-form ./device-name name",
        "Save feed": "feed enabled interval url",
        "Set PLAYER website": "player hosts",
        "Revoke internet access": "server-confirm",
        "startPlayer": "enroll device start-pair",
        "confirmPlayer": "code",
        "End extended maintenance": "cms-maintenance-close",
        "Disable remote control": "remote-control",
        "local": "refresh-status admin-toggle ./logout cms-pairing accessCode link password cms-disconnect cms-pairing-retry",
    },
    "Linux": {
        "Allow USB input": "usb-refresh usb-form instance",
        "maintenanceDisplay": "output resolution rate width height hz rotation",
        "pointerOn": "cursor",
        "scrollOn": "scroll",
        "label": "save label",
        "startDemo": "demo",
        "screenshot": "take",
        "play": "play",
        "reload": "reload",
        "startPlayer": "enroll",
        "local": "login code admin-access admin-toggle admin-password player pin url cancel logout unlock upload keep restore",
    },
    "Android": {
        "maintenanceDisplay": "./display-output mode display-mode display-rate display-resolution rotation",
        "scrollOn": "scroll ./playback-scroll",
        "label": "./save label",
        "startDemo": "./demo",
        "screenshot": "./screenshot take-screenshot",
        "play": "./play",
        "reload": "./reload",
        "startPlayer": "./enroll",
        "local": "admin-toggle admin-access ./login ./logout ./lock ./unlock ./certificate certificate-upload _submission admin certificate code id pin repeatAdmin url web_page",
    },
}


class ConfigParity(unittest.TestCase):
    def test_standalone_playback(self):
        # The local website field stays password protected. CMS access is revocable.
        cms = (PANELS / 'standaloneConnection.tpl.php').read_text()
        for action in ('linkStandalone', 'revokeStandalone'):
            self.assertIn(action, cms)
        self.assertNotIn('maintenanceOrder', cms)

    def test_display_and_usb_feedback(self):
        for source in ("player/r1/config.js", "player/app/src/main/assets/player-ui.js"):
            self.assertIn("resolutionLabel(", (ROOT/source).read_text())
        for source in ("player/r1/config.js", "server/status.html", "panels/admin/015_signage/010_devices/usb.tpl.php"):
            body = (ROOT/source).read_text()
            self.assertIn("USB path", body)
            self.assertIn("046d:c077", body)

    def test_device_controls(self):
        cms = "\n".join(path.read_text() for path in PANELS.glob("*.php"))
        cms += (ROOT / "src/Hub/Maintenance.php").read_text()
        for device, source in PAGES.items():
            with self.subTest(device=device):
                tags = re.findall(r"<(?:form|dialog|input|button|textarea|select)\b[^>]*>", (ROOT/source).read_text())
                present = {key for tag in tags for key in re.findall(
                    r'(?:id|name|action|data-action|data-operation)="([^"]+)"', tag)}
                mapped = {key for names in COVERAGE[device].values() for key in names.split()}
                self.assertEqual(present, mapped, "Review CMS coverage for changed device controls")
                for action in COVERAGE[device].keys() - {"local"}:
                    self.assertIn(action, cms, f"CMS missing {device} action {action}")


if __name__ == "__main__":
    unittest.main()
