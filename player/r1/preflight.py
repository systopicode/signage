"""Read-only prerequisites for the PLAYER setup computer, without connecting a device."""
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path


def openssl3():
    for candidate in ("/opt/homebrew/opt/openssl@3/bin/openssl",
                      "/usr/local/opt/openssl@3/bin/openssl", shutil.which("openssl")):
        if not candidate or not Path(candidate).is_file():
            continue
        try:
            result = subprocess.run([candidate, "version"], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode == 0 and re.match(r"OpenSSL 3\.", result.stdout):
            return candidate
    raise ValueError("OpenSSL 3 fehlt. Ubuntu: sudo apt install openssl; macOS: brew install openssl@3.")


def inspect():
    system = platform.system()
    checks = [{"check": "Setup computer", "ok": system in ("Darwin", "Linux"),
               "detail": system if system in ("Darwin", "Linux") else "Windows: setup-r1.cmd mit Ubuntu unter WSL 2 starten."},
              {"check": "Python >= 3.9", "ok": sys.version_info >= (3, 9),
               "detail": platform.python_version()}]
    for tool in ("bash", "ssh", "ssh-keygen"):
        found = shutil.which(tool)
        checks.append({"check": tool, "ok": bool(found),
                       "detail": found or "Ubuntu: sudo apt install bash openssh-client"})
    try:
        binary = openssl3()
        checks.append({"check": "OpenSSL 3", "ok": True, "detail": binary})
    except ValueError as error:
        checks.append({"check": "OpenSSL 3", "ok": False, "detail": str(error)})
    return {"ok": all(item["ok"] for item in checks), "checks": checks,
            "scope": "LAN setup prerequisites only; no device connection or package/USB verification"}
