#!/usr/bin/env python3
"""Refresh the appliance software without changing its network or access policy."""
import argparse
import filecmp
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE))

from fluxo import __version__, cms, diagnostics, host, release
from fluxo.cli import SETUP_LOCK
from fluxo.media import atomic_write, locked, prune_releases

INSTALL = Path("/usr/local/lib/fluxo-server")
COMMAND = Path("/usr/local/bin/fluxo-server")
UNITS = ("fluxo-web.service", "fluxo-zert.service")


def connected_hub(config):
    try:
        return cms.verify_hub(json.loads(config))["id"]
    except (ValueError, KeyError, TypeError):
        return None


def verify_active_playback(site):
    current = diagnostics.command(
        "curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "2",
        "--cacert", str(host.CA), "--resolve", f"{site.name}:443:{site.lan_ip}",
        f"https://{site.name}/current.json",
    )
    try:
        version = json.loads(current)["version"]
        if type(version) is int and version > 0:
            return
    except (ValueError, KeyError, TypeError):
        pass
    raise ValueError("The previously active CMS playback version is unavailable over local HTTPS.")


def managed_firewall(site, path):
    """Only migrate the exact rules generated for this site, including 0.1.51."""
    try:
        body = release.read_regular(path, 64 * 1024)
        metadata = path.lstat()
    except (OSError, ValueError) as error:
        raise ValueError("Check the installed firewall.nft before updating.") from error
    if (metadata.st_uid != os.geteuid() or metadata.st_mode & 0o022
            or body not in (host.firewall(site).encode(), host.firewall(site, legacy=True).encode())):
        raise ValueError("The installed firewall.nft differs from the managed policy. "
                         "Have site IT review it before updating.")
    return body, metadata


