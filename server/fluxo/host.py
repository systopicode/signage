"""Dateien und Dienste des Fluxo Server. Alle Änderungen betreffen nur die Appliance."""
import hashlib
import ipaddress
import json
import os
import re
import secrets
import subprocess
import tarfile
import tempfile
import urllib.request
from html import escape
from pathlib import Path
from string import Template

from . import __version__
from .config import Site
from .media import atomic_write

CONFIG = Path("/etc/fluxo-server")
DATA = Path("/var/lib/fluxo-server")
CONTENT = DATA / "content"
DEVICE_PAGE = DATA / "device" / "status.html"
DEVICE_STATUS = Path("/run/fluxo-status/status.json")
STATUS_TIMER = "fluxo-status.timer"
CA = DATA / "caddy" / "data" / "caddy" / "pki" / "authorities" / "local" / "root.crt"
CENTRIFUGO = Path("/usr/local/lib/fluxo-server/bin/centrifugo")
CENTRIFUGO_VERSION = "6.9.7"
WG_CONFIG = Path("/etc/wireguard/fluxo.conf")
UNITS = ("fluxo-firewall", "fluxo-lan", "fluxo-dns", "fluxo-relay", "fluxo-web", "fluxo-zert")
PACKAGES = (
    "ca-certificates", "caddy", "curl", "dnsmasq-base", "dosfstools", "fdisk", "iproute2",
    "iputils-ping", "kmod", "nftables", "python3-evdev", "util-linux", "wireguard-tools",
)
FACTORY_DEBIAN_MIRROR = re.compile(
    r"^([ \t]*deb(?:-src)?(?:[ \t]+\[[^\]\n]*\])?[ \t]+)"
    r"https://mirrors\.aliyun\.com/(?=debian(?:-security)?[ \t])",
    re.MULTILINE,
)


def run(*command, capture=False, check=True, input_text=None, timeout=None, env=None):
    if capture:
        return subprocess.run(command, text=True, capture_output=True, check=check,
                              input=input_text, timeout=timeout, env=env)
    return subprocess.run(command, text=True, check=check, input=input_text,
                          timeout=timeout, env=env)


def out(*command, input_text=None):
    return run(*command, capture=True, input_text=input_text).stdout.strip()


def service_active(unit):
    return run("systemctl", "is-active", "--quiet", unit, capture=True, check=False).returncode == 0


def load_site():
    path = CONFIG / "site.json"
    if not path.is_file():
        raise ValueError("Der Server ist noch nicht eingerichtet. Starte: sudo fluxo-server install")
    return Site(**json.loads(path.read_text())).verify()


def initial_site():
    return load_site() if (CONFIG / "site.json").is_file() else None


def hosts_for_hostname(contents, previous_name, name):
    lines = contents.splitlines()
    for index, line in enumerate(lines):
        entry, marker, comment = line.partition("#")
        fields = entry.split()
        if fields[:1] == ["127.0.1.1"]:
            aliases = [alias for alias in fields[1:] if alias not in {previous_name, name}]
            lines[index] = "127.0.1.1\t" + " ".join([name, *aliases])
            if marker:
                lines[index] += " " + marker + comment
            break
    else:
        lines.append(f"127.0.1.1\t{name}")
    return "\n".join(lines) + "\n"


def set_hostname(name):
    hosts = Path("/etc/hosts")
    current = hosts.read_text()
    updated = hosts_for_hostname(current, out("hostname"), name)
    if updated != current:
        atomic_write(hosts, updated, hosts.stat().st_mode & 0o777)
    run("hostnamectl", "set-hostname", name)


def ethernet_names():
    return sorted(item.name for item in Path("/sys/class/net").iterdir()
                  if (item / "device").exists() and (item / "type").read_text().strip() == "1"
                  and not (item / "wireless").exists())


def routes():
    return json.loads(out("ip", "-j", "-4", "route", "show", "table", "main"))


def default_wan():
    return next((route.get("dev", "") for route in routes() if route.get("dst") == "default"), "")


def verify_host():
    if os.uname().sysname != "Linux":
        raise ValueError("Install und Betrieb gehören auf den NanoPi mit Debian und systemd.")
    release = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
    if release.get("ID", "").strip('"') != "debian" or release.get("VERSION_ID", "").strip('"') != "13":
        raise ValueError("Erwartet wird FriendlyELEC Debian 13 Core (ARM64).")
    compatible = Path("/proc/device-tree/compatible")
    if os.uname().machine != "aarch64" or not compatible.exists() or b"nanopi-r3s" not in compatible.read_bytes():
        raise ValueError("Dieser Installer ist für den NanoPi R3S-LTS mit ARM64 vorgesehen.")
    if not Path("/run/systemd/system").is_dir():
        raise ValueError("Das System muss mit systemd gestartet sein.")


