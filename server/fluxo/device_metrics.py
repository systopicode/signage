"""Read-only Linux measurements for the server and Debian player."""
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
