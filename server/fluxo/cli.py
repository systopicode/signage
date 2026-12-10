"""Geführte Installation und lokale Betriebsbefehle."""
import argparse
import ipaddress
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

from . import __version__, access, config, diagnostics, host, player_admin, usb
from .media import active_version, atomic_write, locked, publish

STATIC = Path(__file__).resolve().parents[1]
SETUP_LOCK = Path("/run/lock/fluxo-install.lock")
INSTALL_DECLINED = 3


def ask(label, default=None, validate=str, optional=False, *, prefix=""):
    while True:
        prompt = label + (f" [{default}]" if default else "") + ": " + prefix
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


def vpn_questions(site, choose_endpoint):
    url = (ask("WireGuard-Endpunkt", site.vpn_endpoint, config.endpoint)
           if choose_endpoint else site.vpn_endpoint)
    key = ask("Öffentlicher Schlüssel des WireGuard-Hubs", site.vpn_public_key, config.public_key)
    address = ask("Dem NanoPi zugewiesene Tunnel-IP (ohne /32)", site.vpn_address,
                  lambda value: str(ipaddress.IPv4Address(value)))
    gateway = ask("Tunnel-IP des WireGuard-Hubs (ohne /24)", site.vpn_gateway,
                  lambda value: str(ipaddress.IPv4Address(value)))
    return replace(site, vpn_endpoint=url, vpn_address=address,
                   vpn_gateway=gateway, vpn_public_key=key)


def collect_identity(previous):
    number = previous.device_id if previous else ask(
        "Vorgegebene vierstellige Geräte-ID", validate=device_id, prefix="fluxo-"
    )
    if previous:
        print(f"Vorhandene Geräte-ID bleibt erhalten: {number}")
    label = ask("Anzeigename (Enter für keinen Namen)", previous.label if previous else "", optional=True)
    return number, label


