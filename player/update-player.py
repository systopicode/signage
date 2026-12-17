#!/usr/bin/env python3
"""Check an approved release APK and update one explicitly selected Player."""
import argparse
import contextlib
import filecmp
import hashlib
import ipaddress
import json
import os
import re
import shlex
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

PACKAGE = "systems.fluxo.player"
STATUS = "/run/fluxo-status/status.json"
SITE_CA = "/run/fluxo-status/public-root.crt"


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


def site_trust(binary, apk):
    resources = output(binary, "dump", "resources", str(apk))
    certificate = re.search(
        r"^\s*resource (0x[0-9a-f]+) raw/fluxo_site_ca\s*\n\s*\(\) \(file\) (res/\S+)", resources, re.M
    )
    with zipfile.ZipFile(apk) as archive:
        imported = "assets/site-import.txt" in archive.namelist()
    if not certificate and not imported:
        if "raw/fluxo_site_ca" in resources:
            raise ValueError("Could not read the APK's bundled site CA.")
        return None
    config = re.search(r"^\s*resource 0x[0-9a-f]+ xml/network_security\s*\n\s*\(\) \(file\) (res/\S+)", resources, re.M)
    if not config:
        raise ValueError("Could not read the APK's network security configuration.")
    tree = output(binary, "dump", "xmltree", "--file", config[1], str(apk))
    hosts = re.findall(r"^\s*T: '([a-z0-9.-]+)'$", tree, re.M)
    if (len(hosts) != 1 or "includeSubdomains=false" not in tree
            or (certificate and not re.search(rf"^\s*A: src=@{certificate[1]}\s*$", tree, re.M))):
        raise ValueError("The APK's site CA must belong to one exact HTTPS host.")
    with zipfile.ZipFile(apk) as archive:
        if imported:
            host, _, fingerprint = archive.read("assets/site-import.txt").decode("ascii").partition(" ")
            if (certificate or host != hosts[0] or not re.fullmatch("[0-9a-f]{64}", fingerprint)
                    or "E: pin-set " not in tree or 'A: src="user"' not in tree):
                raise ValueError("Invalid site import profile.")
            return hosts[0], fingerprint, "import"
        fingerprint = hashlib.sha256(archive.read(certificate[2])).hexdigest()
    return hosts[0], fingerprint


def approval_key(apk):
    with zipfile.ZipFile(apk) as archive:
        name = "assets/approval-key.txt"
        if name not in archive.namelist():
            return None
        if archive.namelist().count(name) != 1 or archive.getinfo(name).file_size != 64:
            raise ValueError("Invalid project key.")
        key = archive.read(name)
        if not re.fullmatch(b"[a-f0-9]{64}", key) or key == b"0" * 64:
            raise ValueError("Invalid project key.")
        return key


def verify_site_trust(binary, installed, update, remote):
    old = site_trust(binary, installed)
    new = site_trust(binary, update)
    if old and (not new or new[0] != old[0]):
        raise ValueError(f"The update must keep the private HTTPS trust for {old[0]}.")
    before, after = approval_key(installed), approval_key(update)
    if (new and not after) or (before and before != after):
        raise ValueError("Missing or changed approval key. Verify the project in the workshop.")
    if after and not new:
        raise ValueError("An APK with a project key requires verified site trust.")
    if new and not before and not remote:
        raise ValueError("Use setup or --via with the verified SERVER to add a project key.")
    if new and len(new) == 3 and old != new:
        raise ValueError("Prepare the new CA during on-site setup before switching to an import-only release.")
    if new and remote:
        options, host, _folder = remote
        site_certificate = ssl.PEM_cert_to_DER_cert(output("ssh", *options, host, "cat", SITE_CA).strip())
        if hashlib.sha256(site_certificate).hexdigest() != new[1]:
            raise ValueError("The update's site CA does not match the verified SERVER.")
        try:
            expected = output("ssh", *options, host, "cat", "/etc/fluxo-approval.pub").strip()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise ValueError("Check SERVER access and its project key (trust-project).") from exc
        if expected != after.decode("ascii"):
            raise ValueError("The APK project key does not match the verified SERVER.")
    elif old and new and old[1] != new[1]:
        raise ValueError("Verify a rotated site CA through the SERVER maintenance connection before updating.")
    return new


