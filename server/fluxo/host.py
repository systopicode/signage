"""Dateien und Dienste des fluxo SERVER. Alle Änderungen betreffen nur die Appliance."""
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import quote

from . import __version__
from .config import Site
from .media import atomic_write
from .theme import config_template

CONFIG = Path("/etc/fluxo-server")
DATA = Path("/var/lib/fluxo-server")
CONTENT = DATA / "content"
CMS_SITE = Path("/var/lib/fluxo-cms/site")
CMS_CONFIG = CONFIG / "cms-agent.json"
CMS_UNIT = "fluxo-cms-agent.service"
CMS_PAIRED_CONFIG = CMS_SITE.parent / "connection" / "agent.json"
CMS_PAIR_SOCKET = Path("/run/fluxo-cms-pair.sock")
CMS_PAIR_UNITS = ("fluxo-cms-pair.socket", "fluxo-cms-pair@.service", "fluxo-cms-agent.path",
                  "fluxo-disconnect.socket", "fluxo-disconnect@.service")
DISCONNECT_SOCKET = Path("/run/fluxo-disconnect.sock")
DEVICE_PAGE = DATA / "device" / "status.html"
DEVICE_STATUS = Path("/run/fluxo-status/status.json")
PLAYER_SETTINGS_ROUTES = DEVICE_STATUS.with_name("player-settings.json")
DHCP_LEASES = DATA / "dhcp" / "leases"
INTERNET_HOSTS = DEVICE_STATUS.with_name("internet.hosts")
INTERNET_UNITS = ("fluxo-internet.socket", "fluxo-internet@.service")
PLAYER_CONTACT_LOG = Path("/run/fluxo-web/player-contact.jsonl")
PLAYER_CONTACT_PATH = "/.well-known/fluxo-player-contact/"
PLAYER_SETTINGS_PORT = 8766
PLAYER_SETTINGS_HTTPS_PORT = 8443
PLAYER_EGRESS_PORT = 8444
PLAYER_SETTINGS_UNIT = "fluxo-player-settings.service"
CONFIG_URL_PATH = "/config/"
SYSTEMD = Path("/etc/systemd/system")
STATUS_TIMER = "fluxo-status.timer"
TLS_CLOCK_SERVICE = "fluxo-tls-clock.service"
TLS_CLOCK_TIMER = "fluxo-tls-clock.timer"
WAN_SETUP_TABLE = ("inet", "fluxo_server", "wan_setup_ipv4")
WAN_SETUP_MINUTES = 30
CA = DATA / "caddy" / "data" / "caddy" / "pki" / "authorities" / "local" / "root.crt"
CENTRIFUGO = Path("/usr/local/lib/fluxo-server/bin/centrifugo")
CENTRIFUGO_VERSION = "6.10.5"
CENTRIFUGO_SHA256 = "9a0efd2e1dc152c696faf0d57635a42730891bf71e6934b817b3e0d09a5b6817"
ZEROCONF_VERSION = "0.154.1"
ZEROCONF_LIBRARY = Path("/usr/local/lib/fluxo-server") / f"zeroconf-{ZEROCONF_VERSION}"
ZEROCONF_WHEEL = ("https://files.pythonhosted.org/packages/b5/6c/"
                 "2ae812998bfc4c6ea1974e1208c12ecbf1f5bc15c3c41d3fa22d35b95a46/"
                 f"zeroconf-{ZEROCONF_VERSION}-cp313-cp313-manylinux2014_aarch64"
                 ".manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl")
