#!/usr/bin/env python3
"""Create a pinned SSH profile for a Fluxo maintenance computer."""
import argparse
import base64
import hashlib
import ipaddress
import re
import subprocess
import sys
from pathlib import Path


def ssh_public_key(path, fingerprint):
    fields = path.read_text(encoding="ascii").strip().split()
    if len(fields) < 2 or fields[0] != "ssh-ed25519":
        raise ValueError("Provide the server's public Ed25519 host key.")
    data = base64.b64decode(fields[1], validate=True)
    if len(data) != 51 or not data.startswith(b"\0\0\0\x0bssh-ed25519\0\0\0\x20"):
        raise ValueError("Invalid Ed25519 host key.")
    actual = "SHA256:" + base64.b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
    if actual != fingerprint:
        raise ValueError("Host key fingerprint does not match the device handover.")
    return " ".join(fields[:2])


def write_private(path, content):
    import os

    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        if path.is_symlink() or path.read_text(encoding="ascii") != content:
            raise ValueError(f"{path} already contains different settings.")
    else:
        with os.fdopen(fd, "w", encoding="ascii", newline="\n") as stream:
            stream.write(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device", help="for example fluxo-1001")
    parser.add_argument("--hub-ip", type=ipaddress.IPv4Address, required=True)
    parser.add_argument("--ssh-port", type=int, required=True)
    parser.add_argument("--host-key", type=Path, required=True)
    parser.add_argument("--fingerprint", required=True, help="expected SSH fingerprint from the device handover")
    parser.add_argument("--directory", type=Path, default=Path.home() / ".ssh" / "fluxo-maintenance")
    parser.add_argument("--browser-ca", type=Path, help="also configure Safari with this public site CA")
    parser.add_argument("--browser-fingerprint", help="expected site CA SHA-256 from the device handover")
    parser.add_argument("--browser-alias", help="also trust the site's existing .local alias on the Player LAN")
    args = parser.parse_args()
    try:
        if args.browser_alias and not args.browser_ca:
            raise ValueError("--browser-alias requires --browser-ca and --browser-fingerprint.")
        if bool(args.browser_ca) != bool(args.browser_fingerprint):
            raise ValueError("Provide both --browser-ca and --browser-fingerprint for Safari setup.")
        if args.browser_ca and sys.platform != "darwin":
            raise ValueError("The integrated Safari setup is for macOS.")
        if not re.fullmatch(r"fluxo-[0-9]{4}", args.device) or not 1 <= args.ssh_port <= 65535:
            raise ValueError("Use a Fluxo device name and a valid maintenance relay port.")
        key = ssh_public_key(args.host_key, args.fingerprint)
        output = args.directory.expanduser().resolve()
        output.mkdir(parents=True, mode=0o700, exist_ok=True)
        host_keys = output / f"{args.device}.known_hosts"
        config = output / f"{args.device}.conf"
        path = host_keys.as_posix()
        if not path.isascii() or re.search(r'["\x00-\x1f%\\$]', path):
            raise ValueError("Use an ASCII output directory without SSH configuration metacharacters.")
        write_private(host_keys, f"{args.device} {key}\n")
        write_private(config, f"""Host {args.device}
    HostName {args.hub_ip}
    Port {args.ssh_port}
    User {args.device}
    HostKeyAlias {args.device}
    UserKnownHostsFile "{path}"
    StrictHostKeyChecking yes
    ForwardAgent no
""")
        print(f'Activate the maintenance tunnel in WireGuard, then run:\n  ssh -F "{config}" {args.device}')
        if args.browser_ca:
            helper = Path(__file__).with_name("setup-status-macos.sh").resolve()
            command = ["sudo", "sh", str(helper), f"{args.device}.local", str(args.hub_ip),
                       str(args.browser_ca.expanduser().resolve(strict=True)), args.browser_fingerprint]
            if args.browser_alias:
                command.append(args.browser_alias)
            subprocess.run(command, check=True)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Fluxo maintenance setup: {error}\n")


if __name__ == "__main__":
    main()
