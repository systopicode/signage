#!/usr/bin/env python3
"""Refresh the appliance software without changing its network or access policy."""
import argparse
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

from fluxo import __version__, host, release
from fluxo.cli import SETUP_LOCK
from fluxo.media import atomic_write, locked

INSTALL = Path("/usr/local/lib/fluxo-server")
COMMAND = Path("/usr/local/bin/fluxo-server")
UNITS = ("fluxo-web.service", "fluxo-zert.service")


def install_runtime(site):
    units = UNITS
    if host.CMS_CONFIG.is_file() and host.service_active(host.CMS_UNIT):
        units += (host.CMS_UNIT,)
    caddy = host.CONFIG / "Caddyfile"
    page = host.DEVICE_PAGE
    originals = {path: (path.read_bytes(), path.stat()) for path in (caddy, page)}
    rendered = {
        caddy: host.caddy_config(site),
        page: host.device_page_html(site, PACKAGE / "status.html"),
    }

    def replace_file(path, content):
        previous = originals[path][1]
        atomic_write(path, content, stat.S_IMODE(previous.st_mode))
        os.chown(path, previous.st_uid, previous.st_gid)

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
        # Prepare reboot-critical dependencies before touching the running installation.
        for dependency in (host.CENTRIFUGO.parent, host.ZEROCONF_LIBRARY):
            source = INSTALL / dependency.name
            if source.is_dir():
                shutil.copytree(source, candidate / dependency.name,
                                ignore=shutil.ignore_patterns("__pycache__"))
        host.install_relay(candidate / "bin" / host.CENTRIFUGO.name)
        if site.mdns_names:
            host.install_mdns(candidate / host.ZEROCONF_LIBRARY.name)
        for path, (content, _) in originals.items():
            atomic_write(staging / f"previous-{path.name}", content)
        host.validate_caddy(site, staging)

        INSTALL.rename(previous)
        try:
            candidate.rename(INSTALL)
            for path, content in rendered.items():
                replace_file(path, content)
            host.run("systemctl", "restart", *units)
            host.run("systemctl", "start", "fluxo-status.service")
            host.run(str(COMMAND), "check", "--expect-closed-wan")
        except (Exception, KeyboardInterrupt):
            keep_recovery = True
            if INSTALL.exists():
                INSTALL.rename(staging / "failed")
            previous.rename(INSTALL)
            for path, (content, _) in originals.items():
                replace_file(path, content)
            host.run("systemctl", "restart", *units)
            host.run("systemctl", "start", "fluxo-status.service")
            keep_recovery = False
            raise
    finally:
        if keep_recovery:
            print(f"Recovery files kept at {staging}. Check service logs from an admin shell.", file=sys.stderr)
        else:
            shutil.rmtree(staging)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--signed-release", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise ValueError("Run the appliance update with sudo on the NanoPi.")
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
        print(f"PASS fluxo SERVER {__version__} installed and checked")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Fluxo update: {error}")
