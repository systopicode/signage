"""Small, authenticated handoff from the CMS agent to the existing SERVER Config process."""
import ipaddress
import json
import logging
from pathlib import Path
import pwd
import re
import socket
import struct
import subprocess
import time

from . import approval, host, network_policy
from .media import atomic_write

SOCKET = Path("/run/fluxo-network/cms.sock")
OPERATIONS = {"Save SERVER name", "Save feed", "Remove feed", "Set PLAYER website",
              "Remove PLAYER website", "Revoke internet access",
              "Remove and disconnect PLAYER", "Remove and disconnect SERVER"}


def exchange(envelope=None):
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(1 if envelope is None else 10)
            client.connect(str(SOCKET))
            client.sendall(json.dumps(envelope).encode() + b"\n")
            with client.makefile("rb") as stream:
                return json.loads(stream.readline(65536))
    except (OSError, ValueError, RecursionError):
        return None


def snapshot(config):
    rules = config.network.snapshot()
    # Existing URLs, query strings, site passwords and PLAYER keys stay on site.
    feeds = [{"name": name, "host": network_policy.https_url(rule["url"]).hostname,
              "minutes": rule["interval"] // 60, "failed": rule["failed"]}
             for name, rule in rules["feeds"].items()]
    websites = [{"player": number, "host": network_policy.https_url(rule["url"]).hostname,
                 "stale": rule["needs_approval"]} for number, rule in rules["players"].items()]
    grants = (rules.get("internet") or {}).get("grants", {})
    return {"name": config.saved_name(), "feeds": feeds, "websites": websites[:32],
            "internet": [{"address": address, "instance": key} for key, address in list(grants.items())[:256]],
            "verified": [{"player": number, "fingerprint": entry[1]}
                         for number, entry in list(config.network.players().items())[:32]]}


def apply(config, device, envelope):
    connection = None
    if isinstance(envelope, dict) and set(envelope) == {"connection", "order"}:
        connection, envelope = envelope["connection"], envelope["order"]
    row = approval.verify(envelope, device)
    values = row["parameters"]
    removal = values["operation"] in ("Remove and disconnect SERVER", "Remove and disconnect PLAYER")
    if row["action"] != ("signage.remove" if removal else "signage.manage") or values["role"] != "SERVER" or values["operation"] not in OPERATIONS:
        raise ValueError("Invalid SERVER setting")
    # Keep a separate durable receipt in the service that owns the settings.
    ledger = config.network.directory / ".cms-orders"
    saved = json.loads(ledger.read_text()) if ledger.exists() else {}
    recent = {key: expiry for key, expiry in saved.items() if expiry > time.time()}
    if not re.fullmatch("[a-f0-9]{32}", row["id"]) or row["id"] in recent or len(recent) >= 64:
        raise ValueError("Invalid receipt")
    recent[row["id"]] = row["expires"]
    atomic_write(ledger, json.dumps(recent))
    operation = values["operation"]
    if operation == "Remove and disconnect SERVER":
        if not isinstance(connection, str) or not re.fullmatch("[a-f0-9]{64}", connection):
            raise ValueError("Invalid CMS connection")
        with socket.socket(socket.AF_UNIX) as helper:
            helper.settimeout(46)
            helper.connect(str(host.DISCONNECT_SOCKET))
            helper.sendall(json.dumps(dict(operation="disconnect", connection=connection, remove=row["id"])).encode() + b"\n")
            with helper.makefile("rb") as stream:
                return json.loads(stream.readline(2049)) == {"connected": False}
    if operation == "Remove and disconnect PLAYER":
        player = values["player"]
        if config.network.players().get(player, (None, None))[1] != values["fingerprint"]:
            raise ValueError("PLAYER changed")
        if player in config.network.snapshot()["players"]:
            config.network.update("player", dict(name=player, enabled=False))
    elif operation == "Save SERVER name":
        config.save_name(values["name"])
    elif operation == "Revoke internet access":
        grants = (config.network.snapshot().get("internet") or {}).get("grants", {})
        if grants.get(values["instance"]) != str(ipaddress.IPv4Address(values["address"])):
            raise ValueError("Device no longer present")
        config.network.update("device", dict(name=values["instance"], enabled=False))
    elif operation in ("Save feed", "Remove feed"):
        supplied = dict(name=values["name"], enabled=operation == "Save feed")
        if supplied["enabled"]:
            if type(values["minutes"]) is not int:
                raise ValueError("Invalid interval")
            supplied.update(url=values["url"], interval=values["minutes"] * 60)
        config.network.update("feed", supplied)
    else:
        supplied = dict(name=values["player"], enabled=operation == "Set PLAYER website")
        if supplied["enabled"]:
            supplied.update(url=values["url"], hosts=values["hosts"], expected=values["fingerprint"])
        config.network.update("player", supplied)
    logging.info("CMS setting applied: %s actor=%s id=%s", operation, row["actor"], row["id"])
    return True


def serve(config, device):
    # RuntimeDirectory is owned by Config. No listening TCP port or CMS password.
    uid = pwd.getpwnam("fluxo-cms").pw_uid
    SOCKET.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(SOCKET))
        SOCKET.chmod(0o622)
        listener.listen(3)
        while True:
            client, _ = listener.accept()
            with client:
                try:
                    client.settimeout(2)
                    peer = struct.unpack("3i", client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                    if peer[1] != uid:
                        continue
                    with client.makefile("rb") as stream:
                        envelope = json.loads(stream.readline(4096))
                    result = snapshot(config) if envelope is None else apply(config, device, envelope)
                    client.sendall(json.dumps(result).encode() + b"\n")
                except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, subprocess.SubprocessError):
                    logging.warning("CMS configuration request rejected")
