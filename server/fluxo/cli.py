"""Geführte Installation und lokale Betriebsbefehle."""
import argparse
import getpass
import hashlib
import ipaddress
import json
import logging
import os
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlencode

from . import __version__, access, approval, config, device_metrics, diagnostics, host, lan_access, player_admin, release, security_log, usb
from .media import atomic_write, locked, publish

STATIC = Path(__file__).resolve().parents[1]
SETUP_LOCK = Path("/run/lock/fluxo-install.lock")
INSTALL_DECLINED = 3


CHOICE_LABELS = {
    "ja": "yes", "nein": "no", "testen": "retry", "ändern": "edit",
    "abbrechen": "cancel", "isoliert": "isolated", "kundennetz": "customer-network",
}


def ask(label, default=None, validate=str, optional=False, *, prefix=""):
    while True:
        prompt = label + (f" [{CHOICE_LABELS.get(default, default)}]" if default else "") + ": " + prefix
        value = input(prompt).strip() or default or ""
        if optional and not value:
            return ""
        if not value:
            print("Enter a value.")
            continue
        try:
            return validate(value)
        except (ValueError, TypeError) as exc:
            print(exc)


def choice(*values):
    labels = {CHOICE_LABELS.get(value, value): value for value in values}

    def validate(value):
        if value in labels:
            return labels[value]
        if value in values:
            return value
        raise ValueError(f"Choose one of {', '.join(labels)}.")
    return validate


def device_id(text):
    if re.fullmatch(r"[0-9]{4}", text) is None:
        raise ValueError("Enter exactly four digits, for example 5873.")
    return text


def vpn_questions(site, choose_endpoint):
    url = (ask("WireGuard endpoint", site.vpn_endpoint, config.endpoint)
           if choose_endpoint else site.vpn_endpoint)
    key = ask("WireGuard hub public key", site.vpn_public_key, config.public_key)
    address = ask("SERVER tunnel IP (without /32)", site.vpn_address,
                  lambda value: str(ipaddress.IPv4Address(value)))
    gateway = ask("WireGuard hub tunnel IP (without /24)", site.vpn_gateway,
                  lambda value: str(ipaddress.IPv4Address(value)))
    return replace(site, vpn_endpoint=url, vpn_address=address,
                   vpn_gateway=gateway, vpn_public_key=key)


def collect_identity(previous):
    number = previous.device_id if previous else ask(
        "Four-digit device ID from the label", validate=device_id, prefix="fluxo-"
    )
    if previous:
        print(f"Keeping the current device ID: {number}")
    label = ask("Display name (press Enter to skip)", previous.label if previous else "", optional=True)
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
        raise ValueError("Setup needs two physical Ethernet interfaces.")
    print("Detected Ethernet interfaces: " + ", ".join(ports))
    default = previous.wan if previous else host.default_wan()
    manual = (default not in ports or len(ports) != 2 or
              ask("Configure network settings manually (yes/no)", "nein", choice("ja", "nein")) == "ja")
    wan = ask("WAN interface connected to the setup computer or router", default, choice(*ports)) if manual else default
    remaining = [name for name in ports if name != wan]
    lan_default = previous.lan if previous and previous.lan in remaining else remaining[0]
    lan = ask("LAN interface connected to the PLAYER switch", lan_default, choice(*remaining)) if manual else lan_default
    mode = previous.mode if previous else "isoliert"
    address = previous.lan_address if previous else config.LAN_DEFAULT
    alias = suggested
    if manual:
        alias = ask("DNS alias without dots or a domain", suggested, config.hostname, optional=True)
        mode = ask("LAN mode (isolated/customer-network)", mode, choice("isoliert", "kundennetz"))
        address = ask("Static SERVER LAN IP with prefix length", address, lambda value: str(config.ipv4(value)))
    if mode == "isoliert":
        print("Connect the LAN cable to a dedicated PLAYER switch. The SERVER offers DHCP only on this port.")
    first = last = ""
    if mode == "isoliert":
        first, last = config.default_pool(address)
        if previous and previous.lan_address == address:
            first, last = previous.pool_first or first, previous.pool_last or last
        if manual:
            first = ask("First DHCP address", first, lambda value: str(ipaddress.IPv4Address(value)))
            last = ask("Last DHCP address", last, lambda value: str(ipaddress.IPv4Address(value)))
    endpoint = ask("WireGuard endpoint", previous.vpn_endpoint if previous else config.ENDPOINT, config.endpoint)
    site = config.Site(number, label, alias, wan, lan, mode, address, first, last, vpn_endpoint=endpoint)
    if previous:
        site = replace(site, vpn_address=previous.vpn_address,
                       vpn_gateway=previous.vpn_gateway, vpn_public_key=previous.vpn_public_key,
                       vpn_https=previous.vpn_https)
    return site.verify()


def peer_info(site):
    private = host.ensure_private_key()
    key = host.out("wg", "pubkey", input_text=private + "\n")
    print(f"Device: {site.name}\nWireGuard endpoint: {site.vpn_endpoint}\nDevice public key: {key}")
    if site.vpn_enabled:
        print(f"On the hub, use this address for the peer: AllowedIPs = {site.vpn_address}/32")
    else:
        print("Tunnel is not configured.")


