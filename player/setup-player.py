#!/usr/bin/env python3
"""Guided provisioning of a dedicated Android PLAYER over authorized ADB."""
import argparse
import base64
import contextlib
import csv
import getpass
import hashlib
import http.client
import ipaddress
import json
import os
import re
import secrets
import shlex
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path
from urllib.parse import urlencode, urlsplit

PACKAGE = "systems.fluxo.player"
PORT = 8765
CONFIG_PORT = 8443
ADB_RELEASE = "37.0.3"
ADB_DOWNLOADS = {
    "darwin": ("darwin", "df21339b9371fef9b19264404338dc686f59a88a1dce634b963da344909001d6"),
    "win32": ("win", "89d108360a3bf2924d3bea837239edaccc22fd6ff5befd3787c4348a9fe4f09d"),
}


def run(*command, input_data=None):
    return subprocess.run(command, input=input_data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout


def read_remote(ssh, command):
    return subprocess.run([*ssh, command], stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, check=True, timeout=12).stdout


def site_identity(ssh):
    name = read_remote(ssh, "hostname").strip()
    if not re.fullmatch(r"fluxo-[0-9]{4}", name):
        raise ValueError("The SSH target does not identify itself as a fluxo SERVER.")
    certificate = read_remote(ssh, "cat /run/fluxo-status/public-root.crt")
    return name, ssl.create_default_context(cadata=certificate)


def request_site(url, tls, *, status=200, cookie=None, form=None):
    parsed = urlsplit(url)
    connection = http.client.HTTPSConnection(parsed.hostname, parsed.port, context=tls, timeout=4)
    try:
        headers = {"Cache-Control": "no-cache"}
        if cookie is not None:
            headers["Cookie"] = cookie
        if form is None:
            connection.request("GET", parsed.path, headers=headers)
        else:
            headers["Origin"] = f"https://{parsed.netloc}"
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            connection.request("POST", parsed.path, form, headers)
        response = connection.getresponse()
        data = response.read(256 * 1024 + 1)
        if response.status != status:
            raise OSError(f"{parsed.hostname}{parsed.path} returned HTTP {response.status}.")
        if len(data) > 256 * 1024:
            raise OSError(f"{parsed.hostname}{parsed.path} returned too much data.")
        return response.headers, data
    finally:
        connection.close()


def validate_status_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.path not in
            {"/config", "/config/"}
            or parsed.port not in {None, 443, CONFIG_PORT}
            or parsed.username is not None or parsed.query or parsed.fragment):
        raise ValueError("Enter the full HTTPS URL ending in /config/.")
    return parsed


def login_field(page):
    field = re.search(rb'<input\b[^>]*\bname="(password|pin)"', page)
    return field[1].decode() if field else None


def select_status_url(name, tls, override=None, last_url=None):
    if override is not None:
        validate_status_url(override)
    previous = urlsplit(last_url)._replace(path="/config/").geturl() if last_url else None
    candidates = [override] if override else [f"https://{name}.local/config/", previous, f"https://{name}/config/"]
    for url in dict.fromkeys(filter(None, candidates)):
        try:
            parsed = validate_status_url(url)
            origin = f"https://{parsed.hostname}"
            request_site(origin + "/.well-known/fluxo-health", tls)
            admin = f"{origin}:{CONFIG_PORT}"
            _, page = request_site(admin + "/config/", tls)
            if login_field(page):
                return origin + "/config/"
        except (ValueError, OSError, http.client.HTTPException):
            pass
    raise ValueError("The setup computer could not reach the SERVER Config over verified HTTPS. "
                     "Connect to the PLAYER LAN or activate the site's maintenance tunnel.")


def status_player(report, address):
    if abs(time.time() - report["updated_at"]) > 95:
        return None
    if address is None and len(report["player_admin"]) == 1:
        return report["player_admin"][0]
    return next((player for player in report["player_admin"] if player["address"] == address), None)


def wait_for_player_report(ssh, address):
    # The status timer may need another cycle if Android is still starting its HTTPS service.
    for attempt in range(16):
        report = json.loads(read_remote(ssh, "cat /run/fluxo-status/status.json"))
        if status_player(report, address):
            return report
        if attempt < 15:
            time.sleep(3)
    raise ValueError(f"The SERVER did not verify PLAYER HTTPS at {address}:{PORT}. "
                     "Check the PLAYER LAN address, the saved certificate and the app before handover.")