def verify_network(site, previous):
    ports = ethernet_names()
    if site.wan not in ports or site.lan not in ports:
        raise ValueError(f"WAN und LAN müssen vorhandene Ethernet-Ports sein: {', '.join(ports)}.")
    if previous and (previous.lan, previous.wan, previous.lan_address) != (site.lan, site.wan, site.lan_address):
        raise ValueError("Port- und LAN-IP-Wechsel sind beim erneuten Installationslauf nicht vorgesehen.")
    for route in routes():
        dest = route.get("dst", "default")
        if route.get("dev") != site.lan and dest != "default":
            if ipaddress.IPv4Network(dest, strict=False).overlaps(site.subnet):
                raise ValueError(f"LAN-Subnetz überschneidet sich mit der vorhandenen Route {dest}.")
    addresses = json.loads(out("ip", "-j", "-4", "addr", "show", "dev", site.lan))
    existing = {info["local"] for item in addresses for info in item.get("addr_info", [])}
    if existing - {site.lan_ip}:
        raise ValueError(f"{site.lan} hat bereits IPv4-Adressen: {', '.join(sorted(existing))}. "
                         "Bitte die Portzuordnung und das bisherige LAN-Profil prüfen.")
    if default_wan() != site.wan:
        raise ValueError("Der angegebene WAN-Port braucht vor der Installation die Standardroute.")
    if service_active("networking.service"):
        configs = [Path("/etc/network/interfaces"), *Path("/etc/network/interfaces.d").glob("*")]
        for path in configs:
            if path.is_file():
                for line in path.read_text().splitlines():
                    if line.split()[:3] == ["iface", site.lan, "inet"]:
                        raise ValueError(f"{site.lan} wird in {path} bereits durch ifupdown konfiguriert.")


def prepare_lan(site):
    if service_active("NetworkManager"):
        atomic_write(Path("/etc/NetworkManager/conf.d/90-fluxo-lan.conf"),
                     f"[device-fluxo-lan]\nmatch-device=interface-name:{site.lan}\nmanaged=0\n", 0o644)
        run("nmcli", "general", "reload", "conf")
        run("nmcli", "device", "set", site.lan, "managed", "no")
    if service_active("systemd-networkd"):
        atomic_write(Path("/etc/systemd/network/00-fluxo-lan.network"),
                     f"[Match]\nName={site.lan}\n\n[Link]\nUnmanaged=yes\n", 0o644)
        run("networkctl", "reload")


def dns_config(site):
    return "\n".join((
        f"interface={site.lan}", "except-interface=lo", f"listen-address={site.lan_ip}",
        "bind-dynamic", "no-resolv", "no-hosts", "domain-needed",
        "user=fluxo-dns", "group=fluxo-dns",
        f"host-record={','.join(site.names)},{site.lan_ip}",
        f"dhcp-range={site.pool_first},{site.pool_last},{site.subnet.netmask},12h",
        "dhcp-option=option:router", f"dhcp-option=option:dns-server,{site.lan_ip}",
        f"dhcp-leasefile={DATA / 'dhcp' / 'leases'}", "",
    ))


def caddy_config(site, content=CONTENT, device_page=DEVICE_PAGE, device_status=DEVICE_STATUS):
    names = ", ".join(f"https://{name}" for name in site.names)
    return f"""{{
    admin off
    auto_https disable_redirects
    skip_install_trust
}}
{names} {{
    bind {site.lan_ip}
    tls internal
    handle /.well-known/fluxo-health {{
        respond "ok" 200
    }}
    @device_page path /status.html /.well-known/fluxo-device
    handle @device_page {{
        root * {device_page.parent}
        rewrite * /{device_page.name}
        header Cache-Control "no-store"
        file_server
    }}
    handle /.well-known/fluxo-device-status {{
        root * {device_status.parent}
        rewrite * /status.json
        header Cache-Control "no-store"
        file_server
    }}
    @relay path /connection/websocket /connection/websocket/
    handle @relay {{
        rewrite * /connection/websocket
        reverse_proxy 127.0.0.1:8100
    }}
    handle {{
        root * {content / 'current'}
        file_server
    }}
}}
"""


def device_page_html(site, template):
    return Template(template.read_text()).substitute(
        label=escape(site.label or site.name),
        device_id=escape(site.device_id),
        hostname=escape(site.name),
        alias=escape(site.alias or "–"),
        software_version=escape(__version__),
    )