def wireguard_candidate(old, default, *, choose_endpoint):
    print("\n>>> CONFIGURE THE WIREGUARD PEER ON THE HUB")
    peer_info(old)
    print("Keep this terminal open and open the hub admin page in your browser.")
    if old.vpn_endpoint == config.ENDPOINT:
        print("Open the fluxo hub: https://vpn.fluxo.systems/ · Interfaces → wg0")
    print(f"1. Open settings for {old.name}. If the peer does not exist, "
          "add it using this device name.")
    print("2. Paste the device public key shown above into Public key. "
          "If you reflashed the device, replace its old public key.")
    print("3. Under IP addresses, keep the current assignment or choose a free "
          "tunnel IP with /32. Under Allowed IPs, enter the hub tunnel IP with /32. "
          "Leave additional allowed IPs blank.")
    print("4. Leave the peer's pre-shared key blank. Clear any existing value, "
          "save the peer and reopen it to check the field.")
    print("5. Have the hub interface public key and tunnel IP ready, along with "
          "the peer tunnel IP. Enter both IPs without a prefix here.")
    if ask("Did you save the peer on the hub with the pre-shared key blank (yes/no)", default,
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
            print("Could not restore the previous VPN configuration.", file=sys.stderr)
        raise
    return key


def verify_wireguard(site):
    reachable = vpn_ping(site)
    handshake = bool(latest_handshake())
    print(f"{'PASS' if handshake else 'FAIL'} WireGuard handshake")
    print(f"{'PASS' if reachable else 'FAIL'} Ping to hub {site.vpn_gateway} over WireGuard")
    if handshake and not reachable:
        print("The tunnel is up. Check the peer tunnel IP and whether the hub allows ping.")
    return handshake and reachable


def pair_wireguard(old, default, *, choose_endpoint=True):
    site = wireguard_candidate(old, default, choose_endpoint=choose_endpoint)
    if site is None:
        if not old.vpn_enabled:
            print("Resume later with: sudo fluxo-server wireguard")
            return 1
        return 0
    if old.vpn_https and (site.vpn_address, site.vpn_gateway) != (old.vpn_address, old.vpn_gateway):
        raise ValueError("Turn off maintenance HTTPS in setup before changing either tunnel address.")
    start_wireguard(site, old)
    atomic_write(host.CONFIG / "site.json", site.json())
    if not verify_wireguard(site):
        print("VPN settings saved. After checking the hub, test again with "
              "sudo fluxo-server check --expect-vpn")
        return 1
    return 0


def config_access_handover(site, *, first_setup):
    print("\nSERVER Config: " + ", ".join(f"https://{name}/config/" for name in site.https_names))
    print("Open this address from the PLAYER LAN before pairing this SERVER with the CMS.")
    print("SSH uses your key. sudo and the device console use the device account password.")
    print("Use the device PIN to sign in and the SERVER password to unlock admin settings.")
    if first_setup and sys.stdin.isatty() and sys.stdout.isatty():
        print(f"Device PIN: {host.device_pin()}")
        print(f"SERVER Config password: {host.config_password()}")
        print("Save the SERVER Config password in the team's password vault for the site.")
    else:
        print("Retrieve the PIN with sudo fluxo-server config-pin and the SERVER Config password with sudo fluxo-server config-password.")


def setup_certificate(site, apt_env):
    print(f"\nPLAYER HTTPS · {site.ca_filename}")
    print("Use SERVER Config to download the public certificate, or export it here. "
          "The button never formats the drive. Verify the SHA-256 fingerprint in the handover.")
    if ask("Export to a USB drive on the SERVER now (yes/no)", "nein", choice("ja", "nein")) != "ja":
        print("Later, with USB protection configured, use CERT (USER/CRT) or sudo fluxo-server export-cert.")
        return True
    policy = usb.usb_policy
    try:
        if not policy.configured():
            if any(path.exists() for path in (policy.CONFIG, policy.DROPIN, policy.RULES, Path(policy.GUARD))):
                raise ValueError("Existing USB settings need review. Configure the SERVER USB policy first.")
            print("Disconnect USB devices and use built-in Ethernet. USBGuard blocks external USB devices, "
                  "including keyboards and network adapters. Keep the drive unplugged until prompted.")
            if ask("Install USBGuard and configure the SERVER policy (yes/no)", "nein", choice("ja", "nein")) != "ja":
                raise ValueError("USB protection was not enabled.")
            host.run("apt-get", *host.APT_INSTALL_OPTIONS, "--no-install-recommends", "install", "usbguard", env=apt_env)
            if not policy.configure(False):
                raise ValueError("USB protection was not configured.")
        print("Insert one USB drive with one FAT32 partition directly into this SERVER. "
              "No special label is needed. A different file with the same name will be preserved.")
        while True:
            if ask("Drive connected and ready to write (yes/no)", "nein", choice("ja", "nein")) != "ja":
                print("Export skipped. Use CERT later.")
                return True
            try:
                usb.export()
                print("Remove the drive. On the prepared PLAYER, insert it and briefly press CERT.")
                return True
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                print(f"Export failed. Check the drive and USB protection. {exc}")
                if ask("Try another export (yes/no)", "nein", choice("ja", "nein")) != "ja":
                    return False
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Could not prepare USB export. {exc}")
        return False


def setup_project_key(requested):
    """Run after confirmation, before changing access or starting any services."""
    path = approval.PUBLIC
    if requested is None and not path.exists() and not path.is_symlink():
        requested = input("Paste the public project key from Open approvals (64 characters): ").strip()
        if requested != input("Confirm with the public key from the independent project record: ").strip():
            raise ValueError("The CMS project keys differ. Check the assignment before continuing.")
    if requested is not None:
        if not re.fullmatch("[0-9a-f]{64}", requested) or requested == "0" * 64:
            raise ValueError("A valid CMS public project key is required before setup.")
        if not path.exists() and not path.is_symlink():
            with tempfile.NamedTemporaryFile(dir=path.parent) as temp:
                temp.write(requested.encode("ascii"))
                temp.flush()
                os.fchmod(temp.fileno(), 0o644)
                os.fsync(temp.fileno())
                os.link(temp.name, path)
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o644 or info.st_size not in (64, 65)):
        raise ValueError("Check the installed project key file and its permissions.")
    fingerprint = approval.project_fingerprint()
    if fingerprint == "missing" or (requested is not None and
            fingerprint != hashlib.sha256(bytes.fromhex(requested)).hexdigest()):
        raise ValueError("The installed project key is invalid or belongs to another project. No key replaced.")
    print("CMS project key verified · SHA-256 " + fingerprint)
    return fingerprint


