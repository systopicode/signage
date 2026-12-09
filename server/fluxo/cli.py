"""Geführte Installation und lokale Betriebsbefehle."""
import argparse
import ipaddress
import json
import logging
import os
import re
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

from . import __version__, config, host, usb
from .media import active_version, atomic_write, locked, publish

STATIC = Path(__file__).resolve().parents[1]
SETUP_LOCK = Path("/run/lock/fluxo-install.lock")


def ask(label, default=None, validate=str, optional=False):
    while True:
        prompt = label + (f" [{default}]" if default else "") + ": "
        value = input(prompt).strip() or default or ""
        if optional and not value:
            return ""
        if not value:
            print("Bitte einen Wert eingeben.")
            continue
        try:
            return validate(value)
        except (ValueError, TypeError) as exc:
            print(exc)


def choice(*values):
    def validate(value):
        if value not in values:
            raise ValueError(f"Bitte eine dieser Optionen verwenden: {', '.join(values)}.")
        return value
    return validate


def device_id(text):
    if re.fullmatch(r"[0-9]{4}", text) is None:
        raise ValueError("Bitte genau vier Ziffern eingeben, z. B. 5873.")
    return text


def vpn_questions(site):
    url = ask("WireGuard-Endpunkt", site.vpn_endpoint, config.endpoint)
    key = ask("Öffentlicher Schlüssel des WireGuard-Hubs", site.vpn_public_key, config.public_key)
    address = ask("Dem NanoPi zugewiesene Tunnel-IP (ohne /32)", site.vpn_address,
                  lambda value: str(ipaddress.IPv4Address(value)))
    gateway = ask("Tunnel-IP des WireGuard-Hubs", site.vpn_gateway,
                  lambda value: str(ipaddress.IPv4Address(value)))
    return replace(site, vpn_endpoint=url, vpn_address=address,
                   vpn_gateway=gateway, vpn_public_key=key)


def collect(previous, setup_ssh):
    number = previous.device_id if previous else ask("Vorgegebene vierstellige Geräte-ID", validate=device_id)
    if previous:
        print(f"Vorhandene Geräte-ID bleibt erhalten: {number}")
    label = ask("Anzeigename (Enter für keinen Namen)", previous.label if previous else "", optional=True)
    suggested = previous.alias if previous else config.suggest_alias(label)
    try:
        if suggested:
            config.hostname(suggested)
    except ValueError:
        suggested = ""
    alias = ""
    if (label or suggested) and ask("Zusätzlich einen DNS-Alias verwenden (ja/nein)", "ja",
                                    choice("ja", "nein")) == "ja":
        alias = ask("DNS-Alias ohne Punkt oder Domain", suggested, config.hostname)
    ports = host.ethernet_names()
    if len(ports) < 2:
        raise ValueError("Es wurden nicht zwei physische Ethernet-Schnittstellen erkannt.")
    print("Erkannte Ethernet-Schnittstellen: " + ", ".join(ports))
    default = previous.wan if previous else host.default_wan()
    wan = ask("WAN-Port zum Mac oder Router", default, choice(*ports))
    remaining = [name for name in ports if name != wan]
    lan = ask("LAN-Port zum Player-Switch", previous.lan if previous else remaining[0],
              choice(*remaining))
    mode = ask("LAN-Modus (isoliert/kundennetz)", previous.mode if previous else "isoliert",
               choice("isoliert", "kundennetz"))
    if mode == "isoliert":
        print("Das LAN-Kabel gehört an einen eigenen Player-Switch. Nur dort antwortet unser DHCP.")
    address = ask("Feste LAN-IP des Servers mit Netzmaske",
                  previous.lan_address if previous else config.LAN_DEFAULT,
                  lambda value: str(config.ipv4(value)))
    first = last = ""
    if mode == "isoliert":
        first, last = config.default_pool(address)
        if previous and previous.lan_address == address:
            first, last = previous.pool_first or first, previous.pool_last or last
        first = ask("DHCP erste Adresse", first, lambda value: str(ipaddress.IPv4Address(value)))
        last = ask("DHCP letzte Adresse", last, lambda value: str(ipaddress.IPv4Address(value)))
    site = config.Site(number, label, alias, wan, lan, mode, address, first, last,
                       setup_ssh=setup_ssh or (previous.setup_ssh if previous else ""))
    if previous:
        site = replace(site, vpn_endpoint=previous.vpn_endpoint, vpn_address=previous.vpn_address,
                       vpn_gateway=previous.vpn_gateway, vpn_public_key=previous.vpn_public_key)
    return site.verify()


