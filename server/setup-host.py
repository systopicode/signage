#!/usr/bin/env python3
"""Firmware auf dem Einrichtungsrechner vorbereiten und den Fluxo-Assistenten starten."""
import argparse
import hashlib
import ipaddress
import platform
import re
import shutil
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
FIRMWARE_NAME = "rk3566-usb-debian-trixie-core-6.1-arm64-20260806.zip"
FIRMWARE_DIR = "rk3566-usb-debian-trixie-core-6.1-arm64-20280806"
FILE_ID = "1VfDdDBXfs18_QL_0vZgBXlX6y5ms9MZX"
DOWNLOAD = f"https://drive.usercontent.google.com/download?id={FILE_ID}&export=download&confirm=t"
FILE_PAGE = f"https://drive.google.com/file/d/{FILE_ID}/view"
FIRMWARE_SHA256 = "fdc9f108d029bb9d4436465459c8491b75b763711279f5023c68983a621a4fa8"
FIRMWARE_SIZE = 645946520
ROCKCHIP_SOURCE = "https://github.com/rockchip-linux/rkdeveloptool.git"
ROCKCHIP_COMMIT = "304f073752fd25c854e1bcf05d8e7f925b1f4e14"
LIBUSB_VERSION = "1.0.30"
LIBUSB_SHA256 = "fea36f34f9156400209595e300840767ab1a385ede1dc7ee893015aea9c6dbaf"
FLASH_IMAGES = ("uboot", "misc", "dtbo", "resource", "kernel", "boot", "rootfs", "userdata")
MAC_LEASES = Path("/var/db/dhcpd_leases")
INSTALL_DECLINED = 3  # Rückgabewert des Geräteassistenten bei „nein“ vor dem Start


def verify_firmware(path):
    digest = hashlib.sha256()
    if path.stat().st_size != FIRMWARE_SIZE:
        raise ValueError(f"Unerwartete Größe für das Debian-Archiv {path.name}.")
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != FIRMWARE_SHA256:
        raise ValueError(f"Die SHA-256-Prüfsumme von {path.name} stimmt nicht.")


def download_firmware(cache):
    target = cache / FIRMWARE_NAME
    if target.is_file():
        return target
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".download-", dir=cache) as work:
        partial = Path(work) / FIRMWARE_NAME
        print("Lade Debian 13 Core von FriendlyELEC …", flush=True)
        try:
            with urllib.request.urlopen(DOWNLOAD, timeout=60) as response, partial.open("xb") as out:
                received = 0
                while chunk := response.read(1024 * 1024):
                    received += len(chunk)
                    if received > FIRMWARE_SIZE:
                        raise ValueError("Der Download ist größer als das freigegebene Image.")
                    out.write(chunk)
            verify_firmware(partial)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Download fehlgeschlagen: {exc}\n"
                             f"Alternativ: {FILE_PAGE}\nDanach den Dateipfad mit --archive angeben.") from exc
        partial.replace(target)
    return target


def extract_firmware(archive, directory):
    verify_firmware(archive)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(directory)
    firmware = directory / FIRMWARE_DIR
    expected = ("parameter.txt", "MiniLoaderAll.bin", "RKDevTool.exe",
                *(name + ".img" for name in FLASH_IMAGES))
    if not all((firmware / filename).is_file() for filename in expected):
        raise ValueError("Im Debian-Paket fehlen erwartete Dateien.")
    return firmware


def prepare(args):
    if args.open and platform.system() != "Windows":
        raise ValueError("RKDevTool.exe ist für Windows. Verwende unter macOS oder Ubuntu die USB-Anleitung.")
    archive = args.archive or download_firmware(args.cache)
    args.cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".firmware-", dir=args.cache) as work:
        firmware = extract_firmware(archive, Path(work))
        destination = args.cache / f"{FIRMWARE_DIR}-{uuid.uuid4().hex[:8]}"
        firmware.rename(destination)
    print(f"Debian 13 Core geprüft und entpackt: {destination}", flush=True)
    if args.open:
        print("Verwende im Herstellerwerkzeug ausschließlich das vorgesehene NanoPi-Gerät. "
              "Die Ausführung des Schreibvorgangs überschreibt seinen internen Speicher.", flush=True)
        open_rkdevtool(destination, wait=True)
    else:
        print("Der Vorbereitungsschritt schreibt keine Daten auf den NanoPi.")


