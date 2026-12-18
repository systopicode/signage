"""One-use PLAYER confirmation. The site issues the code over its own TLS connection."""
import hashlib
import hmac
import json
import logging
import pwd
import re
import secrets
import socket
import struct
import subprocess
import sys
import time

from . import host, player_admin
from .media import atomic_write, locked, read_regular

CODE_TTL = 120
SOCKET = "/run/fluxo-enroll.sock"
STATE = host.DEVICE_STATUS.with_name("enrollment.json")
PUBLIC = host.DEVICE_STATUS.with_name("pairing-requests.json")


# Only an authenticated management session can request the physical display.
# Keep idle polls in memory-backed /run. Never export codes or addresses.
READY = host.DEVICE_STATUS.with_name("pair-ready.json")


def ready():
    try:
        return {k:v["id"] for k,v in json.loads(read_regular(READY, 32768)).items()
                if v["until"] > time.monotonic()}
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return {}


def screen(site, device, request, cms):
    now = time.monotonic()
    try:
        rows = json.loads(read_regular(READY, 32768))
    except FileNotFoundError:
        rows = {}
    rows = {k:v for k,v in rows.items() if v["until"] > now}
    row = rows.get(device)
    token = request.get("id")
    if not isinstance(token,str) or not re.fullmatch("[a-f0-9]{32}", token):
        raise ValueError()
    if request["screen"] == "start":
        if not row or token != row["id"] or row.get("cooldown",0)>now or device in pending():
            raise ValueError()
        row.update(start=now+45, cooldown=now+CODE_TTL)
        result = {"ok":True}
    elif request["screen"] == "poll" and not cms:
        address = player_admin.lan_address(site,request["address"])
        if (player_admin.REGISTRY/address).exists() or (not row and len(rows)>=player_admin.MAX_PLAYERS):
            raise ValueError()
        if row and row["id"] != token:
            raise ValueError()
        row = rows.setdefault(device,dict(id=token))
        row["until"] = now+60
        result = {"start":row.pop("start",0)>now}
    else:
        raise ValueError()
    atomic_write(READY,json.dumps(rows),0o644)
    return result


def pending():
    try:
        rows = json.loads(read_regular(PUBLIC, 8192))
        return {k: v["id"] for k, v in rows.items() if v["until"] > time.monotonic()}
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return {}


def call(request):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(8)
        client.connect(SOCKET)
        client.sendall(json.dumps(request).encode() + b"\n")
        with client.makefile("rb") as stream:
            return json.loads(stream.readline(256))


def confirm(device, code):
    if not isinstance(code, str) or not re.fullmatch("[0-9]{8}", code):
        raise ValueError()
    token = pending().get(device)
    if not token:
        raise ValueError()
    return call(dict(device=device, id=token, proof=proof(token, code)))


def proof(token, code):
    return hashlib.sha256((token + ":" + code).encode()).hexdigest()