def peer_info(site):
    private = host.ensure_private_key()
    key = host.out("wg", "pubkey", input_text=private + "\n")
    print(f"Gerät: {site.name}\nWireGuard-Endpunkt: {site.vpn_endpoint}\nÖffentlicher Geräteschlüssel: {key}")
    if site.vpn_enabled:
        print(f"Der Hub braucht für diesen Peer: AllowedIPs = {site.vpn_address}/32")
    else:
        print("Tunnel noch nicht eingerichtet.")


def pair_wireguard(old, default):
    print("\nWireGuard-Kopplung am Hub")
    peer_info(old)
    print(f"Lege in der Hub-Verwaltung einen Peer namens {old.name} mit dem oben angezeigten "
          "Geräteschlüssel an oder öffne den bestehenden Peer.")
    print("Vergib am Hub eine freie Tunnel-IP für diese Box mit /32. "
          "Lass das Feld für den Pre-Shared Key leer.")
    print("Halte den öffentlichen Schlüssel und die Tunnel-IP des Hubs sowie die Tunnel-IP der Box bereit.")
    if ask("Ist der Peer am Hub gespeichert und soll WireGuard jetzt starten (ja/nein)", default,
           choice("ja", "nein")) == "nein":
        if not old.vpn_enabled:
            print("Später fortsetzen: sudo fluxo-server wireguard")
        return 0
    site = vpn_questions(old).verify()
    host.verify_network(site, old)
    key = host.ensure_private_key()
    try:
        host.persist_vpn(site, key)
    except subprocess.CalledProcessError:
        try:
            host.persist_vpn(old, key)
        except subprocess.CalledProcessError:
            print("Auch der bisherige VPN-Stand ließ sich nicht starten.", file=sys.stderr)
        raise
    atomic_write(host.CONFIG / "site.json", site.json())
    reachable = vpn_ping(site)
    handshake = bool(latest_handshake())
    print(f"{'PASS' if handshake else 'FAIL'} WireGuard-Handshake")
    print(f"{'PASS' if reachable else 'FAIL'} Ping zum Hub {site.vpn_gateway} durch WireGuard")
    if not (handshake and reachable):
        print("VPN-Konfiguration gespeichert. Nach der Prüfung am Hub erneut testen: "
              "sudo fluxo-server check --expect-vpn")
        return 1
    return 0


def configure(args):
    with locked(SETUP_LOCK):
        host.verify_host()
        previous = host.initial_site()
        if args.provision_ssh and ipaddress.ip_address(args.provision_ssh).version != 4:
            raise ValueError("Für die Einrichtung per WAN bitte die IPv4-Adresse des Macs angeben.")
        site = collect(previous, args.provision_ssh)
        connection = os.environ.get("SSH_CONNECTION", "").split()
        if connection and not site.setup_ssh and connection[0] not in {site.vpn_gateway}:
            print("Die aktuelle SSH-Verbindung bleibt während der Einrichtung erhalten. "
                  "Neue Verbindungen am WAN sind nach Aktivierung der Firewall gesperrt.")
        host.verify_network(site, previous)
        print(f"\n{site.name} · LAN {site.lan_address} · WAN {site.wan} · LAN {site.lan}")
        print(f"WireGuard-Endpunkt: {site.vpn_endpoint}")
        if site.setup_ssh:
            print(f"WAN-SSH während der Einrichtung freigegeben für: {site.setup_ssh}")
        if ask("Diese Einrichtung anwenden (ja/nein)", "nein", choice("ja", "nein")) != "ja":
            print("Einrichtung abgebrochen.")
            return 0
        print("\nInstalliere Debian-Dienste und den verifizierten Centrifugo-Release.", flush=True)
        host.install_dependencies()
        key = host.ensure_private_key()
        print("\nSchreibe und prüfe die Dienstkonfigurationen.", flush=True)
        host.write_runtime(site, previous, STATIC)
        if site.vpn_enabled:
            host.persist_vpn(site, key)
        print("\nLokale Adressen: " + ", ".join(f"https://{name}/" for name in site.names))
        print("Systemprüfung: sudo fluxo-server check")
        print("USB-Export: FAT32-Stick einstecken und USER-Taster drücken.")
        return pair_wireguard(site, "nein" if site.vpn_enabled else "ja")