def settings_report(status_url, tls, report=None):
    server = urlsplit(status_url)
    origin = f"https://{server.hostname}:{CONFIG_PORT}"
    if report is None:
        _, page = request_site(origin + "/config/", tls)
        field = login_field(page)
        if field is None:
            raise ValueError("The SERVER did not show the SERVER Config sign-in form.")
        if not sys.stdin.isatty():
            raise ValueError("Run the LAN handover check in a terminal to enter the SERVER Config password.")
        credential = getpass.getpass("SERVER Config password: ")
        if not credential:
            raise ValueError("Enter the SERVER Config password.")
        headers, _ = request_site(origin + "/config/login", tls, status=303, form=urlencode({field: credential}))
        cookie = headers.get("Set-Cookie", "").partition(";")[0]
        if not re.fullmatch(r"__Secure-fluxo-server-config=[A-Za-z0-9_-]{43}", cookie):
            raise ValueError("SERVER Config did not start a valid session.")
        try:
            _, data = request_site(origin + "/config/status.json", tls, cookie=cookie)
            report = json.loads(data)
        finally:
            # The session expires automatically if the LAN connection is interrupted.
            with contextlib.suppress(OSError, http.client.HTTPException):
                request_site(origin + "/config/logout", tls, status=303, cookie=cookie, form="")
    if report.get("player_settings_port") != CONFIG_PORT:
        raise ValueError("Update the SERVER to enable PLAYER settings under its existing HTTPS hostname.")
    return report, origin


def verify_settings(status_url, tls, address, report=None):
    report, origin = settings_report(status_url, tls, report)
    player = status_player(report, address)
    if player is None:
        raise ValueError("The current SERVER Config does not contain this verified PLAYER. "
                         "If the site has more than one PLAYER, select one with --address.")
    route = player.get("settings_id")
    if not isinstance(route, str) or not (re.fullmatch(r"[0-9]{4}", route)
                                         or route == str(ipaddress.IPv4Address(player["address"]))):
        raise ValueError("The site returned an invalid PLAYER route.")
    entry_path = f"/{route}/config"
    status_host = urlsplit(status_url).hostname
    settings_url = origin + entry_path + "/"
    try:
        redirect, _ = request_site(f"https://{status_host}{entry_path}", tls, status=302)
        if redirect.get("Location") != settings_url:
            raise OSError("The status link did not preserve the SERVER name.")
        _, page = request_site(settings_url, tls)
        if not (re.search(rb'<form\b[^>]*action="(?:\./|/)login"', page)
                or (b"<body data-site>" in page and b'<form id="login">' in page)):
            raise OSError("The response did not contain the PLAYER login.")
        request_site(settings_url + "player-ui.css", tls)
    except (OSError, http.client.HTTPException) as error:
        raise ValueError(f"The PLAYER is registered, but its settings link did not open at {settings_url}. "
                         "Check the hosts and certificates on the setup computer. "
                         "Use --verify-only to recheck without changing the box.") from error
    name = player["label"] or (f"PLAYER {player['id']}" if player["id"] else "PLAYER awaiting setup")
    print(f"PASS {name}: SERVER Config, PLAYER login and stylesheet are reachable over verified HTTPS.")
    print(settings_url)
    return settings_url


def verify_handover(status_url, tls, address):
    report, _ = settings_report(status_url, tls)
    if report.get("wireguard") == "connected":
        raise ValueError("Disconnect WAN and run this check from the local PLAYER LAN.")
    player = status_player(report, address)
    if player is None or not player.get("id"):
        raise ValueError("The PLAYER has not completed setup or is missing from the current status page.")
    if not report.get("content_version"):
        raise ValueError("Activate the approved site content before the handover check.")
    now = time.time()
    if not any(contact.get("id") == player["id"] and 0 <= now - contact.get("last_seen", 0) <= 120
               for contact in report.get("player_contacts", [])):
        raise ValueError("The PLAYER has not checked in recently. Verify its saved HTTPS start URL and wait for contact.")
    verify_settings(status_url, tls, player["address"], report)
    print(f"PASS Local handover: active content {report['content_version']} and recent contact from PLAYER {player['id']}.")
    print("Confirm on the screen that the assigned content plays after a cold start with WAN disconnected.")


