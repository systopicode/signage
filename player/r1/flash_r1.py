"""Mac USB installer for the 32 GB Youyeetoo PLAYER reference unit."""
import hashlib
import lzma
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import sys

TOOL = "rkdeveloptool-304f073752fd-arm64-libusb1.0.30"
TOOL_HASH = "9a350ef5c52977b50d5fac34b84c1050b636152681ed6dd4de3fa8907ec42c17"
LOADER = "rk3588_spl_loader_v1.15.113.bin"
LOADER_HASH = "26baab70e6b915364f7d73d88298366db1bfc346e34683e95d3d11b52492047f"
IMAGE = "Armbian_26.11.3_Youyeetoo-r1-v3_resolute_vendor_6.1.172_minimal.img.xz"
IMAGE_HASH = "739f263539a404fb3da6d4e1fc05e07a74f7200ef9a56895f02c247ce5464f71"
RAW_HASH = "bcb7a0e4c0ff1d0a7b3a1fa4b93647b3f47aa25e41bc91c887b7cbea1210e7fd"
RAW_SIZE = 2030043136
SECTOR = 512
GIB = 1024 ** 3
BLOCK = 1024 ** 2
BACKUPS = Path.home() / ("Library/Application Support/Fluxo/R1-Backups" if sys.platform == "darwin" else "Fluxo/R1-Backups")


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(BLOCK), b""):
            value.update(chunk)
    return value.hexdigest()


def check(path, expected):
    if digest(path) != expected:
        raise ValueError(f"{path.name} ist verändert. Bitte das geprüfte Paket erneut kopieren.")


def usb_tool(folder):
    if sys.platform.startswith("linux"):
        tool = Path("/usr/bin/rkdeveloptool")
        if not tool.is_file() or tool.stat().st_uid or tool.stat().st_mode & 0o022:
            raise ValueError("Bitte rkdeveloptool aus der Ubuntu-Paketverwaltung installieren.")
        return tool
    check(folder / TOOL, TOOL_HASH)
    return folder / TOOL


def prepare(folder):
    image = folder / IMAGE
    if not image.exists():
        image = Path.home() / "Downloads/Fluxo-Archiv/R1-2026-12-15" / IMAGE
    check(image, IMAGE_HASH)
    usb_tool(folder)
    check(folder / LOADER, LOADER_HASH)
    return image


def unpack(image, raw):
    with lzma.open(image) as reader, raw.open("xb") as writer:
        shutil.copyfileobj(reader, writer, BLOCK)
    check(raw, RAW_HASH)
    if raw.stat().st_size != RAW_SIZE:
        raise ValueError("Unerwartete Größe des PLAYER-Images.")


def identify(output):
    rows = [line.strip() for line in output.splitlines() if "DevNo=" in line]
    match = re.fullmatch(r"DevNo=1\s+Vid=0x2207,\s*Pid=0x350b,\s*LocationID=([0-9a-f]+)\s+(Loader|Maskrom)",
                         rows[0], re.I) if len(rows) == 1 else None
    if not match:
        raise ValueError("Bitte genau einen PLAYER im USB-Recovery-Modus anschließen. Kabel und OTG prüfen.")
    return match[1].lower(), match[2].lower()


class Rockchip:
    def __init__(self, folder, work):
        self.tool = usb_tool(folder)
        self.work = work
        self.port, mode = identify(self.run("ld"))
        if mode == "maskrom":
            print("Maskrom erkannt. Der alternative RK3588-Lader von Radxa ist auf diesem PLAYER noch ungetestet.")
            if input("USB-Lader nur in den Arbeitsspeicher laden? [j/N]  ").strip().lower() not in ("ja", "j"):
                raise ValueError("Bitte mit Recovery im Loader-Modus neu verbinden.")
            self.guard("maskrom")
            self.run("db", folder / LOADER, success="Downloading bootloader succeeded")
            for _ in range(20):
                time.sleep(1)
                try:
                    device = identify(self.run("ld"))
                except ValueError:
                    continue
                if device == (self.port, "loader"):
                    break
            else:
                raise ValueError("Der USB-Lader ist nicht am selben Anschluss bereit.")
        self.sectors = self.storage()

    def run(self, *args, success=None):
        proc = subprocess.run([self.tool, *map(str, args)], cwd=self.work, text=True,
                              capture_output=True, errors="replace", timeout=1800 if args[0] in ("wl", "rl") else 60)
        output = proc.stdout + proc.stderr
        if proc.returncode or (success and success not in output):
            if args[0] == "ld":
                raise ValueError("Kein PLAYER erkannt. Blauen USB-Anschluss, OTG-Schalter und Recovery prüfen.")
            raise ValueError(f"USB-Schritt {args[0]} fehlgeschlagen. {output.strip()[-200:]}")
        return output

    def guard(self, mode="loader"):
        if identify(self.run("ld")) != (self.port, mode):
            raise ValueError("USB-Gerät oder Anschluss hat sich geändert.")

    def storage(self):
        self.guard()
        self.run("cs", 1, success="Change Storage OK")
        sizes = re.findall(r"Flash Size:\s*(\d+) Sectors", self.run("rfi"))
        if len(sizes) != 1 or not 28 * GIB <= int(sizes[0]) * SECTOR <= 31 * GIB:
            raise ValueError("Die erwartete 32-GB-eMMC wurde nicht eindeutig erkannt.")
        return int(sizes[0])

    def read(self, start, count):
        self.guard()
        path = self.work / "readback.bin"
        path.unlink(missing_ok=True)
        self.run("rl", start, count, path)
        if path.stat().st_size != count * SECTOR:
            raise ValueError("Die eMMC wurde unvollständig gelesen.")
        return path