def wireguard(_args):
    with locked(SETUP_LOCK):
        return pair_wireguard(host.load_site(), "ja")


def close_wan(_args):
    with locked(SETUP_LOCK):
        current = host.load_site()
        if not current.setup_ssh:
            print("Die befristet gedachte WAN-SSH-Freigabe ist bereits geschlossen.")
            return 0
        site = replace(current, setup_ssh="")
        rules = host.CONFIG / "firewall.nft"
        body = host.firewall(site)
        host.run("nft", "-c", "-f", "-", input_text=body)
        previous = rules.read_bytes()
        atomic_write(rules, body)
        try:
            host.run("systemctl", "reload", "fluxo-firewall")
        except subprocess.CalledProcessError:
            atomic_write(rules, previous)
            raise
        atomic_write(host.CONFIG / "site.json", site.json())
        print("Neue SSH-Verbindungen am WAN sind gesperrt.")
    return 0


def lan(_args):
    site = host.load_site()
    host.run("ip", "link", "set", "dev", site.lan, "up")
    host.run("ip", "address", "replace", site.lan_address, "dev", site.lan)
    return 0


def status(_args):
    site = host.load_site()
    print(f"{site.name} · Fluxo Server {__version__}")
    print(f"LAN: {site.lan_address} ({site.mode}) · WAN: {site.wan}")
    print("URLs: " + ", ".join(f"https://{name}/" for name in site.names))
    print("Inhaltsversion: " + (active_version(host.CONTENT) or "keine"))
    for unit in (*host.UNITS, "wg-quick@fluxo"):
        if (unit == "fluxo-dns" and site.mode == "kundennetz") or (unit == "wg-quick@fluxo" and not site.vpn_enabled):
            print(f"{unit}: in diesem Modus nicht aktiviert")
        else:
            print(f"{unit}: {'aktiv' if host.service_active(unit) else 'inaktiv'}")
    if site.setup_ssh:
        print(f"WAN-SSH-Wartungsfreigabe offen für {site.setup_ssh}. Schließen: sudo fluxo-server close-wan")
    if site.vpn_enabled and host.service_active("wg-quick@fluxo"):
        seconds = latest_handshake()
        print(f"WireGuard: letzter Handshake vor {max(0, int(time.time()) - seconds)} s"
              if seconds else "WireGuard: noch kein Handshake vom Hub bestätigt")
    return 0


def probe(*cmd):
    result = host.run(*cmd, capture=True, check=False, timeout=12)
    return result.returncode == 0


def latest_handshake():
    values = host.out("wg", "show", "fluxo", "latest-handshakes").splitlines()
    return int(values[0].split()[1]) if values else 0


def write_device_status(_args):
    site = host.load_site()
    now = int(time.time())
    state = "inactive"
    if site.vpn_enabled:
        state = "disconnected"
        if host.default_wan() == site.wan and host.service_active("wg-quick@fluxo"):
            handshake = latest_handshake()
            if handshake and 0 <= now - handshake <= 180:
                state = "connected"
    atomic_write(host.DEVICE_STATUS, json.dumps({"wireguard": state, "updated_at": now}) + "\n", 0o644)


def vpn_ping(site):
    return probe("ping", "-I", "fluxo", "-c", "4", "-W", "3", "-w", "10", site.vpn_gateway)