def configure(args, *, release_key=None, project_key=None):
    with locked(SETUP_LOCK):
        host.verify_host()
        print(f"\n{access.LOGO}\n")
        connection = os.environ.get("SSH_CONNECTION", "").split()
        setup_ssh = str(ipaddress.IPv4Address(args.provision_ssh)) if args.provision_ssh else ""
        if setup_ssh and len(connection) == 4 and connection[0] != setup_ssh:
            raise ValueError("The setup computer IP does not match the current SSH connection.")
        previous = host.initial_site()
        verify_before_handover = len(connection) == 4 and previous is None
        if verify_before_handover and not setup_ssh:
            source = ipaddress.ip_address(connection[0])
            if source.version == 4:
                setup_ssh = str(source)
        number, label = collect_identity(previous)
        user = f"fluxo-{number}"
        print(f"SSH and sudo account: {user}")
        prepare_access(user, connection)
        access.verify(user)
        site = collect(previous, number, label)
        if connection and not setup_ssh and connection[0] != site.vpn_gateway:
            print("Setup keeps this SSH session open. "
                  "The firewall blocks new WAN connections once it starts.")
        host.verify_network(site, previous)
        print(f"\n{site.name} · LAN {site.lan_address}")
        print(f"Check the cables. Connect WAN {site.wan} to the router or Mac and LAN {site.lan} to the PLAYER switch.")
        print(f"WireGuard endpoint: {site.vpn_endpoint}")
        if setup_ssh:
            print(f"Setup allows WAN SSH from {setup_ssh} for up to {host.WAN_SETUP_MINUTES} minutes.")
        print("Press Enter to use these settings or type no to cancel.")
        if ask("Are the cables and settings correct, and should setup start (yes/no)", "ja",
               choice("ja", "nein")) != "ja":
            print("fluxo setup canceled. You can still use the current setup connection.")
            return INSTALL_DECLINED
        apt_env = None
        if verify_before_handover:
            print("\nInstalling tools for the VPN test.", flush=True)
            apt_env = host.install_wireguard_tools(args.package_cache)
            site_with_vpn = wireguard_candidate(site, None, choose_endpoint=False)
            if site_with_vpn is None:
                print("Setup paused. Run it again once you have saved the peer on the hub.")
                return 1
            while True:
                print("\nChecking the VPN connection over WAN.", flush=True)
                try:
                    key = start_wireguard(site_with_vpn, site)
                except subprocess.CalledProcessError as exc:
                    print(f"Could not start WireGuard: {exc}", file=sys.stderr)
                else:
                    if verify_wireguard(site_with_vpn):
                        break
                    host.persist_vpn(site, key)
                print("On the hub, verify the device public key. Open the saved peer and confirm its "
                      "pre-shared key is blank.")
                print("If the handshake still fails after clearing the pre-shared key, "
                      "disable the peer and save it. Reopen it, enable the peer "
                      "and save again.")
                print("Keep WAN connected and leave this window open. Press Enter to retry. "
                      "Choose edit to correct the endpoint, hub key or tunnel IPs.")
                action = ask("Retry the VPN test, edit settings or cancel (retry/edit/cancel)",
                             "testen", choice("testen", "ändern", "abbrechen"))
                if action == "abbrechen":
                    print("Setup paused. You can still use the current setup connection.")
                    return 1
                if action == "ändern":
                    site_with_vpn = vpn_questions(site_with_vpn, True).verify()
            site = site_with_vpn
        if site.vpn_enabled:
            print("Maintenance HTTPS lets the WireGuard hub reach this SERVER's web pages. "
                  "The hub must separately authorize each maintenance peer.")
            vpn_https = ask("Allow HTTPS from the WireGuard hub (yes/no)",
                            "ja" if site.vpn_https else "nein", choice("ja", "nein")) == "ja"
            site = replace(site, vpn_https=vpn_https).verify()
            if host.LEGACY_VPN_HTTPS_FIREWALL.is_file():
                raise ValueError("This device uses a manually installed VPN HTTPS firewall rule. "
                                 "Follow the maintenance guide to migrate it before running setup.")
        project_fingerprint = setup_project_key(project_key)
        access.harden_ssh(user)
        access.lock_factory_accounts()
        access.install_banner()
        print("\nInstalling Debian services and checking required packages.", flush=True)
        host.install_dependencies(site, args.package_cache, apt_env=apt_env)
        if release_key is not None:
            release.trust_key(release_key)
        pending = host.pending_package_changes()
        if not verify_before_handover:
            key = host.ensure_private_key()
        print("\nWriting and checking service configuration.", flush=True)
        host.write_runtime(site, previous, STATIC, setup_ssh)
        if site.vpn_enabled:
            host.persist_vpn(site, key)
        if site.vpn_https or (previous and previous.vpn_https):
            host.configure_vpn_https(site, previous)
            host.run("systemctl", "start", "fluxo-status.service")
        config_access_handover(site, first_setup=previous is None)
        if site.mdns_names:
            print("Offline names on the PLAYER LAN: " + ", ".join(f"https://{name}/" for name in site.mdns_names))
        print("System check: sudo fluxo-server check")
        if verify_before_handover:
            result = 0 if verify_wireguard(site) else 1
        else:
            result = pair_wireguard(site, "nein" if site.vpn_enabled else None, choose_endpoint=False)
        if setup_ssh and result == 0:
            print("\n>>> TEST MAINTENANCE SSH IN A SECOND TERMINAL")
            print("Keep this window open. On the maintenance computer, activate its WireGuard profile "
                  "and use the SSH host name or relay address provided by the hub administrator.")
            print(f"Sign in as {site.name}, then run this command on the device:")
            print('   sudo SSH_CONNECTION="$SSH_CONNECTION" fluxo-server check --from-vpn')
            if site.vpn_https:
                print("Also open the maintenance HTTPS address provided by the hub administrator.")
            print("Choose yes if the maintenance checks pass. This closes the temporary WAN SSH access. "
                  "Choose no if you cannot complete the test. The temporary access will still expire.")
            if ask("Did maintenance access work and can setup close WAN SSH now (yes/no)", "nein",
                   choice("ja", "nein")) == "ja":
                close_wan_access(host.load_site())
            else:
                print("Maintenance access still needs verification. WAN SSH closes automatically when it expires or the device restarts. "
                      "The Debian console on the device is still available.")
                result = result or 1
        elif setup_ssh:
            print("WAN SSH closes automatically when it expires or the device restarts. "
                  "Continue pairing in this terminal before then, or use the local console later.")
        checks = check(argparse.Namespace(expect_vpn=True, expect_closed_wan=True, from_vpn=False))
        if checks == 0:
            host.remove_legacy_network_pin()
        result = max(result, checks)
        if pending:
            print("PENDING Debian package changes. Review them with apt-get --simulate dist-upgrade before handover.")
            for change in pending:
                print(change)
            result = 1
        if host.REBOOT_REQUIRED.is_file():
            print("PENDING Debian needs a restart. Run the checks again after restarting.")
            result = 1
        if approval.project_fingerprint() != project_fingerprint:
            print("CMS project key verification failed. Do not hand over this SERVER.")
            result = 1
        if result:
            print("Setup requires follow-up. Complete the checks above.")
        handover(None)
        if not setup_certificate(site, apt_env):
            print("USB export pending. After checking USB protection run sudo fluxo-server export-cert.")
            result = 1
        if not pending:
            host.clear_package_cache()
        if ask("Show recovery instructions now (yes/no)", "nein", choice("ja", "nein")) == "ja":
            recovery(None)
        else:
            print("To see USB recovery instructions later, run sudo fluxo-server recovery.")
        return result