def sdk_tool(name):
    found = shutil.which(name)
    if found:
        return found
    configured = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        default = Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk"
    else:
        default = Path.home() / ("Library/Android/sdk" if sys.platform == "darwin" else "Android/Sdk")
    roots = [Path(configured)] if configured else [default]
    if sys.platform == "darwin" and not configured:
        roots += [Path(prefix) / "share/android-commandlinetools" for prefix in ("/opt/homebrew", "/usr/local")]
    executable = name + ((".bat" if name == "apksigner" else ".exe") if sys.platform == "win32" else "")
    for root in roots:
        if name == "adb":
            candidates = [root / "platform-tools" / executable]
        else:
            versions = (path for path in (root / "build-tools").glob("*") if re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", path.name))
            candidates = [version / executable for version in sorted(
                versions, key=lambda path: tuple(map(int, path.name.split("."))), reverse=True)]
        for candidate in candidates:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return name


def registered_address(ssh, player_id):
    if not re.fullmatch(r"[0-9]{4}", player_id):
        raise ValueError("Use the four-digit Player ID displayed on the Server status page.")
    status = json.loads(output(*ssh, "cat", STATUS))
    updated = status.get("updated_at", 0) if isinstance(status, dict) else 0
    if type(updated) is not int or abs(time.time() - updated) > 95:
        raise ValueError("The Server status is out of date. Wait for a fresh report before updating.")
    if status.get("lan_mode") != "isoliert":
        raise ValueError("Selection by Player ID needs a Server with an isolated Player LAN.")
    matches = [row.get("address") for row in status.get("player_admin", [])
               if isinstance(row, dict) and row.get("id") == player_id]
    if len(matches) != 1:
        raise ValueError("The registered Player ID must appear exactly once on the current Server status page.")
    return str(ipaddress.IPv4Address(matches[0]))


@contextlib.contextmanager
def selected_device(args):
    if not args.via:
        if args.player_id:
            raise ValueError("Provide the Server SSH alias with --via when selecting a Player ID.")
        yield (args.adb, "-s", args.serial), None
        return
    if not re.fullmatch(r"fluxo-[0-9]{4}", args.via):
        raise ValueError("Use the configured Fluxo maintenance SSH alias.")
    options = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
               "-o", "StrictHostKeyChecking=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2"]
    if args.ssh_config:
        options += ["-F", str(args.ssh_config.expanduser().resolve(strict=True))]
    ssh = ["ssh", *options, args.via]
    if args.player_id:
        address = registered_address(ssh, args.player_id)
    else:
        address, separator, port = args.serial.partition(":")
        if not separator or port != "5555":
            raise ValueError("Use the Player LAN IPv4 address followed by :5555.")
        address = str(ipaddress.IPv4Address(address))
        if args.lan_ip is None:
            raise ValueError("Provide the SERVER Player-LAN address with --lan-ip.")
    serial = f"{address}:5555"
    routes = json.loads(output(*ssh, shlex.join(("ip", "-j", "-4", "route", "get", address))))
    if (not routes or routes[0].get("gateway") or routes[0].get("dev") in (None, "lo")
            or not routes[0].get("prefsrc")
            or (args.lan_ip is not None and routes[0]["prefsrc"] != str(args.lan_ip))):
        raise ValueError("The Player must be directly reachable on the SERVER's Player LAN.")
    output(*ssh, "adb", "connect", serial)
    remote = ".fluxo-player-update-" + uuid.uuid4().hex
    # SSH passes its operands as one command to the server's shell. The caller
    # uses shlex.join before handing over any variable remote operand.
    output(*ssh, f"umask 077; mkdir {remote}")
    try:
        yield (*ssh, "adb", "-s", serial), (options, args.via, remote)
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


def reports_cms_page(status, player_id):
    return any(isinstance(player, dict) and player.get("id") == player_id and player.get("cms_page")
               for player in status.get("player_admin", []))


