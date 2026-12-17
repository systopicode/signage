"""Opt-in, per-attachment USB input permissions. No policy edits or raw device paths."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import socketserver
import subprocess
import sys
import time

SOCKET = "/run/fluxo-usb/input.sock"
ALLOW = "Allow USB input"
BLOCK = "Block USB input"


def request(envelope=None):
    """Unprivileged clients can read the choices or forward a signed decision."""
    if not Path(SOCKET).is_socket():
        return None
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(3)
            client.connect(SOCKET)
            client.sendall(json.dumps(envelope).encode() + b"\n")
            with client.makefile("rb") as stream:
                return json.loads(stream.readline(8192))
    except (OSError, ValueError, RecursionError):
        return None


class Controls:
    def __init__(self, policy, authority, role, device):
        self.policy, self.authority = policy, authority
        self.role, self.device = role, device
        self.salt = secrets.token_bytes(32)
        self.spent = {}
        self.open = set()

    def choices(self):
        if not self.policy.configured():
            raise ValueError("Workshop policy required")
        found = {}
        report = self.policy.run(self.policy.GUARD, "list-devices")
        for number, action, attrs in self.policy.devices(report):
            interfaces = attrs.get("with-interface", [])
            port = attrs.get("via-port", [""])[0]
            model = attrs.get("id", [""])[0]
            digest = attrs.get("hash", [""])[0]
            # Never grant storage, hubs, network adapters or composite devices with other classes.
            if (not interfaces or not all(re.fullmatch("03:[0-9a-f]{2}:[0-9a-f]{2}", i) for i in interfaces)
                    or not re.fullmatch(r"[0-9]+-[0-9]+(?:[.][0-9]+)*", port) or len(port) > 24
                    or not re.fullmatch("[0-9a-f]{4}:[0-9a-f]{4}", model)
                    or not re.fullmatch("[A-Za-z0-9+/]{43}=", digest)):
                continue
            token = hashlib.sha256(self.salt + f"{number}:{port}:{digest}".encode()).hexdigest()
            if action != "block" and not (action == "allow" and token in self.open):
                continue  # never block the installer's permanent input devices
            found[number] = dict(role=self.role, port=port, model=model, instance=token,
                                 operation=ALLOW if action == "block" else BLOCK)
        self.open.intersection_update(row["instance"] for row in found.values())
        return found

    def handle(self, envelope):
        if envelope is None:
            return list(self.choices().values())[:12]
        order = self.authority.verify(envelope, self.device)
        now = time.time()
        self.spent = {k:v for k,v in self.spent.items() if v > now}
        uid = order.get("id")
        if (order.get("purpose") != "signage.maintenance" or order.get("action") != "signage.manage" or not isinstance(uid, str)
                or not re.fullmatch("[a-f0-9]{32}", uid) or uid in self.spent or len(self.spent) >= 32):
            raise ValueError("Invalid USB decision")
        for number, row in self.choices().items():
            if row != order.get("parameters") or order["expires"] <= time.time():
                continue
            self.spent[uid] = order["expires"]
            allow = row["operation"] == ALLOW
            self.policy.run(self.policy.GUARD, "allow-device" if allow else "block-device", number)
            if allow:
                self.open.add(row["instance"])
            else:
                self.open.discard(row["instance"])
            print(row["operation"], self.role, self.device, row["port"], uid, flush=True)
            return True
        raise ValueError("USB attachment changed")


def install(player):
    role = "PLAYER" if player else "SERVER"
    group = "signage" if player else "fluxo-cms"
    path = "/usr/lib/fluxo-r1" if player else "/usr/local/lib/fluxo-server/fluxo"
    if not Path(path, "usb_controls.py").is_file():
        raise ValueError("Install the device update before enabling CMS USB controls.")
    unit = Path("/etc/systemd/system/fluxo-usb-input.service")
    unit.write_text(f"""[Unit]
Description=fluxo signed USB input decisions
After=usbguard.service
PartOf=usbguard.service
BindsTo=usbguard.service
[Service]
Group={group}
RuntimeDirectory=fluxo-usb
RuntimeDirectoryMode=0750
ExecStart=/usr/bin/python3 -BI {path}/usb_controls.py {role}
PrivateTmp=yes
ProtectHome=yes
ProtectSystem=strict
NoNewPrivileges=yes
RestrictAddressFamilies=AF_UNIX
Restart=on-failure
[Install]
WantedBy=multi-user.target
""")
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "enable", "--now", unit.name], check=True)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import approval
    import usb_policy
    role = sys.argv[1]
    hostname = socket.gethostname()
    if role not in ("SERVER", "PLAYER") or not re.fullmatch("fluxo-[0-9]{4}", hostname):
        raise SystemExit("Device identity missing")
    controls = Controls(usb_policy, approval, role, hostname[-4:])

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(3)
            try:
                result = controls.handle(json.loads(self.rfile.readline(4096)))
            except (ValueError, KeyError, IndexError, TypeError, RecursionError, OSError, subprocess.SubprocessError):
                result = None
            self.wfile.write(json.dumps(result).encode() + b"\n")

    Path(SOCKET).unlink(missing_ok=True)
    with socketserver.UnixStreamServer(SOCKET, Handler) as service:
        os.chmod(SOCKET, 0o660)
        service.serve_forever()