def reference(usb):
    # The USB PID identifies the chip family. Require R1 U-Boot and the known ext4 layout too.
    data = usb.read(0, 32772).read_bytes()
    if len(data) == 32772 * SECTOR and data[0] in (0, 255) and data.count(data[0]) == len(data):
        raise ValueError("Leerer Bootbereich. Der USB-Chip allein identifiziert das PLAYER nicht. Kein Schreibzugriff.")
    if (data[512:520] != b"EFI PART" or b"youyeetoo,r1" not in data[:16 * BLOCK] or
            data[16 * BLOCK + 1080:16 * BLOCK + 1082] != b"\x53\xef"):
        raise ValueError("Die vorhandene PLAYER-Installation wurde nicht erkannt. Kein Schreibzugriff.")
    return hashlib.sha256(data).digest()


def transfer(usb, size, destination=None):
    value = hashlib.sha256()
    for offset in range(0, size, GIB):
        length = min(GIB, size - offset)
        part = usb.read(offset // SECTOR, length // SECTOR)
        with part.open("rb") as reader:
            for chunk in iter(lambda: reader.read(BLOCK), b""):
                value.update(chunk)
                if destination is not None:
                    destination.write(chunk)
        print(f"  {(offset + length) * 100 // size} %", flush=True)
    return value.hexdigest()


def backup(usb, directory):
    path = directory / "R1-emmc.img"
    partial = path.with_suffix(".partial")
    size = usb.sectors * SECTOR
    print("Sichere den eMMC-Nutzerspeicher auf dem Rechner. Bitte angeschlossen lassen.")
    with partial.open("xb") as writer:
        expected = transfer(usb, size, writer)
        writer.flush()
        os.fsync(writer.fileno())
    print("Prüfe die Sicherung durch erneutes Lesen der eMMC.")
    if partial.stat().st_size != size or digest(partial) != expected or transfer(usb, size) != expected:
        raise ValueError("Die Sicherung stimmt nicht mit der eMMC überein. Kein Schreibzugriff.")
    partial.rename(path)
    (directory / "SHA256SUMS").write_text(f"{expected}  {path.name}\n")
    print(f"Sicherung geprüft und gespeichert in {directory}")
    return expected


def flash(usb, raw, directory):
    before = reference(usb)
    print(f"PLAYER · USB {usb.port} · eMMC {usb.sectors * SECTOR / GIB:.1f} GiB")
    if input("Sicherung starten? [j/N]  ").strip().lower() not in ("ja", "j"):
        return False
    saved = backup(usb, directory)
    print("ACHTUNG: Die Neuinstallation ersetzt System, Konten und Daten auf dem PLAYER.")
    if input("Zum Überschreiben der internen eMMC jetzt PLAYER eingeben  ").strip() != "PLAYER":
        return False
    check(raw, RAW_HASH)
    check(directory / "R1-emmc.img", saved)
    if usb.storage() != usb.sectors or reference(usb) != before:
        raise ValueError("Das Ziel stimmt nicht mehr mit der Sicherung überein.")
    print("Schreibe Armbian Ubuntu 26.04. Strom und USB angeschlossen lassen.", flush=True)
    usb.guard()
    usb.run("wl", 0, raw)
    print("Vergleiche das komplette geschriebene Image mit der Vorlage.")
    if transfer(usb, RAW_SIZE) != RAW_HASH:
        raise ValueError("Schreibprüfung fehlgeschlagen. USB verbunden lassen. Sicherung aufbewahren.")
    # Retire the old secondary GPT at the physical end. The image includes its own
    # secondary GPT and Armbian grows the new filesystem on first boot.
    tail = usb.sectors - 33
    if usb.read(tail, 33).read_bytes()[-512:-504] == b"EFI PART":
        blank = usb.work / "old-gpt.bin"
        blank.write_bytes(bytes(33 * SECTOR))
        usb.guard()
        usb.run("wl", tail, blank)
        if usb.read(tail, 33).read_bytes() != blank.read_bytes():
            raise ValueError("Alte GPT-Kopie konnte nicht entfernt werden. Bitte vor dem Neustart prüfen.")
    return True


def setup(folder):
    image = prepare(folder)
    print("Nur den PLAYER anschließen. Andere Rockchip-Geräte abziehen. Keine Speicherkarte einlegen.")
    print("PLAYER ausschalten. Stick abziehen. OTG unten auf 1. Rechner mit USB-C auf USB-A-Buchse:")
    print("USB-A-auf-A-Flashkabel vom Adapter zum blauen PLAYER-Port. Kein normales A-auf-C-Kabel.")
    print("Nur im OTG-Gerätemodus verbinden. Recovery gedrückt halten, Strom")
    print("anschließen und nach 2 bis 3 Sekunden loslassen.")
    input("Wenn der PLAYER verbunden ist, Eingabetaste drücken. ")
    os.umask(0o077)
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BACKUPS) as tmp:
        work = Path(tmp)
        usb = Rockchip(folder, work)
        if shutil.disk_usage(work).free < usb.sectors * SECTOR + 5 * GIB:
            raise ValueError("Für Image und Sicherung bitte mindestens 36 GiB auf dem Rechner freigeben.")
        raw = work / "armbian.img"
        print("Entpacke und prüfe das PLAYER-Image.")
        unpack(image, raw)
        directory = Path(tempfile.mkdtemp(prefix=time.strftime("R1-%Y%m%d-%H%M-"), dir=BACKUPS))
        if not flash(usb, raw, directory):
            print("Abgebrochen. Die eMMC wurde nicht beschrieben.")
            return False
    print("Image geschrieben und geprüft. USB-Datenkabel abziehen, PLAYER ausschalten,")
    print("OTG zurück auf HOST stellen und mit LAN und Monitor neu starten.")
    return True
