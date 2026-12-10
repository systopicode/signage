#!/usr/bin/env python3
"""Guided provisioning of a dedicated Android player over authorized ADB."""
import argparse
import base64
import csv
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import webbrowser
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

PACKAGE = "systems.fluxo.player"
PORT = 8765
ADB_RELEASE = "37.0.3"
ADB_DOWNLOADS = {
    "darwin": ("darwin", "df21339b9371fef9b19264404338dc686f59a88a1dce634b963da344909001d6"),
    "win32": ("win", "89d108360a3bf2924d3bea837239edaccc22fd6ff5befd3787c4348a9fe4f09d"),
}


def run(*command, input_data=None):
    return subprocess.run(command, input=input_data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout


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
            raise ValueError("Das Windows-Benutzerkonto konnte nicht bestimmt werden.")
        run("icacls.exe", str(directory), "/grant:r", f"*{sid}:(OI)(CI)F", "/inheritance:r")
    elif directory.stat().st_mode & 0o077:
        raise ValueError(f"Das Büroverzeichnis muss privat sein. Rechte prüfen: {directory}")


def office_ca(directory):
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    key, cert = directory / "office-ca.key", directory / "office-ca.crt"
    if key.exists() != cert.exists():
        raise ValueError("Das Schlüssel- und Zertifikatspaar der Büro-CA ist unvollständig.")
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
        raise ValueError("Der private CA-Schlüssel darf nur für das eigene Konto lesbar sein.")
    return key, cert


def profile(address, ca_key, ca_cert):
    password, code = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    with tempfile.TemporaryDirectory(prefix=".player-", dir=ca_key.parent) as work:
        folder = Path(work)
        ext = folder / "leaf.ext"
        ext.write_text(f"subjectAltName=IP:{address}\nextendedKeyUsage=serverAuth\n"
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
                              "password": password, "code": code}).encode()
    return base64.b64encode(payload).decode(), fingerprint, code


def known_addresses(adb, serial):
    text = run(adb, "-s", serial, "shell", "ip", "-o", "-4", "addr", "show", "scope", "global").decode()
    return re.findall(r"\binet ([0-9.]+)/", text)


def authorized_devices(adb):
    devices = run(adb, "devices").decode().splitlines()[1:]
    return [line.split()[0] for line in devices if line.endswith("\tdevice")]


def install_profile(adb, serial, encoded):
    command = shlex.join(("content", "call", "--uri", f"content://{PACKAGE}.office", "--method", "install", "--arg", encoded))
    result = run(adb, "-s", serial, "shell", "sh", input_data=(command + "\n").encode())
    if b"installed=true" not in result:
        raise ValueError("Die App konnte das Büroprofil nicht übernehmen. Paket und Device Owner prüfen.")


def choose(label, current=None):
    value = input(f"{label} [{current}]: " if current else f"{label}: ").strip()
    return value or current or ""


def latest_apk():
    files = []
    for path in (Path(__file__).resolve().parent / "releases").glob("fluxo-player-*.apk"):
        version = path.stem.removeprefix("fluxo-player-").split(".")
        if all(part.isdecimal() for part in version):
            number = tuple(map(int, version))
            if number >= (0, 1, 27):
                files.append((number, path))
    return max(files)[1] if files else None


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
        raise ValueError("ADB fehlt. Auf Ubuntu den Starter setup-player.sh verwenden.")
    suffix, expected = ADB_DOWNLOADS[sys.platform]
    archive_name = f"platform-tools_r{ADB_RELEASE}-{suffix}.zip"
    binary_name = "adb.exe" if sys.platform == "win32" else "adb"
    target = directory / f"platform-tools-{ADB_RELEASE}-{suffix}"
    if not (target / binary_name).is_file():
        print(f"Lade Android Platform Tools {ADB_RELEASE} von Google …", flush=True)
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
                        raise ValueError("Der Platform-Tools-Download ist zu groß.")
                    digest.update(chunk)
                    out.write(chunk)
            if digest.hexdigest() != expected:
                raise ValueError("Die SHA-256-Prüfsumme der Android Platform Tools stimmt nicht.")
            with zipfile.ZipFile(archive) as package:
                package.extractall(temp)
            (temp / "platform-tools" / binary_name).chmod(0o700)
            (temp / "platform-tools").rename(target)
    return str(target / binary_name)


