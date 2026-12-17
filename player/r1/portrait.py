"""Rotate a native-size frame in Weston before presentation on HDMI."""
import json
import os
from pathlib import Path
import subprocess
import time

import display


def transform(rotation, touch):
    # The nested X11 backend does not forward native multitouch.
    return None if touch else {"right": "rotate-270", "left": "rotate-90"}.get(rotation)


def prepare(argv):
    settings = Path.home()/".config/fluxo-r1/settings.json"
    if os.environ.get("FLUXO_PORTRAIT") != "weston" or not settings.is_file():
        return argv
    proc = None
    original = None
    try:
        mode, rotation = json.loads(settings.read_text()).get("display") or (None, None)
        direction = transform(rotation, "touch mode: direct" in display.run("xinput", "--list", "--long").lower())
        if not direction:
            return argv
        info = display.read()
        if not info["hdmi"]:
            return argv
        original = info["mode"], info["rotation"]
        actual = display.apply(mode, "normal")
        width, height = display.run("xrandr", "--current").splitlines()[0].split("current ")[1].split(",")[0].split(" x ")
        runtime = Path(os.environ["XDG_RUNTIME_DIR"])
        name = f"fluxo-{os.getpid()}"
        ini = Path(os.environ["RUNTIME_DIRECTORY"])/"weston.ini"
        ini.write_text("[core]\nidle-time=0\nxwayland=false\nshell=kiosk-shell.so\n"
                       f"[output]\nname=X1\nmode={int(width)}x{int(height)}\ntransform={direction}\n")
        proc = subprocess.Popen(["weston", "--backend=x11", "--shell=kiosk", "--renderer=gl",
                                 "--fullscreen", "--socket="+name, "--config="+str(ini)])
        for _ in range(50):
            time.sleep(.1)
            if proc.poll() is not None:
                break
            if (runtime/name).is_socket():
                os.environ["WAYLAND_DISPLAY"] = name
                display.offset = display.ROTATIONS.index(rotation)
                print("fluxo HDMI:", actual["mode"], direction, flush=True)
                return [a for a in argv if not a.startswith("--window-size=")] + [
                    "--ozone-platform=wayland", f"--window-size={height},{width}"]
        raise OSError("Weston unavailable")
    except (OSError, ValueError, TypeError, IndexError, subprocess.SubprocessError) as exc:
        print("fluxo HDMI fallback:", type(exc).__name__, flush=True)
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)
        if original:
            display.apply(*original)
    return argv
