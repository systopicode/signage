"""One physical RandR output. Advertised modes and temporary HDMI timings."""
import re
import subprocess
import time

offset = 0  # Quarter turns applied by the compositor, outside RandR.
ROTATIONS = ("normal", "right", "inverted", "left")


def run(*args):
    return subprocess.check_output(args, timeout=5, text=True, stderr=subprocess.DEVNULL)


CUSTOM = re.compile(r"fluxo-([1-9][0-9]{0,3})x([1-9][0-9]{0,3})@([1-9][0-9]{0,2}(?:\.[0-9]{1,3})?)")


def timing(mode):
    match = CUSTOM.fullmatch(mode)
    if not match:
        raise ValueError("Invalid HDMI mode.")
    width, height = map(int, match.group(1, 2))
    whole, _, fraction = match[3].partition(".")
    mhz = int(whole)*1000 + int(fraction.ljust(3, "0"))
    if max(width, height) > 8192 or not 10000 <= mhz <= 240000:
        raise ValueError("Check dimensions and refresh rate.")
    # Progressive CVT-RBv2. At least 460 microseconds of vertical blanking.
    total_x = width + 80
    blank = max(15, 460 * height * mhz // (10**9 - 460 * mhz) + 1)
    total_y = height + blank
    khz = total_x * total_y * mhz // 10**6
    if not 25000 <= khz <= 600000:
        raise ValueError("HDMI pixel clock outside the PLAYER range (25–600 MHz).")
    return [f"{khz/1000:.3f}", *map(str, (width, width+8, width+40, total_x,
            height, total_y-14, total_y-6, total_y)), "+hsync", "-vsync"]


def remove(output, name):
    for args in [("--delmode", output, name), ("--rmmode", name)]:
        try:
            run("xrandr", *args)
        except (OSError, subprocess.SubprocessError):
            pass  # May already be gone after a disconnect.


def read():
    active = None
    outputs = []
    for line in run("xrandr", "--current").splitlines():
        if line and not line.startswith(" "):
            active = re.match(r"^([\w.-]+) connected (?:primary )?\d+x\d+\+\d+\+\d+ (normal|right|inverted|left)?", line)
            if active:
                current = dict(output=active[1], rotation=active[2] or "normal", modes={}, mode="", custom=[], hdmi=active[1].startswith("HDMI"))
                outputs.append(current)
        elif active and (match := re.match(r"^ +(\S+) +(.+)", line)):
            custom = CUSTOM.fullmatch(match[1])
            if custom:
                current["custom"].append(match[1])
            elif not re.fullmatch(r"\d+x\d+", match[1]):
                continue
            for rate in match[2].split():
                value = rate.rstrip("*+")
                if not re.fullmatch(r"\d+(?:\.\d+)?", value):
                    continue
                if custom:
                    if "*" in rate:
                        current["mode"] = match[1]
                        current["rate"] = value
                    continue
                current["modes"].setdefault(match[1], []).append(value)
                if "*" in rate:
                    current["mode"] = match[1]+"@"+value
    if len(outputs) != 1 or not outputs[0]["mode"]:
        raise ValueError("Connect one active display.")
    screen = outputs[0]
    screen["rotation"] = ROTATIONS[(ROTATIONS.index(screen["rotation"]) + offset) % 4]
    return screen


def apply(mode, rotation, fallback=None):
    try:
        info = read()
    except (ValueError, subprocess.SubprocessError):
        if not fallback:
            raise
        info = fallback
    size, _, hz = mode.partition("@")
    custom = mode.startswith("fluxo-")
    if rotation not in ROTATIONS or (not custom and mode != "auto" and hz not in info["modes"].get(size, [])):
        raise ValueError("Choose an available display mode.")
    args = ["--preferred"] if mode == "auto" else ["--mode", size, "--rate", hz]
    output = info["output"]
    created = False
    try:
        if custom:
            if not info["hdmi"]:
                raise ValueError("Custom modes require HDMI.")
            line = timing(mode)
            if mode not in info["custom"]:
                run("xrandr", "--newmode", mode, *line)
                created = True
                run("xrandr", "--addmode", output, mode)
            args = ["--mode", mode]
        rotation = ROTATIONS[(ROTATIONS.index(rotation) - offset) % 4]
        run("xrandr", "--output", output, *args, "--rotate", rotation)
    except subprocess.SubprocessError as exc:
        if created:
            remove(output, mode)
        raise ValueError("Display driver rejected the mode. Try another resolution or rate.") from exc
    for name in info["custom"]:
        if name != mode:
            remove(output, name)
    # Restrict mapping to devices identified as touchscreens by XInput.
    for device in re.findall(r"id=(\d+)\s+\[slave\s+pointer", run("xinput", "--list", "--short")):
        if "touch mode: direct" in run("xinput", "--list", "--long", device).lower():
            matrix = {
                "normal": "1 0 0 0 1 0 0 0 1",
                "right": "0 1 0 -1 0 1 0 0 1",
                "inverted": "-1 0 1 0 -1 1 0 0 1",
                "left": "0 -1 1 1 0 0 0 0 1",
            }[rotation]
            run("xinput", "set-prop", device, "Coordinate Transformation Matrix", *matrix.split())
    return read()


class Trial:
    def __init__(self):
        self.previous = None
        self.until = 0

    def change(self, mode, rotation):
        if self.previous:
            raise ValueError("Confirm the previous change first.")
        old = read()
        self.old = old
        self.previous = (old["mode"], old["rotation"])
        try:
            actual = apply(mode, rotation)
            if (mode != "auto" and mode != actual["mode"]) or rotation != actual["rotation"]:
                raise ValueError("Display did not accept the requested mode.")
            if mode.startswith("fluxo-") and abs(float(actual["rate"]) - float(mode.split("@")[1])) > 0.02:
                raise ValueError("HDMI refresh rate differs from the requested rate.")
            self.expected = (actual["mode"], actual["rotation"])
            self.until = time.monotonic() + 15
            return actual
        except Exception:
            self.restore()
            raise

    def restore(self):
        if self.previous:
            previous, self.previous = self.previous, None
            try:
                apply(*previous)
            except (ValueError, subprocess.SubprocessError):
                apply(*previous, fallback=dict(self.old, custom=[]))


def monitor_info(block):
    """Extract public display characteristics only, never raw EDID or serial numbers."""
    if (len(block) != 128 or block[:8] != bytes.fromhex("00ffffffffffff00")
            or sum(block) % 256 or block[18] != 1):
        return {}
    code = int.from_bytes(block[8:10], "big")
    vendor = "".join(chr(64 + ((code >> n) & 31)) for n in (10, 5, 0))
    info = {"product": f"{int.from_bytes(block[10:12], 'little'):04X}"}
    if re.fullmatch("[A-Z]{3}", vendor):
        info["vendor"] = vendor
    for start in range(54, 126, 18):
        if block[start:start+5] == b"\x00\x00\x00\xfc\x00":
            name = block[start+5:start+18].split(b"\n")[0].strip()
            if re.fullmatch(rb"[A-Za-z0-9 ._+()-]{1,13}", name):
                info["monitor"] = name.decode("ascii")
    if block[21] and block[22]:
        info["dimensions"] = f"{block[21]} x {block[22]} cm"
    if block[17] and block[17] < 100:
        info["year"] = str(1990 + block[17])
    if block[24] & 2 and any(block[54:56]):
        w = block[56] + ((block[58] >> 4) << 8)
        h = block[59] + ((block[61] >> 4) << 8)
        if w and h:
            info["preferred"] = f"{w} x {h} px"
    return info


def hardware(output):
    import platform
    from pathlib import Path
    info = {"output": output, "architecture": platform.machine(), "kernel": platform.release()}
    try:
        info["board"] = Path("/proc/device-tree/model").read_text().strip("\x00\n")
    except (OSError, UnicodeError):
        pass
    try:
        info["os"] = platform.freedesktop_os_release()["PRETTY_NAME"]
    except (OSError, KeyError, AttributeError):
        pass
    try:
        connected = [p for p in Path("/sys/class/drm").glob("card*-*/status")
                     if p.read_text().strip() == "connected"]
        # Never attribute another connector's EDID to this output.
        matches = [p for p in connected if p.parent.name.split("-", 1)[1].replace("HDMI-A-", "HDMI-") == output.replace("HDMI-A-", "HDMI-")]
        if len(matches) == 1:
            with matches[0].with_name("edid").open("rb") as stream:
                info.update(monitor_info(stream.read(128)))
    except (OSError, UnicodeError):
        pass
    return info