def prepare_access(user, connection):
    access.ensure_account(user)
    if access.needs_password(user):
        print("\n>>> CHOOSE A NEW DEVICE PASSWORD")
        print("Save a unique device password in the team vault. Enter it at New password and "
              "Retype new password. The terminal hides what you type.")
        if sys.stdout.isatty() and ask("Show a suggested password (yes/no)", "nein", choice("ja", "nein")) == "ja":
            suggest_password(None)
        host.run("passwd", user)
        if access.needs_password(user):
            raise ValueError("Choose a password different from the factory password.")
    if not access.has_key(user):
        print("\n>>> ADD YOUR PUBLIC SSH KEY")
        print("1. Leave this window open and open another terminal tab on the setup computer "
              "(PowerShell on Windows).")
        print("2. Copy the public key for your operating system:\n"
              "   macOS:   pbcopy < ~/.ssh/id_ed25519.pub\n"
              "   Windows: Get-Content $env:USERPROFILE\\.ssh\\id_ed25519.pub | Set-Clipboard\n"
              "   Ubuntu:  cat ~/.ssh/id_ed25519.pub   (copy the displayed line)")
        print("   If your key uses another name, use its .pub file.\n"
              "   If you need to create a key, run ssh-keygen -t ed25519. Press Enter to accept the "
              "suggested path. Cancel if asked to overwrite an existing key. "
              "Then run the copy command again.")
        print("3. Return to this window, paste the line and press Enter.")
        access.add_key(user, ask("Public SSH key"))
    target = connection[2] if len(connection) == 4 else "NANOPI_IP"
    print("\n>>> TEST THE SSH KEY AND DEVICE PASSWORD IN THE SECOND TERMINAL")
    print("1. Leave setup open. Run the full line below in the second terminal.")
    print(f'   ssh -t -o PreferredAuthentications=publickey {user}@{target} '
          '"sudo -k -v && echo PASS SSH and sudo"')
    print("2. Enter the new device password when sudo asks for it.")
    print("3. Once you see PASS SSH and sudo, come back here and type yes. "
          "If it fails, leave setup here and retry the command.")
    if ask("Did you see PASS SSH and sudo (yes/no)", validate=choice("ja", "nein")) != "ja":
        raise ValueError("Verify the new account before turning off factory access.")


def cert_status(_args):
    report = host.ca_validity()
    report["sha256"] = host.ca_fingerprint()
    print(json.dumps(report, sort_keys=True))
    return 0 if report["state"] == "ok" else 1 if report["state"] == "renewal_due" else 2


