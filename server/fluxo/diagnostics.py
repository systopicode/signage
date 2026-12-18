"""Lokale Betriebsprüfungen für den regelmäßig erneuerten Statusbericht."""
import json
import logging
import re
import subprocess
from pathlib import Path

from . import host, lan_access
from .media import active_version

CERT_BUTTON_READY = Path("/run/fluxo-zert/ready")
CONTACT = re.compile(re.escape(host.PLAYER_CONTACT_PATH) +
                     r"([0-9]{4})(?:\?display=([0-9]{1,5})x([0-9]{1,5})@([0-9]{4,7}))?"
                     r"(?:(?:\?|&)playback=(local|website))?")


def command(*args):
    try:
        result = host.run(*args, capture=True, check=False, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def listeners():
    sockets = set()
    for line in command("ss", "-H", "-lntu").splitlines():
        protocol, _, _, _, local, *_ = line.split()
        address, _, port = local.rpartition(":")
        sockets.add((protocol, port, address.split("%", 1)[0]))
    return sockets


def config_matches(filename, expected):
    try:
        actual = (host.CONFIG / filename).read_text()
    except OSError:
        return False
    if filename == "Caddyfile":
        # Older installations rendered the same Caddyfile with four spaces per indent.
        return actual.expandtabs(4) == expected.expandtabs(4)
    return actual == expected


def caddy_matches(site):
    try:
        relay = json.loads((host.CONFIG / "relay.json").read_text())
        token = (relay["client"]["token"]["hmac_secret_key"]
                 if relay.get("uni_sse", {}).get("enabled") is True else None)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    return config_matches("Caddyfile", host.caddy_config(site, relay_secret=token))


def firewall_loaded():
    ruleset = command("nft", "-j", "list", "table", "inet", "fluxo_server")
    if not ruleset:
        return False
    chains = {item["chain"].get("hook"): item["chain"].get("policy")
              for item in json.loads(ruleset)["nftables"] if "chain" in item}
    return chains.get("input") == chains.get("forward") == "drop"


def ip_forwarding_disabled():
    return all(command("/usr/sbin/sysctl", "-n", setting) == "0" for setting in
               ("net.ipv4.ip_forward", "net.ipv6.conf.all.forwarding"))


def device_internet_locked(site):
    """Verify the optional site lock, stored permissions and real forwarding state."""
    if site.mode != "isoliert":
        return False
    try:
        state = lan_access.snapshot()
        if (not lan_access.site_disabled() or not state or not state.get("disabled")
                or state["grants"] or lan_access.read_grants()):
            return False
        if not config_matches("firewall.nft", host.firewall(site)) or not firewall_loaded():
            return False
        for interface in ("all", site.lan, site.wan):
            for family in ("ipv4", "ipv6"):
                path = Path("/proc/sys/net") / family / "conf" / interface / "forwarding"
                if path.read_text().strip() != "0":
                    return False
        table = json.loads(command("nft", "-j", "list", "table", "inet", "fluxo_server"))
        sets = {row["set"]["name"]: row["set"] for row in table["nftables"] if "set" in row}
        return all(not sets[name].get("elem") for name in ("internet_clients", "internet_replies"))
    except (OSError, KeyError, TypeError, ValueError):
        return False


def adb_listener_local(sockets):
    return bool(sockets) and all(address in ("127.0.0.1", "[::1]")
                                 for protocol, port, address in sockets if protocol == "tcp" and port == "5037")


def https_health(site, name):
    return command(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "2",
        "--cacert", str(host.CA), "--resolve", f"{name}:443:{site.lan_ip}",
        f"https://{name}/.well-known/fluxo-health",
    ) == "ok"


def service_active(unit):
    return command("systemctl", "is-active", unit) == "active"


def refresh_vpn_endpoint(site, now):
    """Retry DNS only for a stale, configured peer. Never cycle the interface."""
    marker = host.DEVICE_STATUS.with_name("vpn-endpoint-retry")
    try:
        if marker.exists() and 0 <= now - marker.stat().st_mtime < 300:
            return
        marker.touch()
        host.run("wg", "set", "fluxo", "peer", site.vpn_public_key, "endpoint",
                 site.vpn_endpoint, capture=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        logging.warning("Maintenance VPN endpoint refresh deferred")


def wireguard_state(site, now):
    if not site.vpn_enabled:
        return "inactive"
    if not service_active("wg-quick@fluxo"):
        return "disconnected"
    interface = command("ip", "-o", "link", "show", "dev", site.wan)
    routes = command("ip", "-j", "-4", "route", "show", "default", "table", "main")
    default_route = next(iter(json.loads(routes or "[]")), {})
    if "LOWER_UP" not in interface or default_route.get("dev") != site.wan:
        return "disconnected"
    for line in command("wg", "show", "fluxo", "latest-handshakes").splitlines():
        key, timestamp = line.split()
        handshake = int(timestamp)
        if key != site.vpn_public_key:
            continue
        if handshake > 0 and 0 <= now - handshake <= 180:
            return "connected"
        if handshake == 0 or now - handshake > 180:
            refresh_vpn_endpoint(site, now)
        break
    return "disconnected"


def player_contacts(now, log_path=None):
    log = log_path or host.PLAYER_CONTACT_LOG
    latest = {}
    for path in [*log.parent.glob(f"{log.stem}-*{log.suffix}"), log]:
        try:
            with path.open("rb") as stream:
                size = stream.seek(0, 2)
                stream.seek(max(0, size - 128 * 1024))
                data = stream.read(128 * 1024)
        except OSError:
            continue
        for line in data.splitlines():
            try:
                entry = json.loads(line)
                seen = int(entry["ts"])
                match = CONTACT.fullmatch(entry["request"]["uri"])
                if match and entry["status"] == 204 and 0 <= now - seen <= 120:
                    number, width, height, refresh, playback = match.groups()
                    if width is not None:
                        width, height, refresh = int(width), int(height), int(refresh)
                        if not (1 <= width <= 16384 and 1 <= height <= 16384 and 1000 <= refresh <= 1000000):
                            continue
                    if seen >= latest.get(number, {}).get("last_seen", 0):
                        contact = {"id": number, "last_seen": seen}
                        if width is not None:
                            contact["display"] = {"width": width, "height": height, "refresh_millihertz": refresh}
                        if playback is not None:
                            contact["playback"] = playback
                        latest[number] = contact
            except (ValueError, KeyError, TypeError, OverflowError):
                continue
    return [latest[number] for number in sorted(latest)]


def content_version():
    try:
        version = json.loads((host.CMS_SITE / "current.json").read_text())["version"]
        if type(version) is int and version > 0:
            return f"CMS v{version}"
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return active_version(host.CONTENT)


def cms_delivery_state():
    if not (host.CMS_CONFIG.is_file() or host.CMS_PAIRED_CONFIG.is_file()):
        return "unconfigured"
    return "running" if service_active(host.CMS_UNIT) else "stopped"


def collect(site):
    sockets = listeners()

    def binds(protocol, port):
        return {address for kind, number, address in sockets if kind == protocol and number == port}

    lan = command("ip", "-o", "-4", "address", "show", "dev", site.lan)
    https_addresses = {site.lan_ip}
    vpn_https = site.vpn_https or (
        site.vpn_enabled and host.LEGACY_VPN_HTTPS_FIREWALL.is_file()
        and binds("tcp", "443") == {site.lan_ip, site.vpn_address}
    )
    if vpn_https:
        https_addresses.add(site.vpn_address)
    https = (service_active("fluxo-web") and binds("tcp", "443") == https_addresses
             and (not vpn_https or service_active(host.VPN_HTTPS_SOCKET.name))
             and caddy_matches(site)
             and host.CA.is_file() and all(https_health(site, name) for name in site.https_names))
    relay = (service_active("fluxo-relay") and binds("tcp", "8100") == {"127.0.0.1"}
             and binds("tcp", "8101") == {"127.0.0.1"} and command(
                 "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "2",
                 "--output", "/dev/null", "--write-out", "%{http_code}", "http://127.0.0.1:8101/health",
             ) == "200")
    checks = {
        "lan": service_active("fluxo-lan") and set(re.findall(r"\binet (\S+)", lan)) == {site.lan_address},
        "https": https,
        "relay": relay,
        "firewall": (service_active("fluxo-firewall") and firewall_loaded()
                     and config_matches("firewall.nft", host.firewall(site))),
        "certificate_button": service_active("fluxo-zert") and CERT_BUTTON_READY.is_file(),
    }
    if site.mode == "isoliert":
        dns = service_active("fluxo-dns") and config_matches("dnsmasq.conf", host.dns_config(site))
        checks["dhcp"] = dns and bool(binds("udp", "67"))
        checks["dns"] = dns and all(
            {address for address in binds(protocol, "53") if ":" not in address} == {site.lan_ip}
            for protocol in ("udp", "tcp")
        )
        checks["mdns"] = (service_active("fluxo-mdns") and bool(binds("udp", "5353"))
                          and config_matches("mdns.env", host.mdns_config(site)))
    return {
        "checks": {name: "ok" if value else "fault" for name, value in checks.items()},
        "content_version": content_version(),
        "cms_delivery": cms_delivery_state(),
        "lan_mode": site.mode,
        "wan_maintenance": host.wan_setup_open(site),
    }