def open_status(url):
    if sys.platform == "darwin":
        subprocess.run(["open", "-a", "Safari", url], check=False)
    else:
        webbrowser.open(url)


def save_preferences(path, values):
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        temporary = Path(work) / path.name
        temporary.write_text(json.dumps(values) + "\n")
        temporary.replace(path)


def office_directory():
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "Fluxo" / "Player Office"
    return Path.home() / ".config/fluxo/player-office"


def prepare_office(directory):
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    if sys.platform == "win32":
        account = run("whoami.exe", "/user", "/fo", "csv", "/nh").decode(errors="replace").strip()
        sid = next(csv.reader([account]))[-1]
        if not re.fullmatch(r"S-1-(?:[0-9]+-)*[0-9]+", sid):
            raise ValueError("Could not identify the Windows account.")
        run("icacls.exe", str(directory), "/grant:r", f"*{sid}:(OI)(CI)F", "/inheritance:r")
    elif directory.stat().st_mode & 0o077:
        raise ValueError(f"The office setup directory must be private. Check permissions for {directory}.")


def office_ca(directory):
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    key, cert = directory / "office-ca.key", directory / "office-ca.crt"
    if key.exists() != cert.exists():
        raise ValueError("The office CA is missing its key or certificate.")
    if not key.exists():
        with tempfile.TemporaryDirectory(dir=directory) as work:
            folder = Path(work)
            run("openssl", "req", "-new", "-x509", "-nodes", "-newkey", "rsa:2048", "-days", "1825",
                "-subj", "/CN=fluxo PLAYER Office CA", "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
                "-addext", "keyUsage=critical,keyCertSign,cRLSign",
                "-keyout", str(folder / "key"), "-out", str(folder / "cert"))
            if sys.platform != "win32":
                (folder / "key").chmod(0o600)
            (folder / "key").replace(key)
            (folder / "cert").replace(cert)
    if sys.platform != "win32" and key.stat().st_mode & 0o077:
        raise ValueError("Only your account should be able to read the private CA key.")
    return key, cert


def profile(address, ca_key, ca_cert, server_url, site_name, ca_hash, r1_button, site_ca=None):
    password, code = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    with tempfile.TemporaryDirectory(prefix=".player-", dir=ca_key.parent) as work:
        folder = Path(work)
        ext = folder / "leaf.ext"
        ext.write_text(f"subjectAltName=IP:{address}\nextendedKeyUsage=serverAuth,clientAuth\n"
                       "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n")
        leaf, key, bundle = folder / "player.crt", folder / "player.key", folder / "player.p12"
        run("openssl", "req", "-new", "-nodes", "-newkey", "rsa:2048", "-subj", f"/CN={address}",
            "-keyout", str(key), "-out", str(folder / "request"))
        run("openssl", "x509", "-req", "-in", str(folder / "request"), "-CA", str(ca_cert), "-CAkey", str(ca_key),
            "-set_serial", str(secrets.randbits(150) + 1), "-days", "365", "-extfile", str(ext), "-out", str(leaf))
        run("openssl", "pkcs12", "-export", "-inkey", str(key), "-in", str(leaf),
            "-certfile", str(ca_cert), "-name", "fluxo-player", "-passout", "stdin", "-out", str(bundle),
            input_data=(password + "\n").encode())
        fingerprint = hashlib.sha256(run("openssl", "x509", "-in", str(leaf), "-outform", "DER")).hexdigest()
        payload = json.dumps({"address": address, "keystore": base64.b64encode(bundle.read_bytes()).decode(),
                              "password": password, "code": code, "server": server_url,
                              "siteCa": base64.b64encode(site_ca or b"").decode(), "siteName": site_name, "caHash": ca_hash, "r1Button": r1_button}).encode()
    return base64.b64encode(payload).decode(), fingerprint, code


def known_addresses(adb, serial):
    text = run(adb, "-s", serial, "shell", "ip", "-o", "-4", "addr", "show", "scope", "global").decode()
    return re.findall(r"\binet ([0-9.]+)/", text)


def authorized_devices(adb):
    devices = run(adb, "devices").decode().splitlines()[1:]
    return [line.split()[0] for line in devices if line.endswith("\tdevice")]