def handover(_args):
    site = host.load_site()
    validity = host.ca_validity()
    wan = host.wan_setup_open(site)
    web_host = (site.mdns_names or site.names)[-1]
    values = [
        ("Device", "fluxo SERVER"),
        ("ID", site.device_id),
        ("Name", " ".join(site.label.split())),
        ("DNS-Alias", site.alias),
        ("Hostname", site.name),
        ("SERVER Config", f"https://{web_host}/config/"),
        ("Config sign-in", "Device PIN from sudo fluxo-server config-pin"),
        ("LAN", f"{site.lan_address} ({CHOICE_LABELS[site.mode]})"),
        ("DHCP range", f"{site.pool_first} – {site.pool_last}" if site.pool_first else "Customer network"),
        ("VPN-Peer", site.name if site.vpn_enabled else "not paired"),
        ("Device VPN IP", site.vpn_address or "–"),
        ("Hub VPN IP", site.vpn_gateway or "–"),
        ("VPN endpoint", site.vpn_endpoint),
        ("Software version", __version__),
        ("CMS project key SHA-256", approval.project_fingerprint()),
        ("CMS delivery", {"running": "service running", "stopped": "service stopped",
                          "unconfigured": "not configured"}[diagnostics.cms_delivery_state()]),
        ("SSH account", site.name),
        ("SSH-Port", "22 over WireGuard"),
        ("Temporary WAN SSH", {True: "open", False: "closed", None: "unknown"}[wan]),
        ("Device password vault reference", site.name),
        ("HTTPS root certificate file", site.ca_filename),
        ("HTTPS root certificate URL", f"https://{web_host}/{site.ca_filename}"),
        ("Root certificate SHA-256", host.ca_fingerprint() or "unavailable"),
        ("Root certificate expires (UTC)", validity["not_after"]),
        ("Root certificate lifetime check", validity["state"]),
        ("HTTPS from the VPN hub", "enabled" if site.vpn_https else "disabled"),
    ]
    print("\nDevice handover · copy this record")
    for label, value in values:
        print(f"{label}: {value or '–'}")
    host_key = Path("/etc/ssh/ssh_host_ed25519_key.pub")
    if host_key.is_file():
        public_key = " ".join(host_key.read_text().split()[:2])
        fingerprint = host.out("ssh-keygen", "-lf", str(host_key)).split()[1]
        print(f"SSH host public key: {public_key}")
        print(f"SSH host key fingerprint: {fingerprint}")
    print("Update the vault reference if you stored the password under a different name.")
    if not (host.CMS_CONFIG.is_file() or host.CMS_PAIRED_CONFIG.is_file()):
        print("For CMS playback, create a pairing link under Signage → Devices → your SERVER.")
        print("Paste the link under Connect to CMS in SERVER Config.")
    return 0


def wireguard(_args):
    with locked(SETUP_LOCK):
        return pair_wireguard(host.load_site(), None)


def recovery(_args):
    print("\nNanoPi R3S-LTS USB recovery")
    print("1. From Debian, run sudo poweroff and unplug the power supply.")
    print("2. Hold MASK and connect the SERVER to the computer with a USB data cable. "
          "Hold the button for at least three seconds.")
    print("3. Flash the matching Debian 13 Core USB image using the vendor instructions. "
          "This erases the device configuration and content on the eMMC.")
    print("4. Start Debian, run fluxo-server install, then update the WireGuard peer and trusted HTTPS root certificate.")
    print("Vendor instructions: https://wiki.friendlyelec.com/wiki/index.php/NanoPi_R3S#Option_3:_Install_OS_via_USB")
    print("This image does not support automatic A/B recovery.")
    return 0


def close_wan(_args):
    with locked(SETUP_LOCK):
        current = host.load_site()
        close_wan_access(current)
    return 0


def close_wan_access(current):
    if not current.setup_ssh:
        host.run("nft", "flush", "set", *host.WAN_SETUP_TABLE)
        print("New WAN SSH connections are blocked.")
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
    print("New WAN SSH connections are blocked.")


def lan(_args):
    site = host.load_site()
    host.run("ip", "link", "set", "dev", site.lan, "up")
    host.run("ip", "address", "replace", site.lan_address, "dev", site.lan)
    return 0