def collect(previous, number, label):
    suggested = previous.alias if previous else config.suggest_alias(label)
    try:
        if suggested:
            config.hostname(suggested)
    except ValueError:
        suggested = ""
    ports = host.ethernet_names()
    if len(ports) < 2:
        raise ValueError("Es wurden nicht zwei physische Ethernet-Schnittstellen erkannt.")
    print("Erkannte Ethernet-Schnittstellen: " + ", ".join(ports))
    default = previous.wan if previous else host.default_wan()
    manual = (default not in ports or len(ports) != 2 or
              ask("Netzwerkdetails manuell einstellen (ja/nein)", "nein", choice("ja", "nein")) == "ja")
    wan = ask("WAN-Port zum Mac oder Router", default, choice(*ports)) if manual else default
    remaining = [name for name in ports if name != wan]
    lan_default = previous.lan if previous and previous.lan in remaining else remaining[0]
    lan = ask("LAN-Port zum Player-Switch", lan_default, choice(*remaining)) if manual else lan_default
    mode = previous.mode if previous else "isoliert"
    address = previous.lan_address if previous else config.LAN_DEFAULT
    alias = suggested
    if manual:
        alias = ask("DNS-Alias ohne Punkt oder Domain", suggested, config.hostname, optional=True)
        mode = ask("LAN-Modus (isoliert/kundennetz)", mode, choice("isoliert", "kundennetz"))
        address = ask("Feste LAN-IP des Servers mit Netzmaske", address, lambda value: str(config.ipv4(value)))
    if mode == "isoliert":
        print("Das LAN-Kabel gehört an einen eigenen Player-Switch. Nur dort antwortet unser DHCP.")
    first = last = ""
    if mode == "isoliert":
        first, last = config.default_pool(address)
        if previous and previous.lan_address == address:
            first, last = previous.pool_first or first, previous.pool_last or last
        if manual:
            first = ask("DHCP erste Adresse", first, lambda value: str(ipaddress.IPv4Address(value)))
            last = ask("DHCP letzte Adresse", last, lambda value: str(ipaddress.IPv4Address(value)))
    endpoint = ask("WireGuard-Endpunkt", previous.vpn_endpoint if previous else config.ENDPOINT, config.endpoint)
    site = config.Site(number, label, alias, wan, lan, mode, address, first, last, vpn_endpoint=endpoint)
    if previous:
        site = replace(site, vpn_address=previous.vpn_address,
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


def wireguard_candidate(old, default, *, choose_endpoint):
    print("\n>>> JETZT AM HUB: WireGuard-Peer einrichten")
    peer_info(old)
    print("Lass dieses Terminal offen und öffne die Hub-Verwaltung im Browser.")
    if old.vpn_endpoint == config.ENDPOINT:
        print("Fluxo-Hub öffnen: https://vpn.fluxo.systems/ · Schnittstellen → wg0")
    print(f"1. Öffne beim bestehenden Peer {old.name} das Zahnrad. Gibt es den Peer noch nicht, "
          "wähle Peer hinzufügen und verwende diesen Gerätenamen.")
    print("2. Setze unter Öffentlicher Schlüssel den oben angezeigten Geräteschlüssel ein. "
          "Nach einem erneuten Flashen den alten Schlüssel dort ersetzen.")
    print("3. Verwende unter IP-Adressen die bisherige Zuweisung dieses Peers oder eine freie "
          "Tunnel-IP mit /32. Unter Erlaubte IP-Adressen die Tunnel-IP des Hubs mit /32 eintragen. "
          "Zusätzliche erlaubte IP-Adressen leer lassen.")
    print("4. WICHTIG · Pre-Shared Key am Peer muss leer sein. Lösche einen vorausgefüllten oder "
          "vorhandenen Wert, speichere den Peer und öffne ihn erneut zur Kontrolle.")
    print("5. Halte den öffentlichen Schlüssel und die IP-Adresse der Hub-Schnittstelle aus der "
          "Schnittstellenübersicht sowie die IP-Adresse des Peers bereit. Beide IPs hier ohne Netzmaske eingeben.")
    if ask("Ist der Peer am Hub gespeichert und das Feld Pre-Shared Key leer (ja/nein)", default,
           choice("ja", "nein")) == "nein":
        return None
    return vpn_questions(old, choose_endpoint).verify()


def start_wireguard(site, old):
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
    return key


def verify_wireguard(site):
    reachable = vpn_ping(site)
    handshake = bool(latest_handshake())
    print(f"{'PASS' if handshake else 'FAIL'} WireGuard-Handshake")
    print(f"{'PASS' if reachable else 'FAIL'} Ping zum Hub {site.vpn_gateway} durch WireGuard")
    if handshake and not reachable:
        print("Der Tunnel steht. Prüfe am Hub die Tunnel-IP des Peers und ob der Hub auf Ping antworten darf.")
    return handshake and reachable


def pair_wireguard(old, default, *, choose_endpoint=True):
    site = wireguard_candidate(old, default, choose_endpoint=choose_endpoint)
    if site is None:
        if not old.vpn_enabled:
            print("Später fortsetzen: sudo fluxo-server wireguard")
            return 1
        return 0
    start_wireguard(site, old)
    atomic_write(host.CONFIG / "site.json", site.json())
    if not verify_wireguard(site):
        print("VPN-Konfiguration gespeichert. Nach der Prüfung am Hub erneut testen: "
              "sudo fluxo-server check --expect-vpn")
        return 1
    return 0


def configure(args):
    with locked(SETUP_LOCK):
        host.verify_host()
        print(f"\n{access.LOGO}\n")
        connection = os.environ.get("SSH_CONNECTION", "").split()
        setup_ssh = str(ipaddress.IPv4Address(args.provision_ssh)) if args.provision_ssh else ""
        if setup_ssh and len(connection) == 4 and connection[0] != setup_ssh:
            raise ValueError("Die angegebene Mac-IP stimmt nicht mit der aktuellen SSH-Verbindung überein.")
        previous = host.initial_site()
        verify_before_handover = len(connection) == 4 and previous is None
        if verify_before_handover and not setup_ssh:
            source = ipaddress.ip_address(connection[0])
            if source.version == 4:
                setup_ssh = str(source)
        number, label = collect_identity(previous)
        user = f"fluxo-{number}"
        print(f"SSH- und sudo-Konto: {user}")
        prepare_access(user, connection)
        access.verify(user)
        site = collect(previous, number, label)
        if connection and not setup_ssh and connection[0] != site.vpn_gateway:
            print("Die aktuelle SSH-Verbindung bleibt während der Einrichtung erhalten. "
                  "Neue Verbindungen am WAN sind nach Aktivierung der Firewall gesperrt.")
        host.verify_network(site, previous)
        print(f"\n{site.name} · LAN {site.lan_address}")
        print(f"Buchsen prüfen: WAN {site.wan} zum Router oder Mac, LAN {site.lan} zum Player-Switch.")
        print(f"WireGuard-Endpunkt: {site.vpn_endpoint}")
        if setup_ssh:
            print(f"WAN-SSH während der Einrichtung für {setup_ssh}, höchstens {host.WAN_SETUP_MINUTES} Minuten.")
        print("Enter startet die Einrichtung mit diesen Einstellungen. Tippe nein, wenn du abbrechen willst.")
        if ask("Stimmen Buchsen und Einstellungen, und soll die Einrichtung starten (ja/nein)", "ja",
               choice("ja", "nein")) != "ja":
            print("Fluxo-Einrichtung abgebrochen. Der bisherige Einrichtungszugang bleibt verfügbar.")
            return INSTALL_DECLINED
        apt_env = None
        if verify_before_handover:
            print("\nBereite die Werkzeuge für den VPN-Test vor.", flush=True)
            apt_env = host.install_wireguard_tools(args.package_cache)
            site_with_vpn = wireguard_candidate(site, None, choose_endpoint=False)
            if site_with_vpn is None:
                print("Einrichtung pausiert. Starte den Installationsassistenten erneut, sobald der Peer am Hub gespeichert ist.")
                return 1
            while True:
                print("\nPrüfe die VPN-Verbindung über das angeschlossene WAN-Kabel.", flush=True)
                try:
                    key = start_wireguard(site_with_vpn, site)
                except subprocess.CalledProcessError as exc:
                    print(f"WireGuard-Start fehlgeschlagen: {exc}", file=sys.stderr)
                else:
                    if verify_wireguard(site_with_vpn):
                        break
                    host.persist_vpn(site, key)
                print("Prüfe am Hub den aktuellen öffentlichen Geräteschlüssel und ob das Feld "
                      "Pre-Shared Key nach erneutem Öffnen des gespeicherten Peers leer ist.")
                print("Falls der Handshake nach dem Löschen des Pre-Shared Keys weiter fehlschlägt, "
                      "setze beim Peer den Haken „Peer deaktiviert“ und speichere. Öffne denselben Peer, "
                      "entferne den Haken und speichere wieder.")
                print("Lass WAN angeschlossen und dieses Fenster offen. Enter wiederholt den Test. "
                      "Mit ändern kannst du Endpunkt, Hub-Schlüssel und Tunnel-IPs korrigieren.")
                action = ask("VPN erneut testen, Angaben ändern oder abbrechen (testen/ändern/abbrechen)",
                             "testen", choice("testen", "ändern", "abbrechen"))
                if action == "abbrechen":
                    print("Einrichtung pausiert. Der bisherige Einrichtungszugang bleibt verfügbar.")
                    return 1
                if action == "ändern":
                    site_with_vpn = vpn_questions(site_with_vpn, True).verify()
            site = site_with_vpn
        access.harden_ssh(user)
        access.lock_factory_accounts()
        access.install_banner()
        print("\nInstalliere Debian-Dienste und prüfe die zusätzlichen Pakete.", flush=True)
        host.install_dependencies(site, args.package_cache, apt_env=apt_env)
        pending = host.pending_package_changes()
        if not verify_before_handover:
            key = host.ensure_private_key()
        print("\nSchreibe und prüfe die Dienstkonfigurationen.", flush=True)
        host.write_runtime(site, previous, STATIC, setup_ssh)
        if site.vpn_enabled:
            host.persist_vpn(site, key)
        print("\nLokale Adressen: " + ", ".join(f"https://{name}/" for name in site.names))
        if site.mdns_names:
            print("Offline-Namen am Player-LAN: " + ", ".join(f"https://{name}/" for name in site.mdns_names))
        print("Systemprüfung: sudo fluxo-server check")
        if verify_before_handover:
            result = 0 if verify_wireguard(site) else 1
        else:
            result = pair_wireguard(site, "nein" if site.vpn_enabled else None, choose_endpoint=False)
        if setup_ssh and result == 0:
            print("\n>>> JETZT IM ZWEITEN TERMINAL: SSH über WireGuard prüfen")
            print("Der Tunnel zum Hub funktioniert. Für die Fernwartung braucht es zusätzlich eine "
                  "SSH-Verbindung vom Wartungsrechner zur Tunnel-IP dieses Geräts.")
            print("Ein SSH-Sprungserver leitet diese Verbindung über den Hub weiter. Der WireGuard-Server "
                  "kann diese Rolle übernehmen, wenn dort ein SSH-Zugang dafür eingerichtet ist. "
                  "Das WireGuard-Webportal ist nur die Verwaltung. Dieses Setup richtet keinen Sprungserver ein.")
            print("Wenn du einen eingerichteten Sprungserver hast, lass dieses Fenster offen und "
                  "öffne ein zweites Terminal. Ersetze TECHNIKER und SPRUNGSERVER durch deinen "
                  "SSH-Benutzernamen und den Hostnamen des Sprungservers.")
            print(f"   ssh -J TECHNIKER@SPRUNGSERVER {site.name}@{site.vpn_address}")
            print("Führe in dieser neuen Verbindung den folgenden Befehl aus. Gib bei sudo "
                  "das Gerätepasswort ein.")
            print('   sudo SSH_CONNECTION="$SSH_CONNECTION" fluxo-server check --from-vpn')
            print("JA · Der Befehl im zweiten Terminal zeigt durchgehend PASS, einschließlich „Diese "
                  "SSH-Sitzung erreicht das Gerät über den WireGuard-Hub“. WAN-SSH wird jetzt geschlossen.")
            print("NEIN oder Enter · Kein Sprungserver, keine SSH-Sitzung über den Hub oder ein FAIL. "
                  "Die Abschlussprüfung läuft weiter und markiert die Fernwartung als offen. "
                  "Die vorübergehende WAN-SSH-Freigabe läuft automatisch ab.")
            if ask("Ist die SSH-Fernwartung über den Hub geprüft und darf WAN-SSH jetzt schließen (ja/nein)", "nein",
                   choice("ja", "nein")) == "ja":
                close_wan_access(host.load_site())
            else:
                print("Abnahme offen. WAN-SSH schließt nach Ablauf oder Neustart automatisch. "
                      "Am Gerät ist die lokale Debian-Konsole weiterhin verfügbar.")
                result = result or 1
        elif setup_ssh:
            print("WAN-SSH schließt nach Ablauf oder Neustart automatisch. "
                  "Die Kopplung bis dahin im offenen Terminal oder später an der Konsole fortsetzen.")
        result = max(result, check(argparse.Namespace(expect_vpn=True,
                                                       expect_closed_wan=True, from_vpn=False)))
        if pending:
            print("OFFEN Debian-Paketänderungen. Vor der Abnahme mit apt-get --simulate dist-upgrade prüfen.")
            for change in pending:
                print(change)
            result = 1
        if host.REBOOT_REQUIRED.is_file():
            print("OFFEN Debian meldet einen notwendigen Neustart. Danach erneut prüfen.")
            result = 1
        if result:
            print("Inbetriebnahme offen. Die oben genannten Prüfungen abschließen.")
        if not pending:
            host.clear_package_cache()
        handover(None)
        print(f"\nHTTPS am Player: Einen entbehrlichen USB-Stick einstecken und den USER-/CRT-Taster drücken. "
              f"Der Stick wird formatiert. Nach drei LED-Pulsen {site.name}-ca.crt als Stamm-CA "
              "am Player oder Testrechner importieren.")
        if ask("Recovery-Anleitung jetzt anzeigen (ja/nein)", "nein", choice("ja", "nein")) == "ja":
            recovery(None)
        else:
            print("Später: sudo fluxo-server recovery zeigt den Start der USB-Wiederherstellung.")
        return result


def prepare_access(user, connection):
    access.ensure_account(user)
    if access.needs_password(user):
        print("\n>>> JETZT: Neues Gerätepasswort festlegen")
        print("Hinterlege ein eigenes Gerätepasswort im Team-Tresor. Gib es bei New password und "
              "Retype new password ein. Beim Tippen sind keine Zeichen sichtbar.")
        if sys.stdout.isatty() and ask("Passwortvorschlag anzeigen (ja/nein)", "nein", choice("ja", "nein")) == "ja":
            suggest_password(None)
        host.run("passwd", user)
        if access.needs_password(user):
            raise ValueError("Das Gerätepasswort muss sich vom Herstellerpasswort unterscheiden.")
    if not access.has_key(user):
        print("\n>>> JETZT: Öffentlichen SSH-Schlüssel hinterlegen")
        print("1. Lass dieses Fenster offen. Öffne am Einrichtungsrechner einen zweiten Terminal-Tab "
              "(unter Windows PowerShell).")
        print("2. Kopiere den öffentlichen Schlüssel mit dem passenden Befehl:\n"
              "   macOS:   pbcopy < ~/.ssh/id_ed25519.pub\n"
              "   Windows: Get-Content $env:USERPROFILE\\.ssh\\id_ed25519.pub | Set-Clipboard\n"
              "   Ubuntu:  cat ~/.ssh/id_ed25519.pub   (die ausgegebene Zeile kopieren)")
        print("   Hat dein Schlüssel einen anderen Namen, verwende seine Datei mit der Endung .pub.\n"
              "   Hast du noch keinen Schlüssel, führe ssh-keygen -t ed25519 aus. Bestätige den "
              "vorgeschlagenen Speicherort mit Enter. Brich ab, falls nach Überschreiben gefragt wird. "
              "Wiederhole danach den Kopierbefehl.")
        print("3. Wechsle zurück zu diesem Fenster, füge die kopierte Zeile ein und drücke Enter.")
        access.add_key(user, ask("Öffentlicher SSH-Schlüssel"))
    target = connection[2] if len(connection) == 4 else "NANOPI_IP"
    print("\n>>> JETZT IM ZWEITEN TERMINAL: SSH-Schlüssel und Gerätepasswort testen")
    print("1. Lass dieses Setup-Fenster offen. Kopiere die ganze nächste Zeile ins zweite Terminal.")
    print(f'   ssh -t -o PreferredAuthentications=publickey {user}@{target} '
          '"sudo -k -v && echo PASS SSH und sudo"')
    print("2. Bei der sudo-Abfrage für das Fluxo-Konto gib das neu festgelegte Gerätepasswort ein.")
    print("3. Erst wenn PASS SSH und sudo erscheint, kehre hierher zurück und tippe ja. "
          "Bei einem Fehler bleibt das Setup hier stehen, während du den Befehl erneut versuchst.")
    if ask("Ist PASS SSH und sudo erschienen (ja/nein)", validate=choice("ja", "nein")) != "ja":
        raise ValueError("Den Zugang des neuen Kontos vor dem Abschalten des Herstellerzugangs prüfen.")


def handover(_args):
    site = host.load_site()
    wan = host.wan_setup_open(site)
    values = [
        ("Gerät", "fluxo SERVER"),
        ("ID", site.device_id),
        ("Name", " ".join(site.label.split())),
        ("DNS-Alias", site.alias),
        ("Hostname", site.name),
        ("Statusseite", f"https://{(site.mdns_names or site.names)[-1]}/status.html"),
        ("LAN", f"{site.lan_address} ({site.mode})"),
        ("DHCP-Bereich", f"{site.pool_first} – {site.pool_last}" if site.pool_first else "Kundennetz"),
        ("VPN-Peer", site.name if site.vpn_enabled else "noch nicht gekoppelt"),
        ("VPN-IP der Box", site.vpn_address or "–"),
        ("VPN-IP des Hubs", site.vpn_gateway or "–"),
        ("VPN-Endpunkt", site.vpn_endpoint),
        ("Softwareversion", __version__),
        ("SSH-Konto", site.name),
        ("SSH-Port", "22 über WireGuard"),
        ("WAN-SSH-Wartung", {True: "offen", False: "geschlossen", None: "nicht prüfbar"}[wan]),
        ("Tresorverweis für Gerätepasswort", site.name),
        ("Dateiname der HTTPS-Stamm-CA", f"{site.name}-ca.crt"),
    ]
    print("\nGeräteübergabe · zum Kopieren")
    for label, value in values:
        print(f"{label}: {value or '–'}")
    print("Den Tresorverweis bei Bedarf an den tatsächlich gespeicherten Eintrag anpassen.")
    return 0


def wireguard(_args):
    with locked(SETUP_LOCK):
        return pair_wireguard(host.load_site(), None)


def recovery(_args):
    print("\nUSB-Wiederherstellung des NanoPi R3S-LTS")
    print("1. Bei laufendem Debian die Box mit sudo poweroff herunterfahren und das Netzteil trennen.")
    print("2. MASK-Taste gedrückt halten und den NanoPi per USB-Datenkabel am Rechner anschließen. "
          "Die Taste laut Hersteller mindestens drei Sekunden halten.")
    print("3. Das passende Debian-13-Core-USB-Upgrade mit dem Herstellerverfahren einspielen. "
          "Das Flashen löscht Gerätekonfiguration und Inhalte auf dem eMMC.")
    print("4. Debian starten, fluxo-server install ausführen, WireGuard-Peer und HTTPS-Stamm-CA erneuern.")
    print("Herstelleranleitung: https://wiki.friendlyelec.com/wiki/index.php/NanoPi_R3S#Option_3:_Install_OS_via_USB")
    print("Automatische Slot-Wiederherstellung per A/B ist auf diesem Image noch offen.")
    return 0


def close_wan(_args):
    with locked(SETUP_LOCK):
        current = host.load_site()
        close_wan_access(current)
    return 0


def close_wan_access(current):
    if not current.setup_ssh:
        host.run("nft", "flush", "set", *host.WAN_SETUP_TABLE)
        print("Neue SSH-Verbindungen am WAN sind gesperrt.")
        return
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


def lan(_args):
    site = host.load_site()
    host.run("ip", "link", "set", "dev", site.lan, "up")
    host.run("ip", "address", "replace", site.lan_address, "dev", site.lan)
    return 0


def status(_args):
    site = host.load_site()
    print(f"{site.name} · fluxo SERVER {__version__}")
    print(f"LAN: {site.lan_address} ({site.mode}) · WAN: {site.wan}")
    print("URLs: " + ", ".join(f"https://{name}/" for name in site.https_names))
    print("Inhaltsversion: " + (active_version(host.CONTENT) or "keine"))
    for unit in (*host.UNITS, "wg-quick@fluxo"):
        if (unit in host.ISOLATED_UNITS and site.mode == "kundennetz") or (unit == "wg-quick@fluxo" and not site.vpn_enabled):
            print(f"{unit}: in diesem Modus nicht aktiviert")
        else:
            print(f"{unit}: {'aktiv' if host.service_active(unit) else 'inaktiv'}")
    wan = host.wan_setup_open(site)
    if wan is None:
        print("WAN-SSH-Wartungsfreigabe nicht prüfbar.")
    elif wan:
        print("WAN-SSH-Wartungsfreigabe offen. Schließen: sudo fluxo-server close-wan")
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
    report = diagnostics.collect(site)
    now = int(time.time())
    report.update(wireguard=diagnostics.wireguard_state(site, now),
                  player_contacts=diagnostics.player_contacts(now),
                  player_admin=player_admin.players(site), updated_at=now)
    atomic_write(host.DEVICE_STATUS, json.dumps(report) + "\n", 0o644)


def vpn_ping(site):
    return probe("ping", "-I", "fluxo", "-c", "4", "-W", "3", "-w", "10", site.vpn_gateway)


def maintenance_connection(site):
    fields = os.environ.get("SSH_CONNECTION", "").split()
    if len(fields) != 4 or os.environ.get("SUDO_USER") != site.name or not site.vpn_enabled:
        return False
    source, source_port, target, target_port = fields
    if (source, target, target_port) != (site.vpn_gateway, site.vpn_address, "22"):
        return False
    sockets = diagnostics.command("ss", "-Htn", "state", "established")
    for line in sockets.splitlines():
        local, peer = line.split()[-2:]
        if local == f"{target}:{target_port}" and peer == f"{source}:{source_port}":
            return True
        if local == f"[::ffff:{target}]:{target_port}" and peer == f"[::ffff:{source}]:{source_port}":
            return True
    return False


def check(args):
    site = host.load_site()
    active = [unit for unit in host.UNITS if unit not in host.ISOLATED_UNITS or site.mode == "isoliert"]
    results = [(unit, host.service_active(unit)) for unit in active]
    results.append(("Timer für den Gerätestatus", host.service_active(host.STATUS_TIMER)))
    for name in site.https_names:
        results.append((f"HTTPS {name} mit Stammzertifikat", host.CA.is_file() and diagnostics.https_health(site, name)))
    results.append(("Statusdaten erreichbar", host.CA.is_file() and probe(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5",
        "--cacert", str(host.CA), "--resolve", f"{site.name}:443:{site.lan_ip}",
        f"https://{site.name}/.well-known/fluxo-device-status")))
    results.append(("Geräteseite /status.html erreichbar", host.CA.is_file() and probe(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5",
        "--cacert", str(host.CA), "--resolve", f"{site.name}:443:{site.lan_ip}",
        f"https://{site.name}/status.html")))
    results.append(("Centrifugo Health", probe(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5", "http://127.0.0.1:8101/health")))
    results.append(("USER-Taster vom Zert-Dienst übernommen", diagnostics.CERT_BUTTON_READY.is_file()))
    if site.vpn_enabled or args.expect_vpn or args.from_vpn:
        active_vpn = site.vpn_enabled and host.service_active("wg-quick@fluxo")
        reachable = active_vpn and vpn_ping(site)
        results.append(("WireGuard-Handshake", active_vpn and bool(latest_handshake())))
        results.append(("Ping durch WireGuard", reachable))
    else:
        print("OFFEN WireGuard-Peer und tatsächlicher Tunneltest am Hub")
    if args.expect_closed_wan:
        wan = host.wan_setup_open(site)
        results.append(("WAN-SSH-Ausnahme geschlossen und Paketfilter geladen",
                        wan is False and diagnostics.firewall_loaded()))
        if wan is None:
            print("WAN-SSH-Ausnahme nicht prüfbar. Den geladenen Fluxo-Paketfilter kontrollieren.")
    if args.from_vpn:
        results.append((f"Diese SSH-Sitzung erreicht {site.name} über den WireGuard-Hub",
                        maintenance_connection(site)))
    for item, ok in results:
        print(f"{'PASS' if ok else 'FAIL'} {item}")
    print("Am LAN-Client separat prüfen: DHCP-Lease, DNS und im isolierten LAN .local. Am Gerät: USB-Export und LED-Signal.")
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
    publish(host.CONTENT, Path(args.source), args.version, cms_export=args.cms_export)
    print(f"Aktiver Inhalt: {args.version}")
    return 0


def run_export(_args):
    usb.export()
    return 0


def watch_button(_args):
    usb.watch()


def suggest_password(_args):
    if not sys.stdout.isatty():
        raise ValueError("Den Passwortvorschlag im eigenen interaktiven Terminal aufrufen.")
    alphabet = "23456789abcdefghjkmnpqrstuvwxyz"
    print("-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(4)))
    return 0


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(prog="fluxo-server", description="fluxo SERVER einrichten und prüfen")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("install", help="geführte Einrichtung auf dem NanoPi")
    install.add_argument("--provision-ssh", metavar="MAC-IP", default="",
                         help="während der Einrichtung SSH am WAN höchstens 30 Minuten von dieser IPv4-Adresse erlauben")
    install.add_argument("--package-cache", type=Path, metavar="ORDNER",
                         help="passende Debian-Pakete aus einem entpackten Cache wiederverwenden")
    check_parser = commands.add_parser("check", help="lokale Dienste, HTTPS und optional VPN prüfen")
    check_parser.add_argument("--expect-vpn", action="store_true", help="fehlende VPN-Kopplung als Fehler melden")
    check_parser.add_argument("--expect-closed-wan", action="store_true",
                              help="den Paketfilter und die geschlossene WAN-SSH-Ausnahme prüfen")
    check_parser.add_argument("--from-vpn", action="store_true",
                              help="diese SSH-Sitzung als Fernwartungszugang über WireGuard prüfen")
    commands.add_parser("status", help="Gerät und Dienste anzeigen")
    commands.add_parser("uebergabe", help="kopierbare Geräteübersicht ohne Zugangsdaten anzeigen")
    commands.add_parser("wireguard", help="VPN-Peer konfigurieren")
    commands.add_parser("recovery", help="Start der USB-Wiederherstellung anzeigen")
    commands.add_parser("peer-info", help="öffentlichen WireGuard-Schlüssel anzeigen")
    commands.add_parser("ping", help="WAN-Gateway und eingerichteten VPN-Hub anpingen")
    commands.add_parser("export-cert", help="öffentliches Zertifikat auf USB-Stick schreiben")
    commands.add_parser("passwort", help="lokal einen zufälligen Passwortvorschlag anzeigen")
    format_usb = commands.add_parser("format-usb", help="ausgehängtes USB-Gerät nach Bestätigung als FAT32 formatieren")
    format_usb.add_argument("device", help="Gerätepfad des gesamten Sticks aus lsblk, zum Beispiel /dev/sda")
    serve = commands.add_parser("publish", help="fertigen lokalen Inhalt atomar aktivieren")
    serve.add_argument("source", help="Ordner mit fertigem HTML-Paket")
    serve.add_argument("version", help="eindeutige Versionsbezeichnung")
    serve.add_argument("--cms-export", action="store_true", help="Dateigrößen und SHA-256 im CMS-Manifest prüfen")
    commands.add_parser("close-wan", help="temporäre WAN-SSH-Freigabe entfernen")
    register_player = commands.add_parser("register-player", help="Player-Zertifikat für die Statusseite hinterlegen")
    register_player.add_argument("address")
    register_player.add_argument("fingerprint")
    remove_player = commands.add_parser("remove-player", help="Player-Link von der Statusseite entfernen")
    remove_player.add_argument("address")
    # Interne systemd-Einstiegspunkte werden nicht als Benutzerbefehle angezeigt.
    internal = {"_lan": lan, "_button": watch_button, "_device_status": write_device_status}
    if len(sys.argv) == 2 and sys.argv[1] in internal and os.geteuid() == 0:
        return safe(internal[sys.argv[1]], None)
    args = parser.parse_args()
    if args.command == "passwort":
        return safe(suggest_password, args)
    if os.geteuid() != 0:
        parser.error("Bitte mit sudo auf dem NanoPi ausführen.")
    handlers = {"install": configure, "check": check, "status": status, "uebergabe": handover, "wireguard": wireguard,
                "recovery": recovery,
                "peer-info": lambda _: peer_info(host.load_site()), "ping": ping,
                "export-cert": run_export, "format-usb": lambda args: usb.format_fat32(args.device),
                "publish": serve_package, "close-wan": close_wan,
                "register-player": lambda args: player_admin.register(host.load_site(), args.address, args.fingerprint),
                "remove-player": lambda args: player_admin.remove(host.load_site(), args.address)}
    return safe(handlers[args.command], args)


def safe(handler, args):
    try:
        return handler(args)
    except (EOFError, KeyboardInterrupt):
        print("\nAbgebrochen.", file=sys.stderr)
        return 2
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"fluxo SERVER: {exc}", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.strip(), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
