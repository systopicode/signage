"""Verify release packages using a key installed separately on the appliance."""
import filecmp
import hashlib
import os
import re
import signal
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from . import host
from .media import atomic_write, locked, read_regular

LOCK = Path("/run/lock/fluxo-release.lock")
OPENSSL = "/usr/bin/openssl"
MAX_ARCHIVE = 16 * 1024 * 1024  # The appliance code bundle contains scripts, not Debian firmware.
ED25519_PUBLIC_KEY = bytes.fromhex("302a300506032b6570032100")  # DER SubjectPublicKeyInfo prefix.
PACKAGE_FILE = re.compile(
    r"bootstrap\.sh|status\.html|maintenance/update_runtime\.py|agent/signage-agent\.py"
    r"|fluxo/[a-z_]+\.py|systemd/fluxo-[a-z-]+\.(?:service|timer)"
)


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
        from . import assignment
        from .assignment_key import PUBLIC_KEY
        for authority in [PUBLIC_KEY] + ([read_regular(assignment.authority(), 8192)] if assignment.authority().exists() else []):
            if parsed.stdout == subprocess.run(
                [OPENSSL, "pkey", "-pubin", "-outform", "DER"],
                input=authority, capture_output=True, check=True,
            ).stdout:
                raise ValueError("A separate release key is required.")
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
        raise ValueError("The SERVER release signature does not match the installed release key.")


def unpack_release(archive, staging):
    total = 0
    paths = set()
    try:
        with tarfile.open(archive, "r:gz") as bundle:
            for entry in bundle:
                if not entry.isfile() or not PACKAGE_FILE.fullmatch(entry.name) or entry.name in paths:
                    raise ValueError("The SERVER release contains an unexpected archive entry.")
                paths.add(entry.name)
                total += entry.size
                if len(paths) > 512 or total > 2 * MAX_ARCHIVE:
                    raise ValueError("The unpacked SERVER release is too large.")
                bundle.extract(entry, staging, filter="data")
    except tarfile.TarError as error:
        raise ValueError("The SERVER release is not a valid archive.") from error
    if not {"maintenance/update_runtime.py", "fluxo/__init__.py"} <= paths:
        raise ValueError("The SERVER release is missing its update entry point or version.")


def version(package):
    source = (package / "fluxo" / "__init__.py").read_text()
    match = re.search(r'^__version__\s*=\s*"([0-9]+)\.([0-9]+)\.([0-9]+)"$', source, re.MULTILINE)
    if match is None:
        raise ValueError("The SERVER package has no valid version.")
    return tuple(map(int, match.groups()))


def reject_downgrade(package, installed):
    if version(package) < version(installed):
        raise ValueError("Cannot install an older SERVER release.")


def inventory(root):
    files = set()
    for folder in ("fluxo", "agent", "systemd"):
        directory = root / folder
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(f"Missing or unsafe runtime directory: {folder}")
        for item in directory.iterdir():
            if item.is_symlink():
                raise ValueError(f"Unexpected link in {folder}")
            if item.name == "__pycache__" and item.is_dir():
                continue
            if not item.is_file():
                raise ValueError(f"Unexpected directory in {folder}")
            files.add(item.relative_to(root))
    return files | {Path("status.html")}


def runtime_digest(root):
    digest = hashlib.sha256()
    for name in sorted(inventory(root)):
        digest.update(name.as_posix().encode() + b'\0')
        digest.update(hashlib.sha256(read_regular(root / name, MAX_ARCHIVE)).digest())
    return digest.hexdigest()


def record_install(root):
    # Created by setup or the verified updater, never learned at boot.
    atomic_write(root / "runtime.sha256", runtime_digest(root))


def boot_integrity():
    root = Path(__file__).resolve().parents[1]
    reference = root / "runtime.sha256"
    cache = host.DEVICE_STATUS.with_name("integrity")
    try:
        # /run is cleared on startup. A new install also invalidates the cache.
        if not reference.exists():
            return "unverified"
        expected = read_regular(reference, 64).decode('ascii')
        key = str(reference.stat().st_ino) + ":" + expected + ":"
        if cache.exists():
            previous = cache.read_text()
            if previous in (key + 'changed', key + 'unchanged'):
                return previous[len(key):]
        state = "unchanged" if runtime_digest(root) == expected else "changed"
        atomic_write(cache, key + state)
        return state
    except (ValueError, FileNotFoundError):
        return "changed"
    except OSError:
        return "unverified"


def check_runtime(package, installed):
    """Compare only static release files. Never follow links or execute staged code."""
    files = inventory(package)
    if inventory(installed) != files:
        raise ValueError("Unexpected or missing SERVER files.")
    for name in sorted(files):
        target = installed / name
        if (target.is_symlink() or not target.is_file()
                or not filecmp.cmp(package / name, target, shallow=False)):
            raise ValueError(f"SERVER release mismatch: {name}")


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
        installed = Path(__file__).resolve().parents[1]
        if args.command == "verify-release":
            check_runtime(package, installed)
            print("PASS installed SERVER application files match the signed release.")
            return 0
        reject_downgrade(package, installed)
        subprocess.run(
            [sys.executable, "-BEs", str(package / "maintenance" / "update_runtime.py"), "--signed-release"],
            check=True,
        )
    return 0
