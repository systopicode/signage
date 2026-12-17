"""Per-device IPv4 egress. Only the local socket helper can save grants."""
import grp
import hashlib
import ipaddress
import json
import logging
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from . import host, player_admin
from .media import atomic_write, locked, read_regular

SOCKET = "/run/fluxo-internet.sock"
GRANTS = Path("/var/lib/fluxo-internet/grants.json")
STATE = host.DEVICE_STATUS.with_name("internet.json")
LOCK = STATE.with_suffix(".lock")
DISABLED = host.CONFIG / "internet-disabled"
KEY = re.compile(r"[a-f0-9]{64}")
# Exclude private, shared, link-local, special-use, test and multicast networks.
RESERVED = ("0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
            "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24", "192.168.0.0/16",
            "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/3")
LOG = logging.getLogger(__name__)


def snapshot():
    try:
        data = json.loads(read_regular(STATE, 128 * 1024))
        if not isinstance(data["grants"], dict) or not isinstance(data["available"], dict):
            return None
        if 0 <= time.monotonic() - data["updated"] < 90:
            return data
        return {"available": {}, "grants": data["grants"], "stale": True}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def request_change(key, enabled):
    if not isinstance(key, str) or not KEY.fullmatch(key) or type(enabled) is not bool:
        raise ValueError("Invalid device selection.")
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(8)
        client.connect(SOCKET)
        client.sendall(json.dumps([key, enabled]).encode() + b"\n")
        with client.makefile("rb") as stream:
            reply = stream.readline(256)
    if reply == b"stale\n":
        raise ValueError("Device changed or unavailable. Refresh the list and try again.")
    if reply != b"ok\n":
        raise OSError("Internet access could not be confirmed.")


def rules(active):
    commands = [f"flush set inet fluxo_server {name}"
                for name in ("internet_clients", "internet_replies", "protected_routes")]
    if active:
        # Also protect non-default routes, including publicly numbered customer LANs.
        routes = json.loads(host.run("ip", "-j", "-4", "route", "show", "table", "all",
                                     capture=True, timeout=2).stdout)
        if not routes or not isinstance(routes, list):
            raise ValueError("No routing information.")
        protected = set(RESERVED)
        for route in routes:
            dest = route.get("dst", "default")
            if dest not in ("default", "0.0.0.0/0"):
                protected.add(str(ipaddress.IPv4Network(dest)))
        for name, entries in (("protected_routes", sorted(protected)),
                              ("internet_clients", [f"{ip} . {mac}" for ip, mac in active.items()]),
                              ("internet_replies", active.keys())):
            commands.append(f"add element inet fluxo_server {name} {{ " + ", ".join(entries) + " }")
    return "\n".join(commands) + "\n"


def forwarding(site, enabled):
    value = "1" if enabled else "0"
    for interface in (site.lan, site.wan):
        path = Path("/proc/sys/net/ipv4/conf") / interface / "forwarding"
        if path.read_text().strip() != value:
            path.write_text(value + "\n")


def apply(site, active):
    # No forwarding before the entire nft transaction succeeds.
    try:
        host.run("nft", "-f", "-", input_text=rules(active), timeout=3)
    except (OSError, ValueError, subprocess.SubprocessError):
        forwarding(site, False)
        raise
    forwarding(site, bool(active))
    tags = "".join(f"{mac},set:fluxo-internet\n" for mac in sorted(set(active.values())))
    if not host.INTERNET_HOSTS.exists() or host.INTERNET_HOSTS.read_text() != tags:
        atomic_write(host.INTERNET_HOSTS, tags, 0o640, gid=grp.getgrnam("fluxo-dns").gr_gid)
        try:
            host.run("systemctl", "kill", "--signal=HUP", "fluxo-dns.service", timeout=2)
        except (OSError, subprocess.SubprocessError):
            # Leave a retry marker even if the last grant was removed.
            atomic_write(host.INTERNET_HOSTS, "# retry\n", 0o640, gid=grp.getgrnam("fluxo-dns").gr_gid)
            raise


