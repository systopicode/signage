"""Pair a Fluxo appliance with its CMS for verified content delivery."""
from contextlib import contextmanager
import fcntl
import hashlib
import getpass
import grp
import json
import os
import re
import ssl
import sys
import subprocess
from pathlib import Path
import urllib.request
from urllib.parse import urlsplit

from . import host, maintenance
from .media import atomic_write


class PairingError(ValueError):
    """A message safe to display in Server Config."""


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


def verify_hub(config, *, control=False):
    checked = settings(json.dumps({"hub": config["hub"], "key": config["key"]}))
    request = urllib.request.Request(checked["hub"] + "status", headers={"X-Signage-Key": checked["key"]})
    if control:
        request.add_header("X-Fluxo-Control", "1")
    try:
        handlers = [NoRedirect(), urllib.request.ProxyHandler({})]
        if config.get("ca_file"):
            context = ssl.create_default_context()
            context.load_verify_locations(cafile=config["ca_file"])
            handlers.append(urllib.request.HTTPSHandler(context=context))
        with urllib.request.build_opener(*handlers).open(request, timeout=12) as response:
            report = json.loads(response.read(65536))
    except (OSError, ValueError) as error:
        raise ValueError(f"Cannot verify the CMS connection ({error}). Check the address and server key.") from None
    return server_info(report)


def server_info(report):
    if not isinstance(report, dict):
        raise ValueError("The CMS did not return server information. Check the hub address.")
    server = report.get("server")
    if (not isinstance(server, dict) or report.get("protocol") != 1
            or type(server.get("id")) is not int or server["id"] < 1):
        raise ValueError("The CMS did not return server information. Check the hub address.")
    return server


def registered_config():
    return next((path for path in (host.CMS_CONFIG, host.CMS_PAIRED_CONFIG) if path.is_file()), None)


def connection_status():
    path = registered_config()
    if not path:
        return {"connected": False}
    meta = path.stat()
    identity = f"{path.name}:{meta.st_ino}:{meta.st_ctime_ns}"
    return {"connected": True, "connection": hashlib.sha256(identity.encode()).hexdigest()}


def check_binding(hub, server_id):
    path = host.CMS_PAIRED_CONFIG.with_name("binding.json")
    if path.exists():
        binding = json.loads(path.read_text())
        if binding.get("hub") != hub or binding.get("id") != server_id:
            raise PairingError("Use the original CMS and SERVER entry to preserve the installed versions.")


