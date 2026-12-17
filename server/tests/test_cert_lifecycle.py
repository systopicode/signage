"""Actual public CA parsing, expiry boundaries and machine-readable monitoring."""
import io
import json
import shutil
import ssl
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from fluxo import cli, host


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL required for a disposable CA")
class CertificateLifecycle(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.ca = self.folder / "root.crt"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "400",
                        "-subj", "/CN=Fluxo disposable test CA", "-addext", "basicConstraints=critical,CA:TRUE",
                        "-keyout", str(self.folder / "root.key"), "-out", str(self.ca)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.enterContext(patch.object(host, "CA", self.ca))
        # Decode the fixture itself, independently of locally preloaded roots.
        root = ssl._ssl._test_decode_cert(str(self.ca))
        self.start = ssl.cert_time_to_seconds(root["notBefore"])
        self.end = ssl.cert_time_to_seconds(root["notAfter"])

    def test_clock_and_warning_boundaries(self):
        for now, expected in ((self.start - 1, "not_yet_valid"), (self.start, "ok"),
                              (self.end - 365 * 86400 - 1, "ok"),
                              (self.end - 365 * 86400, "renewal_due"),
                              (self.end, "renewal_due"), (self.end + 1, "expired")):
            with self.subTest(state=expected, now=now):
                self.assertEqual(host.ca_validity(now)["state"], expected)

    def test_monitoring_reports_dates_fingerprint_and_exit_status_without_keys(self):
        for now, code in ((self.start, 0), (self.end - 86400, 1), (self.end + 1, 2)):
            output = io.StringIO()
            with patch.object(host.time, "time", return_value=now), redirect_stdout(output), \
                    patch.object(cli.sys, "argv", ["fluxo-server", "cert-status"]), \
                    patch.object(cli.os, "geteuid", return_value=0):
                self.assertEqual(cli.main(), code)
            report = json.loads(output.getvalue())
            self.assertEqual(report["sha256"], host.ca_fingerprint())
            self.assertTrue(report["not_after"].endswith("Z"))
            self.assertNotIn("PRIVATE", output.getvalue())

    def test_missing_corrupt_key_or_symlink_never_looks_healthy(self):
        self.ca.unlink()
        self.assertEqual(host.ca_validity()["state"], "unavailable")
        for data in (b"broken", (self.folder / "root.key").read_bytes()):
            self.ca.write_bytes(data)
            self.assertEqual(host.ca_validity()["state"], "unavailable")
        self.ca.unlink()
        self.ca.symlink_to(self.folder / "root.key")
        self.assertEqual(host.ca_validity()["state"], "unavailable")

    def test_leaf_certificate_is_not_a_healthy_root(self):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "400",
                        "-subj", "/CN=Fluxo disposable leaf", "-addext", "basicConstraints=critical,CA:FALSE",
                        "-keyout", str(self.folder / "leaf.key"), "-out", str(self.ca)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.assertEqual(host.ca_validity()["state"], "unavailable")


if __name__ == "__main__":
    unittest.main()