def check(args):
    site = host.load_site()
    active = [unit for unit in host.UNITS if unit != "fluxo-dns" or site.mode == "isoliert"]
    results = [(unit, host.service_active(unit)) for unit in active]
    results.append(("Timer für den VPN-Status", host.service_active(host.STATUS_TIMER)))
    for name in site.names:
        results.append((f"HTTPS {name} mit Stammzertifikat", host.CA.is_file() and probe(
            "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5",
            "--cacert", str(host.CA), "--resolve", f"{name}:443:{site.lan_ip}",
            f"https://{name}/.well-known/fluxo-health")))
    results.append(("VPN-Statusseite erreichbar", host.CA.is_file() and probe(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5",
        "--cacert", str(host.CA), "--resolve", f"{site.name}:443:{site.lan_ip}",
        f"https://{site.name}/.well-known/fluxo-device-status")))
    results.append(("Geräteseite /status.html erreichbar", host.CA.is_file() and probe(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5",
        "--cacert", str(host.CA), "--resolve", f"{site.name}:443:{site.lan_ip}",
        f"https://{site.name}/status.html")))
    results.append(("Centrifugo Health", probe(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5", "http://127.0.0.1:8101/health")))
    results.append(("USER-Taster vom Zert-Dienst übernommen", Path("/run/fluxo-zert/ready").is_file()))
    if site.vpn_enabled or args.expect_vpn:
        active_vpn = site.vpn_enabled and host.service_active("wg-quick@fluxo")
        reachable = active_vpn and vpn_ping(site)
        results.append(("WireGuard-Handshake", active_vpn and bool(latest_handshake())))
        results.append(("Ping durch WireGuard", reachable))
    else:
        print("OFFEN WireGuard-Peer und tatsächlicher Tunneltest am Hub")
    for item, ok in results:
        print(f"{'PASS' if ok else 'FAIL'} {item}")
    print("Am LAN-Client separat prüfen: DHCP-Lease und DNS. Am Gerät: USB-Export und LED-Signal.")
    return 0 if all(ok for _, ok in results) else 1


def ping(_args):
    site = host.load_site()
    gateway = next((route.get("gateway") for route in host.routes()
                    if route.get("dst") == "default" and route.get("dev") == site.wan), None)
    tests = [(site.wan, gateway)]
    if site.vpn_enabled:
        tests.append(("fluxo", site.vpn_gateway))
    outcomes = []
    for interface, address in tests:
        print(f"{interface}: {address or 'Kein Gateway'}", flush=True)
        outcomes.append(bool(address) and host.run(
            "ping", "-I", interface, "-c", "2", "-W", "2", address, check=False).returncode == 0)
    return 0 if all(outcomes) else 1


def serve_package(args):
    host.load_site()
    publish(host.CONTENT, Path(args.source), args.version)
    print(f"Aktiver Inhalt: {args.version}")
    return 0


def run_export(_args):
    usb.export()
    return 0


def watch_button(_args):
    usb.watch()


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(prog="fluxo-server", description="Fluxo Server einrichten und prüfen")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("install", help="geführte Einrichtung auf dem NanoPi")
    install.add_argument("--provision-ssh", metavar="MAC-IP", default="",
                         help="während der Einrichtung SSH am WAN nur von dieser Mac-IP erlauben")
    check_parser = commands.add_parser("check", help="lokale Dienste, HTTPS und optional VPN prüfen")
    check_parser.add_argument("--expect-vpn", action="store_true", help="fehlende VPN-Kopplung als Fehler melden")
    commands.add_parser("status", help="Gerät und Dienste anzeigen")
    commands.add_parser("wireguard", help="VPN-Peer konfigurieren")
    commands.add_parser("peer-info", help="öffentlichen WireGuard-Schlüssel anzeigen")
    commands.add_parser("ping", help="WAN-Gateway und eingerichteten VPN-Hub anpingen")
    commands.add_parser("export-cert", help="öffentliches Zertifikat auf USB-Stick schreiben")
    format_usb = commands.add_parser("format-usb", help="ausgehängtes USB-Gerät nach Bestätigung als FAT32 formatieren")
    format_usb.add_argument("device", help="Gerätepfad des gesamten Sticks aus lsblk, zum Beispiel /dev/sda")
    serve = commands.add_parser("publish", help="fertigen lokalen Inhalt atomar aktivieren")
    serve.add_argument("source", help="Ordner mit fertigem HTML-Paket")
    serve.add_argument("version", help="eindeutige Versionsbezeichnung")
    commands.add_parser("close-wan", help="temporäre WAN-SSH-Freigabe entfernen")
    # Interne systemd-Einstiegspunkte werden nicht als Benutzerbefehle angezeigt.
    internal = {"_lan": lan, "_button": watch_button, "_device_status": write_device_status}
    if len(sys.argv) == 2 and sys.argv[1] in internal and os.geteuid() == 0:
        return safe(internal[sys.argv[1]], None)
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Bitte mit sudo auf dem NanoPi ausführen.")
    handlers = {"install": configure, "check": check, "status": status, "wireguard": wireguard,
                "peer-info": lambda _: peer_info(host.load_site()), "ping": ping,
                "export-cert": run_export, "format-usb": lambda args: usb.format_fat32(args.device),
                "publish": serve_package, "close-wan": close_wan}
    return safe(handlers[args.command], args)


def safe(handler, args):
    try:
        return handler(args)
    except (EOFError, KeyboardInterrupt):
        print("\nAbgebrochen.", file=sys.stderr)
        return 2
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"Fluxo Server: {exc}", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.strip(), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