def relay_config(site, keys):
    return json.dumps({
        "http_server": {"address": "127.0.0.1", "port": 8100,
                        "internal_address": "127.0.0.1", "internal_port": "8101"},
        "health": {"enabled": True},
        "client": {"allowed_origins": [f"https://{name}" for name in site.names],
                   "token": {"hmac_secret_key": keys["token"]}},
        "http_api": {"key": keys["api"]},
        "channel": {"namespaces": [{"name": "control"}, {"name": "state"}]},
    }, indent=2) + "\n"


def firewall(site):
    ssh = ""
    if site.setup_ssh:
        family = "ip" if ipaddress.ip_address(site.setup_ssh).version == 4 else "ip6"
        ssh = f'        iifname "{site.wan}" {family} saddr {site.setup_ssh} tcp dport 22 accept\n'
    dns = ""
    if site.mode == "isoliert":
        dns = f'''        iifname "{site.lan}" ip protocol udp udp sport 68 udp dport 67 accept
        iifname "{site.lan}" ip saddr {site.subnet} udp dport 53 accept
        iifname "{site.lan}" ip saddr {site.subnet} tcp dport 53 accept
'''
    return f"""add table inet fluxo_server
flush table inet fluxo_server
table inet fluxo_server {{
    chain input {{
        type filter hook input priority filter; policy drop;
        iifname "lo" accept
        ct state established,related accept
        ct state invalid drop
        iifname "{site.wan}" ip protocol udp udp sport 67 udp dport 68 accept
        iifname "{site.wan}" ip6 nexthdr ipv6-icmp icmpv6 type {{ nd-router-advert, nd-neighbor-solicit, nd-neighbor-advert }} accept
{ssh}{dns}        iifname "{site.lan}" ip saddr {site.subnet} tcp dport 443 accept
        iifname "{site.lan}" ip saddr {site.subnet} icmp type echo-request accept
        iifname "fluxo" tcp dport 22 accept
        iifname "fluxo" icmp type echo-request accept
    }}
    chain forward {{
        type filter hook forward priority filter; policy drop;
    }}
}}
"""


def wireguard_config(site, private_key):
    return f"""[Interface]
PrivateKey = {private_key}
Address = {site.vpn_address}/32

[Peer]
PublicKey = {site.vpn_public_key}
Endpoint = {site.vpn_endpoint}
AllowedIPs = {site.vpn_gateway}/32
PersistentKeepalive = 25
"""


def download(url, target):
    with urllib.request.urlopen(url, timeout=35) as response, target.open("wb") as stream:
        while chunk := response.read(1024 * 1024):
            stream.write(chunk)


def install_relay():
    if CENTRIFUGO.is_file() and CENTRIFUGO_VERSION in out(str(CENTRIFUGO), "version"):
        return
    version = CENTRIFUGO_VERSION
    base = f"https://github.com/centrifugal/centrifugo/releases/download/v{version}"
    filename = f"centrifugo_{version}_linux_arm64.tar.gz"
    with tempfile.TemporaryDirectory(prefix="fluxo-relay-") as work:
        work = Path(work)
        archive, sums = work / filename, work / "checksums.txt"
        download(f"{base}/{filename}", archive)
        download(f"{base}/centrifugo_{version}_checksums.txt", sums)
        expected = [item.split()[0].lower() for item in sums.read_text().splitlines()
                    if len(item.split()) == 2 and item.split()[1].lstrip("*") == filename]
        with archive.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if expected != [actual]:
            raise ValueError("SHA-256 von Centrifugo stimmt nicht mit der Herstellerdatei überein.")
        with tarfile.open(archive, "r:gz") as bundle:
            members = [item for item in bundle.getmembers()
                       if item.name.removeprefix("./") == "centrifugo" and item.isfile()]
            if len(members) != 1:
                raise ValueError("Das Centrifugo-Archiv enthält kein eindeutiges Programm.")
            with bundle.extractfile(members[0]) as stream:
                atomic_write(CENTRIFUGO, stream.read(), 0o755)
    run(str(CENTRIFUGO), "version")


def configure_debian_mirror(sources=Path("/etc/apt/sources.list")):
    if not sources.is_file() or sources.is_symlink():
        return
    original = sources.read_text()
    updated = FACTORY_DEBIAN_MIRROR.sub(r"\g<1>https://deb.debian.org/", original)
    if updated == original:
        return
    mode = sources.stat().st_mode & 0o777
    backup = sources.with_name(sources.name + ".friendlyelec")
    if not backup.exists():
        atomic_write(backup, original, mode)
    atomic_write(sources, updated, mode)
    print(f"Debian-Paketquellen auf deb.debian.org umgestellt. Sicherung: {backup}", flush=True)