ZEROCONF_SHA256 = "658d922f117d5574d5e62613df1f7b34e1c607d5a734e16c0e3fa106e1faa40b"
WG_CONFIG = Path("/etc/wireguard/fluxo.conf")
WG_SERVICE_OVERRIDE = Path("/etc/systemd/system/wg-quick@fluxo.service.d/90-fluxo.conf")
LEGACY_VPN_HTTPS_FIREWALL = Path("/etc/systemd/system/fluxo-firewall.service.d/80-vpn-https.conf")
VPN_HTTPS_SOCKET = Path("/etc/systemd/system/fluxo-vpn-https.socket")
VPN_HTTPS_SERVICE = VPN_HTTPS_SOCKET.with_suffix(".service")
VPN_SETTINGS_SOCKET = VPN_HTTPS_SOCKET.with_name("fluxo-vpn-player-settings.socket")
VPN_SETTINGS_SERVICE = VPN_SETTINGS_SOCKET.with_suffix(".service")
# A WireGuard-bound socket starts after normal services, not during sockets.target.
VPN_SOCKET_BOOT = """DefaultDependencies=no
Conflicts=shutdown.target
Before=shutdown.target
"""
SETTINGS_FIREWALL = Path("fluxo-firewall.service.d/85-player-settings-https.conf")
WG_START_POLICY = """[Service]
Environment=WG_ENDPOINT_RESOLUTION_RETRIES=3
TimeoutStartSec=30s
Restart=on-failure
RestartSec=30s
"""
JOURNAL_CONFIG = Path("/etc/systemd/journald.conf.d/60-fluxo-retention.conf")
JOURNAL_RETENTION = """[Journal]
SystemMaxUse=64M
SystemKeepFree=128M
RuntimeMaxUse=16M
MaxRetentionSec=14day
"""
REBOOT_REQUIRED = Path("/run/reboot-required")
APT_STORAGE_CONFIG = Path("/etc/apt/apt.conf.d/60-fluxo-storage")
APT_LISTS = Path("/var/lib/apt/lists")
APT_CACHE = Path("/var/cache/apt")
APT_STORAGE = '''\
#clear Acquire::Languages;
Acquire::Languages "none";
APT::Keep-Downloaded-Packages "false";
Dir::Cache::pkgcache "";
Dir::Cache::srcpkgcache "";
'''
UNITS = ("fluxo-firewall", "fluxo-lan", "fluxo-dns", "fluxo-relay", "fluxo-web", "fluxo-mdns", "fluxo-zert")
ISOLATED_UNITS = ("fluxo-dns", "fluxo-mdns")
PACKAGES = (
    "ca-certificates", "caddy", "curl", "dnsmasq-base", "dosfstools", "fdisk", "iproute2",
    "iputils-ping", "kmod", "nftables", "openssl", "python3-evdev", "python3-ifaddr", "util-linux", "wireguard-tools",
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


def cms_pairing_units():
    return {
        SYSTEMD / CMS_PAIR_UNITS[3]: """[Unit]
Description=fluxo CMS disconnection socket

[Socket]
ListenStream=/run/fluxo-disconnect.sock
SocketMode=0660
SocketGroup=fluxo-pairing
Accept=yes
MaxConnections=2
RemoveOnStop=yes

[Install]
WantedBy=sockets.target
""",
        SYSTEMD / CMS_PAIR_UNITS[4]: """[Unit]
Description=Disconnect the local SERVER from the CMS

[Service]
WorkingDirectory=/usr/local/lib/fluxo-server
ExecStart=/usr/bin/python3 -BEs -m fluxo.disconnect
StandardInput=socket
StandardOutput=socket
UMask=0077
RuntimeMaxSec=45s
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
ReadWritePaths=/etc/fluxo-server /var/lib/fluxo-cms/connection
""",
        SYSTEMD / CMS_PAIR_UNITS[0]: """[Unit]
Description=fluxo CMS pairing socket

[Socket]
ListenStream=/run/fluxo-cms-pair.sock
SocketMode=0660
SocketGroup=fluxo-pairing
Accept=yes
MaxConnections=4
RemoveOnStop=yes

[Install]
WantedBy=sockets.target
""",
        SYSTEMD / CMS_PAIR_UNITS[1]: """[Unit]
Description=fluxo CMS pairing request

[Service]
Type=exec
User=fluxo-cms
Group=fluxo-cms
WorkingDirectory=/usr/local/lib/fluxo-server
ExecStart=/usr/bin/python3 -BEs -m fluxo.cms
StandardInput=socket
StandardOutput=socket
UMask=0077
RuntimeMaxSec=30s
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
ReadWritePaths=/var/lib/fluxo-cms/connection
""",
        SYSTEMD / CMS_PAIR_UNITS[2]: """[Unit]
Description=Start fluxo CMS delivery once paired

[Path]
PathExists=/var/lib/fluxo-cms/connection/agent.json
Unit=fluxo-cms-agent.service

[Install]
WantedBy=multi-user.target
""",
    }


def prepare_cms_pairing():
    for group in ("fluxo-pairing", "fluxo-internet", "fluxo-enroll"):
        if run("getent", "group", group, check=False, capture=True).returncode:
            run("groupadd", "--system", group)
    if run("id", "-u", "fluxo-cms", check=False, capture=True).returncode:
        run("useradd", "--system", "--user-group", "--no-create-home",
            "--shell", "/usr/sbin/nologin", "fluxo-cms")
    run("install", "-d", "-m", "0755", "-o", "fluxo-cms", "-g", "fluxo-cms", str(CMS_SITE.parent))
    run("install", "-d", "-m", "0700", "-o", "fluxo-cms", "-g", "fluxo-cms", str(CMS_PAIRED_CONFIG.parent))


def service_active(unit):
    return run("systemctl", "is-active", "--quiet", unit, capture=True, check=False).returncode == 0


def load_site():
    path = CONFIG / "site.json"
    if not path.is_file():
        raise ValueError("The SERVER is not configured. Run sudo fluxo-server install.")
    return Site(**json.loads(path.read_text())).verify()


def initial_site():
    return load_site() if (CONFIG / "site.json").is_file() else None


def public_ca():
    def open_certificate(path, flags):
        return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)

    with open(CA, "rb", opener=open_certificate) as certificate:
        pem = certificate.read(8193)
    if len(pem) > 8192 or not re.fullmatch(
        rb"-----BEGIN CERTIFICATE-----\n[A-Za-z0-9+/=\n]+-----END CERTIFICATE-----\n?", pem
    ):
        raise ValueError("Expected one public Caddy root certificate.")
    ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cadata=pem.decode("ascii"))
    return pem


def refresh_web_tls(site):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=public_ca().decode("ascii"))
    root, = context.get_ca_certs()
    now = time.time()
    if not ssl.cert_time_to_seconds(root["notBefore"]) <= now <= ssl.cert_time_to_seconds(root["notAfter"]):
        raise ValueError("The local HTTPS root CA is outside its validity period. Check the system clock.")
    for name in site.https_names:
        try:
            with socket.create_connection((site.lan_ip, 443), timeout=2) as connection:
                with context.wrap_socket(connection, server_hostname=name):
                    pass
        except ssl.SSLCertVerificationError as error:
            if error.verify_code != 10:  # Certificate expired.
                raise
            print(f"HTTPS certificate for {name} expired. Restarting Caddy.", flush=True)
            run("systemctl", "--no-block", "restart", "fluxo-web.service")
            return 0
    return 0


def ca_fingerprint():
    try:
        der = ssl.PEM_cert_to_DER_cert(public_ca().decode("ascii"))
    except (OSError, ValueError):
        return "unavailable"
    return hashlib.sha256(der).digest().hex(":").upper()


