"""Exportiert das öffentliche Zertifikat und bereitet USB-Sticks vor."""
import contextlib
import json
import logging
import os
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from . import host
from .media import locked

USB_LOCK = Path("/run/lock/fluxo-usb.lock")
LED_ROOT = Path("/sys/class/leds")
CERT_LABEL = "fluxo"


def block_devices():
    inventory = host.out("lsblk", "--json", "--paths", "--properties-by", "blkid", "--output",
                         "NAME,PATH,TYPE,TRAN,FSTYPE,LABEL,MOUNTPOINTS,SIZE,RO,MODEL,MAJ:MIN")
    return json.loads(inventory)["blockdevices"]


def usb_partitions(tree):
    targets = []
    for disk in tree:
        if disk["type"] != "disk" or disk.get("tran") != "usb" or disk.get("ro"):
            continue
        parts = disk.get("children") or []
        if disk.get("fstype") or len(parts) != 1:
            continue
        item = parts[0]
        if (item.get("type") == "part" and item.get("fstype") == "vfat"
                and item.get("label") in (CERT_LABEL, CERT_LABEL.upper())
                and not (any(item.get("mountpoints") or []) or item.get("ro"))):
            targets.append(item)
    return targets


def format_target(tree, device):
    for disk in tree:
        if (disk["type"] != "disk" or disk.get("tran") != "usb" or disk.get("ro")
                or disk.get("path") != str(device)):
            continue
        partitions = disk.get("children") or []
        if any(disk.get("mountpoints") or []) or any(
            item["type"] != "part" or item.get("children") or any(item.get("mountpoints") or [])
            for item in partitions
        ):
            continue
        return disk
    raise ValueError("Ein ganzes ausgehängtes, beschreibbares USB-Laufwerk wählen, zum Beispiel /dev/sda.")


def block_device(item):
    device = Path(item["path"])
    if device.parent != Path("/dev"):
        raise ValueError("Kein gültiger Gerätepfad unter /dev.")
    info = device.lstat()
    if not stat.S_ISBLK(info.st_mode) or f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}" != item["maj:min"]:
        raise ValueError("Das ausgewählte USB-Gerät ist nicht mehr verfügbar.")
    return device


def format_identity(device):
    disk = format_target(block_devices(), device)
    block_device(disk)
    disk_seq = (Path("/sys/class/block") / device.name / "diskseq").read_text().strip()
    return disk, disk_seq


def verify_fat32(partition):
    # lsblk mit direkter blkid-Abfrage liefert für FAT oft kein FSVER.
    if host.out("blkid", "-p", "-s", "VERSION", "-o", "value", str(partition)) != "FAT32":
        raise ValueError("Für den Zertifikatsexport ist FAT32 erforderlich.")


def prepare_usb(device, identity):
    disk, disk_seq = identity
    if format_identity(device) != identity:
        raise ValueError("Das USB-Gerät hat sich seit der Auswahl geändert. Bitte erneut prüfen.")
    print(f"Bereite {device} ({disk['size']}) als Zertifikatsstick vor.", flush=True)
    host.run("sfdisk", "--lock=yes", "--wipe=always", "--wipe-partitions=always", str(device),
             input_text="label: dos\n\ntype=c\n")
    host.run("udevadm", "settle", "--timeout=10")
    current, current_seq = format_identity(device)
    partitions = current.get("children") or []
    if current_seq != disk_seq or current["maj:min"] != disk["maj:min"] or len(partitions) != 1:
        raise ValueError("Neue USB-Partition auf dem ausgewählten Stick konnte nicht bestätigt werden.")
    partition = block_device(partitions[0])
    host.run("mkfs.fat", "-F", "32", "-n", CERT_LABEL, str(partition))
    host.run("sync", str(partition))
    verify_fat32(partition)
    return partition


def format_fat32(path):
    device = Path(path)
    if device.parent != Path("/dev"):
        raise ValueError("Ein USB-Laufwerk aus lsblk angeben, zum Beispiel /dev/sda.")
    with locked(USB_LOCK):
        identity = format_identity(device)
        disk = identity[0]
        model = "".join(char for char in (disk.get("model") or "USB") if char.isprintable())
        print(f"FAT32-Vorbereitung von {device}, {disk['size']}, {model}. "
              "Alle Partitionen und Daten auf dem Stick werden gelöscht.")
        confirmation = f"FORMAT {device}"
        if input(f"Zur Bestätigung exakt {confirmation} eingeben: ").strip() != confirmation:
            print("Formatierung abgebrochen.")
            return 0
        partition = prepare_usb(device, identity)
    print(f"{partition} ist als FAT32 ({CERT_LABEL}) formatiert und für den Zertifikatsexport bereit.")
    return 0


def led_pulses(brightness, trigger, maximum, count, duration):
    try:
        trigger.write_text("none")
        for _ in range(count):
            brightness.write_text(maximum)
            time.sleep(duration)
            brightness.write_text("0")
            time.sleep(0.20)
    except OSError as exc:
        logging.warning("LED-Signal nicht verfügbar: %s", exc)


