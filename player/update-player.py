#!/usr/bin/env python3
"""Check an approved release APK and update one explicitly selected Player."""
import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

PACKAGE = "systems.fluxo.player"


def output(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT)


def package(binary, apk):
    manifest = output(binary, "dump", "badging", str(apk))
    match = re.search(r"^package: name='([^']+)' versionCode='([0-9]+)'", manifest, re.M)
    if not match:
        raise ValueError("Could not read the APK package or version.")
    return match[1], int(match[2])


def signers(binary, apk):
    report = output(binary, "verify", "--print-certs", str(apk))
    certificates = set(re.findall(r"^Signer #[0-9]+ certificate SHA-256 digest: ([a-fA-F0-9]{64})$", report, re.M))
    if not certificates:
        raise ValueError("Could not verify the APK signing certificate.")
    return {certificate.lower() for certificate in certificates}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--serial", required=True, help="exact Player shown by adb devices")
    parser.add_argument("--adb", default=shutil.which("adb") or "adb")
    parser.add_argument("--aapt2", default=shutil.which("aapt2") or "aapt2")
    parser.add_argument("--apksigner", default=shutil.which("apksigner") or "apksigner")
    parser.add_argument("--apply", action="store_true", help="install after the checks pass")
    args = parser.parse_args()
    adb = (args.adb, "-s", args.serial)
    try:
        if output(*adb, "get-state").strip() != "device":
            raise ValueError("The selected Android device has not authorized ADB.")
        path = output(*adb, "shell", "pm", "path", PACKAGE).splitlines()
        if len(path) != 1 or not path[0].startswith("package:/"):
            raise ValueError("Expected one installed Fluxo release APK. Use normal setup for a new Player.")
        with tempfile.TemporaryDirectory(prefix="fluxo-player-update-") as work:
            installed = Path(work) / "installed.apk"
            update = Path(work) / "approved.apk"
            subprocess.run([*adb, "pull", path[0][len("package:"):], str(installed)], check=True)
            shutil.copyfile(args.apk, update)
            old_name, old_code = package(args.aapt2, installed)
            new_name, new_code = package(args.aapt2, update)
            if old_name != PACKAGE or new_name != PACKAGE:
                raise ValueError("The APK must use the Fluxo release package name.")
            if new_code <= old_code:
                raise ValueError(f"The update must be newer than the installed version code {old_code}.")
            if signers(args.apksigner, installed) != signers(args.apksigner, update):
                raise ValueError("The update signing certificate differs from the installed release.")
            print(f"PASS approved APK matches the installed signer. Version {old_code} → {new_code}.", flush=True)
            if args.apply:
                subprocess.run([*adb, "install", "-r", str(update)], check=True)
                installed_version = output(*adb, "shell", "dumpsys", "package", PACKAGE)
                if not re.search(rf"\bversionCode={new_code}\b", installed_version):
                    raise ValueError("Android did not report the expected version after installation.")
                print(f"PASS Android reports version code {new_code}.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"fluxo PLAYER update: {error}\n")


if __name__ == "__main__":
    main()
