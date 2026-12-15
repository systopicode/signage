"""Smoke-test an unpacked preview without starting a browser or changing X11."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main(root):
    lib = root / "usr/lib/fluxo-r1-preview"
    unit = (root / "usr/lib/systemd/system/fluxo-r1-preview.service").read_text()
    assert "User=signage\n" in unit and "[Install]" not in unit
    assert "ExecStart=/bin/sh /usr/lib/fluxo-r1-preview/preview.sh" in unit
    for folder in ("kiosk", "probe"):
        manifest = json.loads((lib / folder / "manifest.json").read_text())
        for script in manifest["content_scripts"]:
            for name in script["js"] + script.get("css", []):
                assert (lib / folder / name).is_file()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        for command, body in {
            "id": "echo 1000",
            "xrandr": "echo 'Screen 0: minimum 8 x 8, current 1920 x 1080, maximum 8192 x 8192'",
            "xset": "exit 0",
            "python3": 'case "$2" in */hide-cursor.py) exit 0;; esac\nexec "$PYTHON" "$@"',
            "chromium": '''printf '%s\\n' "$@" > "$RUNTIME_DIRECTORY/flags"''',
        }.items():
            path = tmp / command
            path.write_text("#!/bin/sh\n" + body + "\n")
            path.chmod(0o700)
        flags = tmp / "flags"
        env = dict(PATH=f"{work}:/usr/bin:/bin", PYTHON=sys.executable, RUNTIME_DIRECTORY=work,
                   FLUXO_POLICY_FILE=str(lib / "policies/managed/fluxo.json"))
        for probe in ("0", "1"):
            result = subprocess.run(["/bin/sh", lib / "preview.sh"], env=env | {"FLUXO_FRAME_PROBE": probe},
                                    capture_output=True, timeout=10, check=True)
            assert b"R1 CPU" in result.stdout
            args = flags.read_text().splitlines()
            assert {"--window-size=1920,1080", "--hide-scrollbars", "--disable-pinch", "--kiosk"} <= set(args)
            assert not any("remote-debugging" in arg or arg == "--no-sandbox" for arg in args)
            assert any(arg.endswith("/probe") for arg in args) == (probe == "1")
            flags.unlink()
        env["FLUXO_POLICY_FILE"] = str(tmp / "missing")
        failure = subprocess.run(["/bin/sh", lib / "preview.sh"], env=env, capture_output=True, timeout=10)
        assert failure.returncode and b"Missing kiosk translation policy" in failure.stderr and not flags.exists()
    print("PASS R1 preview layout, launch arguments, diagnostic toggle and missing policy")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
