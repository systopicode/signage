#!/usr/bin/env python3
"""Check an approved release APK and update one explicitly selected Player."""
import argparse
import contextlib
import filecmp
import ipaddress
import json
import re
import shlex
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

PACKAGE = "systems.fluxo.player"


def output(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT, timeout=30)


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


@contextlib.contextmanager
def selected_device(args):
    if not args.via:
        yield (args.adb, "-s", args.serial), None
        return
    if not re.fullmatch(r"fluxo-[0-9]{4}", args.via):
        raise ValueError("Use the configured Fluxo maintenance SSH alias.")
    address, separator, port = args.serial.partition(":")
    if not separator or port != "5555":
        raise ValueError("Use the Player LAN IPv4 address followed by :5555.")
    address = str(ipaddress.IPv4Address(address))
    if args.lan_ip is None:
        raise ValueError("Provide the NanoPi Player-LAN address with --lan-ip.")
    options = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
               "-o", "StrictHostKeyChecking=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2"]
    if args.ssh_config:
        options += ["-F", str(args.ssh_config.expanduser().resolve(strict=True))]
    ssh = ["ssh", *options, args.via]
    routes = json.loads(output(*ssh, shlex.join(("ip", "-j", "-4", "route", "get", address))))
    if (not routes or routes[0].get("gateway") or routes[0].get("dev") in (None, "lo")
            or routes[0].get("prefsrc") != str(args.lan_ip)):
        raise ValueError("The Player must be directly reachable on the NanoPi's Player LAN.")
    output(*ssh, f"adb connect {address}:5555")
    remote = ".fluxo-player-update-" + uuid.uuid4().hex
    # SSH passes its operands as one command to the server's shell. The caller
    # uses shlex.join before handing over any variable remote operand.
    output(*ssh, f"umask 077; mkdir {remote}")
    try:
        yield (*ssh, "adb", "-s", args.serial), (options, args.via, remote)
    finally:
        subprocess.run([*ssh, f"rm -rf -- {remote}"], check=False)


def device_call(adb, remote, *arguments):
    if not remote:
        return (*adb, *arguments)
    return (*adb[:-3], shlex.join((*adb[-3:], *arguments)))


def pull_installed(adb, remote, source, destination):
    if not remote:
        subprocess.run(device_call(adb, remote, "pull", source, str(destination)), check=True)
        return
    options, host, folder = remote
    remote_apk = f"{folder}/installed.apk"
    subprocess.run(device_call(adb, remote, "pull", source, remote_apk), check=True)
    subprocess.run(["scp", *options, f"{host}:{remote_apk}", destination.name],
                   cwd=destination.parent, check=True)


def install_update(adb, remote, apk):
    if not remote:
        subprocess.run(device_call(adb, remote, "install", "-r", str(apk)), check=True)
        return
    options, host, folder = remote
    remote_apk = f"{folder}/approved.apk"
    subprocess.run(["scp", *options, apk.name, f"{host}:{remote_apk}"], cwd=apk.parent, check=True)
    subprocess.run(device_call(adb, remote, "install", "-r", remote_apk), check=True)


def check_update(args, adb, remote):
    if output(*device_call(adb, remote, "get-state")).strip() != "device":
        raise ValueError("The selected Android device has not authorized ADB.")
    if remote and output(*device_call(adb, remote, "shell", "getprop", "ro.adb.secure")).strip() != "1":
        raise ValueError("Remote updates require authenticated ADB on the Player. Use approved local installation.")
    path = output(*device_call(adb, remote, "shell", "pm", "path", PACKAGE)).splitlines()
    if len(path) != 1 or not path[0].startswith("package:/"):
        raise ValueError("Expected one installed Fluxo release APK. Use normal setup for a new Player.")
    with tempfile.TemporaryDirectory(prefix="fluxo-player-update-") as work:
        installed = Path(work) / "installed.apk"
        update = Path(work) / "approved.apk"
        pull_installed(adb, remote, path[0][len("package:"):], installed)
        shutil.copyfile(args.apk, update)
        old_name, old_code = package(args.aapt2, installed)
        new_name, new_code = package(args.aapt2, update)
        if old_name != PACKAGE or new_name != PACKAGE:
            raise ValueError("The APK must use the Fluxo release package name.")
        if signers(args.apksigner, installed) != signers(args.apksigner, update):
            raise ValueError("The update signing certificate differs from the installed release.")
        if new_code < old_code:
            raise ValueError(f"Cannot downgrade the installed version code {old_code}.")
        if new_code == old_code:
            if not filecmp.cmp(installed, update, shallow=False):
                raise ValueError("The APK differs from the installed release and has the same version code.")
            print(f"PASS the approved APK with version code {old_code} is already installed.")
            return
        print(f"PASS approved APK matches the installed signer. Version {old_code} → {new_code}.", flush=True)
        if args.apply:
            install_update(adb, remote, update)
            installed_version = output(*device_call(adb, remote, "shell", "dumpsys", "package", PACKAGE))
            if not re.search(rf"\bversionCode={new_code}\b", installed_version):
                raise ValueError("Android did not report the expected version after installation.")
            started = output(*device_call(adb, remote, "shell", "am", "start", "-W", "-n",
                                          PACKAGE + "/.PlayerActivity"))
            if not re.search(r"^Status:\s+ok\s*$", started, re.MULTILINE):
                raise ValueError("The APK was installed, but Android did not confirm the Player activity started.")
            print(f"PASS Android reports version code {new_code} and started the Player.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--serial", required=True, help="exact Player shown by adb devices, or LAN IPv4:5555 with --via")
    parser.add_argument("--adb", default=shutil.which("adb") or "adb")
    parser.add_argument("--aapt2", default=shutil.which("aapt2") or "aapt2")
    parser.add_argument("--apksigner", default=shutil.which("apksigner") or "apksigner")
    parser.add_argument("--via", help="run ADB on the site NanoPi through its maintenance SSH alias")
    parser.add_argument("--lan-ip", type=ipaddress.IPv4Address, help="known NanoPi Player-LAN IPv4 address with --via")
    parser.add_argument("--ssh-config", type=Path, help="use a dedicated maintenance SSH profile with --via")
    parser.add_argument("--apply", action="store_true", help="install after the checks pass")
    args = parser.parse_args()
    try:
        if not args.apk.is_file():
            raise ValueError("Choose the signed Fluxo release APK first.")
        with selected_device(args) as (adb, remote):
            check_update(args, adb, remote)
    except subprocess.CalledProcessError as error:
        detail = error.output.strip() if isinstance(error.output, str) else str(error)
        parser.exit(1, f"fluxo PLAYER update: {detail}\n")
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"fluxo PLAYER update: {error}\n")


if __name__ == "__main__":
    main()