def provision_admin(args):
    """One-time migration on an authorised, locally attached Device Owner PLAYER."""
    if not args.adb or args.adb_address or not sys.stdin.isatty():
        raise ValueError("Use a private terminal and local ADB over USB.")
    devices = authorized_devices(args.adb)
    serial = args.serial or (devices[0] if len(devices) == 1 else None)
    if not serial or serial not in devices or ":" in serial:
        raise ValueError("Select exactly one local Android PLAYER.")
    password = getpass.getpass(f"{serial} · New web admin password from Passbolt: ")
    if not re.fullmatch(r"[!-~]{16,96}", password) or password != getpass.getpass("Repeat password: "):
        raise ValueError("Use matching passwords with 16 to 96 printable ASCII characters without spaces.")
    salt = secrets.token_bytes(16)
    verifier = salt + hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 210000)
    command = shlex.join(("content", "call", "--uri", f"content://{PACKAGE}.office", "--method",
                          "provision-admin", "--arg", verifier.hex()))
    result = run(args.adb, "-s", serial, "shell", "sh", input_data=(command + "\n").encode())
    if b"provisioned=true" not in result:
        raise ValueError("Check Device Owner, version and existing admin access. No password was replaced.")
    print("Web admin access configured. Disable USB debugging.")


def install_profile(adb, serial, encoded):
    command = shlex.join(("content", "call", "--uri", f"content://{PACKAGE}.office", "--method", "install", "--arg", encoded))
    result = run(adb, "-s", serial, "shell", "sh", input_data=(command + "\n").encode())
    if b"installed=true" not in result:
        raise ValueError("The app could not apply the office profile. Check the installed app and Android device owner settings.")


def choose(label, current=None):
    value = input(f"{label} [{current}]: " if current else f"{label}: ").strip()
    return value or current or ""


# Keep the last signed APK pinned until the next release passes signer verification.
UNIVERSAL = "fluxo-player-0.1.87.apk"
RELEASE_HASHES = {
    UNIVERSAL: "1c2622e1b8f6881b079d390438219c1e1293d03abcccd431cd0a0d8c4ef85eed",
    "fluxo-player-0.1.84.apk": "9652eb8071d11e03a802d241b1cf38f0bd25ea4541533f10642a1a79cbee73a4",
}


def standalone(args):
    if args.adb_address or args.server or args.r1_cert_button or args.pair_by_code is not None:
        raise ValueError("Standalone setup requires a local Android device without SERVER options.")
    if not args.adb:
        prepare_office(args.ca_directory)
        args.adb = download_adb(args.ca_directory)
    devices = authorized_devices(args.adb)
    serial = args.serial or (devices[0] if len(devices) == 1 else None)
    if not serial or serial not in devices or ":" in serial:
        raise ValueError("Connect one authorized USB device or select a local emulator with --serial.")
    adb = (args.adb, "-s", serial)
    if "package:" + PACKAGE in run(*adb, "shell", "pm", "list", "packages", PACKAGE).decode().splitlines():
        raise ValueError("PLAYER already installed. Use update-player.py.")
    apk = args.apk or Path(__file__).resolve().parent / "releases" / UNIVERSAL
    with verified_apk(apk, RELEASE_HASHES[UNIVERSAL]) as (snapshot, _):
        run(*adb, "install", str(snapshot))
    run(*adb, "shell", "am", "start", "-W", "-n", PACKAGE + "/.PlayerActivity")
    print("Set ID, PIN, a separate web admin password and an external HTTPS start URL. Disable USB debugging after setup.")


def latest_apk():
    files = []
    releases = Path(__file__).resolve().parent / "releases"
    for path in releases.glob("fluxo-player-*.apk"):
        version = path.stem.removeprefix("fluxo-player-").split(".")
        if all(part.isdecimal() for part in version):
            number = tuple(map(int, version))
            if number >= (0, 1, 27):
                files.append((number, path))
    if files:
        return max(files)[1]
    unversioned = releases / "fluxo-player.apk"
    return unversioned if unversioned.is_file() else None


def approved_hash(value):
    expected = value.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Enter the 64-character APK SHA-256 from the approved release handover.")
    return expected


