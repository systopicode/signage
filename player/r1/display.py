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
        raise ValueError("HDMI pixel clock outside the player range (25–600 MHz).")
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