def process(site, request, *, cms=False, local_status=False):
    if site.mode != "isoliert" or not isinstance(request, dict):
        raise ValueError()
    device = request.get("device")
    if not isinstance(device, str) or not re.fullmatch("[0-9]{4}", device) or device == site.device_id:
        raise ValueError()
    with locked(STATE.with_suffix(".lock")):
        from . import assignment
        if cms and set(request) == {"device", "disconnect"}:
            from . import approval
            order = approval.verify(request["disconnect"], site.device_id)
            pin = order["parameters"]["fingerprint"]
            if (order["action"] != "signage.remove" or not re.fullmatch("[a-f0-9]{64}", pin)
                    or order["parameters"] != dict(role="SERVER", operation="Remove and disconnect PLAYER",
                                                   player=device, fingerprint=pin)):
                raise ValueError("Invalid removal order")
            registry = player_admin.REGISTRY
            with locked(registry / ".lock"):
                paths = [p for p in registry.glob("[0-9]*") if read_regular(p, 256).decode().strip() == pin]
                if len(paths) != 1:
                    raise ValueError("PLAYER registration changed")
                if assignment.enabled():
                    rows = assignment.records()
                    if rows.get(device, {}).get("pin") != pin or rows[device].get("retired"):
                        raise ValueError("Assignment changed")
                    # Re-installing the original signed assignment explicitly restores enrollment.
                    rows[device]["disconnected"] = True
                    atomic_write(registry / ".assignments", json.dumps(rows))
                paths[0].unlink()
            return {"ok": True}
        if request.get("screen") == "relocate":
            if not local_status or cms or not assignment.enabled():
                raise ValueError("Local status service required.")
            return assignment.claim(site, request, relocate=True)
        if assignment.enabled():
            if not cms and request.get("screen") == "poll":
                return assignment.claim(site, request)
            raise ValueError("This SERVER requires signed assignments.")
        if "screen" in request:
            return screen(site,device,request,cms)
        try:
            rows = json.loads(read_regular(STATE, 32768))
        except FileNotFoundError:
            rows = {}
        now = time.monotonic()
        rows = {k: v for k, v in rows.items() if v["until"] > now}

        def save():
            atomic_write(STATE, json.dumps(rows))
            atomic_write(PUBLIC, json.dumps({k: dict(id=v["id"], until=v["until"])
                                             for k, v in rows.items()}), 0o644)

        row = rows.get(device)
        if not cms and "address" in request:
            address = player_admin.lan_address(site, request["address"])
            fingerprint = request["fingerprint"]
            if (not isinstance(fingerprint, str) or not re.fullmatch("[a-f0-9]{64}", fingerprint)
                    or (player_admin.REGISTRY / address).exists()
                    or (row and (row["address"] != address or row["fingerprint"] != fingerprint
                                 or row["until"] - now > CODE_TTL - 15))
                    or (not row and len(rows) >= player_admin.MAX_PLAYERS)
                    or any(k != device and v["address"] == address for k, v in rows.items())):
                raise ValueError()
            code = f"{secrets.randbelow(100000000):08d}"
            token = secrets.token_hex(16)
            rows[device] = dict(id=token, address=address, fingerprint=fingerprint,
                                proof=proof(token, code), until=now+CODE_TTL, tries=5)
            save()
            return {"code": code}

        if not row or request.get("id") != row["id"]:
            raise ValueError()
        supplied = request.get("proof")
        if not isinstance(supplied, str) or not re.fullmatch("[a-f0-9]{64}", supplied):
            raise ValueError()
        if not hmac.compare_digest(supplied, row["proof"]):
            row["tries"] -= 1
            if row["tries"] <= 0:
                del rows[device]
            save()
            raise ValueError()
        # Consume before touching the registry. Never replace a previously pinned certificate.
        del rows[device]
        save()
        address = player_admin.lan_address(site, row["address"])
        player = player_admin.probe(address, row["fingerprint"])
        if not player or player.get("id") != device or not (
                player.get("managed_key") or player.get("registration_pending")):
            raise ValueError()
        if any(other.get("id") == device for other in player_admin.players(site)):
            raise ValueError()
        player_admin.register(site, address, row["fingerprint"], new_only=True)
        # Wake the normal pinned health check without waiting for the status timer.
        try:
            subprocess.run(["systemctl", "start", "--no-block", "fluxo-status.service"],
                           check=True, timeout=2, stdout=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            logging.warning("PLAYER registered, waiting for scheduled status refresh")
        logging.info("PLAYER registered device=%s via=%s", device, "cms" if cms else "server")
        return {"ok": True}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        with socket.fromfd(0, socket.AF_UNIX, socket.SOCK_STREAM) as peer:
            _, uid, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        payload = json.loads(sys.stdin.buffer.readline(4096))
        result = process(host.load_site(), payload, cms=uid == pwd.getpwnam("fluxo-cms").pw_uid,
                         local_status=uid == 0)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, subprocess.SubprocessError):
        result = {"ok": False}
    print(json.dumps(result))
