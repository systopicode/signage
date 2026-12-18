"""Smoke-test an unpacked preview without starting a browser or changing X11."""
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile


def main(root):
    lib = root / "usr/lib/fluxo-r1"
    unit = (root / "usr/lib/systemd/system/fluxo-r1.service").read_text()
    assert "User=signage\n" in unit and "[Install]" not in unit
    assert "ExecStart=/bin/sh /usr/lib/fluxo-r1/player.sh" in unit
    assert not (lib / "kiosk").exists()
    probe_dir = lib / "probe"
    manifest = json.loads((probe_dir / "manifest.json").read_text())
    for script in manifest["content_scripts"]:
        for name in script["js"] + script.get("css", []):
            assert (probe_dir / name).is_file()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        # Keep the real device config out of the smoke test, even on a player.
        lib = Path(shutil.copytree(lib, tmp / "preview"))
        override = tmp / "device-url"
        entry = lib / "player.sh"
        entry.write_text(entry.read_text().replace("/etc/fluxo-r1-start-url", str(override)))
        for command, body in {
            "id": "echo 1000",
            "xrandr": "echo 'Screen 0: minimum 8 x 8, current 1920 x 1080, maximum 8192 x 8192'",
            "xset": "exit 0",
            "picom": ('test "$1" = --config && test "$3" = -b && '
                      'grep -Fxq "vsync = true;" "$2" && grep -Fxq "unredir-if-possible = false;" "$2" '
                      '&& touch "$RUNTIME_DIRECTORY/compositor" && exit "${FAIL_SYNC:-0}"'),
            "xwallpaper": 'test "$1" = --zoom && test -s "$2" && touch "$RUNTIME_DIRECTORY/background"',
            "python3": 'case "$2" in */hide-cursor.py) exit 0;; esac\nexec "$PYTHON" "$@"',
            "chromium": '''printf '%s\\n' "$@" > "$RUNTIME_DIRECTORY/flags"''',
        }.items():
            path = tmp / command
            path.write_text("#!/bin/sh\n" + body + "\n")
            path.chmod(0o700)
        flags = tmp / "flags"
        env = dict(PATH=f"{work}:/usr/bin:/bin", PYTHON=sys.executable, RUNTIME_DIRECTORY=work,
                   FLUXO_POLICY_FILE=str(lib / "policies/managed/fluxo.json"))
        default = (lib / "start-url").read_text().strip()
        assert default == ""
        for probe, url in (("0", default), ("1", "https://example.org/insel_03/?lang=de&mode=1")):
            if url != default:
                override.write_text(url + "\n")
            result = subprocess.run(["/bin/sh", lib / "player.sh"], env=env | {"FLUXO_FRAME_PROBE": probe},
                                    capture_output=True, timeout=10, check=True)
            assert b"PLAYER CPU" in result.stdout
            (tmp / "background").unlink()
            args = flags.read_text().splitlines()
            assert {"--window-size=1920,1080", "--hide-scrollbars", "--blink-settings=hideScrollbars=true", "--disable-pinch", "--kiosk"} <= set(args)
            assert args[args.index("--start-fullscreen")+1] == (url or (lib/"welcome.html").as_uri())
            assert not any("remote-debugging" in arg or arg == "--no-sandbox" for arg in args)
            assert ("--disable-extensions" in args) == (probe != "1")
            assert any(arg.endswith("/probe") for arg in args) == (probe == "1")
            assert (tmp / "compositor").exists()
            assert b"VSync enabled" in result.stdout
            (tmp / "compositor").unlink()
            flags.unlink()
        for overrides in ({"FLUXO_VSYNC":"0"}, {"FAIL_SYNC":"1"}):
            result = subprocess.run(["/bin/sh", lib / "player.sh"], env=env | overrides,
                                    capture_output=True, timeout=10, check=True)
            assert flags.exists()
            assert (tmp/"compositor").exists() == ("FAIL_SYNC" in overrides)
            assert (b"could not start picom" in result.stderr) == ("FAIL_SYNC" in overrides)
            flags.unlink()
        env["FLUXO_POLICY_FILE"] = str(tmp / "missing")
        failure = subprocess.run(["/bin/sh", lib / "player.sh"], env=env, capture_output=True, timeout=10)
        assert failure.returncode and b"Missing kiosk translation policy" in failure.stderr and not flags.exists()
    print("PASS R1 player layout, launch arguments, diagnostic toggle and missing policy")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
