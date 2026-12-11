"""Verify release packages using a key installed separately on the appliance."""
import os
import re
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from . import host
from .media import atomic_write, locked

LOCK = Path("/run/lock/fluxo-release.lock")
OPENSSL = "/usr/bin/openssl"
MAX_ARCHIVE = 16 * 1024 * 1024  # The appliance code bundle contains scripts, not Debian firmware.
ED25519_PUBLIC_KEY = bytes.fromhex("302a300506032b6570032100")  # DER SubjectPublicKeyInfo prefix.
PACKAGE_FILE = re.compile(
    r"bootstrap\.sh|status\.html|maintenance/update_runtime\.py|agent/signage-agent\.py"
    r"|fluxo/[a-z_]+\.py|systemd/fluxo-[a-z-]+\.(?:service|timer)"
)


def read_regular(path, limit):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError(f"{path.name} must be a regular file.")
        data = stream.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError(f"{path.name} has an invalid size.")
    return data


def release_key():
    return host.CONFIG / "release-key.pem"


def trust_key(public_key):
    destination = release_key()
    with locked(destination.with_suffix(".lock")):
        key = read_regular(public_key, 8192)
        parsed = subprocess.run(
            [OPENSSL, "pkey", "-pubin", "-outform", "DER"],
            input=key, capture_output=True, check=False,
        )
        if (parsed.returncode or len(parsed.stdout) != len(ED25519_PUBLIC_KEY) + 32
                or not parsed.stdout.startswith(ED25519_PUBLIC_KEY)):
            raise ValueError("Provide the approved Ed25519 public key in PEM format.")
        if destination.exists() and read_regular(destination, 8192) != key:
            raise ValueError("A different release key is already installed. Use the approved key rotation procedure.")
        atomic_write(destination, key, 0o644)
    print("Release signing key installed.")
    return 0


def verify_release(archive, signature, key):
    verified = subprocess.run(
        [OPENSSL, "pkeyutl", "-verify", "-pubin", "-inkey", str(key),
         "-rawin", "-in", str(archive), "-sigfile", str(signature)],
        capture_output=True, check=False,
    )
    if verified.returncode:
        raise ValueError("The Server release signature does not match the installed release key.")


def unpack_release(archive, staging):
    total = 0
    paths = set()
    try:
        with tarfile.open(archive, "r:gz") as bundle:
            for entry in bundle:
                if not entry.isfile() or not PACKAGE_FILE.fullmatch(entry.name) or entry.name in paths:
                    raise ValueError("The Server release contains an unexpected archive entry.")
                paths.add(entry.name)
                total += entry.size
                if len(paths) > 512 or total > 2 * MAX_ARCHIVE:
                    raise ValueError("The unpacked Server release is too large.")
                bundle.extract(entry, staging, filter="data")
    except tarfile.TarError as error:
        raise ValueError("The Server release is not a valid archive.") from error
    if not {"maintenance/update_runtime.py", "fluxo/__init__.py"} <= paths:
        raise ValueError("The Server release is missing its update entry point or version.")


def version(package):
    source = (package / "fluxo" / "__init__.py").read_text()
    match = re.search(r'^__version__\s*=\s*"([0-9]+)\.([0-9]+)\.([0-9]+)"$', source, re.MULTILINE)
    if match is None:
        raise ValueError("The Server package has no valid version.")
    return tuple(map(int, match.groups()))


def reject_downgrade(package, installed):
    if version(package) < version(installed):
        raise ValueError("Cannot install an older Server release.")


def apply_release(args):
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    with locked(LOCK), tempfile.TemporaryDirectory(prefix="fluxo-signed-update-") as work:
        staging = Path(work)
        key = staging / "release-key.pem"
        try:
            key.write_bytes(read_regular(release_key(), 8192))
        except FileNotFoundError as error:
            raise ValueError("Install the approved public release key with sudo fluxo-server trust-release-key.") from error
        archive = staging / "server.tar.gz"
        signature = staging / "server.tar.gz.sig"
        # Verify and unpack the same root-owned snapshot, even if an upload changes.
        archive.write_bytes(read_regular(args.archive, MAX_ARCHIVE))
        signature.write_bytes(read_regular(args.signature, 64))
        verify_release(archive, signature, key)
        package = staging / "package"
        package.mkdir()
        unpack_release(archive, package)
        reject_downgrade(package, Path(__file__).resolve().parents[1])
        subprocess.run(
            [sys.executable, "-BEs", str(package / "maintenance" / "update_runtime.py"), "--signed-release"],
            check=True,
        )
    return 0