@contextlib.contextmanager
def verified_apk(apk, expected, *, reapprove=None):
    expected = approved_hash(expected)
    with tempfile.TemporaryDirectory(prefix="fluxo-player-setup-") as work:
        snapshot = Path(work) / "fluxo-player.apk"
        digest = hashlib.sha256()
        with apk.open("rb") as source, snapshot.open("xb") as target:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
                target.write(chunk)
        actual = digest.hexdigest()
        if reapprove is not None and not secrets.compare_digest(actual, expected):
            expected = approved_hash(reapprove())
        if not secrets.compare_digest(actual, expected):
            raise ValueError("The APK SHA-256 does not match the approved release. Nothing was installed.")
        yield snapshot, expected


def check_site_import(apk, host, digest, button, project_key):
    try:
        with zipfile.ZipFile(apk) as archive:
            name = "assets/approval-key.txt"
            if (archive.namelist().count(name) != 1 or archive.getinfo(name).file_size != 64
                    or not re.fullmatch("[a-f0-9]{64}", project_key) or project_key == "0" * 64
                    or archive.read(name) != project_key.encode("ascii")):
                raise ValueError("Choose a site APK with the correct project approval key.")
            profiles = [entry for entry in archive.namelist()
                        if entry in ("assets/site-import.txt", "assets/site-bundled.txt")]
            if (len(profiles) != 1 or archive.getinfo(profiles[0]).file_size > 318
                    or archive.read(profiles[0]) != f"{host} {digest}".encode("ascii")):
                raise ValueError("Choose a site APK for this SERVER name and HTTPS certificate. Rebuild older site APKs.")
            if button and profiles[0] != "assets/site-import.txt":
                raise ValueError("CERT requires a site import APK. Nothing was installed.")
    except zipfile.BadZipFile as exc:
        raise ValueError("Invalid PLAYER APK.") from exc


def check_installed_site(adb, host, digest, project_key):
    """Apply the same project and HTTPS checks when resuming managed setup."""
    packages = run(*adb, "shell", "pm", "list", "packages", PACKAGE).decode().splitlines()
    if any(not line.startswith("package:") for line in packages):
        raise ValueError("Android did not confirm the installed packages. Check the device connection.")
    if "package:" + PACKAGE not in packages:
        return
    paths = run(*adb, "shell", "pm", "path", PACKAGE).decode().splitlines()
    if len(paths) != 1 or not paths[0].startswith("package:/"):
        raise ValueError("Cannot verify the installed PLAYER. Check the existing installation first.")
    with tempfile.TemporaryDirectory(prefix="fluxo-installed-") as work:
        installed = Path(work) / "installed.apk"
        run(*adb, "pull", paths[0][len("package:"):], str(installed))
        if hashlib.sha256(installed.read_bytes()).hexdigest() in RELEASE_HASHES.values():
            return
        try:
            check_site_import(installed, host, digest, False, project_key)
        except ValueError as exc:
            raise ValueError("The installed PLAYER does not match this project and SERVER. "
                             "Check the device assignment before continuing. Nothing was installed.") from exc


def find_adb():
    if sys.platform == "win32":
        default = Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk"
        binary = "adb.exe"
    else:
        default = Path.home() / ("Library/Android/sdk" if sys.platform == "darwin" else "Android/Sdk")
        binary = "adb"
    candidate = Path(os.environ.get("ANDROID_HOME", str(default))) / "platform-tools" / binary
    return shutil.which("adb") or (str(candidate) if os.access(candidate, os.X_OK) else None)


def download_adb(directory):
    if sys.platform not in ADB_DOWNLOADS:
        raise ValueError("ADB is missing. On Ubuntu, run setup-player.sh.")
    suffix, expected = ADB_DOWNLOADS[sys.platform]
    archive_name = f"platform-tools_r{ADB_RELEASE}-{suffix}.zip"
    binary_name = "adb.exe" if sys.platform == "win32" else "adb"
    target = directory / f"platform-tools-{ADB_RELEASE}-{suffix}"
    if not (target / binary_name).is_file():
        print(f"Downloading Android Platform Tools {ADB_RELEASE} from Google …", flush=True)
        with tempfile.TemporaryDirectory(dir=directory) as work:
            temp = Path(work)
            archive = temp / archive_name
            url = f"https://dl.google.com/android/repository/{archive_name}"
            digest = hashlib.sha256()
            with urllib.request.urlopen(url, timeout=30) as source, archive.open("wb") as out:
                total = 0
                while chunk := source.read(1024 * 1024):
                    total += len(chunk)
                    if total > 64 * 1024 * 1024:
                        raise ValueError("The Platform Tools download exceeds the expected size.")
                    digest.update(chunk)
                    out.write(chunk)
            if digest.hexdigest() != expected:
                raise ValueError("SHA-256 checksum mismatch for Android Platform Tools.")
            with zipfile.ZipFile(archive) as package:
                package.extractall(temp)
            (temp / "platform-tools" / binary_name).chmod(0o700)
            (temp / "platform-tools").rename(target)
    return str(target / binary_name)


