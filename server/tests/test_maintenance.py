"""Regression tests for the SSH update and its filesystem rollback."""
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fluxo import host
from fluxo.config import Site

SERVER = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MaintenanceTest(unittest.TestCase):
    def test_client_pins_the_provided_host_key_and_preserves_existing_files(self):
        client = load("setup_client", SERVER / "maintenance/setup-client.py")
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            key = folder / "test-key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            public = key.with_suffix(".pub")
            expected = subprocess.check_output(["ssh-keygen", "-lf", str(public)], text=True).split()[1]
            profile = folder / "profile"
            args = ["setup-client.py", "fluxo-1001", "--hub-ip", "10.213.67.1", "--ssh-port",
                    "21001", "--host-key", str(public), "--fingerprint", expected, "--directory", str(profile)]
            with patch("sys.argv", args):
                client.main()
                client.main()
            config = profile / "fluxo-1001.conf"
            effective = subprocess.check_output(["ssh", "-F", str(config), "-G", "fluxo-1001"], text=True)
            self.assertIn("stricthostkeychecking true", effective)
            self.assertIn("hostname 10.213.67.1", effective)
            self.assertIn("port 21001", effective)
            with self.assertRaises(ValueError):
                client.ssh_public_key(public, "SHA256:wrong")
            with self.assertRaises(ValueError):
                client.write_private(config, "different")
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)

    def test_runtime_update_keeps_configuration_and_rolls_back_a_failed_restart(self):
        updater = load("update_runtime", SERVER / "maintenance/update_runtime.py")
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            install, config, page = (folder / name for name in ("runtime", "config", "device.html"))
            install.mkdir()
            config.mkdir()
            live_caddy = config / "Caddyfile"
            site_json = config / "site.json"
            live_caddy.write_text("old caddy")
            site_json.write_text("old site")
            page.write_text("old page")
            (install / "old-runtime").write_text("old")
            site = Site("1001", "Fixture", "", "eth0", "eth1", "isoliert", "172.27.73.1/24")
            restart = subprocess.CalledProcessError(1, ["systemctl", "restart"])
            with (patch.object(updater, "INSTALL", install), patch.object(host, "CONFIG", config),
                  patch.object(host, "DEVICE_PAGE", page), patch.object(host, "validate_caddy"),
                  patch.object(host, "run", side_effect=[restart, None, None]) as run):
                with self.assertRaises(subprocess.CalledProcessError):
                    updater.install_runtime(site)
                self.assertEqual((install / "old-runtime").read_text(), "old")
                self.assertEqual(live_caddy.read_text(), "old caddy")
                self.assertEqual(page.read_text(), "old page")
                run.side_effect = None
                run.reset_mock()
                updater.install_runtime(site)
                self.assertTrue((install / "fluxo" / "cli.py").is_file())
                self.assertIn("Fixture", page.read_text())
                self.assertIn("fluxo-1001", live_caddy.read_text())
                self.assertEqual(site_json.read_text(), "old site")
                systemctl = [call.args for call in run.call_args_list if call.args[0] == "systemctl"]
                self.assertEqual(systemctl, [
                    ("systemctl", "restart", "fluxo-web.service", "fluxo-zert.service"),
                    ("systemctl", "start", "fluxo-status.service"),
                ])
