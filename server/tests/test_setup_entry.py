"""Exercise the common Mac menu and NanoPi resume without touching a device."""
import hashlib
import importlib
import io
from argparse import Namespace
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fluxo import cli

setup = importlib.import_module("setup-host")
ROOT = Path(__file__).resolve().parents[2]


class Entry(unittest.TestCase):
    def test_guided_launchers_share_resume_and_flash_dispatch(self):
        for launcher in ("setup.sh", "setup.cmd"):
            invocations = [line for line in (ROOT / "server" / launcher).read_text().splitlines()
                           if "setup-host.py" in line]
            self.assertTrue(invocations)
            self.assertTrue(all("--guided" in line for line in invocations))
        for args in ([], ["install"], ["install", "192.0.2.3"]):
            with patch.object(setup.sys, "argv", ["setup-host.py", "--guided", *args]), \
                    patch.object(setup, "install") as resume, patch.object(setup, "setup") as flash:
                setup.main()
                if args:
                    flash.assert_not_called()
                    resume.assert_called_once()
                    self.assertEqual(resume.call_args.args[0].address, args[1] if len(args)>1 else None)
                else:
                    resume.assert_not_called()
                    flash.assert_called_once()

    def test_project_before_flash_and_no_second_prompt(self):
        with tempfile.TemporaryDirectory() as work, patch.object(setup, "download_firmware") as download, \
                patch.object(setup, "extract_firmware"), patch.object(setup, "rockchip_tool"), \
                patch.object(setup, "flash_native") as flash, patch.object(setup, "show_network_steps"), \
                patch.object(setup, "clean_downloads"), patch.object(setup, "install") as install, \
                patch.object(setup.platform, "system", return_value="Linux"), patch("builtins.print"):
            public = Path(work) / "public project.key"
            args = Namespace(address="192.0.2.3", cache=Path(work), archive=None, public_key=None, expected=None)
            public.write_text("a"*64)
            for record in ("", "b"*64):
                with patch("builtins.input", side_effect=[str(public), record]), self.assertRaises(ValueError):
                    setup.setup(args)
            download.assert_not_called()
            flash.assert_not_called()
            install.assert_not_called()
            with patch("builtins.input", side_effect=[f"'{public}'", "a"*64]):
                setup.setup(args)
            flash.assert_called_once()
            install.assert_called_once_with(Namespace(address=args.address), project_key="a"*64)

    def test_install_pin_readback_and_reentry(self):
        with tempfile.TemporaryDirectory() as work, patch("builtins.print"), \
                patch.object(cli.approval, "PUBLIC", Path(work)/"approval.pub") as path:
            key = "a"*64
            fingerprint = hashlib.sha256(bytes.fromhex(key)).hexdigest()
            for value in ("0"*64, "", "wrong"):
                self.assertRaises(ValueError, cli.setup_project_key, value)
            with patch("builtins.input", side_effect=[key, "b"*64]):
                self.assertRaises(ValueError, cli.setup_project_key, None)
            self.assertFalse(path.exists())
            with patch("builtins.input", side_effect=[key, key]):
                self.assertEqual(cli.setup_project_key(None), fingerprint)
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            inode = path.stat().st_ino
            self.assertEqual(cli.setup_project_key(key), fingerprint)
            self.assertEqual(cli.setup_project_key(None), fingerprint)
            self.assertRaises(ValueError, cli.setup_project_key, "b"*64)
            self.assertEqual(path.stat().st_ino, inode)
            self.assertEqual(path.read_text(), key)
            path.chmod(0o666)
            self.assertRaises(ValueError, cli.setup_project_key, key)
            path.rename(path.with_suffix(".original"))
            path.symlink_to(path.with_suffix(".original"))
            self.assertRaises(ValueError, cli.setup_project_key, key)

    def test_project_pin_touch(self):
        with tempfile.TemporaryDirectory() as work, patch.object(subprocess, "run") as run, \
                patch.object(setup.sys, "platform", "darwin"), patch.object(setup.sys.stdin, "isatty", return_value=True), \
                patch("runpy.run_path") as loader:
            key = Path(work) / "public.key"
            key.write_text("a" * 64)
            args = Namespace(target="fluxo-1001", public_key=key, expected="b" * 64, ssh_config=None)
            with self.assertRaises(ValueError):
                setup.trust_project(args)
            loader.assert_not_called()
            args.expected = "a" * 64
            touch = loader.return_value["maintenance"]
            touch.return_value = True
            setup.trust_project(args)
            options, target, command = touch.call_args.args
            self.assertIn("StrictHostKeyChecking=yes", options)
            self.assertEqual(target, args.target)
            self.assertIn("/etc/fluxo-approval.pub", command)
            self.assertTrue(command.startswith("sudo "))
            run.assert_not_called()
            touch.side_effect = ValueError("cancelled")
            with self.assertRaises(ValueError):
                setup.trust_project(args)
            run.assert_not_called()

    def test_project_pin(self):
        with tempfile.TemporaryDirectory() as work, patch.object(subprocess, "run") as run, patch.object(setup.sys.stdin, "isatty", return_value=False):
            path = Path(work) / "public.key"
            args = Namespace(target="fluxo-1002", public_key=path, expected="a"*64, ssh_config=None)
            for value in ("b"*64, "0"*64, "not a key"):
                path.write_text(value)
                with self.assertRaises(ValueError):
                    setup.trust_project(args)
            run.assert_not_called()
            path.write_text(args.expected)
            setup.trust_project(args)
            command = run.call_args.args[0]
            self.assertIn("StrictHostKeyChecking=yes", command)
            self.assertIn("/etc/fluxo-approval.pub", command[-1])
            self.assertNotIn(str(path), command[-1])

    def test_device_menu(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            menu = folder / "Fluxo einrichten.command"
            menu.write_bytes((ROOT / menu.name).read_bytes())
            for stub in ("server/setup.sh", "player/setup-player.sh", "player/r1/R1 einrichten.command"):
                target = folder / stub
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text('echo "START $0 $*"\n')
            (folder/"server/assign-screen.py").write_text('print("START server/assign-screen.py")')
            for answer, expected in (("5", "server/assign-screen.py"), ("4", "player/setup-player.sh --standalone"),
                                     ("3\n2", "server/setup.sh "), ("3\n3", "server/setup.sh install"),
                                     ("1", "player/r1/R1 einrichten.command "), ("2\nn", "player/setup-player.sh "),
                                     ("2\nj", "player/setup-player.sh --r1-cert-button"), ("3\n", ""), ("", "")):
                result = subprocess.run(["/bin/bash", str(menu)], input=answer+"\n", text=True,
                                        capture_output=True, check=True, timeout=4)
                self.assertIn("fluxo einrichten · Gerät auswählen", result.stdout)
                self.assertIn("PLAYER · Ubuntu", result.stdout)
                self.assertIn("SERVER · Debian", result.stdout)
                started = [line for line in result.stdout.splitlines() if line.startswith("START ")]
                self.assertEqual(len(started), int(bool(expected)))
                if expected:
                    self.assertTrue(started[0].endswith(expected), started)

    def test_debian_resume_never_flashes(self):
        for address in ("192.168.2.8", None):
            with patch.object(setup, "show_network_steps") as help_text, \
                    patch.object(setup, "ask_address", return_value="192.168.2.8") as ask, \
                    patch.object(setup, "flash_native", side_effect=AssertionError), \
                    patch.object(setup, "download_firmware", side_effect=AssertionError), \
                    patch.object(setup, "make_server_archive"), patch.object(setup.shutil,"which",return_value="fixture"), \
                    patch.object(setup.socket, "create_connection") as connect, patch("sys.stdout", io.StringIO()), \
                    patch.object(setup.subprocess, "run") as call:
                call.return_value.returncode = 0
                with tempfile.TemporaryDirectory() as work:
                    public = Path(work) / "public.key"
                    public.write_bytes(b"a"*64 + b"\n")
                    setup.install(Namespace(address=address, public_key=public, expected="a"*64))
                self.assertEqual(ask.called,address is None)
                self.assertEqual(help_text.called,address is None)
                connect.assert_called_once_with(("192.168.2.8",22),timeout=5)
                self.assertIn("pi@192.168.2.8",call.call_args.args[0])
                self.assertIn("fluxo-server install --project-key " + "a"*64, call.call_args.args[0][-1])


if __name__ == "__main__":
    unittest.main()
