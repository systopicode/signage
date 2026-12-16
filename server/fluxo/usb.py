"""Exportiert das öffentliche Zertifikat und bereitet USB-Sticks vor."""
import contextlib
import hashlib
import ssl
import json
import logging
import os
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from . import host, usb_policy
from .assignment_key import PUBLIC_KEY as CERT_KEY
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
    raise ValueError("Choose an unmounted, writable USB drive, for example /dev/sda.")


def block_device(item):
    device = Path(item["path"])
    if device.parent != Path("/dev"):
        raise ValueError("Enter a valid device path under /dev.")
    info = device.lstat()
    if not stat.S_ISBLK(info.st_mode) or f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}" != item["maj:min"]:
        raise ValueError("The selected USB drive is no longer available.")
    return device


def format_identity(device):
    disk = format_target(block_devices(), device)
    block_device(disk)
    disk_seq = (Path("/sys/class/block") / device.name / "diskseq").read_text().strip()
    return disk, disk_seq


def verify_fat32(partition):
    # lsblk mit direkter blkid-Abfrage liefert für FAT oft kein FSVER.
    if host.out("blkid", "-p", "-s", "VERSION", "-o", "value", str(partition)) != "FAT32":
        raise ValueError("The certificate export requires FAT32.")


def prepare_usb(device, identity):
    disk, disk_seq = identity
    if format_identity(device) != identity:
        raise ValueError("The selected USB drive has changed. Check the drive and try again.")
    print(f"Preparing {device} ({disk['size']}) for certificate export.", flush=True)
    host.run("sfdisk", "--lock=yes", "--wipe=always", "--wipe-partitions=always", str(device),
             input_text="label: dos\n\ntype=c\n")
    host.run("udevadm", "settle", "--timeout=10")
    current, current_seq = format_identity(device)
    partitions = current.get("children") or []
    if current_seq != disk_seq or current["maj:min"] != disk["maj:min"] or len(partitions) != 1:
        raise ValueError("Could not confirm the new partition on the selected USB drive.")
    partition = block_device(partitions[0])
    host.run("mkfs.fat", "-F", "32", "-n", CERT_LABEL, str(partition))
    host.run("sync", str(partition))
    verify_fat32(partition)
    return partition


def format_fat32(path):
    device = Path(path)
    if device.parent != Path("/dev"):
        raise ValueError("Enter a USB drive shown by lsblk, for example /dev/sda.")
    with locked(USB_LOCK):
        identity = format_identity(device)
        disk = identity[0]
        model = "".join(char for char in (disk.get("model") or "USB") if char.isprintable())
        print(f"Preparing to format {device}, {disk['size']}, {model}, as FAT32. "
              "This erases all partitions and data on the drive.")
        confirmation = f"FORMAT {device}"
        if input(f"Type exactly {confirmation} to confirm: ").strip() != confirmation:
            print("Formatting canceled.")
            return 0
        partition = prepare_usb(device, identity)
    print(f"{partition} is formatted as FAT32 ({CERT_LABEL}) and ready for certificate export.")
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
        logging.warning("LED signal unavailable: %s", exc)


@contextlib.contextmanager
def export_led():
    entries = [path for path in LED_ROOT.glob("*")
               if path.name.startswith("red:") or "sys" in path.name.lower()]
    if len(entries) != 1:
        logging.warning("Could not identify the system LED.")
        yield
        return
    led = entries[0]
    brightness, trigger = led / "brightness", led / "trigger"
    try:
        original = brightness.read_text().strip()
        maximum = (led / "max_brightness").read_text().strip()
        previous = next((name[1:-1] for name in trigger.read_text().split() if name.startswith("[")), "none")
    except OSError as exc:
        logging.warning("System LED unavailable: %s", exc)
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
            logging.warning("Could not flash the LED quickly: %s", exc)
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
            logging.warning("Could not restore the normal LED state: %s", exc)


CERT_OPENSSL = "/usr/bin/openssl"


def verify_medium(root, name, digest):
    with os.fdopen(os.open(root / "fluxo-cert.sig", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        signature = f.read(65)
    if len(signature) != 64:
        raise ValueError("Invalid CERT signature.")
    with tempfile.TemporaryDirectory() as work:
        data, sig, key = (Path(work) / x for x in ("request", "signature", "key"))
        data.write_bytes(f"fluxo-cert-v1 {name} {digest}".encode("ascii"))
        sig.write_bytes(signature)
        key.write_bytes(CERT_KEY)
        subprocess.run([CERT_OPENSSL, "pkeyutl", "-verify", "-rawin", "-pubin",
                        "-inkey", str(key), "-in", str(data), "-sigfile", str(sig)],
                       check=True, capture_output=True, timeout=5)


def export():
    with locked(USB_LOCK), export_led(), usb_policy.storage():
        site = host.load_site()
        cert = host.public_ca()
        filename = site.ca_filename
        targets = usb_partitions(block_devices())
        if len(targets) != 1:
            raise ValueError(f"Insert exactly one FAT32 USB drive labeled {CERT_LABEL}. "
                             "Use workshop setup option 6 to sign the site drive.")
        selected = targets[0]
        device = block_device(selected)
        verify_fat32(device)
        mountpoint = Path(tempfile.mkdtemp(prefix="fluxo-cert-", dir="/run"))
        mounted = False
        stage = mountpoint / (os.urandom(12).hex() + ".tmp")
        try:
            host.run("mount", "-t", selected["fstype"], "-o",
                     "ro,nodev,nosuid,noexec,uid=0,gid=0,fmask=0133,dmask=0022",
                     str(device), str(mountpoint))
            mounted = True
            digest = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.decode("ascii"))).hexdigest()
            verify_medium(mountpoint, site.name, digest)
            host.run("mount", "-o", "remount,rw,nodev,nosuid,noexec", str(mountpoint))
            with stage.open("xb") as stream:
                stream.write(cert)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(stage, mountpoint / filename)
            host.run("sync", "-f", str(mountpoint))
        finally:
            if mounted:
                host.run("umount", str(mountpoint))
            mountpoint.rmdir()
    print(f"Wrote {filename}. The USB drive is unmounted.", flush=True)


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
            logging.warning("The kernel did not report a unique USER button.")
            time.sleep(10)
            continue
        device = candidates[0]
        try:
            # Exklusive Belegung verhindert, dass die Hersteller-Neustartaktion
            # denselben Tastendruck erhält. Der PMIC-Power-Taster ist separat.
            with device.grab_context():
                ready.touch()
                logging.info("Certificate button active: %s", device.path)
                for event in device.read_loop():
                    if event.type == evdev.ecodes.EV_KEY and event.code in wanted and event.value == 1:
                        try:
                            export()
                        except (OSError, ValueError, subprocess.SubprocessError) as exc:
                            logging.error("Certificate export failed: %s", exc)
        except OSError as exc:
            logging.warning("USER button unavailable: %s", exc)
            time.sleep(2)
        finally:
            ready.unlink(missing_ok=True)
            device.close()
