"""Workshop-only USBGuard policy and non-persistent CERT access on Linux."""
import contextlib
import os
import shlex
from pathlib import Path
import re
import subprocess
import tempfile
import time

GUARD = "/usr/bin/usbguard"
CONFIG = Path("/etc/usbguard/fluxo.conf")
RULES = Path("/etc/usbguard/fluxo.rules")
DROPIN = Path("/etc/systemd/system/usbguard.service.d/90-fluxo.conf")
DAEMON = """RuleFile=/etc/usbguard/fluxo.rules
ImplicitPolicyTarget=block
PresentDevicePolicy=apply-policy
PresentControllerPolicy=keep
InsertedDevicePolicy=apply-policy
AuthorizedDefault=none
RestoreControllerDeviceState=false
IPCAllowedUsers=root
"""
SERVICE = """[Service]
Type=simple
PIDFile=
ExecStart=
ExecStart=/usr/sbin/usbguard-daemon -s -c /etc/usbguard/fluxo.conf
"""


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=8).stdout


def devices(report):
    for line in report.splitlines():
        # Parse quoted USB strings as single fields, never match text inside a label.
        fields = shlex.split(line)
        number, action = fields[:2]
        if not re.fullmatch(r"[1-9][0-9]*:", number) or action not in ("block", "allow", "reject"):
            raise ValueError("Invalid USBGuard report")
        attrs = {}
        i = 2
        while i < len(fields):
            key = fields[i]
            i += 1
            if key in attrs or i == len(fields):
                raise ValueError("Invalid USBGuard fields")
            if fields[i] == "{" and key == "with-interface":
                end = fields.index("}", i+1)
                attrs[key] = fields[i+1:end]
                i = end+1
            else:
                attrs[key] = [fields[i]]
                i += 1
        yield number[:-1], action, attrs


def rules(report, selected):
    lines = []
    remaining = set(selected)
    for number, action, attrs in devices(report):
        if number not in remaining:
            continue
        interfaces = attrs.get("with-interface", [])
        digest = attrs.get("hash", [""])[0]
        port = attrs.get("via-port", [""])[0]
        if (not interfaces or not all(re.fullmatch(r"(03|09):[0-9a-f]{2}:[0-9a-f]{2}", x) for x in interfaces)
                or not re.fullmatch(r"[A-Za-z0-9+/]{43}=", digest)
                or not re.fullmatch(r"[0-9]+-[0-9]+([.][0-9]+)*", port)):
            raise ValueError("Select only verified touch, input and hub devices on fixed ports.")
        lines.append(f'allow hash "{digest}" via-port "{port}"')
        remaining.remove(number)
    if remaining:
        raise ValueError("USB inventory changed")
    return "\n".join(lines + ["block", ""])


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as f:
        f.write(data)
    os.replace(f.name, path)


def choose(report, player):
    if not player:
        return []
    print("PLAYER · Eingabegeräte und USB-Hubs")
    for number, action, attrs in devices(report):
        interfaces = attrs.get("with-interface", [])
        if interfaces and all(x.startswith(("03:", "09:")) for x in interfaces):
            print("Nr.", number, "Anschluss", ascii(attrs.get("via-port", [])),
                  "Typ", ascii(interfaces), "Gerät", ascii(attrs.get("name", [])))
    return input("Alle erlaubten Nummern mit Leerzeichen, leer sperrt alle: ").split()


def ready_inventory():
    # Type=simple reports active before the USBGuard IPC socket is ready.
    deadline = time.monotonic() + 10
    while True:
        try:
            return run(GUARD, "list-devices")
        except subprocess.CalledProcessError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.25)


def configure(player):
    if not Path("/usr/sbin/usbguard-daemon").is_file():
        raise ValueError("Install usbguard first")
    report = ready_inventory()
    policy = rules(report, choose(report, player))
    print(policy)
    if input("Apply this USB policy on the appliance? Type APPLY: ") != "APPLY":
        return False
    write(RULES, policy)
    write(CONFIG, DAEMON)
    write(DROPIN, SERVICE)
    run("systemctl", "daemon-reload")
    run("systemctl", "enable", "usbguard.service")
    run("systemctl", "restart", "usbguard.service")
    print(ready_inventory())
    controls = "CMS" if player else "SERVER Config and CMS"
    if input(f"Enable {controls} control for individual USB input devices? Type ENABLE: ") == "ENABLE":
        if __package__:
            from . import usb_controls
        else:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import usb_controls
        usb_controls.install(player)
    elif Path("/etc/systemd/system/fluxo-usb-input.service").is_file():
        run("systemctl", "disable", "--now", "fluxo-usb-input.service")
    return True


def configured():
    return (CONFIG.is_file() and CONFIG.read_text() == DAEMON
            and DROPIN.is_file() and DROPIN.read_text() == SERVICE
            and RULES.is_file() and RULES.read_text().splitlines()[-1:] == ["block"])


@contextlib.contextmanager
def storage():
    if not configured():
        raise ValueError("Configure the workshop USB policy before using CERT.")
    choices = []
    for number, action, attrs in devices(run(GUARD, "list-devices")):
        interfaces = attrs.get("with-interface", [])
        if any(x.startswith("08:") for x in interfaces):
            if action != "block" or interfaces != ["08:06:50"]:
                raise ValueError("Use one blocked USB mass storage device without additional interfaces.")
            choices.append(number)
    if len(choices) != 1:
        raise ValueError("Insert exactly one CERT drive.")
    number = choices[0]
    # Independent revocation also runs if the button service dies during mount.
    unit = "fluxo-cert-" + os.urandom(12).hex()
    run("systemd-run", "--unit="+unit, "--on-active=115s", "--timer-property=AccuracySec=1s",
        "--collect", GUARD, "block-device", number)
    try:
        run(GUARD, "allow-device", number)
        run("udevadm", "settle", "--timeout=5")
        yield
    finally:
        run(GUARD, "block-device", number)
        run("systemctl", "stop", unit+".timer")


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 1 or os.geteuid() != 0:
        raise SystemExit("Run as root, without arguments.")
    configure(Path(__file__).resolve().parent == Path("/usr/lib/fluxo-r1"))