def open_rkdevtool(firmware, *, wait):
    process = subprocess.Popen([str((firmware / "RKDevTool.exe").resolve())], cwd=firmware)
    if wait and process.wait():
        raise ValueError("RKDevTool wurde mit einem Fehler beendet.")
    return process


def flash_plan(firmware):
    parameters = (firmware / "parameter.txt").read_text(encoding="ascii")
    if "MACHINE_MODEL: RK3566" not in parameters or "TYPE: GPT" not in parameters:
        raise ValueError("Das Image enthält keine RK3566-GPT-Aufteilung.")
    partitions = {name: (int(start, 16), int(size, 16) if size != "-" else None)
                  for size, start, name in re.findall(
                      r"(0x[0-9a-f]+|-)@(0x[0-9a-f]+)\(([a-z]+)(?::grow)?\)", parameters)}
    plan = []
    for name in FLASH_IMAGES:
        image = firmware / (name + ".img")
        start, capacity = partitions.get(name, (0, 0))
        size = image.stat().st_size
        with image.open("rb") as source:
            header = source.read(28)
        if header[:4] == b"\x3a\xff\x26\xed":
            sparse = struct.unpack("<I4H4I", header)
            size = sparse[5] * sparse[6]
        if start < 0x4000 or not size or (capacity is not None and size > capacity * 512):
            raise ValueError(f"{name} passt nicht zur Partitionsaufteilung.")
        plan.append((start, image))
    return plan