@contextmanager
def pairing_lock():
    # The directory exists after appliance setup and is owned by fluxo-cms.
    try:
        fd = os.open(host.CMS_PAIRED_CONFIG.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        yield
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    except BlockingIOError:
        raise PairingError("A CMS connection is already being checked. Try again shortly.") from None
    finally:
        os.close(fd)


def pair_browser(link):
    with pairing_lock():
        if registered_config() is not None:
            raise PairingError("Already connected. Disconnect before using another link.")
        if (not isinstance(link, str) or not 1 <= len(link) <= 2048
                or any(character.isspace() for character in link.strip())):
            raise PairingError("Paste the connection link from the CMS.")
        address = urlsplit(link.strip())
        if not re.fullmatch(r"[1-9][0-9]{0,9}-(?:[a-f0-9]{48}|[0-9]{12})", address.fragment):
            raise PairingError("Paste the complete connection link from the CMS.")
        # Validate the origin and fixed hub path before making a request.
        hub = address._replace(fragment="").geturl()
        verified = settings(json.dumps({"hub": hub, "key": "0" * 32}))
        check_binding(verified["hub"], int(address.fragment.split("-", 1)[0]))
        if address.port is not None and not 1 <= address.port <= 65535:
            raise PairingError("Invalid CMS port.")
        request = urllib.request.Request(verified["hub"] + "pair", method="POST",
                                         data=json.dumps({"code": address.fragment}).encode(),
                                         headers={"Content-Type": "application/json", "X-Fluxo-Control": "1"})
        try:
            opener = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
            with opener.open(request, timeout=10) as response:
                reply = json.loads(response.read(1025))
            config = settings(json.dumps({"hub": hub, "key": reply["key"]}))
            # Older CMS versions returned only the key. Current versions confirm the server
            # in the authenticated HTTPS redemption, even if a separate status call would fail.
            server = verify_hub(config) if reply.keys() == {"key"} else server_info(reply)
        except urllib.error.HTTPError as error:
            if error.code == 403:
                raise PairingError("This link has expired or was already used. Get a new link in the CMS.") from None
            raise PairingError("The CMS refused the connection. Check the link and try again.") from None
        except urllib.error.URLError as error:
            if isinstance(error.reason, ssl.SSLCertVerificationError):
                raise PairingError("The server could not verify the CMS certificate. Use the trusted HTTPS address of the CMS.") from None
            raise PairingError("The server could not reach the CMS. Check the server’s network connection and try again.") from None
        except (OSError, ValueError, KeyError, TypeError):
            raise PairingError("Could not verify the connection to the CMS. Check the server’s network connection and try again.") from None
        if str(server["id"]) != address.fragment.split("-", 1)[0]:
            raise PairingError("The CMS returned a different server.")
        maintenance.grant_path().unlink(missing_ok=True)
        maintenance.control_path().unlink(missing_ok=True)
        if "controlKey" in server:
            maintenance.enable_control(server)
        atomic_write(host.CMS_PAIRED_CONFIG, json.dumps(config) + "\n")
        return {"connected": True}


def serve_pairing(stream, output):
    try:
        raw = stream.readline(4097)
        if not raw.endswith(b"\n") or len(raw) > 4096:
            raise PairingError("Invalid CMS pairing request.")
        request = json.loads(raw)
        if not isinstance(request, dict):
            raise PairingError("Invalid CMS pairing request.")
        if request == {"operation": "status"}:
            reply = connection_status()
        elif request.get("operation") == "connect":
            pair_browser(request.get("link"))
            reply = connection_status()
        elif request.get("operation") in {"maintenance-status", "maintenance-on", "maintenance-off", "control-on", "control-off"}:
            try:
                with pairing_lock():
                    path = registered_config()
                    if request["operation"] == "control-on":
                        if not path:
                            raise ValueError("Connect this SERVER first.")
                        server = verify_hub(json.loads(path.read_text()), control=True)
                        maintenance.enable_control(server)
                    if request["operation"] == "control-off":
                        maintenance.control_path().unlink(missing_ok=True)
                        maintenance.grant_path().unlink(missing_ok=True)
                    if request["operation"].startswith("control-"):
                        request = {"operation": "maintenance-status"}
                    reply = maintenance.configure(request, path is not None)
                    reply["remoteControl"] = bool(path and maintenance.control())
            except ValueError as error:
                raise PairingError(str(error)) from None
        else:
            raise PairingError("Unknown CMS pairing request.")
    except PairingError as error:
        reply = {"error": str(error)}
    except (ValueError, RecursionError):
        reply = {"error": "Invalid CMS pairing request."}
    except OSError:
        reply = {"error": "Could not save the CMS connection."}
    output.write(json.dumps(reply).encode() + b"\n")
    output.flush()


def connect(static):
    host.verify_host()
    host.load_site()
    if not sys.stdin.isatty():
        raise ValueError("Run cms-connect in an interactive terminal on the server.")
    print("In Signage → Devices, open your server → Advanced → Manual setup → Connect a server using the terminal.")
    config = settings(getpass.getpass("Paste the Fluxo Server connection and press Enter: "))
    with pairing_lock():
        return connect_cli(static, config)


def connect_cli(static, config):
    existing = registered_config()
    if existing and json.loads(existing.read_text()) != config:
        raise ValueError("A different CMS connection is already configured. Keep its content until the site is migrated.")
    server = verify_hub(config)
    check_binding(config["hub"], server["id"])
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
    print("In Signage → Devices, open that server and choose Publish to players.")
    return 0


if __name__ == "__main__":
    serve_pairing(sys.stdin.buffer, sys.stdout.buffer)