def ca_validity(now=None):
    """Public CA expiry for handover and monitoring; never reads a private key."""
    try:
        # Inspect this public certificate only. Some OpenSSL builds preload
        # additional trust anchors even on a newly constructed SSLContext.
        dates = subprocess.run(
            ["openssl", "x509", "-noout", "-startdate", "-enddate", "-ext", "basicConstraints"],
            input=public_ca(), capture_output=True, check=True, timeout=5,
        ).stdout.decode("ascii")
        if not re.search(r"\bCA:TRUE\b", dates):
            raise ValueError("The public certificate is not a CA.")
        fields = dict(line.split("=", 1) for line in dates.splitlines()
                      if line.startswith(("notBefore=", "notAfter=")))
        start = ssl.cert_time_to_seconds(fields["notBefore"])
        end = ssl.cert_time_to_seconds(fields["notAfter"])
        current = time.time() if now is None else now
        state = ("not_yet_valid" if current < start else "expired" if current > end
                 else "renewal_due" if end - current <= 365 * 86400 else "ok")
        return {"state": state, "not_before": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(start)),
                "not_after": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end)),
                "days_remaining": int((end - current) // 86400)}
    except (OSError, ValueError, KeyError, ssl.SSLError, subprocess.SubprocessError):
        return {"state": "unavailable", "not_before": None, "not_after": None, "days_remaining": None}


def publish_ca():
    destination = DEVICE_STATUS.with_name("public-root.crt")
    try:
        public_certificate = public_ca()
    except (OSError, ValueError):
        destination.unlink(missing_ok=True)
    else:
        atomic_write(destination, public_certificate, 0o644)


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


def ensure_local_hostname(name):
    hosts = Path("/etc/hosts")
    current = hosts.read_text()
    updated = hosts_for_hostname(current, out("hostname"), name)
    if updated != current:
        atomic_write(hosts, updated, hosts.stat().st_mode & 0o777)


def set_hostname(name):
    ensure_local_hostname(name)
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
        raise ValueError("Run setup on the SERVER with Debian and systemd.")
    release = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
    if release.get("ID", "").strip('"') != "debian" or release.get("VERSION_ID", "").strip('"') != "13":
        raise ValueError("Install FriendlyELEC Debian 13 Core (ARM64) first.")
    compatible = Path("/proc/device-tree/compatible")
    if os.uname().machine != "aarch64" or not compatible.exists() or b"nanopi-r3s" not in compatible.read_bytes():
        raise ValueError("This installer requires the ARM64 SERVER.")
    if not Path("/run/systemd/system").is_dir():
        raise ValueError("The system must boot with systemd.")
    if Path("/etc/signage/agent.json").is_file() or service_active("signage-agent"):
        raise ValueError("The CMS delivery agent is configured here. "
                         "Use a dedicated Debian installation for fluxo SERVER.")


def verify_network(site, previous):
    ports = ethernet_names()
    if site.wan not in ports or site.lan not in ports:
        raise ValueError(f"WAN and LAN must use existing Ethernet interfaces: {', '.join(ports)}.")
    if previous and (previous.lan, previous.wan, previous.lan_address) != (site.lan, site.wan, site.lan_address):
        raise ValueError("Setup cannot change the WAN or LAN interface or LAN IP on a configured SERVER.")
    for route in routes():
        dest = route.get("dst", "default")
        if route.get("dev") != site.lan and dest != "default":
            if ipaddress.IPv4Network(dest, strict=False).overlaps(site.subnet):
                raise ValueError(f"The LAN subnet overlaps the existing route {dest}.")
    addresses = json.loads(out("ip", "-j", "-4", "addr", "show", "dev", site.lan))
    existing = {info["local"] for item in addresses for info in item.get("addr_info", [])}
    if existing - {site.lan_ip}:
        raise ValueError(f"{site.lan} already has IPv4 addresses: {', '.join(sorted(existing))}. "
                         "Check the interface assignment and existing LAN profile.")
    if default_wan() != site.wan:
        raise ValueError("Set the default route through the selected WAN interface before setup.")
    if service_active("networking.service"):
        configs = [Path("/etc/network/interfaces"), *Path("/etc/network/interfaces.d").glob("*")]
        for path in configs:
            if path.is_file():
                for line in path.read_text().splitlines():
                    if line.split()[:3] == ["iface", site.lan, "inet"]:
                        raise ValueError(f"ifupdown already configures {site.lan} in {path}.")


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
        # Android's network-bound mDNS queries need a route to the multicast group.
        "dhcp-vendorclass=set:fluxo-android,android-dhcp-",
        f"dhcp-hostsfile={INTERNET_HOSTS}",
        f"dhcp-option=tag:fluxo-internet,option:router,{site.lan_ip}",
        "dhcp-option=tag:fluxo-internet,option:dns-server,1.1.1.1,9.9.9.9",
        f"dhcp-option=tag:fluxo-android,option:router,{site.lan_ip}",
        "dhcp-option=option:router", f"dhcp-option=option:dns-server,{site.lan_ip}",
        f"dhcp-leasefile={DHCP_LEASES}", "",
    ))


def mdns_config(site):
    names = " ".join(site.mdns_names)
    return f'PYTHONPATH={ZEROCONF_LIBRARY}\nFLUXO_MDNS_ADDRESS={site.lan_ip}\nFLUXO_MDNS_NAMES="{names}"\n'


def valid_config_password(value):
    return 12 <= len(value) <= 128 and value == value.strip() and value.isprintable()


def device_pin(create=False):
    path = CONFIG / "device-pin"
    if create and not path.exists():
        atomic_write(path, f"{secrets.randbelow(10**10):010d}\n")
    pin = path.read_text().removesuffix("\n")
    if not re.fullmatch("[0-9]{10}", pin):
        raise ValueError("Invalid SERVER device PIN.")
    return pin


def config_password(create=False, *, replace=None):
    # Keep the existing file so upgrades preserve the Server Config password.
    path = CONFIG / "config-pin"
    if replace is not None:
        if not valid_config_password(replace):
            raise ValueError("Invalid SERVER Config password.")
        atomic_write(path, replace + "\n")
    if create and not path.exists():
        atomic_write(path, secrets.token_urlsafe(18) + "\n")
    credential = path.read_text().removesuffix("\n")
    if not valid_config_password(credential):
        raise ValueError("Invalid SERVER Config password.")
    return credential


def rotate_config_password(replacement=None):
    previous = config_password()
    credential = secrets.token_urlsafe(18) if replacement is None else replacement
    config_password(replace=credential)
    try:
        run("systemctl", "restart", PLAYER_SETTINGS_UNIT)
    except (OSError, subprocess.SubprocessError):
        config_password(replace=previous)
        run("systemctl", "restart", PLAYER_SETTINGS_UNIT, check=False)
        raise
    return credential


def remove_legacy_network_pin():
    # Run after the new Config service has passed its checks. Rollback needs the old file.
    try:
        (CONFIG / "network-pin").unlink(missing_ok=True)
    except OSError as error:
        print(f"Legacy credential cleanup deferred: {error}", file=sys.stderr)