def build_command(command, directory):
    result = subprocess.run(command, cwd=directory, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace")
    if result.returncode:
        details = "\n".join(result.stdout.splitlines()[-24:])
        raise ValueError(f"Das USB-Werkzeug konnte nicht gebaut werden ({command[0]}).\n{details}")


def build_rockchip_macos(source):
    compiler = subprocess.run(["/usr/bin/xcrun", "--find", "clang++"], capture_output=True, text=True)
    if compiler.returncode or not compiler.stdout.strip():
        raise ValueError("Die Apple Command Line Tools fehlen. Einmalig mit xcode-select --install einrichten.")
    libusb_dir = f"libusb-{LIBUSB_VERSION}"
    archive = source.parent / f"{libusb_dir}.tar.bz2"
    url = f"https://github.com/libusb/libusb/releases/download/v{LIBUSB_VERSION}/{archive.name}"
    with urllib.request.urlopen(url, timeout=60) as response, archive.open("xb") as out:
        shutil.copyfileobj(response, out)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != LIBUSB_SHA256:
        raise ValueError("Die Prüfsumme des libusb-Quellarchivs stimmt nicht.")
    subprocess.run(["/usr/bin/tar", "-xf", str(archive)], cwd=source.parent, check=True)
    libusb = source.parent / libusb_dir
    build_command(["./configure", "--disable-shared", "--enable-static",
                   "CC=/usr/bin/clang", "CXX=/usr/bin/clang++"], libusb)
    build_command(["/usr/bin/make", "-j4", "-C", "libusb"], libusb)

    # The pinned Rockchip source uses two fixed sector sizes as C++ array bounds.
    main_source = source / "main.cpp"
    original = main_source.read_bytes()
    declaration = b"int nSectorSize = 512;\n\tBYTE pBuf[nSectorSize * DEFAULT_RW_LBA];"
    if original.count(declaration) != 2:
        raise ValueError("Der rkdeveloptool-Quelltext enthält unerwartete Sektorpuffer.")
    main_source.write_bytes(original.replace(declaration, b"const " + declaration))
    (source / "config.h").write_text('#define PACKAGE_VERSION "1.32"\n', encoding="ascii")
    sources = ("main.cpp", "crc.cpp", "RKBoot.cpp", "RKComm.cpp", "RKDevice.cpp",
               "RKImage.cpp", "RKLog.cpp", "RKScan.cpp")
    build_command([compiler.stdout.strip(), "-O2", "-fno-strict-aliasing", "-D_FILE_OFFSET_BITS=64",
                   "-I.", "-I", str(libusb / "libusb"), *sources,
                   str(libusb / "libusb/.libs/libusb-1.0.a"),
                   "-framework", "IOKit", "-framework", "CoreFoundation", "-framework", "Security",
                   "-o", "rkdeveloptool"], source)


def build_rockchip_linux(source):
    has_build_tools = all(shutil.which(name) for name in ("autoreconf", "automake", "pkg-config", "make"))
    has_usb_headers = has_build_tools and subprocess.run(
        ["pkg-config", "--exists", "libusb-1.0"], check=False).returncode == 0
    if not has_usb_headers:
        print("Installiere die Build-Abhängigkeiten für rkdeveloptool …", flush=True)
        subprocess.run(["sudo", "apt-get", "install", "-y", "build-essential", "autoconf",
                        "automake", "pkg-config", "libusb-1.0-0-dev", "libudev-dev"], check=True)
    for command in (["autoreconf", "-i"], ["./configure"], ["make", "-j4"]):
        build_command(command, source)


def rockchip_tool(cache):
    mac = platform.system() == "Darwin"
    suffix = f"-{platform.machine()}-libusb{LIBUSB_VERSION}" if mac else ""
    target = cache / f"rkdeveloptool-{ROCKCHIP_COMMIT[:12]}{suffix}"
    if target.is_file():
        return str(target.resolve())
    if mac and subprocess.run(["/usr/bin/xcrun", "--find", "clang++"], capture_output=True).returncode:
        raise ValueError("Die Apple Command Line Tools fehlen. Einmalig mit xcode-select --install einrichten.")
    if not mac and not shutil.which("git"):
        subprocess.run(["sudo", "apt-get", "install", "-y", "git"], check=True)
    print("Das USB-Werkzeug wird einmalig vorbereitet. Das kann kurz dauern.", flush=True)
    with tempfile.TemporaryDirectory(prefix=".rockchip-", dir=cache) as work:
        source = Path(work) / "src"
        git = "/usr/bin/git" if mac else "git"
        build_command([git, "clone", "--quiet", ROCKCHIP_SOURCE, str(source)], Path(work))
        build_command([git, "checkout", "--quiet", "--detach", ROCKCHIP_COMMIT], source)
        build = build_rockchip_macos if mac else build_rockchip_linux
        build(source)
        (source / "rkdeveloptool").replace(target)
    return str(target.resolve())


def usb_command(tool, *arguments, success=None):
    result = subprocess.run(["sudo", tool, *map(str, arguments)], capture_output=True, text=True,
                            timeout=1800 if arguments[0] == "wl" else 60)
    output = result.stdout + result.stderr
    if result.returncode or (success and success.casefold() not in output.casefold()):
        raise ValueError(f"Rockchip-Befehl {arguments[0]} fehlgeschlagen: {output.strip()}")
    return output


def usb_device(tool, *, mask=False):
    output = usb_command(tool, "ld")
    lines = [line for line in output.splitlines() if "DevNo=" in line]
    return (len(lines) == 1 and
            re.search(r"Vid=0x2207,\s*Pid=0x350a\b", lines[0], re.IGNORECASE) is not None
            and (not mask or "maskrom" in lines[0].lower()))


def wait_usb(tool, *, mask=False):
    print("Warte auf den NanoPi am USB-Kabel …", flush=True)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if usb_device(tool, mask=mask):
            return
        time.sleep(2)
    raise ValueError("Der NanoPi im erwarteten USB-Modus wurde nicht eindeutig erkannt.")


def flash_native(firmware, tool):
    plan = flash_plan(firmware)
    subprocess.run(["sudo", "-p", "Anmeldepasswort dieses Rechners für den USB-Zugriff: ", "-v"], check=True)
    wait_usb(tool, mask=True)
    print("NanoPi erkannt. Die Neuinstallation löscht die bisherigen Daten im Gerät. "
          "Es darf nur dieser NanoPi angeschlossen sein und keine microSD-Karte im Gerät stecken.", flush=True)
    ack = input("Soll dieser NanoPi neu installiert werden? [ja/Nein] ").strip().lower()
    if ack != "ja":
        raise ValueError("Flashen abgebrochen.")
    print("Die Neuinstallation läuft. Lass das USB-Kabel angeschlossen.", flush=True)
    usb_command(tool, "db", firmware / "MiniLoaderAll.bin", success="Downloading bootloader succeeded")
    wait_usb(tool)
    usb_command(tool, "cs", "1", success="Change Storage OK")
    usb_command(tool, "gpt", firmware / "parameter.txt", success="Writing gpt succeeded")
    usb_command(tool, "ul", firmware / "MiniLoaderAll.bin", success="Upgrading loader succeeded")
    for number, (start, image) in enumerate(plan, start=1):
        print(f"Debian wird geschrieben ({number}/{len(plan)}) …", flush=True)
        if not usb_device(tool):
            raise ValueError(f"USB-Gerät vor {image.name} nicht eindeutig erkannt.")
        usb_command(tool, "wl", hex(start), image)
    usb_command(tool, "rd", success="Reset Device OK")


def show_network_steps(system):
    print(
        "\nSchritt 3 von 4 · Netzwerkkabel anschließen\n"
        "Dieses Terminal offen lassen.\n"
        "1. USB-Datenkabel vom NanoPi abziehen und sein normales Netzteil anschließen.\n"
        "2. WAN am NanoPi per Netzwerkkabel direkt mit dem Einrichtungsrechner verbinden. "
        "Am Rechner dafür die Ethernet-Buchse oder einen Ethernet-Adapter nutzen. "
        "Die LAN-Buchse am NanoPi bleibt frei.\n"
        "3. Die Internetverbindung des Einrichtungsrechners auf diesen Ethernet-Anschluss freigeben. "
        "So erhält der NanoPi eine IP-Adresse und Internet für die Installation.",
        flush=True,
    )
    if system == "Darwin":
        print(
            "\nAm Mac: Systemeinstellungen → Allgemein → Freigabe → Internetfreigabe. "
            "Die aktive Internetverbindung, etwa WLAN, nur für diesen Ethernet-Adapter freigeben. "
            "Die Freigabe nach der Einrichtung wieder ausschalten.",
            flush=True,
        )
    print(
        "\nDie IP-Adresse ist die Zahlenadresse des NanoPi. Wenn beide Geräte über "
        "einen Router verbunden sind, steht sie in dessen Geräteliste. "
        "Am NanoPi selbst zeigt sie der Befehl ip -br -4 addr.",
        flush=True,
    )


def mac_address_suggestion():
    try:
        leases = MAC_LEASES.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    candidates = set()
    for record in re.findall(r"\{([^{}]*)\}", leases):
        fields = dict(re.findall(r"^\s*([a-z_]+)=(\S+)", record, re.MULTILINE))
        name = fields.get("name", "").lower()
        if not name.startswith(("nanopi", "friendlyelec")):
            continue
        try:
            address = ipaddress.IPv4Address(fields["ip_address"])
            expires = int(fields["lease"], 0)
        except (KeyError, ValueError):
            continue
        if address.is_private and not address.is_link_local and expires > time.time():
            candidates.add(str(address))
    return next(iter(candidates)) if len(candidates) == 1 else None


def wait_for_mac_address(timeout=90):
    print("Suche den NanoPi automatisch. Du kannst jetzt das Netzwerkkabel anschließen.", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        address = mac_address_suggestion()
        if address:
            try:
                with socket.create_connection((address, 22), timeout=1):
                    return address
            except OSError:
                pass
        time.sleep(2)
    print("Der Mac hat den NanoPi noch nicht eindeutig gefunden. "
          "Prüfe das Kabel und die Internetfreigabe. Du kannst erneut suchen.")
    return None


def ask_address(system):
    mac = system == "Darwin"
    suggestion = wait_for_mac_address() if mac else None
    while True:
        if suggestion:
            prompt = (f"NanoPi erreichbar unter {suggestion}. "
                      "Enter zum Verwenden oder andere IP-Adresse eingeben: ")
        elif mac:
            prompt = "Drück Enter, um noch einmal zu suchen, oder tippe die IP-Adresse ein: "
        else:
            prompt = "IP-Adresse des NanoPi: "
        entry = input(prompt).strip() or suggestion
        if not entry and mac:
            suggestion = wait_for_mac_address()
            continue
        try:
            return str(ipaddress.IPv4Address(entry))
        except ValueError:
            print("Bitte die vier Zahlen mit Punkten eingeben, zum Beispiel 192.168.1.42.")


def setup(args):
    system = platform.system()
    if system not in {"Darwin", "Linux", "Windows"}:
        raise ValueError("Dieser Assistent unterstützt macOS, Ubuntu und Windows.")
    address = str(ipaddress.IPv4Address(args.address)) if args.address else ""
    print("fluxo SERVER einrichten\n\nSchritt 1 von 4 · Debian vorbereiten", flush=True)
    archive = args.archive or download_firmware(args.cache)
    args.cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".setup-", dir=args.cache) as work:
        firmware = extract_firmware(archive, Path(work))
        print("\nSchritt 2 von 4 · Debian auf dem NanoPi installieren\n"
              "Am ausgeschalteten NanoPi die Taste MASK gedrückt halten. "
              "Das USB-Datenkabel mit diesem Rechner verbinden, drei Sekunden warten und MASK loslassen. "
              "Wenn der NanoPi bereits so angeschlossen ist, lass ihn dran.", flush=True)
        if system == "Windows":
            print("Windows benötigt einmalig FriendlyELECs Rockchip-Treiber DriverAssitant_v5.12.zip "
                  "aus dem Ordner 05_Tools: https://download.friendlyelec.com/NanoPiR3S\n"
                  "Im Herstellerwerkzeug auf die Meldung 'Found One MASKROM Device' warten, "
                  "den Schreibvorgang ausführen und nach Erfolg das Fenster schließen.", flush=True)
            open_rkdevtool(firmware, wait=True)
        else:
            flash_native(firmware, rockchip_tool(args.cache))
    show_network_steps(system)
    address = address or ask_address(system)
    print("\nSchritt 4 von 4 · Fluxo einrichten", flush=True)
    install(argparse.Namespace(address=address))
    clean_downloads(args.cache, archive if args.archive is not None else None)


def clean_downloads(cache, supplied_archive):
    downloaded = cache / FIRMWARE_NAME
    try:
        if supplied_archive is None or supplied_archive.resolve() != downloaded.resolve():
            downloaded.unlink(missing_ok=True)
        name_pattern = re.compile(re.escape(FIRMWARE_DIR) + r"-[0-9a-f]{8}")
        for directory in cache.iterdir():
            if name_pattern.fullmatch(directory.name) and not directory.is_symlink() and directory.is_dir():
                if all((directory / name).is_file() for name in ("parameter.txt", "MiniLoaderAll.bin", "RKDevTool.exe")):
                    shutil.rmtree(directory)
    except OSError as exc:
        print(f"Einrichtung erfolgreich. Aufräumen in {cache} fehlgeschlagen: {exc}")
    else:
        print("Einrichtung abgeschlossen. Die Setup-Downloads wurden aufgeräumt.")


def make_server_archive(path):
    with tarfile.open(path, "w:gz") as bundle:
        for source in [ROOT / "bootstrap.sh", ROOT / "status.html", *sorted((ROOT / "fluxo").glob("*.py")),
                       *sorted((ROOT / "systemd").glob("fluxo-*.service")),
                       *sorted((ROOT / "systemd").glob("fluxo-*.timer"))]:
            bundle.add(source, arcname=source.relative_to(ROOT).as_posix(), recursive=False)


def probe(_args):
    tool = shutil.which("rkdeveloptool")
    if tool is None:
        raise ValueError("rkdeveloptool fehlt. Installiere das USB-Werkzeug für dein Betriebssystem.")
    help_result = subprocess.run([tool, "--help"], capture_output=True, text=True)
    if "list-partitions" in help_result.stdout + help_result.stderr:
        command = "list"
    else:
        command = "ld"
    subprocess.run([tool, command], check=True)


def install(args):
    address = str(ipaddress.IPv4Address(args.address))
    for tool in ("ssh", "scp"):
        if shutil.which(tool) is None:
            raise ValueError(f"{tool} fehlt. Installiere den OpenSSH-Client auf diesem Rechner.")
    target = f"pi@{address}"
    remote = ".fluxo-setup-" + uuid.uuid4().hex
    try:
        with socket.create_connection((address, 22), timeout=5):
            pass
    except OSError as exc:
        raise ValueError(f"Der NanoPi antwortet unter {address} noch nicht auf SSH. "
                         "Prüfe Netzteil, WAN-Kabel und Internetfreigabe. "
                         "Wenn Debian erreichbar ist, kannst du mit „install "
                         f"{address}“ fortsetzen. Debian muss dafür nicht erneut geschrieben werden.") from exc
    ssh_options = ["-o", "ConnectTimeout=8", "-o", "ConnectionAttempts=1"]
    print(f"Verbinde mit dem NanoPi unter {address}. Wenn SSH den Fingerabdruck des Geräts anzeigt, "
          "gleiche ihn vor dem Bestätigen mit der Debian-Konsole ab. Dort zeigt ihn "
          "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub. "
          "Bei „REMOTE HOST IDENTIFICATION HAS CHANGED“ nach dem Flashen den neuen Fingerabdruck am Gerät prüfen. "
          f"Wenn er stimmt, am Einrichtungsrechner ssh-keygen -R {address} ausführen und „install {address}“ erneut starten.\n"
          "FriendlyELEC: https://wiki.friendlyelec.com/wiki/index.php/NanoPi_R3S#Work_with_Debian_Core\n\n"
          ">>> JETZT: Debian-Werkspasswort für pi eingeben\n"
          "    Passwort: pi\n"
          "    Bei jeder SSH- oder sudo-Passwortabfrage für pi erneut pi eingeben.\n"
          "    Beim Tippen sind keine Zeichen sichtbar. Das neue Gerätepasswort kommt im nächsten Schritt.\n",
          flush=True)
    with tempfile.TemporaryDirectory(prefix="fluxo-setup-") as work:
        archive = Path(work) / "server.tar.gz"
        make_server_archive(archive)
        subprocess.run(["ssh", *ssh_options, target, f"umask 077; mkdir {remote}"], check=True)
        subprocess.run(["scp", *ssh_options, archive.name, f"{target}:{remote}/server.tar.gz"],
                       cwd=archive.parent, check=True)
        remote_command = (
            f"cd {remote} && tar -xzf server.tar.gz && sudo sh bootstrap.sh && "
            f'cd "$HOME" && rm -rf -- {remote} && '
            'sudo SSH_CONNECTION="$SSH_CONNECTION" fluxo-server install'
        )
        result = subprocess.run(["ssh", *ssh_options, "-t", target, remote_command], check=False)
        if result.returncode == INSTALL_DECLINED:
            prefix = "& " if platform.system() == "Windows" else ""
            restart = f'{prefix}"{sys.executable}" "{Path(__file__).resolve()}" install {address}'
            raise ValueError(f"Debian ist bereits installiert. Fluxo hier erneut starten:\n  {restart}")
        if result.returncode:
            raise ValueError("Die Einrichtung auf dem NanoPi ist noch offen. "
                             "Lies den letzten Hinweis oberhalb dieser Meldung. Debian ist bereits installiert.")


def main():
    parser = argparse.ArgumentParser(description="fluxo SERVER · Einrichtung vom Mac, Windows oder Ubuntu")
    commands = parser.add_subparsers(dest="command", required=True)
    full = commands.add_parser("setup", help="Debian vorbereiten, flashen und Fluxo installieren")
    full.add_argument("--address", help="IPv4-Adresse des NanoPi nach dem Debian-Start")
    firmware = commands.add_parser("prepare", help="Debian-USB-Paket herunterladen, prüfen und entpacken")
    for command in (full, firmware):
        command.add_argument("--archive", type=Path, help="eine bereits heruntergeladene Hersteller-ZIP verwenden")
        command.add_argument("--cache", type=Path, default=Path.home() / "Downloads" / "fluxo-setup")
    firmware.add_argument("--open", action="store_true", help="unter Windows RKDevTool öffnen")
    commands.add_parser("probe", help="Rockchip-USB-Gerät mit rkdeveloptool suchen")
    server = commands.add_parser("install", help="Fluxo auf dem bereits gestarteten Debian installieren")
    server.add_argument("address", metavar="NANOPI_IP")
    args = parser.parse_args()
    if hasattr(args, "cache"):
        args.cache = args.cache.expanduser().resolve()
    try:
        {"setup": setup, "prepare": prepare, "probe": probe, "install": install}[args.command](args)
    except (EOFError, ValueError, OSError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"fluxo Setup: {exc}\n")


if __name__ == "__main__":
    main()