@contextlib.contextmanager
def export_led():
    entries = [path for path in LED_ROOT.glob("*")
               if path.name.startswith("red:") or "sys" in path.name.lower()]
    if len(entries) != 1:
        logging.warning("System-LED nicht eindeutig gefunden.")
        yield
        return
    led = entries[0]
    brightness, trigger = led / "brightness", led / "trigger"
    try:
        original = brightness.read_text().strip()
        maximum = (led / "max_brightness").read_text().strip()
        previous = next((name[1:-1] for name in trigger.read_text().split() if name.startswith("[")), "none")
    except OSError as exc:
        logging.warning("System-LED nicht verfügbar: %s", exc)
        yield
        return
    try:
        started = None
        try:
            trigger.write_text("timer")
            (led / "delay_on").write_text("80")
            (led / "delay_off").write_text("80")
            started = time.monotonic()
        except OSError as exc:
            logging.warning("Schnelles LED-Blinken nicht verfügbar: %s", exc)
        try:
            yield
        except Exception:
            led_pulses(brightness, trigger, maximum, 2, 0.75)
            raise
        else:
            if started is not None:
                time.sleep(max(0, 0.65 - (time.monotonic() - started)))
            led_pulses(brightness, trigger, maximum, 3, 0.30)
    finally:
        try:
            trigger.write_text(previous)
            if previous == "none":
                brightness.write_text(original)
        except OSError as exc:
            logging.warning("Normaler LED-Zustand konnte nicht wiederhergestellt werden: %s", exc)


def export(prepare=False):
    with locked(USB_LOCK), export_led():
        site = host.load_site()
        cert = host.CA.read_bytes()
        if not cert.startswith(b"-----BEGIN CERTIFICATE-----") or b"PRIVATE KEY" in cert:
            raise ValueError("Für den Export fehlt ein gültiges öffentliches Caddy-Stammzertifikat.")
        filename = f"{site.name}-ca.crt"
        if prepare:
            drives = [disk for disk in block_devices() if disk["type"] == "disk" and disk.get("tran") == "usb"]
            if len(drives) != 1:
                raise ValueError("Für die Vorbereitung am Zert-Knopf genau einen USB-Stick einstecken.")
            stick = Path(drives[0]["path"])
            identity = format_identity(stick)
            partition = prepare_usb(stick, identity)
            current, current_seq = format_identity(stick)
            if current_seq != identity[1] or current["maj:min"] != identity[0]["maj:min"]:
                raise ValueError("USB-Stick hat sich nach der Formatierung geändert.")
        targets = usb_partitions(block_devices())
        if len(targets) != 1:
            raise ValueError(f"Genau einen vorbereiteten USB-Stick mit FAT32 und Label {CERT_LABEL} einstecken. "
                             "Vorbereitung: sudo fluxo-server format-usb /dev/sdX")
        selected = targets[0]
        device = block_device(selected)
        if prepare and device != partition:
            raise ValueError("USB-Ziel hat sich nach der Formatierung geändert.")
        verify_fat32(device)
        mountpoint = Path(tempfile.mkdtemp(prefix="fluxo-cert-", dir="/run"))
        mounted = False
        stage = mountpoint / f".{filename}.tmp"
        try:
            host.run("mount", "-t", selected["fstype"], "-o",
                     "nodev,nosuid,noexec,uid=0,gid=0,fmask=0133,dmask=0022",
                     str(device), str(mountpoint))
            mounted = True
            with stage.open("xb") as stream:
                stream.write(cert)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(stage, mountpoint / filename)
            host.run("sync", "-f", str(mountpoint))
        finally:
            if mounted:
                with contextlib.suppress(FileNotFoundError):
                    stage.unlink()
                host.run("umount", str(mountpoint))
            mountpoint.rmdir()
    print(f"{filename} wurde geschrieben. Der USB-Stick ist ausgehängt.", flush=True)


def watch():
    import evdev

    wanted = {evdev.ecodes.KEY_RESTART, evdev.ecodes.BTN_1}
    ready = Path("/run/fluxo-zert/ready")
    while True:
        candidates = []
        for path in evdev.list_devices():
            device = evdev.InputDevice(path)
            physical_path = device.phys or ""
            is_board_keys = (physical_path.startswith("gpio-keys/")
                             or ("gpio-keys" in device.name.lower() and "usb" not in physical_path))
            keys = set(device.capabilities().get(evdev.ecodes.EV_KEY, []))
            if is_board_keys and keys.intersection(wanted):
                candidates.append(device)
            else:
                device.close()
        if len(candidates) != 1:
            for device in candidates:
                device.close()
            logging.warning("Der USER-Taster wird vom laufenden Kernel nicht eindeutig gemeldet.")
            time.sleep(10)
            continue
        device = candidates[0]
        try:
            # Exklusive Belegung verhindert, dass die Hersteller-Neustartaktion
            # denselben Tastendruck erhält. Der PMIC-Power-Taster ist separat.
            with device.grab_context():
                ready.touch()
                logging.info("Zert-Knopf aktiv: %s", device.path)
                for event in device.read_loop():
                    if event.type == evdev.ecodes.EV_KEY and event.code in wanted and event.value == 1:
                        try:
                            export(prepare=True)
                        except (OSError, ValueError, subprocess.SubprocessError) as exc:
                            logging.error("Zertifikat nicht exportiert: %s", exc)
        except OSError as exc:
            logging.warning("USER-Taster nicht verfügbar: %s", exc)
            time.sleep(2)
        finally:
            ready.unlink(missing_ok=True)
            device.close()