def status(_args):
    site = host.load_site()
    print(f"{site.name} · fluxo SERVER {__version__}")
    print(f"LAN: {site.lan_address} ({CHOICE_LABELS[site.mode]}) · WAN: {site.wan}")
    print("URLs: " + ", ".join(f"https://{name}/" for name in site.https_names))
    print("Content version: " + (diagnostics.content_version() or "none"))
    for unit in (*host.UNITS, "wg-quick@fluxo"):
        if (unit in host.ISOLATED_UNITS and site.mode == "kundennetz") or (unit == "wg-quick@fluxo" and not site.vpn_enabled):
            print(f"{unit}: disabled in this mode")
        else:
            print(f"{unit}: {'active' if host.service_active(unit) else 'inactive'}")
    wan = host.wan_setup_open(site)
    if wan is None:
        print("Could not check temporary WAN SSH access.")
    elif wan:
        print("Temporary WAN SSH access is open. Close it with: sudo fluxo-server close-wan")
    if site.vpn_enabled and host.service_active("wg-quick@fluxo"):
        seconds = latest_handshake()
        print(f"WireGuard: last handshake {max(0, int(time.time()) - seconds)} seconds ago"
              if seconds else "WireGuard: waiting for the first handshake from the hub")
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
    host.publish_ca()
    try:
        devices = lan_access.refresh(site)
    except (OSError, ValueError, subprocess.SubprocessError):
        logging.exception("Could not refresh device internet access")
        devices = player_admin.lan_devices(site, now, [])
    from . import assignment
    verified = player_admin.players(site, with_fingerprints=True)
    try:
        if assignment.rediscover(site, devices, verified, now):
            verified = player_admin.players(site, with_fingerprints=True)
    except (OSError, ValueError, subprocess.SubprocessError):
        logging.warning("PLAYER address check deferred")
    ids = [player["id"] for player, _ in verified]
    routes = {}
    for player, fingerprint in verified:
        route = player["id"] if player["id"] and ids.count(player["id"]) == 1 else player["address"]
        player["settings_id"] = route
        routes[route] = {"address": player["address"], "fingerprint": fingerprint,
                         "prefix": player.pop("prefix", "")}
    atomic_write(host.PLAYER_SETTINGS_ROUTES, json.dumps({"updated_at": now, "routes": routes,
                 "hosts": [f"{name}:{host.PLAYER_SETTINGS_HTTPS_PORT}" for name in site.https_names]}) + "\n", 0o644)
    if assignment.enabled():
        report["factory_assigned"] = True
    report.update(device_id=site.device_id, player_lan=site.lan, player_network=site.lan_address,
                  vpn_address=site.vpn_address if site.vpn_enabled else "",
                  wireguard=diagnostics.wireguard_state(site, now),
                  integrity=release.boot_integrity(),
                  overview=device_metrics.overview(), temperatureC=device_metrics.temperature_c(), storage=device_metrics.storage(host.DATA),
                  lan_devices=devices,
                  player_contacts=diagnostics.player_contacts(now),
                  player_admin=[player for player, _ in verified], updated_at=now,
                  player_settings_port=host.PLAYER_SETTINGS_HTTPS_PORT)
    atomic_write(host.DEVICE_STATUS, json.dumps(report) + "\n", 0o644)
    security_log.collect()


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
    lan_only = getattr(args, "lan_only", False)
    active = [unit for unit in host.UNITS if unit not in host.ISOLATED_UNITS or site.mode == "isoliert"]
    results = [(unit, host.service_active(unit)) for unit in active]
    results.append(("PLAYER settings relay", host.service_active(host.PLAYER_SETTINGS_UNIT)))
    results.append(("CMS pairing socket", host.service_active(host.CMS_PAIR_UNITS[0])))
    results.append(("Device status timer", host.service_active(host.STATUS_TIMER)))
    if site.mode == "isoliert":
        permissions = lan_access.snapshot()
        results.append(("Device internet permissions refreshed",
                        host.service_active(host.INTERNET_UNITS[0]) and permissions is not None
                        and not permissions.get("stale")))
    results.append(("HTTPS certificate recovery timer", host.service_active(host.TLS_CLOCK_TIMER)))
    validity = host.ca_validity()
    results.append((f"HTTPS root CA lifetime: {validity['state']} (expires {validity['not_after'] or 'unknown'})",
                    validity["state"] in ("ok", "renewal_due")))
    if validity["state"] == "renewal_due":
        print("WARN Plan the local HTTPS CA replacement: one year or less remains. Maintenance updates remain available.")
    port = host.PLAYER_SETTINGS_HTTPS_PORT
    results.append(("PLAYER settings HTTPS on the PLAYER LAN", host.CA.is_file() and probe(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5",
        "--cacert", str(host.CA), "--resolve", f"{site.name}:{port}:{site.lan_ip}",
        f"https://{site.name}:{port}/.well-known/fluxo-player-settings-health")))
    if not lan_only and host.vpn_settings_enabled(site):
        results.append(("PLAYER settings socket on WireGuard", host.service_active(host.VPN_SETTINGS_SOCKET.name)))
    for name in site.https_names:
        results.append((f"HTTPS {name} with the root certificate", host.CA.is_file() and diagnostics.https_health(site, name)))
    results.append(("SERVER Config and status data require HTTPS sign-in", check_config_access(site, port)))
    results.append(("Public HTTPS root certificate download", host.CA.is_file() and probe(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5",
        "--cacert", str(host.CA), "--resolve", f"{site.name}:443:{site.lan_ip}",
        f"https://{site.name}/{site.ca_filename}")))
    results.append(("Centrifugo Health", probe(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5", "http://127.0.0.1:8101/health")))
    results.append(("Certificate service has claimed the USER button", diagnostics.CERT_BUTTON_READY.is_file()))
    if not lan_only and (site.vpn_enabled or args.expect_vpn or args.from_vpn):
        active_vpn = site.vpn_enabled and host.service_active("wg-quick@fluxo")
        reachable = active_vpn and vpn_ping(site)
        results.append(("WireGuard handshake", active_vpn and bool(latest_handshake())))
        results.append(("Ping over WireGuard", reachable))
    elif not lan_only:
        print("PENDING Configure the WireGuard peer and test the tunnel from the hub.")
    if getattr(args, "expect_no_device_internet", False):
        results.append(("Site lock enabled, no LAN device grants or forwarding",
                        diagnostics.device_internet_locked(site)))
    if args.expect_closed_wan:
        wan = host.wan_setup_open(site)
        results.append(("WAN SSH exception closed and firewall loaded",
                        wan is False and diagnostics.firewall_loaded()))
        results.append(("Global IPv4 and IPv6 forwarding disabled", diagnostics.ip_forwarding_disabled()))
        results.append(("ADB host service confined to loopback", diagnostics.adb_listener_local(diagnostics.listeners())))
        if wan is None:
            print("Could not check the WAN SSH exception. Inspect the active fluxo firewall rules.")
    if args.from_vpn:
        results.append((f"This SSH session reaches {site.name} through the WireGuard hub",
                        maintenance_connection(site)))
    for item, ok in results:
        print(f"{'PASS' if ok else 'FAIL'} {item}")
    print("Check DHCP, DNS and .local names from a PLAYER on the isolated LAN. Check USB export and LED flashes on the SERVER.")
    return 0 if all(ok for _, ok in results) else 1


def check_config_access(site, port):
    if not host.CA.is_file():
        return False
    curl = ("curl", "--noproxy", "*", "--silent", "--max-time", "5", "--cacert", str(host.CA),
            "--resolve", f"{site.name}:{port}:{site.lan_ip}", "--output", "/dev/null",
            "--write-out", "%{http_code}")
    url = f"https://{site.name}:{port}{host.CONFIG_URL_PATH}"
    login = 'data = "' + urlencode({"pin": host.device_pin()}) + '"\n'
    protected = (url + "status.json", url + "network")
    anonymous = [host.run(*curl, path, capture=True, check=False) for path in protected]
    if any(response.returncode or response.stdout != "401" for response in anonymous):
        return False
    origin = f"https://{site.name}:{port}"
    with tempfile.TemporaryDirectory(prefix="fluxo-config-check-") as directory:
        cookie = str(Path(directory) / "cookie")
        signed_in = host.run(*curl, "--cookie-jar", cookie, "-H", f"Origin: {origin}", "--config", "-",
                             url + "login", capture=True, check=False, input_text=login)
        if signed_in.returncode or signed_in.stdout != "303":
            return False
        paths = (url, *protected)
        status = [host.run(*curl, "--cookie", cookie, path, capture=True, check=False) for path in paths]
        host.run(*curl, "--cookie", cookie, "-H", f"Origin: {origin}", "-X", "POST", url + "logout",
                 capture=True, check=False)
        return all(not response.returncode and response.stdout == "200" for response in status)


def show_config_password(args):
    if args.set_password:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise ValueError("Set the SERVER password from an interactive terminal.")
        password = getpass.getpass("New SERVER Config password: ")
        if not host.valid_config_password(password):
            raise ValueError("Use 12 to 128 printable characters without leading or trailing whitespace.")
        if password != getpass.getpass("Repeat the new SERVER Config password: "):
            raise ValueError("The passwords did not match.")
        with locked(SETUP_LOCK):
            host.rotate_config_password(password)
        print("SERVER Config password saved. Existing sessions have ended.")
        return
    if args.rotate:
        if not sys.stdout.isatty():
            raise ValueError("Rotate Config credentials from an interactive terminal.")
        with locked(SETUP_LOCK):
            print(host.rotate_config_password())
    else:
        print(host.config_password())


def ping(_args):
    site = host.load_site()
    gateway = next((route.get("gateway") for route in host.routes()
                    if route.get("dst") == "default" and route.get("dev") == site.wan), None)
    tests = [(site.wan, gateway)]
    if site.vpn_enabled:
        tests.append(("fluxo", site.vpn_gateway))
    outcomes = []
    for interface, address in tests:
        print(f"{interface}: {address or 'No gateway'}", flush=True)
        outcomes.append(bool(address) and host.run(
            "ping", "-I", interface, "-c", "2", "-W", "2", address, check=False).returncode == 0)
    return 0 if all(outcomes) else 1


def serve_package(args):
    host.load_site()
    if (host.CMS_SITE / "current.json").is_file():
        raise ValueError("This SERVER plays a CMS-delivered version. Use Deliver and Activate in the CMS.")
    publish(host.CONTENT, Path(args.source), args.version, cms_export=args.cms_export)
    print(f"Active content: {args.version}")
    return 0


def connect_cms(_args):
    from . import cms
    with locked(SETUP_LOCK):
        return cms.connect(STATIC)


def run_export(_args):
    usb.export()
    return 0


def watch_button(_args):
    usb.watch()


def suggest_password(_args):
    if not sys.stdout.isatty():
        raise ValueError("Run the password generator in an interactive terminal.")
    alphabet = "23456789abcdefghjkmnpqrstuvwxyz"
    print("-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(4)))
    return 0


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(prog="fluxo-server", description="Set up and check fluxo SERVER")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("install", help="run guided setup on the SERVER")
    install.add_argument("--provision-ssh", metavar="MAC-IP", default="",
                         help="allow WAN SSH from this IPv4 address for up to 30 minutes during setup")
    install.add_argument("--package-cache", type=Path, metavar="ORDNER",
                         help="reuse matching Debian packages from an unpacked cache")
    install.add_argument("--project-key", help="public key already checked by the office installer")
    install.add_argument("--release-key", type=Path, help="install the approved SERVER release public key")
    check_parser = commands.add_parser("check", help="check local services, HTTPS and optionally VPN")
    check_parser.add_argument("--expect-vpn", action="store_true", help="fail if the VPN is not paired")
    check_parser.add_argument("--expect-closed-wan", action="store_true",
                              help="verify the firewall and closed WAN SSH exception")
    check_parser.add_argument("--expect-no-device-internet", action="store_true",
                              help="require the site lock, no grants and disabled PLAYER LAN forwarding")
    check_parser.add_argument("--from-vpn", action="store_true",
                              help="verify this SSH session reaches the device through WireGuard")
    check_parser.add_argument("--lan-only", action="store_true",
                              help="verify local services with WAN and WireGuard disconnected")
    commands.add_parser("status", help="show the device and service status")
    commands.add_parser("config-pin", help="show the SERVER device PIN")
    password_parser = commands.add_parser("config-password", help="manage the SERVER Config password")
    credential_action = password_parser.add_mutually_exclusive_group()
    credential_action.add_argument("--rotate", action="store_true", help="generate a new credential and end Config sessions")
    credential_action.add_argument("--set", dest="set_password", action="store_true", help="choose the SERVER Config password interactively")
    commands.add_parser("handover", aliases=["uebergabe"], help="show a device handover without credentials")
    commands.add_parser("wireguard", help="configure the VPN peer")
    commands.add_parser("recovery", help="show USB recovery instructions")
    commands.add_parser("peer-info", help="show the public WireGuard key")
    commands.add_parser("ping", help="ping the WAN gateway and configured VPN hub")
    commands.add_parser("export-cert", help="write the public certificate to a USB drive")
    commands.add_parser("cert-status", help="check public root CA expiry; JSON, exit 0 OK / 1 due / 2 invalid")
    commands.add_parser("password", aliases=["passwort"], help="generate a random password locally")
    format_usb = commands.add_parser("format-usb", help="format an unmounted USB drive as FAT32 after confirmation")
    format_usb.add_argument("device", help="whole-drive path from lsblk, for example /dev/sda")
    serve = commands.add_parser("publish", help="activate prepared local content atomically")
    serve.add_argument("source", help="folder containing the prepared HTML package")
    serve.add_argument("version", help="unique version identifier")
    serve.add_argument("--cms-export", action="store_true", help="verify the file sizes and SHA-256 values in the CMS manifest")
    trust_release = commands.add_parser("trust-release-key", help="install the approved SERVER release public key")
    trust_release.add_argument("public_key", type=Path)
    for command, help_text in (("apply-release", "verify and install a signed SERVER release"),
                               ("verify-release", "compare installed files with a signed SERVER release")):
        operation = commands.add_parser(command, help=help_text)
        operation.add_argument("archive", type=Path)
        operation.add_argument("signature", type=Path)
    commands.add_parser("cms-connect", help="connect this SERVER to the CMS for content delivery")
    commands.add_parser("close-wan", help="remove temporary WAN SSH access")
    from . import assignment
    trust = commands.add_parser("trust-assignment-key")
    trust.add_argument("public_key", type=Path)
    trust.add_argument("--adopt", action="store_true")
    assign = commands.add_parser("assign-screen")
    assign.add_argument("order", type=Path)
    assign.add_argument("signature", type=Path)
    confirm = commands.add_parser("confirm-player", help="confirm a code displayed in PLAYER Config")
    confirm.add_argument("device", help="four digits of the PLAYER ID")
    register_player = commands.add_parser("register-player", help="register a PLAYER certificate for the status page")
    register_player.add_argument("address")
    register_player.add_argument("fingerprint")
    remove_player = commands.add_parser("remove-player", help="remove a PLAYER link from the status page")
    remove_player.add_argument("address")
    # Interne systemd-Einstiegspunkte werden nicht als Benutzerbefehle angezeigt.
    internal = {"_lan": lan, "_button": watch_button, "_device_status": write_device_status,
                "_refresh_web_tls": lambda _: host.refresh_web_tls(host.load_site())}
    if len(sys.argv) == 2 and sys.argv[1] in internal and os.geteuid() == 0:
        return safe(internal[sys.argv[1]], None)
    args = parser.parse_args()
    if args.command == "check" and args.lan_only and (args.expect_vpn or args.from_vpn):
        parser.error("--lan-only cannot be combined with a WireGuard check.")
    if args.command in {"password", "passwort"}:
        return safe(suggest_password, args)
    if os.geteuid() != 0:
        parser.error("Run this command with sudo on the SERVER.")
    handlers = {"trust-assignment-key": assignment.trust, "assign-screen": assignment.install,
                "install": lambda args: configure(args, release_key=args.release_key, project_key=args.project_key),
                "check": check, "status": status, "handover": handover, "uebergabe": handover, "wireguard": wireguard,
                "config-password": show_config_password, "config-pin": lambda args: print(host.device_pin()), "recovery": recovery,
                "peer-info": lambda _: peer_info(host.load_site()), "ping": ping,
                "export-cert": run_export, "cert-status": cert_status, "format-usb": lambda args: usb.format_fat32(args.device),
                "publish": serve_package, "cms-connect": connect_cms, "close-wan": close_wan,
                "trust-release-key": lambda args: release.trust_key(args.public_key), "apply-release": release.apply_release,
                "verify-release": release.apply_release,
                "confirm-player": confirm_player,
                "register-player": lambda args: player_admin.register(host.load_site(), args.address, args.fingerprint),
                "remove-player": lambda args: player_admin.remove(host.load_site(), args.address)}
    return safe(handlers[args.command], args)


def confirm_player(args):
    from . import enrollment
    code = getpass.getpass("One-time code from PLAYER Config: ")
    if not enrollment.confirm(args.device, code).get("ok"):
        raise ValueError("Check the PLAYER ID, connection and one-time code.")
    print("PLAYER verified. Choose Add PLAYER in the CMS.")


def safe(handler, args):
    try:
        return handler(args)
    except (EOFError, KeyboardInterrupt):
        print("\nCanceled.", file=sys.stderr)
        return 2
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"fluxo SERVER: {exc}", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.strip(), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
