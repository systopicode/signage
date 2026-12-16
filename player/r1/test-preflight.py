"""Host setup must diagnose missing tools without contacting or changing a device."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import preflight


class HostPreflight(unittest.TestCase):
    def test_missing_tools_are_reported_together_without_ssh(self):
        with patch.object(preflight.shutil, "which", return_value=None), \
                patch.object(preflight, "openssl3", side_effect=ValueError("OpenSSL 3 fehlt")), \
                patch.object(preflight.subprocess, "run") as run:
            report = preflight.inspect()
        self.assertFalse(report["ok"])
        self.assertEqual({row["check"] for row in report["checks"] if not row["ok"]},
                         {"bash", "ssh", "ssh-keygen", "OpenSSL 3"})
        run.assert_not_called()

    def test_libressl_is_not_accepted_as_openssl3(self):
        with patch.object(preflight.Path, "is_file", return_value=True), \
                patch.object(preflight.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "LibreSSL 3.3.6")):
            with self.assertRaisesRegex(ValueError, "OpenSSL 3"):
                preflight.openssl3()

    def test_real_cli_returns_parseable_failure_without_package_or_connection(self):
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("setup-r1.py")), "--preflight"],
                                    env=dict(os.environ, PATH=work), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["ok"])
        self.assertIn("no device connection", report["scope"])


if __name__ == "__main__":
    unittest.main()