def ensure_host_tools(args):
    for tool in ("ssh", "openssl"):
        if not shutil.which(tool):
            raise ValueError(f"{tool} fehlt. Bitte den Starter für dein Betriebssystem verwenden.")
    if not args.adb:
        args.adb = download_adb(args.ca_directory)
    run(args.adb, "version")
    run("openssl", "version")
    run("ssh", "-V")


def main():
    parser = argparse.ArgumentParser(description="fluxo PLAYER im Büro einrichten")
    parser.add_argument("--adb", default=find_adb())
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--serial")
    target.add_argument("--adb-address", type=ipaddress.IPv4Address, help="IPv4-Adresse der Box für ADB über Ethernet")
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--address")
    parser.add_argument("--server", help="SSH-Ziel des fluxo SERVER")
    parser.add_argument("--status-url", help="HTTPS-Adresse der Statusseite des fluxo SERVER")
    parser.add_argument("--ca-directory", type=Path, default=office_directory())
    parser.add_argument("--check-host", action="store_true", help="Einrichtungsrechner ohne Player prüfen")
    args = parser.parse_args()
    os.umask(0o077)
    office = args.ca_directory = args.ca_directory.expanduser()
    print("fluxo PLAYER · Einrichtung", flush=True)
    prepare_office(office)
    ensure_host_tools(args)
    if args.check_host:
        print("ADB, OpenSSL und OpenSSH-Client sind verfügbar.")
        return
    preferences = office / "setup.json"
    saved = json.loads(preferences.read_text()) if preferences.is_file() else {}
    selected_serial = args.serial
    if args.adb_address is not None:
        selected_serial = f"{args.adb_address}:5555"
        run(args.adb, "connect", selected_serial)
    devices = authorized_devices(args.adb)
    if args.adb_address is not None and selected_serial not in devices:
        print("Auf der Box Allow USB debugging? für diesen Rechner bestätigen. "
              "Android verwendet diese Meldung auch bei ADB über Ethernet.", flush=True)
        if sys.stdin.isatty():
            input("Nach der Bestätigung Eingabetaste drücken, um die Freigabe zu prüfen. ")
            devices = authorized_devices(args.adb)
    elif not devices:
        print(
            "Die Box ist noch nicht für ADB freigegeben. Ersteinrichtung am Orbsmart S89L:\n"
            "1. Netzteil an USB-C, Monitor an HDMI und Ethernet ins Player-LAN stecken. "
            "Eine USB-Maus kommt an die USB-Host-Buchse. Die Orbsmart-Fernbedienung geht ebenfalls.\n"
            "2. Settings → Device Preferences → Inputs & Devices → USB öffnen. "
            "USB Mode auf Device stellen.\n"
            "3. Settings → Device Preferences → Additional settings öffnet eine zweite Einstellungs-App.\n"
            "   Fehlt unter System der Eintrag Developer options, zurück zur Hauptliste dieser App gehen.\n"
            "   Unter About device oder About tablet den Eintrag Build number siebenmal anklicken.\n"
            "   Unter System → Developer options USB debugging einschalten.\n"
            "4. Die USB-OTG-Buchse mit einem Datenkabel direkt am Rechner anschließen. "
            "Allow USB debugging? auf der Box bestätigen. Falls kein Dialog erscheint, "
            "USB Mode prüfen, das Datenkabel neu einstecken und bei Bedarf ein anderes verwenden.",
            flush=True,
        )
        if sys.stdin.isatty():
            input("Nach der Bestätigung Eingabetaste drücken, um die Box erneut zu suchen. ")
            devices = authorized_devices(args.adb)
    if not devices:
        raise ValueError("Die Box ist noch nicht als autorisiertes ADB-Gerät sichtbar.")
    serial = selected_serial or (devices[0] if len(devices) == 1 else choose("Box auswählen (" + ", ".join(devices) + ")"))
    if serial not in devices:
        raise ValueError("Die gewählte Box ist nicht als autorisiertes ADB-Gerät verbunden.")
    addresses = known_addresses(args.adb, serial)
    if not addresses:
        raise ValueError("Die Box braucht zuerst eine erreichbare IPv4-Adresse im Player-LAN.")
    address = str(ipaddress.IPv4Address(args.address or (addresses[0] if len(addresses) == 1 else
                                                        choose("Adresse im Player-LAN (" + ", ".join(addresses) + ")"))))
    if address not in addresses:
        raise ValueError("Diese IP ist aktuell nicht auf der gewählten Box eingerichtet.")
    apk = args.apk or latest_apk() or Path(choose("Pfad zur signierten fluxo-PLAYER-APK"))
    if not apk.is_file():
        raise ValueError("Die APK wurde unter diesem Pfad nicht gefunden.")
    server = args.server or saved.get("server") or choose("Büroserver (SSH-Alias oder Benutzer@Host)")
    if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.@-]{0,160}", server) is None:
        raise ValueError("Ungültiges SSH-Ziel.")
    saved_url = saved.get("status_url") if server == saved.get("server") else None
    status_url = args.status_url or saved_url or choose("HTTPS-Adresse der Statusseite des Büroservers")
    parsed = urlsplit(status_url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.path != "/status.html" or parsed.username:
        raise ValueError("Bitte die vollständige HTTPS-Adresse bis /status.html angeben.")

    adb = (args.adb, "-s", serial)
    print(f"Installiere {apk.name} auf {serial}.", flush=True)
    run(*adb, "install", "-r", str(apk.absolute()))
    owners = run(*adb, "shell", "dpm", "list-owners").decode()
    if not any(PACKAGE + "/" in line and "DeviceOwner" in line for line in owners.splitlines()):
        run(*adb, "shell", "dpm", "set-device-owner", PACKAGE + "/.FluxoDeviceAdmin")
    try:
        run(*adb, "shell", "pm", "grant", PACKAGE, "android.permission.WRITE_SECURE_SETTINGS")
    except subprocess.CalledProcessError:
        print("Android hat die Freigabe für Gerätename und Systemrotation abgelehnt. Player und PIN-Einrichtung sind verfügbar.")

    new_ca = not (office / "office-ca.crt").is_file()
    ca_key, ca_cert = office_ca(office)
    payload, fingerprint, code = profile(address, ca_key, ca_cert)
    install_profile(args.adb, serial, payload)
    run(*adb, "shell", "am", "force-stop", PACKAGE)
    run(*adb, "shell", "am", "start", "-n", PACKAGE + "/.PlayerActivity")
    print("Bei einer neuen Box am Bildschirm „Zum Startbildschirm hinzufügen“ bestätigen, falls Android danach fragt.", flush=True)
    if new_ca:
        print(f"Einmalig auf diesem Rechner der öffentlichen Büro-CA vertrauen: {ca_cert}", flush=True)
    print(f"Zugangscode für Geräte ohne eingerichtete PIN: {code}", flush=True)
    subprocess.run(["ssh", "-t", server, "sudo", "fluxo-server", "register-player", address, fingerprint], check=True)
    preferences.write_text(json.dumps({"server": server, "status_url": status_url}) + "\n")
    print("Auf der fluxo SERVER Statusseite auf „Neuer Player“ → „Konfigurieren“ klicken.")
    print(f"Direkter Zugang: https://{address}:{PORT}/", flush=True)
    webbrowser.open(status_url)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        # Provisioning failures can refer to an ADB request containing secrets.
        detail = str(error) if not isinstance(error, subprocess.CalledProcessError) else "ADB-, OpenSSL- oder SSH-Schritt fehlgeschlagen."
        raise SystemExit(f"fluxo PLAYER: {detail}")