def install_dependencies():
    if service_active("caddy") or service_active("dnsmasq"):
        raise ValueError("Ein bestehender Caddy- oder dnsmasq-Dienst ist aktiv. Erwartet wird ein frischer NanoPi.")
    # Das Debian-Paket soll vor dem Schreiben der Fluxo-Konfiguration
    # keinen eigenen Webdienst mit Default-Konfiguration öffnen.
    run("systemctl", "mask", "caddy.service")
    configure_debian_mirror()
    env = os.environ | {"DEBIAN_FRONTEND": "noninteractive"}
    run("apt-get", "update", env=env)
    run("apt-get", "install", "-y", "--no-install-recommends", *PACKAGES, env=env)
    for name in ("caddy", "fluxo-relay", "fluxo-dns"):
        if run("id", "-u", name, capture=True, check=False).returncode:
            run("useradd", "--system", "--user-group", "--no-create-home",
                "--shell", "/usr/sbin/nologin", name)
    install_relay()


def ensure_private_key():
    path = CONFIG / "wireguard.key"
    if not path.is_file():
        atomic_write(path, out("wg", "genkey") + "\n")
    return path.read_text().strip()


def relay_keys():
    path = CONFIG / "relay-secrets.json"
    if not path.is_file():
        atomic_write(path, json.dumps({"token": secrets.token_hex(32), "api": secrets.token_hex(24)}))
    return json.loads(path.read_text())


def persist_vpn(site, private_key):
    if site.vpn_enabled:
        run("modprobe", "wireguard")
        atomic_write(WG_CONFIG, wireguard_config(site, private_key))
        run("systemctl", "enable", "wg-quick@fluxo.service")
        run("systemctl", "restart", "wg-quick@fluxo.service")
    elif WG_CONFIG.is_file():
        run("systemctl", "disable", "--now", "wg-quick@fluxo.service")
        WG_CONFIG.unlink()


def write_runtime(site, previous, static):
    DATA.mkdir(parents=True, exist_ok=True, mode=0o755)
    CONTENT.mkdir(exist_ok=True, mode=0o755)
    caddy_home = DATA / "caddy"
    caddy_home.mkdir(exist_ok=True, mode=0o750)
    run("chown", "caddy:caddy", str(caddy_home))
    if site.mode == "isoliert":
        dhcp_home = DATA / "dhcp"
        dhcp_home.mkdir(exist_ok=True, mode=0o750)
        run("chown", "fluxo-dns:fluxo-dns", str(dhcp_home))
    stage = CONFIG / "staging"
    stage.mkdir(exist_ok=True, mode=0o700)
    artifacts = {
        "Caddyfile": caddy_config(site),
        "relay.json": relay_config(site, relay_keys()),
        "firewall.nft": firewall(site),
        "dnsmasq.conf": dns_config(site) if site.mode == "isoliert" else "",
    }
    for name, body in artifacts.items():
        atomic_write(stage / name, body)
    run("nft", "-c", "-f", str(stage / "firewall.nft"))
    run("caddy", "validate", "--adapter", "caddyfile", "--config", str(stage / "Caddyfile"),
        env=os.environ | {"XDG_DATA_HOME": str(stage / "caddy-validate")})
    run(str(CENTRIFUGO), "checkconfig", "-c", str(stage / "relay.json"))
    if site.mode == "isoliert":
        run("dnsmasq", "--test", f"--conf-file={stage / 'dnsmasq.conf'}")
    page = device_page_html(site, static / "status.html")
    atomic_write(DEVICE_PAGE, page, 0o644)
    prepare_lan(site)
    for name, body in artifacts.items():
        atomic_write(CONFIG / name, body, 0o640)
    run("chgrp", "caddy", str(CONFIG / "Caddyfile"))
    run("chgrp", "fluxo-relay", str(CONFIG / "relay.json"))
    unit_files = [f"{unit}.service" for unit in UNITS] + ["fluxo-status.service", STATUS_TIMER]
    for filename in unit_files:
        atomic_write(Path("/etc/systemd/system") / filename,
                     (static / "systemd" / filename).read_bytes(), 0o644)
    atomic_write(CONFIG / "site.json", site.json())
    set_hostname(site.name)
    run("systemctl", "daemon-reload")
    for unit in UNITS:
        if unit == "fluxo-dns" and site.mode == "kundennetz":
            if previous and previous.mode == "isoliert":
                run("systemctl", "disable", "--now", unit)
            continue
        run("systemctl", "enable", unit)
        run("systemctl", "restart", unit)
    run("systemctl", "enable", "--now", STATUS_TIMER)
    run("systemctl", "start", "fluxo-status.service")
