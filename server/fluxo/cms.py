"""Pair a Fluxo appliance with its CMS for verified content delivery."""
import getpass
import grp
import json
import os
import re
import sys
import subprocess
from pathlib import Path
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from . import host
from .media import atomic_write


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def settings(payload):
    value = json.loads(payload)
    if not isinstance(value, dict) or set(value) != {"hub", "key"}:
        raise ValueError("Copy the CMS connection from the server's Setup panel.")
    hub, key = value["hub"], value["key"]
    if not isinstance(hub, str) or not isinstance(key, str):
        raise ValueError("Invalid CMS connection.")
    url = urlsplit(hub)
    if (url.scheme != "https" or not url.hostname or url.username is not None
            or url.query or url.fragment or not url.path.rstrip("/").endswith("/signage/hub/v1")
            or any(character.isspace() for character in hub)):
        raise ValueError("Use the CMS Setup entry with its final HTTPS hub address.")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{16,128}", key):
        raise ValueError("Invalid CMS server key.")
    return {"hub": hub.rstrip("/") + "/", "key": key,
            "data": str(host.CMS_SITE.parent), "content_only": True}


def verify_hub(config):
    request = urllib.request.Request(config["hub"] + "status", headers={"X-Signage-Key": config["key"]})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=12) as response:
            report = json.loads(response.read(65536))
    except (OSError, ValueError) as error:
        raise ValueError(f"Cannot verify the CMS connection ({error}). Check the address and server key.") from None
    server = report.get("server") if isinstance(report, dict) else None
    if (not isinstance(server, dict) or report.get("protocol") != 1
            or type(server.get("id")) is not int or server["id"] < 1):
        raise ValueError("The CMS did not return server information. Check the hub address.")
    return server


def connect(static):
    host.verify_host()
    host.load_site()
    if not sys.stdin.isatty():
        raise ValueError("Run cms-connect in an interactive terminal on the server.")
    print("In the CMS, open Signage → Devices → your server → Setup.")
    config = settings(getpass.getpass("Paste the Fluxo Server connection and press Enter: "))
    existing = host.CMS_CONFIG.is_file()
    if existing and json.loads(host.CMS_CONFIG.read_text()) != config:
        raise ValueError("A different CMS connection is already configured. Keep its content until the site is migrated.")
    server = verify_hub(config)
    if host.run("id", "-u", "fluxo-cms", check=False, capture=True).returncode:
        host.run("useradd", "--system", "--user-group", "--no-create-home",
                 "--shell", "/usr/sbin/nologin", "fluxo-cms")
    unit = Path("/etc/systemd/system") / host.CMS_UNIT
    atomic_write(unit, (static / "systemd" / host.CMS_UNIT).read_bytes(), 0o644)
    if not existing:
        atomic_write(host.CMS_CONFIG, json.dumps(config) + "\n", 0o640)
        os.chown(host.CMS_CONFIG, 0, grp.getgrnam("fluxo-cms").gr_gid)
    try:
        host.run("systemctl", "daemon-reload")
        host.run("systemctl", "enable", "--now", host.CMS_UNIT)
        host.run("systemctl", "is-active", "--quiet", host.CMS_UNIT)
    except (OSError, subprocess.SubprocessError):
        if not existing:
            host.run("systemctl", "disable", "--now", host.CMS_UNIT, check=False)
            host.CMS_CONFIG.unlink(missing_ok=True)
        raise
    print(f"Connected to the CMS server {server.get('name') or server.get('id', '')}.")
    print("In Signage → Devices, open that server and choose Build, Deliver and Activate.")
    return 0
