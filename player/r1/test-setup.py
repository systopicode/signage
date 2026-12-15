"""Offline R1 setup tests. No network, root, package manager or disks."""
import base64
import hashlib
import importlib.util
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
    def setUp(self):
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
            "boot/armbianEnv.txt": "rootdev=UUID=fixture\n",
            "boot/dtb/rockchip/overlay/rockchip-rk3588-panthor-gpu.dtbo": "fixture",
            "sys/block/mmcblk1/device/type": "SD",
            "r1.known_hosts": "fixture",
        }.items():
            (self.root / name).write_text(value)
        # Only the test copy sees fixtures. Never give the production script a path override.
        script = (HERE / "install-r1.sh").read_text()
        for prefix in ("var", "etc", "sys", "run", "boot", "proc", "home"):
            script = script.replace("/" + prefix + "/", str(self.root) + "/" + prefix + "/")
        script = script.replace("export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C", STUBS)
        (self.root / "install-r1.sh").write_text(script)
        self.log = self.root / "log"

    def simulate(self, mode="reference", **env):
        with patch.object(app, "HERE", self.root), patch.object(app, "PACKAGE_HASH", DIGEST), \
                patch.object(app.subprocess, "check_output",
                             return_value="256 SHA256:QRRuOp35ow9ky+oQ49okEZSyMELCx3m8IBilqm2EcBY"), \
                patch.object(app.subprocess, "run") as call:
            call.return_value.returncode = 0
            app.install(mode, app.REFERENCE, "root", DEB)
            ssh = call.call_args.args[0]
            self.assertIn("StrictHostKeyChecking=" + ("yes" if mode == "reference" else "ask"), ssh)
            args = shlex.split(ssh[-1])
        self.assertEqual(args[:2], ["/bin/bash", "-c"])
        self.assertIn("function dpkg", args[2])
        self.assertEqual(base64.b64decode(args[-1]), DEB)
        self.log.write_text("")
        return subprocess.run(args, cwd=self.root, timeout=5, capture_output=True, text=True,
                              env=dict(PATH="/usr/bin:/bin", LOG=str(self.log), **env))

    def test_existing(self):
        for _ in range(2):
            run = self.simulate()
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(self.log.read_text().splitlines(), ["install", "stop", "restart"])

    def test_refusals(self):
        for env in ({"OFFLINE": "1"}, {"BROKEN": "1"}, {"NO_SCREEN": "1"}, {"NEWER": "1"}):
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

    def test_emmc(self):
        (self.root / "sys/block/mmcblk1/device/type").write_text("MMC")
        (self.root / "home/signage/.Xauthority").unlink()
        (self.root / "home/signage").rmdir()
        for _ in range(2):
            run = self.simulate("emmc")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("enable fluxo-r1-preview.timer", self.log.read_text())
            self.assertEqual((self.root / "boot/armbianEnv.txt").read_text().count("panthor-gpu"), 1)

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
function dpkg {
    case "$1" in
        --print-architecture) echo arm64;;
        --dry-run) true;;
        -i) echo install >> "$LOG";;
        *) exit 99;;
    esac
}
function dpkg-deb {
    case "$3" in
        Package) echo fluxo-r1-preview;;
        Version) echo '0.1.0~preview1';;
        Architecture) echo arm64;;
    esac
}
function dpkg-query { [ -z "${NEWER:-}" ] || echo 9; }
function sha256sum { [ -z "${BROKEN:-}" ] && shasum -a 256 -c -; }
function flock { true; }
function runuser { [ -z "${NO_SCREEN:-}" ] && echo 'HDMI-1 connected primary 1920x1080+0+0'; }
function curl { [ -z "${OFFLINE:-}" ]; }
function systemctl {
    case "$1" in
        is-active) [ "$3" != fluxo-player ];;
        show) case "$3" in User) echo signage;; Transient) echo yes;; NRestarts) echo 0;; esac;;
        stop|restart) echo "$1" >> "$LOG";;
        enable|set-default) echo "$*" >> "$LOG";;
        daemon-reload) true;;
        *) exit 99;;
    esac
}
function sleep { true; }
function lsblk { echo mmcblk1; }
function findmnt { echo 179:1; }
function apt-get { echo apt >> "$LOG"; }
function useradd { mkdir home/signage; }
function passwd { echo 'signage L'; }
function install { mkdir -p "${!#}"; }
"""

if __name__ == "__main__":
    unittest.main()