def ensure_host_tools(args):
    for tool in ("ssh", "openssl"):
        if not shutil.which(tool):
            raise ValueError(f"{tool} is missing. Use the launcher for your operating system.")
    if not args.adb:
        args.adb = download_adb(args.ca_directory)
    run(args.adb, "version")
    run("openssl", "version")
    run("ssh", "-V")


def main():
    parser = argparse.ArgumentParser(description="Set up fluxo PLAYER for the office")
    parser.add_argument("--adb", default=find_adb())
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--serial")
    target.add_argument("--adb-address", type=ipaddress.IPv4Address, help="device IPv4 address for ADB over Ethernet")
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--apk-sha256", help="expected SHA-256 from the approved signed release handover")
    pairing = parser.add_mutually_exclusive_group()
    pairing.add_argument("--register-via-ssh", dest="pair_by_code", action="store_false", default=None)
    pairing.add_argument("--pair-by-code", action="store_true", default=None, help="confirm a new PLAYER in SERVER Config or the CMS after provisioning")
    parser.add_argument("--address")
    parser.add_argument("--server", help="fluxo SERVER SSH target")
    parser.add_argument("--ssh-config", type=Path, help="use a dedicated maintenance SSH profile")
    parser.add_argument("--status-url", help="override the automatically selected SERVER Config URL")
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--provision-admin", action="store_true", help="add missing web admin access on a managed PLAYER")
    operation.add_argument("--standalone", action="store_true", help="install the universal APK without a SERVER")
    operation.add_argument("--verify-only", action="store_true", help="check the status link without changing the PLAYER")
    operation.add_argument("--handover-check", action="store_true", help="check the configured PLAYER over LAN without SSH")
    operation.add_argument("--check-host", action="store_true", help="check this computer without a connected PLAYER")
    parser.add_argument("--r1-cert-button", action="store_true", help="enable CERT for a verified PLAYER only")
    parser.add_argument("--site-ca", type=Path, help="verified public site CA for the LAN handover check")
    parser.add_argument("--ca-directory", type=Path, default=office_directory())
    args = parser.parse_args()
    os.umask(0o077)
    office = args.ca_directory = args.ca_directory.expanduser()
    print("fluxo PLAYER · Setup", flush=True)
    if args.provision_admin:
        return provision_admin(args)
    if args.standalone:
        return standalone(args)
    if args.handover_check:
        if not args.status_url or args.site_ca is None:
            parser.error("--handover-check requires --status-url and the verified --site-ca.")
        address = str(ipaddress.IPv4Address(args.address)) if args.address else None
        validate_status_url(args.status_url)
        status_url = args.status_url
        tls = ssl.create_default_context(cafile=args.site_ca.expanduser())
        verify_handover(status_url, tls, address)
        return
    if args.check_host:
        prepare_office(office)
        ensure_host_tools(args)
        print("ADB, OpenSSL and the OpenSSH client are available.")
        return
    preferences = office / "setup.json"
    saved = json.loads(preferences.read_text()) if preferences.is_file() else {}
    server = args.server or saved.get("server") or choose("Office SERVER (SSH alias or user@host)")
    if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.@-]{0,160}", server) is None:
        raise ValueError("Invalid SSH target.")
    same_site = server == saved.get("server")
    ssh = ["ssh", "-o", "ConnectTimeout=8", "-o", "StrictHostKeyChecking=yes"]
    config = args.ssh_config or (saved.get("ssh_config") if same_site else None)
    if not config and re.fullmatch(r"fluxo-[0-9]{4}", server):
        installed_profile = Path.home() / ".ssh" / "fluxo-maintenance" / f"{server}.conf"
        if installed_profile.is_file():
            config = installed_profile
    if config:
        config = str(Path(config).expanduser().resolve(strict=True))
        ssh += ["-F", config]
    read_ssh = [*ssh, "-o", "BatchMode=yes", server]
    site_name, tls = site_identity(read_ssh)
    status_url = select_status_url(site_name, tls, args.status_url, saved.get("status_url") if same_site else None)
    roots = tls.get_ca_certs(binary_form=True)
    if len(roots) != 1:
        raise ValueError("Expected exactly one verified SERVER CA.")
    ca_hash = hashlib.sha256(roots[0]).hexdigest()
    office_certificate = office / "office-ca.crt"
    report = json.loads(read_remote(read_ssh, "cat /run/fluxo-status/status.json"))
    if args.verify_only:
        address = str(ipaddress.IPv4Address(args.address)) if args.address else None
        verify_settings(status_url, tls, address, report)
        return
    try:
        project_key = read_remote(read_ssh, "cat /etc/fluxo-approval.pub").strip()
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Check SERVER access and install the CMS public key with trust-project before setup.") from exc
    if not re.fullmatch("[a-f0-9]{64}", project_key) or project_key == "0" * 64:
        raise ValueError("Check the CMS public key on the SERVER before setup.")
    if args.pair_by_code is None:
        args.pair_by_code = report.get("lan_mode") == "isoliert"
    if args.pair_by_code and report.get("lan_mode") != "isoliert":
        raise ValueError("Code pairing requires an isolated PLAYER LAN.")
    _, settings_origin = settings_report(status_url, tls, report)
    try:
        request_site(settings_origin + "/.well-known/fluxo-player-settings-health", tls)
    except (OSError, http.client.HTTPException) as error:
        raise ValueError(f"{settings_origin} is unreachable. Connect to the PLAYER LAN "
                         "or check that the WireGuard hub relays the PLAYER settings port.") from error
    prepare_office(office)
    ensure_host_tools(args)
    selected_serial = args.serial
    if args.adb_address is not None:
        selected_serial = f"{args.adb_address}:5555"
        run(args.adb, "connect", selected_serial)
    devices = authorized_devices(args.adb)
    if args.adb_address is not None and selected_serial not in devices:
        print("On the box, accept Allow USB debugging? for this computer. "
              "Android uses the same prompt for ADB over Ethernet.", flush=True)
        if sys.stdin.isatty():
            input("After accepting, press Enter to check access. ")
            devices = authorized_devices(args.adb)
    elif not devices:
        print(
            "ADB access is not authorized.\n"
            "1. Connect the Android device to the PLAYER LAN. Unlock its display.\n"
            "2. Enable USB debugging in Developer options. If hidden, tap Build number seven times in About.\n"
            "3. Use a USB data cable and the device or OTG port. If available, set USB Mode to Device.\n"
            "4. Accept Allow USB debugging? on the device for this computer. "
            "If the prompt is missing, check the USB port, mode and cable.",
        )
        if sys.stdin.isatty():
            input("After accepting, press Enter to look for the box again. ")
            devices = authorized_devices(args.adb)
    if not devices:
        raise ValueError("ADB does not list an authorized box yet.")
    serial = selected_serial or (devices[0] if len(devices) == 1 else choose("Select a box (" + ", ".join(devices) + ")"))
    if serial not in devices:
        raise ValueError("The selected box is not connected as an authorized ADB device.")
    addresses = known_addresses(args.adb, serial)
    if not addresses:
        raise ValueError("The box needs a reachable IPv4 address on the PLAYER LAN.")
    address = str(ipaddress.IPv4Address(args.address or (addresses[0] if len(addresses) == 1 else
                                                        choose("Address on the PLAYER LAN (" + ", ".join(addresses) + ")"))))
    if address not in addresses:
        raise ValueError("The selected box does not have this IP address.")
    saved_apk = Path(saved["apk"]) if saved.get("apk") else None
    apk = args.apk or latest_apk()
    if not args.apk and apk:
        site_apk = apk.with_name(f"{apk.stem}-{site_name.removesuffix('.local')}.apk")
        if site_apk.is_file():
            apk = site_apk
        elif apk.name == UNIVERSAL:
            apk = None
    if not apk:
        apk = (saved_apk if same_site and saved_apk and saved_apk.is_file() and saved_apk.name != UNIVERSAL
               else Path(choose("Path to the signed site APK for " + site_name)))
    if not apk.is_file():
        raise ValueError("No APK found at that path.")
    apk_path = str(apk.resolve())
    saved_hash = saved.get("apk_sha256") if saved.get("apk") == apk_path else None
    pinned = RELEASE_HASHES.get(apk.name)
    if pinned and args.apk_sha256 and args.apk_sha256.lower() != pinned:
        raise ValueError("The supplied digest differs from the approved release.")
    expected_sha256 = pinned or args.apk_sha256 or saved_hash or choose("Approved APK SHA-256")
    reapprove = None
    if not pinned and saved_hash and not args.apk_sha256 and sys.stdin.isatty():
        def reapprove():
            print("The APK at this path has changed. Check the new release handover.")
            return choose("Approved SHA-256 for the new APK")
    adb = (args.adb, "-s", serial)
    with verified_apk(apk, expected_sha256, reapprove=reapprove) as (snapshot, expected_sha256):
        site_host = urlsplit(status_url).hostname
        check_site_import(snapshot, site_host, ca_hash, args.r1_cert_button, project_key)
        check_installed_site(adb, site_host, ca_hash, project_key)
        save_preferences(preferences, {"server": server, "ssh_config": config, "status_url": status_url,
                                       "apk": apk_path, "apk_sha256": expected_sha256})
        print(f"Verified and installing {apk.name} on {serial}.", flush=True)
        run(*adb, "install", "-r", str(snapshot))
    owners = run(*adb, "shell", "dpm", "list-owners").decode()
    if not any(PACKAGE + "/" in line and "DeviceOwner" in line for line in owners.splitlines()):
        run(*adb, "shell", "dpm", "set-device-owner", PACKAGE + "/.FluxoDeviceAdmin")
    try:
        run(*adb, "shell", "pm", "grant", PACKAGE, "android.permission.WRITE_SECURE_SETTINGS")
    except subprocess.CalledProcessError:
        print("Android did not grant permission to set the device name or rotation. You can still use the PLAYER and set its PIN.")

    new_ca = not office_certificate.is_file()
    ca_key, ca_cert = office_ca(office)
    if new_ca:
        print(f"For direct access on a customer-managed LAN, trust the verified office CA once: {ca_cert}", flush=True)
    payload, fingerprint, code = profile(address, ca_key, ca_cert, status_url, site_name, ca_hash, args.r1_cert_button, roots[0])
    install_profile(args.adb, serial, payload)
    run(*adb, "shell", "am", "start", "-W", "-f", "0x10008000", "-n", PACKAGE + "/.PlayerActivity")
    print("On a new box, accept Add to Home screen if Android asks.", flush=True)
    print("On the display, choose Got it if Android shows a full-screen notice.", flush=True)
    print(f"Setup code for a device without a PIN: {code}", flush=True)
    print(f"Factory assignment · PLAYER SHA-256 {fingerprint} · SERVER CA {ca_hash}")
    if report.get("factory_assigned") is True:
        print("In the workshop set the new PLAYER ID, PIN and separate web admin password, leave the manual start URL empty and sign the ID and fingerprint using assign-screen.py.")
        return
    if args.pair_by_code:
        print("Open PLAYER Config on the device, set its ID, PIN and separate web admin password, and leave the manual Start URL empty.")
        print("Verify the site certificate. In SERVER Config or CMS → Devices, select Connect next to the correct ID and enter the eight digits shown on the PLAYER.")
        print("Check registration with --verify-only before handover.")
        open_status(status_url)
        return
    register = shlex.join(("sudo", "fluxo-server", "register-player", address, fingerprint))
    subprocess.run([*ssh, "-t", server, register + " && sudo systemctl start fluxo-status.service"], check=True)
    report = wait_for_player_report(read_ssh, address)
    verify_settings(status_url, tls, address, report)
    print("In SERVER Config, choose Open PLAYER Config.", flush=True)
    print("Before delivery, complete the offline cold-start acceptance in the PLAYER README.", flush=True)
    open_status(status_url)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        # Provisioning failures can refer to an ADB request containing secrets.
        detail = str(error) if not isinstance(error, subprocess.CalledProcessError) else "An ADB, OpenSSL or SSH command failed."
        raise SystemExit(f"fluxo PLAYER: {detail}")