def wait_for_player_contact(remote, player_id, since, expect_cms_page=False):
    options, host, _folder = remote
    deadline = time.monotonic() + 95
    while True:
        status = json.loads(output("ssh", *options, host, "cat", STATUS))
        fresh_contact = any(isinstance(contact, dict) and contact.get("id") == player_id
                            and type(contact.get("last_seen")) is int and contact["last_seen"] >= since
                            for contact in status.get("player_contacts", []))
        if fresh_contact and (not expect_cms_page or reports_cms_page(status, player_id)):
            suffix = " and reported its playback page" if expect_cms_page else ""
            print(f"PASS the updated Player contacted the server over local HTTPS{suffix}.")
            return
        if time.monotonic() >= deadline:
            if fresh_contact:
                raise ValueError("The Player returned over HTTPS, but its CMS playback page did not. "
                                 "Stop the rollout and check the display.")
            raise ValueError("The Player did not report over local HTTPS after installation. "
                             "Stop the rollout and check the display and site certificate.")
        time.sleep(3)


def check_admin_migration(old_code, new_code, adb, remote):
    # Existing unprivileged installs cannot provision a missing maintenance credential.
    if old_code < 75 <= new_code:
        owners = output(*device_call(adb, remote, "shell", "dpm", "list-owners"))
        if not any(PACKAGE + "/" in line and "DeviceOwner" in line for line in owners.splitlines()):
            raise ValueError("Update stopped. This older PLAYER needs a managed migration "
                             "to retain admin access. Preserve its settings and contact Fluxo.")
        print("After the update use setup-player.py --provision-admin via local USB for missing admin access.")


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
        approved = signers(args.apksigner, update)
        if approved != {"ed9c7d44b24326bd3b98d8d0562b085a88e5639e745fbb897a6a520114392e96"}:
            raise ValueError("Unexpected Fluxo release signing certificate.")
        if signers(args.apksigner, installed) != approved:
            raise ValueError("The update signing certificate differs from the installed release.")
        trust = verify_site_trust(args.aapt2, installed, update, remote)
        if new_code < old_code:
            raise ValueError(f"Cannot downgrade the installed version code {old_code}.")
        if new_code == old_code:
            if not filecmp.cmp(installed, update, shallow=False):
                raise ValueError("The APK differs from the installed release and has the same version code.")
            print(f"PASS the approved APK with version code {old_code} is already installed.")
            return
        check_admin_migration(old_code, new_code, adb, remote)
        print(f"PASS approved APK matches the installed signer. Version {old_code} → {new_code}.", flush=True)
        if args.apply:
            watch_player = False
            expect_cms_page = False
            if remote and args.player_id:
                options, host, _folder = remote
                before = json.loads(output("ssh", *options, host, "cat", STATUS))
                expect_cms_page = reports_cms_page(before, args.player_id)
                watch_player = bool(trust or expect_cms_page or any(
                    isinstance(contact, dict) and contact.get("id") == args.player_id
                    for contact in before.get("player_contacts", [])
                ))
            install_update(adb, remote, update)
            installed_version = output(*device_call(adb, remote, "shell", "dumpsys", "package", PACKAGE))
            if not re.search(rf"\bversionCode={new_code}\b", installed_version):
                raise ValueError("Android did not report the expected version after installation.")
            since = None
            if watch_player:
                since = int(output("ssh", *options, host, "date", "+%s"))
            started = output(*device_call(adb, remote, "shell", "am", "start", "-W", "-n",
                                          PACKAGE + "/.PlayerActivity"))
            if not re.search(r"^Status:\s+ok\s*$", started, re.MULTILINE):
                raise ValueError("The APK was installed, but Android did not confirm the Player activity started.")
            print(f"PASS Android reports version code {new_code} and started the Player.")
            if since is not None:
                wait_for_player_contact(remote, args.player_id, since, expect_cms_page)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--player-id", help="registered four-digit Player ID from Server Config, with --via")
    target.add_argument("--serial", help="exact Player shown by adb devices, or LAN IPv4:5555 with --via")
    parser.add_argument("--adb", default=sdk_tool("adb"))
    parser.add_argument("--aapt2", default=sdk_tool("aapt2"))
    parser.add_argument("--apksigner", default=sdk_tool("apksigner"))
    parser.add_argument("--via", help="run ADB on the site SERVER through its maintenance SSH alias")
    parser.add_argument("--lan-ip", type=ipaddress.IPv4Address, help="known SERVER Player-LAN IPv4 address with --via")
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
    except (OSError, ValueError, subprocess.TimeoutExpired, zipfile.BadZipFile) as error:
        parser.exit(1, f"fluxo PLAYER update: {error}\n")


if __name__ == "__main__":
    main()