def read_grants():
    try:
        data = json.loads(read_regular(GRANTS, 32768))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or len(data) > 256:
        raise ValueError("Invalid internet permissions.")
    for key, address in data.items():
        if not KEY.fullmatch(key) or not isinstance(address, str) or str(ipaddress.IPv4Address(address)) != address:
            raise ValueError("Invalid internet permission.")
    return data


def write_state(grants, **details):
    atomic_write(STATE, json.dumps(dict(grants=grants, **details)), 0o640,
                 gid=grp.getgrnam("fluxo-internet").gr_gid)


def withdraw_for_player(site, address):
    if site.mode == "isoliert" and (GRANTS.exists() or STATE.exists()):
        refresh(site, registered=address)


def site_disabled():
    try:
        DISABLED.lstat()
    except FileNotFoundError:
        return False
    return True


class InvalidSelection(ValueError):
    """Invalid admin input must not interrupt other devices."""


def refresh(site, change=None, *, registered=None):
    if site.mode != "isoliert":
        if change is not None:
            raise ValueError("Requires the isolated PLAYER LAN.")
        return []
    with locked(LOCK):
        grants = {}
        try:
            grants = read_grants()
            return sync_permissions(site, grants, change, registered)
        except InvalidSelection:
            raise
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            # Do not keep refreshing the previous rules after a failed check.
            try:
                write_state(grants, updated=-100, available={})
            finally:
                apply(site, {})
            raise


def sync_permissions(site, grants, change, registered):
    key, enabled = change or (None, False)
    if change is not None and (type(enabled) is not bool or not isinstance(key, str) or not KEY.fullmatch(key)):
        raise InvalidSelection("Invalid request.")
    # Revoke before discovery. Even a failed neighbour lookup or DHCP reload
    # must not bring a permission back on the next timer tick.
    if registered or (change is not None and not enabled):
        for saved, ip in list(grants.items()):
            if saved == key or ip == registered:
                del grants[saved]
                atomic_write(GRANTS, json.dumps(grants) + "\n")
                LOG.info("Internet revoked device=%s address=%s", saved[:12], ip)
    neighbors = json.loads(host.run("ip", "-j", "-4", "neigh", "show", "dev", site.lan,
                                    capture=True, timeout=2).stdout)
    if not isinstance(neighbors, list):
        raise ValueError("Invalid LAN status.")
    identities, fresh = {}, set()
    devices = player_admin.lan_devices(site, time.time(), neighbors, identities=identities, fresh=fresh)
    disabled = site_disabled()
    available = {}
    if not disabled:
        for ip, mac in identities.items():
            token = hashlib.sha256(f"{site.device_id}/{site.lan_address}/{ip}/{mac}".encode()).hexdigest()
            if token in grants and grants[token] != ip:
                raise ValueError("Inconsistent device address.")
            if ip in fresh or token in grants:
                available[token] = ip
    if enabled:
        if key not in available or (len(grants) >= 256 and key not in grants):
            raise InvalidSelection("Device is not eligible.")
        grants[key] = available[key]
    active = {ip: identities[ip] for token, ip in available.items() if grants.get(token) == ip}
    if change is not None or registered or grants or (host.INTERNET_HOSTS.exists() and host.INTERNET_HOSTS.stat().st_size):
        apply(site, active)
    # Publish names and matching selections together. A separate status poll
    # may still have the previous occupant of an address.
    write_state(grants, updated=time.monotonic(), devices=devices, available=available, disabled=disabled)
    if enabled:
        atomic_write(GRANTS, json.dumps(grants) + "\n")
        LOG.info("Internet enabled device=%s address=%s", key[:12], grants[key])
    return devices


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        key, enabled = json.loads(sys.stdin.buffer.readline(128))
        refresh(host.load_site(), (key, enabled))
    except InvalidSelection:
        print("stale")
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        LOG.exception("Failed to apply LAN permissions")
        print("failed")
    else:
        print("ok")