def install_runtime(site):
    firewall = host.CONFIG / "firewall.nft"
    previous_policy = managed_firewall(site, firewall)
    units = UNITS
    pairing = cms.registered_config()
    initial_pairing = pairing.read_bytes() if pairing else None
    initial_hub = connected_hub(initial_pairing) if initial_pairing else None
    initial_root = host.public_ca() if host.CA.is_file() else None
    active_playback = (host.CMS_SITE / "current.json").is_file()
    if pairing and host.service_active(host.CMS_UNIT):
        units += (host.CMS_UNIT,)
    if (host.SYSTEMD / "fluxo-usb-input.service").is_file() and host.service_active("fluxo-usb-input.service"):
        units += ("fluxo-usb-input.service",)
    caddy = host.CONFIG / "Caddyfile"
    relay_config = host.CONFIG / "relay.json"
    relay_settings = json.loads(relay_config.read_text())
    relay_token = relay_settings.get("client", {}).get("token", {}).get("hmac_secret_key")
    relay_api_key = relay_settings.get("http_api", {}).get("key")
    if not relay_token or not relay_api_key:
        raise ValueError("The installed relay configuration is missing its credentials.")
    content_events_key = host.CONFIG / "content-events-key"
    sse_settings = relay_settings.setdefault("uni_sse", {})
    enable_sse = sse_settings.get("enabled") is not True
    sse_settings["enabled"] = True
    page = host.DEVICE_PAGE
    settings_unit = host.SYSTEMD / host.PLAYER_SETTINGS_UNIT
    settings_socket = host.SYSTEMD / host.VPN_SETTINGS_SOCKET.name
    https_socket = host.SYSTEMD / host.VPN_HTTPS_SOCKET.name
    host.config_password(create=True)
    host.device_pin(create=True)
    host.prepare_cms_pairing()
    rendered = {
        **host.settings_access_files(site),
        **host.cms_pairing_units(),
        firewall: host.firewall(site),
        caddy: host.caddy_config(site, relay_secret=relay_token),
        content_events_key: relay_api_key,
        page: host.device_page_html(site, PACKAGE / "status.html"),
        settings_unit: (PACKAGE / "systemd" / host.PLAYER_SETTINGS_UNIT).read_bytes(),
    }
    if enable_sse:
        rendered[relay_config] = json.dumps(relay_settings, indent=2) + "\n"
    for unit in (host.TLS_CLOCK_SERVICE, host.TLS_CLOCK_TIMER, host.CMS_UNIT):
        rendered[host.SYSTEMD / unit] = (PACKAGE / "systemd" / unit).read_bytes()
    clock_timer = host.SYSTEMD / host.TLS_CLOCK_TIMER
    pairing_units = (host.CMS_PAIR_UNITS[0], host.CMS_PAIR_UNITS[2], host.CMS_PAIR_UNITS[3])
    sockets = [settings_socket.name] if settings_socket in rendered else []
    if host.vpn_settings_enabled(site) and https_socket.is_file():
        # A pilot can have a hand-written port 443 socket. Keep its bind address and proxy.
        dropin = host.SYSTEMD / f"{https_socket.name}.d" / "90-fluxo-boot.conf"
        rendered[dropin] = "[Unit]\n" + host.VPN_SOCKET_BOOT
        sockets.append(https_socket.name)
    if site.mdns_names:
        rendered[host.SYSTEMD / "fluxo-dns.service"] = (PACKAGE / "systemd/fluxo-dns.service").read_bytes()
        rendered[host.CONFIG / "mdns.env"] = host.mdns_config(site)
        rendered[host.CONFIG / "dnsmasq.conf"] = host.dns_config(site)
        units += ("fluxo-mdns.service", "fluxo-dns.service")
    originals = {path: (path.read_bytes(), path.stat()) if path.exists() else None
                 for path in rendered if path != firewall}
    originals[firewall] = previous_policy

    def replace_file(path, content, metadata):
        if metadata is None:
            atomic_write(path, content, 0o600 if path == content_events_key else 0o644)
        else:
            atomic_write(path, content, stat.S_IMODE(metadata.st_mode))
            os.chown(path, metadata.st_uid, metadata.st_gid)

    staging = Path(tempfile.mkdtemp(prefix=".fluxo-upgrade-", dir=INSTALL.parent))
    keep_recovery = False
    try:
        candidate = staging / "new"
        previous = staging / "old"
        candidate.mkdir(mode=0o755)
        shutil.copytree(PACKAGE / "fluxo", candidate / "fluxo", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(PACKAGE / "systemd", candidate / "systemd")
        shutil.copytree(PACKAGE / "agent", candidate / "agent")
        shutil.copyfile(PACKAGE / "status.html", candidate / "status.html")
        release.record_install(candidate)

        def link_or_copy(source, destination):
            try:
                os.link(source, destination)
            except OSError:
                shutil.copy2(source, destination)
            return destination

        # Both dependency installers either reuse files or replace them atomically.
        # Sharing their unchanged files keeps the rollback copy without duplicating them.
        for dependency in (host.CENTRIFUGO.parent, host.ZEROCONF_LIBRARY):
            source = INSTALL / dependency.name
            if source.is_dir():
                shutil.copytree(source, candidate / dependency.name,
                                copy_function=link_or_copy,
                                ignore=shutil.ignore_patterns("__pycache__"))
        relay = candidate / "bin" / host.CENTRIFUGO.name
        host.install_relay(relay)
        current_relay = INSTALL / "bin" / relay.name
        if enable_sse or not current_relay.is_file() or (
                not current_relay.samefile(relay) and not filecmp.cmp(current_relay, relay, shallow=False)):
            staged_relay_config = staging / "relay.json"
            atomic_write(staged_relay_config, json.dumps(relay_settings))
            host.run(str(relay), "checkconfig", "-c", str(staged_relay_config))
            units += ("fluxo-relay.service",)
        if site.mdns_names:
            host.install_mdns(candidate / host.ZEROCONF_LIBRARY.name)
        for path, old in originals.items():
            if old is not None:
                atomic_write(staging / f"previous-{path.name}", old[0])
        host.validate_caddy(site, staging, relay_secret=relay_token)
        host.run("nft", "-c", "-f", "-", input_text=rendered[firewall])
        if site.mdns_names:
            host.run("dnsmasq", "--test", "--conf-file=-", input_text=host.dns_config(site))

        # Dependencies can take time to stage. Respect policy changes made meanwhile.
        current, metadata = managed_firewall(site, firewall)
        if current != previous_policy[0] or metadata.st_ctime_ns != previous_policy[1].st_ctime_ns:
            raise ValueError("The installed firewall.nft changed during the update.")
        INSTALL.rename(previous)
        try:
            candidate.rename(INSTALL)
            for path, content in rendered.items():
                old = originals[path]
                replace_file(path, content, old[1] if old else None)
            host.run("systemctl", "daemon-reload")
            host.run("systemctl", "reload", "fluxo-firewall.service")
            host.run("systemctl", "start", *pairing_units)
            host.run("systemctl", "restart", host.PLAYER_SETTINGS_UNIT, *units)
            if sockets:
                host.run("systemctl", "start", *sockets)
            host.run("systemctl", "start", "fluxo-status.service", host.TLS_CLOCK_TIMER)
            host.run(str(COMMAND), "check", "--expect-closed-wan")
            if initial_root is not None and host.public_ca() != initial_root:
                raise ValueError("The site's HTTPS root CA changed during the update.")
            if active_playback:
                verify_active_playback(site)
            if pairing:
                # The local version can continue playing through an existing WAN outage.
                if cms.registered_config() != pairing or pairing.read_bytes() != initial_pairing:
                    raise ValueError("The existing CMS connection changed during the update.")
                if host.CMS_UNIT in units and not host.service_active(host.CMS_UNIT):
                    raise ValueError("The previously running CMS agent is offline after the update.")
                if initial_hub is not None:
                    if connected_hub(initial_pairing) != initial_hub:
                        raise ValueError("The previously reachable CMS connection failed after the update.")
                    print("PASS existing CMS connection reached the same hub SERVER.", flush=True)
                else:
                    print("PENDING the CMS hub was unreachable before the update. Check it when WAN is available.",
                          flush=True)
            enable = [host.PLAYER_SETTINGS_UNIT, host.TLS_CLOCK_TIMER, *pairing_units]
            if settings_socket in rendered:
                enable.append(settings_socket.name)
            host.run("systemctl", "enable", *enable)
            # Older units only start at boot. Retry them with WireGuard after WAN recovery.
            if sockets:
                host.run("systemctl", "add-wants", "wg-quick@fluxo.service", *sockets)
        except (Exception, KeyboardInterrupt):
            keep_recovery = True
            if INSTALL.exists():
                INSTALL.rename(staging / "failed")
            previous.rename(INSTALL)
            if originals[host.SYSTEMD / host.INTERNET_UNITS[0]] is None:
                host.run("systemctl", "stop", host.INTERNET_UNITS[0], check=False)
            if originals.get(host.SYSTEMD / "fluxo-enroll.socket") is None:
                host.run("systemctl", "stop", "fluxo-enroll.socket", check=False)
            for unit in pairing_units:
                if originals[host.SYSTEMD / unit] is None:
                    host.run("systemctl", "disable", "--now", unit, check=False)
            if originals[settings_unit] is None:
                host.run("systemctl", "disable", "--now", host.PLAYER_SETTINGS_UNIT)
            if settings_socket in rendered and originals[settings_socket] is None:
                host.run("systemctl", "disable", "--now", settings_socket.name)
            if originals[clock_timer] is None:
                host.run("systemctl", "disable", "--now", host.TLS_CLOCK_TIMER)
                host.run("systemctl", "stop", host.TLS_CLOCK_SERVICE)
            for path, old in originals.items():
                if old is None:
                    path.unlink(missing_ok=True)
                else:
                    replace_file(path, *old)
            host.run("systemctl", "daemon-reload")
            host.run("systemctl", "reload", "fluxo-firewall.service")
            old_units = units + (host.PLAYER_SETTINGS_UNIT,) if originals[settings_unit] else units
            host.run("systemctl", "restart", *old_units)
            host.run("systemctl", "start", "fluxo-status.service")
            keep_recovery = False
            raise
    finally:
        if keep_recovery:
            print(f"Recovery files kept at {staging}. Check service logs from an admin shell.", file=sys.stderr)
        else:
            shutil.rmtree(staging)
    host.remove_legacy_network_pin()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--signed-release", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise ValueError("Run the appliance update with sudo on the SERVER.")
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    with locked(SETUP_LOCK):
        host.verify_host()
        site = host.load_site()
        if not (INSTALL / "fluxo").is_dir() or not COMMAND.is_file():
            raise ValueError("Run initial appliance setup before updating.")
        if args.signed_release:
            # A checkout migration may have completed while this release was being staged.
            release.reject_downgrade(PACKAGE, INSTALL)
        if host.wan_setup_open(site) is not False:
            raise ValueError("Close temporary WAN SSH and verify maintenance access before updating.")
        install_runtime(site)
        host.configure_log_retention()
        try:
            prune_releases(host.CONTENT)
        except OSError as error:
            print(f"Content cleanup deferred: {error}", file=sys.stderr)
        try:
            host.configure_package_storage()
            host.clear_package_cache(keep_indexes=True)
        except (OSError, subprocess.SubprocessError) as error:
            print(f"Debian package cache cleanup deferred: {error}", file=sys.stderr)
        print(f"PASS fluxo SERVER {__version__} installed and checked")
        print("Open SERVER Config at /config/. Use sudo fluxo-server config-pin for sign-in. The existing password unlocks admin settings.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"fluxo update: {error}")
