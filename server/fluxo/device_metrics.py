"""Read-only Linux measurements for the SERVER and Debian PLAYER."""
import shutil
from pathlib import Path


def temperature_c(root=Path("/sys/class/thermal")):
    """Hottest readable CPU/SoC zone, in whole degrees. Ignore unrelated sensors."""
    readings = []
    for zone in root.glob("thermal_zone*"):
        try:
            name = (zone / "type").read_text().strip().lower()
            if not name.startswith(("cpu", "soc", "bigcore", "littlecore", "package", "x86_pkg")):
                continue
            value = int((zone / "temp").read_text())
            if -40000 <= value <= 150000:
                readings.append(value)
        except (OSError, ValueError):
            continue
    return round(max(readings) / 1000) if readings else None


def storage(data):
    try:
        total, used, free = shutil.disk_usage(data)
    except OSError:
        return None
    return {"total": total, "used": used, "free": free}


def overview(proc=Path("/proc"), usb=Path("/sys/bus/usb/devices")):
    """Only numeric metrics and USB classes. Never query identifiers or media."""
    values = {}
    try:
        minutes = int(float((proc/"uptime").read_text().split()[0])) // 60
        values["uptime"] = f"{minutes//1440} d {minutes//60%24} h {minutes%60} min"
    except (OSError, ValueError, IndexError):
        pass
    try:
        ram = {k: int(v.split()[0]) for k, v in
               (line.split(":", 1) for line in (proc/"meminfo").read_text().splitlines())
               if k in ("MemAvailable", "MemTotal")}
        values["memory"] = f'{ram["MemAvailable"]//1024} / {ram["MemTotal"]//1024} MiB'
    except (OSError, ValueError, KeyError, IndexError):
        pass
    classes = {1:"Audio", 3:"Input", 7:"Printer", 8:"Storage", 9:"Hub", 14:"Video"}
    try:
        devices = []
        for port in sorted(usb.iterdir()):
            if not port.name[:1].isdigit() or ":" in port.name:
                continue
            types = {classes.get(int(path.read_text().strip(),16)) for path in port.glob("*:*/bInterfaceClass")}
            devices.append(" + ".join(sorted(types - {None})) or "Other")
        values["usb"] = ", ".join(devices[:12]) + (" …" if len(devices)>12 else "") if devices else "None detected"
    except (ValueError, OSError):
        pass
    return values