def content_events_config(secret):
    if not secret:
        return ""
    def encode(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=")
    header = encode(b'{"alg":"HS256","typ":"JWT"}')
    claims = encode(b'{"sub":"fluxo-content-reader","channels":["state:content"]}')
    token = b".".join((header, claims))
    signature = hmac.new(secret.encode(), token, hashlib.sha256).digest()
    connect = quote(json.dumps({"token": (token + b"." + encode(signature)).decode()}), safe="")
    return f"""@content_events {{
		method GET
		path /.well-known/fluxo-content-events
	}}
	handle @content_events {{
		rewrite * /connection/uni_sse?cf_connect={connect}
		reverse_proxy 127.0.0.1:8100
	}}"""


def caddy_config(site, content=CONTENT, device_page=DEVICE_PAGE, device_status=DEVICE_STATUS,
                 player_contact_log=PLAYER_CONTACT_LOG, cms_site=CMS_SITE, settings_port=PLAYER_SETTINGS_PORT,
                 *, https_port=443, settings_https_port=PLAYER_SETTINGS_HTTPS_PORT, relay_secret=None):
    suffix = f":{https_port}" if https_port != 443 else ""
    names = ", ".join(f"https://{name}{suffix}" for name in site.https_names)
    settings_names = ", ".join(f"https://{name}:{settings_https_port}" for name in site.https_names)
    contact_pattern = "^/" + re.escape(PLAYER_CONTACT_PATH.lstrip("/")) + "[0-9]{4}$"
    config_url = f"https://{{http.request.host}}:{settings_https_port}{CONFIG_URL_PATH}"
    public_certificate = f"""handle /{site.ca_filename} {{
		root * {device_status.parent}
		rewrite * /public-root.crt
		header Content-Type "application/x-x509-ca-cert"
		header Content-Disposition "attachment; filename={site.ca_filename}"
		header Cache-Control "no-store"
		file_server
	}}"""
    return f"""{{
	admin off
	auto_https disable_redirects
	grace_period 5s
	skip_install_trust
	renew_interval 30s
}}
{names} {{
	bind {site.lan_ip}
	tls internal {{
        client_auth {{
            mode request
        }}
    }}
	log {{
		output file {player_contact_log} {{
			roll_size 1MiB
			roll_keep 2
			roll_uncompressed
		}}
		format filter {{
			wrap json
			fields {{
				request>headers delete
				request>tls delete
				request>remote_ip delete
				request>remote_port delete
				request>client_ip delete
				resp_headers delete
				user_id delete
			}}
		}}
	}}
	@ignore_contact_log not {{
		method POST
		path_regexp ignored_contact {contact_pattern}
		header X-Fluxo-Player-Contact 1
	}}
	# Debian 13 packages Caddy 2.6, which calls this directive skip_log.
	skip_log @ignore_contact_log
	@player_contact path_regexp player_contact {contact_pattern}
	handle @player_contact {{
		@heartbeat {{
			method POST
			header X-Fluxo-Player-Contact 1
		}}
		header Cache-Control "no-store"
		respond @heartbeat 204
		respond 405
	}}
	handle /.well-known/fluxo-health {{
		header X-Fluxo-Player-Contact 1
		header X-Fluxo-Player-Display 1
		respond "ok" 200
	}}
	handle /.well-known/fluxo-enroll {{
        header Cache-Control "no-store"
        reverse_proxy 127.0.0.1:{settings_port} {{
            header_up X-Fluxo-LAN-Peer {{http.request.remote.host}}
            header_up X-Fluxo-TLS-Pin {{http.request.tls.client.fingerprint}}
        }}
    }}
    handle /.well-known/fluxo-live/* {{
		reverse_proxy 127.0.0.1:{settings_port}
	}}
	handle /.well-known/fluxo-playback-policy/* {{
		reverse_proxy 127.0.0.1:{settings_port} {{
			header_up X-Fluxo-LAN-Peer {{http.request.remote.host}}
		}}
	}}
	@config_entry path /config /config/
	handle @config_entry {{
		header Cache-Control "no-store"
		redir * {config_url} 302
	}}
	@player_config_entry {{
		method GET HEAD
		path_regexp config_entry ^/config/([0-9]{{4}}|[0-9]{{1,3}}(?:[.][0-9]{{1,3}}){{3}})/?$
	}}
	handle @player_config_entry {{
		header Cache-Control "no-store"
		redir https://{{http.request.host}}:{settings_https_port}/{{re.config_entry.1}}/config/ 302
	}}
	@player_device_entry {{
		method GET HEAD
		path_regexp device_entry ^/([0-9]{{4}}|[0-9]{{1,3}}(?:[.][0-9]{{1,3}}){{3}})/config/?$
	}}
	handle @player_device_entry {{
		header Cache-Control "no-store"
		redir https://{{http.request.host}}:{settings_https_port}/{{re.device_entry.1}}/config/ 302
	}}
	handle /config/* {{
		respond 404
	}}
	{public_certificate}
	{content_events_config(relay_secret)}
	@maintenance_ticket {{
		method GET
		remote_ip {site.subnet}
		path_regexp ticket ^/[.]well-known/fluxo-maintenance/([0-9a-f]{{64}})$
	}}
	handle @maintenance_ticket {{
		root * {cms_site.parent / 'maintenance-tickets'}
		rewrite * /{{re.ticket.1}}.json
		header Cache-Control "no-store"
		file_server
	}}
	@relay path /connection/websocket /connection/websocket/
	handle @relay {{
		rewrite * /connection/websocket
		reverse_proxy 127.0.0.1:8100
	}}
	@content_pointer path / /index.html /player /player/ /player/index.html /current.json
	header @content_pointer Cache-Control "no-cache"
	@cms_active file {{
		root {cms_site}
		try_files /current.json
	}}
	handle @cms_active {{
		root * {cms_site}
		file_server
	}}
	@empty_home {{
		method GET HEAD
		path /
		not file {{
			root {content / 'current'}
			try_files /index.html
		}}
	}}
	handle @empty_home {{
		header Cache-Control "no-store"
		redir * {config_url} 302
	}}
	handle {{
		root * {content / 'current'}
		file_server
	}}
}}
{settings_names} {{
	bind {site.lan_ip}
	tls internal
	@config_alias path / /config
	handle @config_alias {{
		header Cache-Control "no-store"
		redir * {CONFIG_URL_PATH} 302
	}}
	{public_certificate}
	respond /favicon.ico 204
	respond /.well-known/fluxo-player-settings-health "ok" 200
	@settings path {CONFIG_URL_PATH}* /*/config /*/config/*
	handle @settings {{
		reverse_proxy 127.0.0.1:{settings_port} {{
			header_up X-Fluxo-LAN-Peer {{http.request.remote.host}}
		}}
	}}
	respond 404
}}
"""


def device_page_html(site, template):
    return Template(config_template(template)).substitute(
        label=escape(site.label or site.name),
        device_id=escape(site.device_id),
        hostname=escape(site.name),
        software_version=escape(__version__),
        ca_filename=site.ca_filename,
        alias=escape(site.alias or "–"),
        mdns_names=escape(", ".join(site.mdns_names) or "–"),
        lan_address=escape(site.lan_address),
        dhcp_range=escape(f"{site.pool_first} – {site.pool_last}" if site.pool_first else "Managed by the customer network"),
    )


def relay_config(site, keys):
    return json.dumps({
        "http_server": {"address": "127.0.0.1", "port": 8100,
                        "internal_address": "127.0.0.1", "internal_port": "8101"},
        "health": {"enabled": True},
        "client": {"allowed_origins": [f"https://{name}" for name in site.https_names],
                   "token": {"hmac_secret_key": keys["token"]}},
        "http_api": {"key": keys["api"]},
        "uni_sse": {"enabled": True},
        "channel": {"namespaces": [{"name": "control"}, {"name": "state"}]},
    }, indent=2) + "\n"


def firewall(site, *, legacy=False):
    # The previous managed template is used solely for safe upgrade comparisons.
    dns = ""
    internet = forward = reset = ""
    mdns_output = ""
    vpn_https = (
        f'        iifname "fluxo" ip saddr {site.vpn_gateway} ip daddr {site.vpn_address} tcp dport 443 accept\n'
        if site.vpn_https else ""
    )
    if site.mode == "isoliert" and not legacy:
        internet = f'''    set internet_clients {{ type ipv4_addr . ether_addr; flags timeout; timeout 90s; }}
    set internet_replies {{ type ipv4_addr; flags timeout; timeout 90s; }}
    set protected_routes {{ type ipv4_addr; flags interval; auto-merge; }}
    chain internet_nat {{
        type nat hook postrouting priority srcnat; policy accept;
        iifname "{site.lan}" oifname "{site.wan}" ip saddr @internet_replies masquerade
    }}
'''
        forward = f'''        ct state invalid drop
        iifname "{site.lan}" oifname "{site.wan}" ip daddr @protected_routes drop
        iifname "{site.wan}" oifname "{site.lan}" ip saddr @protected_routes drop
        iifname "{site.lan}" oifname "{site.wan}" ip saddr {site.subnet} ip saddr . ether saddr @internet_clients ct direction original accept
        iifname "{site.wan}" oifname "{site.lan}" ip daddr @internet_replies ct direction reply ct state established,related accept
'''
        reset = "flush set inet fluxo_server internet_clients\nflush set inet fluxo_server internet_replies\n"
    if site.mode == "isoliert":
        dns = f'''        iifname "{site.lan}" ip protocol udp udp sport 68 udp dport 67 accept
        iifname "{site.lan}" ip saddr {site.subnet} udp dport 53 accept
        iifname "{site.lan}" ip saddr {site.subnet} tcp dport 53 accept
        iifname "{site.lan}" ip saddr {site.subnet} ip daddr {{ 224.0.0.251, {site.lan_ip} }} udp dport 5353 accept
'''
        mdns_output = f'''    chain output {{
        type filter hook output priority filter; policy accept;
        oifname != "{site.lan}" udp sport 5353 drop
    }}
'''
    wan_log = "" if legacy else (
        f'        iifname "{site.wan}" ct state new meta l4proto {{ tcp, udp }} fib daddr type local '
        'limit rate 6/minute burst 10 packets log prefix "fluxo-wan-denied " drop\n'
    )
    return f"""add table inet fluxo_server
flush table inet fluxo_server
table inet fluxo_server {{
    set wan_setup_ipv4 {{
        type ipv4_addr
        flags timeout
    }}
    chain input {{
        type filter hook input priority filter; policy drop;
        iifname "lo" accept
        ct state established,related accept
        ct state invalid drop
        iifname "{site.wan}" ip protocol udp udp sport 67 udp dport 68 accept
        iifname "{site.wan}" ip6 nexthdr ipv6-icmp icmpv6 type {{ nd-router-advert, nd-neighbor-solicit, nd-neighbor-advert }} accept
        iifname "{site.wan}" ip saddr @wan_setup_ipv4 tcp dport 22 accept
{dns}        iifname "{site.lan}" ip saddr {site.subnet} tcp dport 443 accept
        iifname "{site.lan}" ip saddr {site.subnet} icmp type echo-request accept
        iifname "fluxo" tcp dport 22 accept
{vpn_https}        iifname "fluxo" icmp type echo-request accept
{wan_log}    }}
{internet}    chain forward {{
        type filter hook forward priority filter; policy drop;
{forward}    }}
{mdns_output}}}
flush set inet fluxo_server wan_setup_ipv4
{reset}"""


def open_wan_setup(address):
    run("nft", "add", "element", *WAN_SETUP_TABLE, "{", address,
        "timeout", f"{WAN_SETUP_MINUTES}m", "}")


def wan_setup_open(site):
    if site.setup_ssh:  # Older installations saved a permanent rule.
        return True
    try:
        result = run("nft", "-j", "list", "set", *WAN_SETUP_TABLE, capture=True, check=False, timeout=3)
        if result.returncode:
            return None
        sets = (item.get("set", {}) for item in json.loads(result.stdout)["nftables"])
        setup = next((entry for entry in sets if entry.get("name") == WAN_SETUP_TABLE[-1]), {})
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return None
    return bool(setup.get("elem")) if "timeout" in setup.get("flags", ()) else None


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
    run("curl", "--fail", "--silent", "--show-error", "--location",
        "--proto", "=https", "--proto-redir", "=https",
        "--connect-timeout", "8", "--max-time", "60", "--output", str(target), url)


def install_relay(target=None):
    target = CENTRIFUGO if target is None else target
    if target.is_file() and CENTRIFUGO_VERSION in out(str(target), "version"):
        return
    version = CENTRIFUGO_VERSION
    base = f"https://github.com/centrifugal/centrifugo/releases/download/v{version}"
    filename = f"centrifugo_{version}_linux_arm64.tar.gz"
    with tempfile.TemporaryDirectory(prefix="fluxo-relay-") as work:
        work = Path(work)
        archive = work / filename
        download(f"{base}/{filename}", archive)
        with archive.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != CENTRIFUGO_SHA256:
            raise ValueError("Centrifugo SHA-256 does not match the expected value.")
        with tarfile.open(archive, "r:gz") as bundle:
            members = [item for item in bundle.getmembers()
                       if item.name.removeprefix("./") == "centrifugo" and item.isfile()]
            if len(members) != 1:
                raise ValueError("Could not identify the binary in the Centrifugo archive.")
            with bundle.extractfile(members[0]) as stream:
                atomic_write(target, stream.read(), 0o755)
    run(str(target), "version")


def install_mdns(target=None):
    target = ZEROCONF_LIBRARY if target is None else target
    if (target / "zeroconf" / "__init__.py").is_file():
        return
    with tempfile.TemporaryDirectory(prefix="fluxo-mdns-", dir=target.parent) as work:
        archive = Path(work) / "zeroconf.whl"
        library = Path(work) / "library"
        download(ZEROCONF_WHEEL, archive)
        with archive.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != ZEROCONF_SHA256:
                raise ValueError("SHA-256 checksum mismatch for the Zeroconf library.")
        with zipfile.ZipFile(archive) as wheel:
            wheel.extractall(library)
        library.chmod(0o755)
        for path in library.rglob("*"):
            path.chmod(0o755 if path.is_dir() else 0o644)
        run("/usr/bin/python3", "-s", "-c",
            f"import zeroconf; assert zeroconf.__version__ == {ZEROCONF_VERSION!r}",
            env=os.environ | {"PYTHONPATH": str(library)})
        library.rename(target)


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
    print(f"Switched Debian package sources to deb.debian.org. Backup: {backup}", flush=True)


def seed_package_cache(source):
    source = source.resolve(strict=True)
    if not source.is_dir():
        raise ValueError("Extract the Debian package cache to a folder first.")
    packages = [item for item in sorted(source.glob("*.deb"))
                if item.is_file() and not item.is_symlink()
                and re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", item.name.split("_", 1)[0])]
    if not packages:
        raise ValueError("The package cache is missing Debian packages.")
    names = sorted({item.name.split("_", 1)[0] for item in packages})
    available = run("apt-cache", "--no-all-versions", "show", *names, capture=True, check=False).stdout
    expected = {}
    headers = {"Package", "Version", "Architecture", "SHA256"}
    for stanza in available.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in stanza.splitlines()
                      if ": " in line and line.split(": ", 1)[0] in headers)
        if headers <= fields.keys():
            version = fields["Version"].replace(":", "%3a")
            filename = f'{fields["Package"]}_{version}_{fields["Architecture"]}.deb'
            expected[filename] = fields["SHA256"]
    count = 0
    for package in packages:
        if package.name in expected:
            data = package.read_bytes()
            if hashlib.sha256(data).hexdigest() != expected[package.name]:
                continue
            atomic_write(Path("/var/cache/apt/archives") / package.name, data, 0o644)
            count += 1
    print(f"Reused {count} matching Debian packages from the local cache.", flush=True)


APT_INSTALL_OPTIONS = ("-y", "--no-remove", "-o", "Dpkg::Options::=--force-confold")


def prepare_package_install(package_cache):
    configure_debian_mirror()
    configure_package_storage()
    env = os.environ | {"DEBIAN_FRONTEND": "noninteractive", "NEEDRESTART_MODE": "l"}
    run("apt-get", "-o", "Acquire::Retries=3", "-o", "APT::Update::Error-Mode=any", "update", env=env)
    if package_cache is not None:
        seed_package_cache(package_cache)
    return env


def install_wireguard_tools(package_cache):
    env = prepare_package_install(package_cache)
    run("apt-get", *APT_INSTALL_OPTIONS, "--no-install-recommends", "install",
        "iputils-ping", "wireguard-tools", env=env)
    return env


def install_dependencies(site, package_cache=None, *, apt_env=None):
    if service_active("caddy") or service_active("dnsmasq"):
        raise ValueError("A Caddy or dnsmasq service is already running. Use a fresh SERVER installation.")
    # Das Debian-Paket soll vor dem Schreiben der Fluxo-Konfiguration
    # keinen eigenen Webdienst mit Default-Konfiguration öffnen.
    run("systemctl", "mask", "caddy.service")
    env = apt_env if apt_env is not None else prepare_package_install(package_cache)
    run("apt-get", *APT_INSTALL_OPTIONS, "--with-new-pkgs", "upgrade", env=env)
    run("apt-get", *APT_INSTALL_OPTIONS, "--no-install-recommends", "install", *PACKAGES, env=env)
    for name in ("caddy", "fluxo-relay", "fluxo-dns"):
        if run("id", "-u", name, capture=True, check=False).returncode:
            run("useradd", "--system", "--user-group", "--no-create-home",
                "--shell", "/usr/sbin/nologin", name)
    install_relay()
    if site.mdns_names:
        install_mdns()


def configure_package_storage():
    if not APT_STORAGE_CONFIG.is_file() or APT_STORAGE_CONFIG.read_text() != APT_STORAGE:
        atomic_write(APT_STORAGE_CONFIG, APT_STORAGE, 0o644)


def clear_package_cache(*, keep_indexes=False):
    run("apt-get", "clean")
    if not keep_indexes:
        run("apt-get", "distclean")
    for translation in APT_LISTS.glob("*_i18n_Translation-*"):
        if translation.is_file() or translation.is_symlink():
            translation.unlink(missing_ok=True)
    for filename in ("pkgcache.bin", "srcpkgcache.bin"):
        (APT_CACHE / filename).unlink(missing_ok=True)


def configure_log_retention():
    previous = JOURNAL_CONFIG.read_text() if JOURNAL_CONFIG.is_file() else None
    if previous == JOURNAL_RETENTION:
        return
    atomic_write(JOURNAL_CONFIG, JOURNAL_RETENTION, 0o644)
    try:
        run("systemctl", "restart", "systemd-journald.service")
    except (OSError, subprocess.SubprocessError):
        if previous is None:
            JOURNAL_CONFIG.unlink(missing_ok=True)
        else:
            atomic_write(JOURNAL_CONFIG, previous, 0o644)
        raise


def pending_package_changes():
    plan = out("apt-get", "--simulate", "dist-upgrade")
    return [line for line in plan.splitlines() if line.startswith(("Inst ", "Remv "))]


def validate_caddy(site, stage, *, relay_secret=None):
    with tempfile.TemporaryDirectory(prefix="caddy-validate-", dir=stage) as directory:
        scratch = Path(directory)
        validation = scratch / "Caddyfile"
        atomic_write(validation, caddy_config(site, player_contact_log=scratch / "player-contact.jsonl",
                                             relay_secret=relay_secret))
        result = run("caddy", "validate", "--adapter", "caddyfile", "--config", str(validation),
                     capture=True, env=os.environ | {"XDG_DATA_HOME": str(scratch)})
        for line in result.stderr.splitlines():
            fields = line.split("\t", 4)
            level, logger, message = fields[1:4] if len(fields) >= 4 else ("", "", "")
            if line.startswith("{"):
                try:
                    entry = json.loads(line)
                    level, logger, message = (entry.get(key, "") for key in ("level", "logger", "msg"))
                except json.JSONDecodeError:
                    pass
            if level in ("INFO", "info") or (
                level in ("WARN", "warn") and logger in ("http", "http.auto_https")
                and message == "automatic HTTP->HTTPS redirects are disabled"
            ):
                continue
            print(line, file=sys.stderr)
    print("HTTPS configuration validated for PLAYER access.", flush=True)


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
        body = wireguard_config(site, private_key)
        if WG_CONFIG.is_file() and WG_CONFIG.read_text() == body:
            run("systemctl", "enable", "--now", "wg-quick@fluxo.service")
        else:
            atomic_write(WG_CONFIG, body)
            run("systemctl", "enable", "wg-quick@fluxo.service")
            run("systemctl", "restart", "wg-quick@fluxo.service")
    elif WG_CONFIG.is_file():
        run("systemctl", "disable", "--now", "wg-quick@fluxo.service")
        WG_CONFIG.unlink()


def vpn_https_units(site, socket=VPN_HTTPS_SOCKET, port=443):
    return {
        socket: f"""[Unit]
Description=fluxo HTTPS over WireGuard
{VPN_SOCKET_BOOT}Requires=wg-quick@fluxo.service fluxo-firewall.service
After=wg-quick@fluxo.service fluxo-firewall.service
PartOf=wg-quick@fluxo.service

[Socket]
ListenStream={site.vpn_address}:{port}
BindToDevice=fluxo

[Install]
WantedBy=multi-user.target wg-quick@fluxo.service
""",
        socket.with_suffix(".service"): f"""[Unit]
Description=Proxy fluxo HTTPS to the local web service
Requires=fluxo-web.service
After=fluxo-web.service

[Service]
ExecStart=/usr/lib/systemd/systemd-socket-proxyd {site.lan_ip}:{port}
DynamicUser=yes
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
""",
    }


def vpn_settings_enabled(site):
    return site.vpn_enabled and (site.vpn_https or LEGACY_VPN_HTTPS_FIREWALL.is_file())


def settings_access_files(site):
    port = PLAYER_SETTINGS_HTTPS_PORT
    rules = [f"iifname {site.lan} ip saddr {site.subnet} ip daddr {site.lan_ip} tcp dport {port} accept"]
    if site.mode == "isoliert":
        rules.append(f"iifname {site.lan} ip saddr {site.subnet} ip daddr {site.lan_ip} tcp dport {PLAYER_EGRESS_PORT} accept")
    vpn_access = vpn_settings_enabled(site)
    if vpn_access:
        rules.append(f"iifname fluxo ip saddr {site.vpn_gateway} ip daddr {site.vpn_address} tcp dport {port} accept")
    firewall = "[Service]\n" + "".join(
        f"{action}=/usr/sbin/nft add rule inet fluxo_server input {rule}\n"
        for action in ("ExecStartPost", "ExecReload") for rule in rules
    )
    # Generate the socket pair locally, just like CMS pairing. Older signed
    # release verifiers only accept regular service and timer filenames.
    files = {
        SYSTEMD / SETTINGS_FIREWALL: firewall,
        SYSTEMD / "fluxo-enroll.socket": """[Unit]
Description=Local fluxo PLAYER confirmation
PartOf=fluxo-player-settings.service
[Socket]
ListenStream=/run/fluxo-enroll.sock
SocketMode=0660
SocketGroup=fluxo-enroll
Accept=yes
MaxConnections=4
RemoveOnStop=yes
""",
        SYSTEMD / "fluxo-enroll@.service": """[Unit]
Description=Verify a single PLAYER connection
[Service]
WorkingDirectory=/usr/local/lib/fluxo-server
ExecStart=/usr/bin/python3 -BEs -m fluxo.enrollment
StandardInput=socket
StandardOutput=socket
StandardError=journal
StateDirectory=fluxo-internet fluxo-server/player-admin
StateDirectoryMode=0700
SupplementaryGroups=fluxo-dns fluxo-internet
ReadWritePaths=/run/fluxo-status
RuntimeMaxSec=10
NoNewPrivileges=yes
CapabilityBoundingSet=CAP_NET_ADMIN CAP_DAC_READ_SEARCH
PrivateDevices=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
RestrictAddressFamilies=AF_UNIX AF_NETLINK AF_INET
UMask=0077
""",
        SYSTEMD / INTERNET_UNITS[0]: """[Unit]
Description=Local fluxo device internet permissions
PartOf=fluxo-player-settings.service

[Socket]
ListenStream=/run/fluxo-internet.sock
SocketMode=0660
SocketGroup=fluxo-internet
Accept=yes
MaxConnections=4
RemoveOnStop=yes
""",
        SYSTEMD / INTERNET_UNITS[1]: """[Unit]
Description=Apply one local device internet permission
Requires=fluxo-firewall.service
After=fluxo-firewall.service

[Service]
WorkingDirectory=/usr/local/lib/fluxo-server
ExecStart=/usr/bin/python3 -BEs -m fluxo.lan_access
StandardInput=socket
StandardOutput=socket
StandardError=journal
StateDirectory=fluxo-internet
StateDirectoryMode=0700
SupplementaryGroups=fluxo-dns fluxo-internet
ReadWritePaths=/run/fluxo-status
RuntimeMaxSec=12
NoNewPrivileges=yes
CapabilityBoundingSet=CAP_NET_ADMIN CAP_DAC_READ_SEARCH
PrivateDevices=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
RestrictAddressFamilies=AF_UNIX AF_NETLINK AF_INET
UMask=0077
""",
    }
    if vpn_access:
        files.update(vpn_https_units(site, SYSTEMD / VPN_SETTINGS_SOCKET.name, port))
    return files


def activate_vpn_settings(site):
    if vpn_settings_enabled(site):
        run("systemctl", "enable", "--now", VPN_SETTINGS_SOCKET.name)



def configure_vpn_https(site, previous):
    if site.vpn_https:
        for path, contents in vpn_https_units(site).items():
            atomic_write(path, contents, 0o644)
        run("systemctl", "daemon-reload")
        run("systemctl", "stop", VPN_HTTPS_SERVICE.name)
        run("systemctl", "enable", VPN_HTTPS_SOCKET.name)
        run("systemctl", "restart", VPN_HTTPS_SOCKET.name)
    elif previous and previous.vpn_https:
        run("systemctl", "disable", "--now", VPN_HTTPS_SOCKET.name)
        run("systemctl", "stop", VPN_HTTPS_SERVICE.name)
        for path in (VPN_HTTPS_SOCKET, VPN_HTTPS_SERVICE):
            path.unlink(missing_ok=True)
        run("systemctl", "daemon-reload")
    if vpn_settings_enabled(site):
        activate_vpn_settings(site)
    elif previous and previous.vpn_https:
        run("systemctl", "disable", "--now", VPN_SETTINGS_SOCKET.name)
        run("systemctl", "stop", VPN_SETTINGS_SERVICE.name)
        for path in (VPN_SETTINGS_SOCKET, VPN_SETTINGS_SERVICE):
            path.unlink(missing_ok=True)
        run("systemctl", "daemon-reload")


def write_runtime(site, previous, static, setup_ssh=""):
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
    if previous is None and site.mode == "isoliert":
        from . import assignment
        atomic_write(CONFIG / "factory-required", "1\n", 0o644)
        assignment.provision()
    config_password(create=True)
    device_pin(create=True)
    keys = relay_keys()
    artifacts = {
        "Caddyfile": caddy_config(site, relay_secret=keys["token"]),
        "relay.json": relay_config(site, keys),
        "firewall.nft": firewall(site),
        "dnsmasq.conf": dns_config(site) if site.mode == "isoliert" else "",
        "mdns.env": mdns_config(site) if site.mode == "isoliert" else "",
    }
    for name, body in artifacts.items():
        atomic_write(stage / name, body)
    run("nft", "-c", "-f", str(stage / "firewall.nft"))
    validate_caddy(site, stage, relay_secret=keys["token"])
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
    atomic_write(CONFIG / "content-events-key", keys["api"])
    unit_files = [f"{unit}.service" for unit in UNITS] + [
        "fluxo-status.service", STATUS_TIMER, PLAYER_SETTINGS_UNIT, TLS_CLOCK_SERVICE, TLS_CLOCK_TIMER,
    ]
    prepare_cms_pairing()
    for filename in [*unit_files, CMS_UNIT]:
        atomic_write(SYSTEMD / filename, (static / "systemd" / filename).read_bytes(), 0o644)
    for path, body in cms_pairing_units().items():
        atomic_write(path, body, 0o644)
    for path, body in settings_access_files(site).items():
        atomic_write(path, body, 0o644)
    atomic_write(WG_SERVICE_OVERRIDE, WG_START_POLICY, 0o644)
    atomic_write(CONFIG / "site.json", site.json())
    set_hostname(site.name)
    run("systemctl", "daemon-reload")
    run("systemctl", "enable", "--now", CMS_PAIR_UNITS[0], CMS_PAIR_UNITS[2], CMS_PAIR_UNITS[3])
    if CMS_CONFIG.is_file() or CMS_PAIRED_CONFIG.is_file():
        run("systemctl", "restart", CMS_UNIT)
    run("systemctl", "enable", PLAYER_SETTINGS_UNIT)
    run("systemctl", "restart", PLAYER_SETTINGS_UNIT)
    for unit in UNITS:
        if unit in ISOLATED_UNITS and site.mode == "kundennetz":
            if previous and previous.mode == "isoliert":
                run("systemctl", "disable", "--now", unit)
            continue
        run("systemctl", "enable", unit)
        run("systemctl", "restart", unit)
        if unit == "fluxo-firewall" and setup_ssh:
            open_wan_setup(setup_ssh)
    run("systemctl", "enable", "--now", STATUS_TIMER, TLS_CLOCK_TIMER)
    run("systemctl", "start", "fluxo-status.service")
    configure_log_retention()
