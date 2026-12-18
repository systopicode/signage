"""Factory authority for a logical screen. The management key stays off the SERVER."""
import hashlib
import json
import logging
import os
import re
import ssl
import subprocess
import tempfile
from pathlib import Path

from . import host, player_admin, release
from .media import atomic_write, locked, read_regular


def authority():
    return host.CONFIG / "assignment.pub"


def enabled():
    return (authority().exists() or (host.CONFIG / "factory-required").exists()
            or (player_admin.REGISTRY / ".assignments").exists())


def trust(args):
    return _trust(read_regular(args.public_key, 8192), getattr(args, "adopt", False))


def provision():
    from .assignment_key import PUBLIC_KEY
    return _trust(PUBLIC_KEY, False)


def _trust(key, adopt):
    from . import enrollment
    with locked(enrollment.STATE.with_suffix(".lock")), locked(player_admin.REGISTRY / ".lock"):
        def der(data):
            return subprocess.run([release.OPENSSL, "pkey", "-pubin", "-outform", "DER"],
                                  input=data, capture_output=True, check=True).stdout
        raw = der(key)
        if (len(raw) != 44 or not raw.startswith(release.ED25519_PUBLIC_KEY)
                or (release.release_key().exists() and raw == der(read_regular(release.release_key(), 8192)))):
            raise ValueError("A separate Ed25519 assignment key is required.")
        if authority().exists() and read_regular(authority(), 8192) != key:
            raise ValueError("Assignment authority already installed.")
        if not authority().exists() and any(player_admin.REGISTRY.glob("[0-9]*")):
            if not adopt:
                raise ValueError("Check existing PLAYER identities before using --adopt.")
            site = host.load_site()
            fleet = player_admin.players(site, with_fingerprints=True)
            rows = {}
            for player, pin in fleet:
                device = player.get("id")
                if not device or not player.get("managed_key") or device in rows:
                    raise ValueError("Ambiguous or incomplete PLAYER identity.")
                rows[device] = dict(server=site.device_id, ca=root_pin(), pin=pin, device=device)
            if len(rows) != len(list(player_admin.REGISTRY.glob("[0-9]*"))) or records():
                raise ValueError("Every existing PLAYER must be online and verified.")
            atomic_write(player_admin.REGISTRY / ".assignments", json.dumps(rows))
        atomic_write(authority(), key, 0o644)
    return 0


def root_pin():
    pem = host.public_ca().decode("ascii")
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()


def records():
    try:
        return json.loads(read_regular(player_admin.REGISTRY / ".assignments", 2097152))
    except FileNotFoundError:
        return {}


def verify(site, data, signature):
    # Verify a private snapshot, never re-open the supplied file after checking.
    with tempfile.TemporaryDirectory() as work:
        source, sig = Path(work)/"order", Path(work)/"signature"
        source.write_bytes(data)
        sig.write_bytes(signature)
        release.verify_release(source, sig, authority())
    row = json.loads(data)
    if (not isinstance(row, dict) or set(row) != {"purpose","server","ca","device","pin","retire"}
            or not all(isinstance(v,str) for v in row.values())
            or row["purpose"] != "fluxo-screen-v1" or row["server"] != site.device_id
            or row["ca"] != root_pin() or row["device"] == site.device_id
            or not re.fullmatch("[0-9]{4}", row["device"])
            or not re.fullmatch("[a-f0-9]{64}", row["pin"])
            or not re.fullmatch("(?:[0-9]{4})?", row["retire"])):
        raise ValueError("Invalid assignment or wrong SERVER.")
    return row


def install(args):
    from . import enrollment
    site = host.load_site()
    with locked(enrollment.STATE.with_suffix(".lock")), locked(player_admin.REGISTRY / ".lock"):
        row = verify(site, read_regular(args.order, 2048), read_regular(args.signature, 64))
        device = row["device"]
        rows = records()
        retire = row["retire"]
        if rows.get(device) == dict(row, disconnected=True):
            rows[device] = row
            atomic_write(player_admin.REGISTRY / ".assignments", json.dumps(rows))
        if rows.get(device) != row:
            if (device in rows or any(r["pin"] == row["pin"] for r in rows.values())
                    or retire and (retire not in rows or rows[retire].get("retired"))
                    or not retire and sum(not r.get("retired") for r in rows.values()) >= player_admin.MAX_PLAYERS):
                raise ValueError("Use a new PLAYER ID and certificate. Check the retired device ID.")
            if retire:
                rows[retire] = dict(pin=rows[retire]["pin"], retired=True)
            rows[device] = row
            atomic_write(player_admin.REGISTRY / ".assignments", json.dumps(rows))
        if retire:
            for path in player_admin.REGISTRY.glob("[0-9]*"):
                if read_regular(path, 256).decode().strip() == rows[retire]["pin"]:
                    path.unlink()
    return 0


def rediscover(site, devices, verified, now):
    """The read-only status service can suggest a lease, never authorize one."""
    from . import enrollment
    if site.mode != "isoliert" or not devices or not enabled():
        return False
    online = {player["id"] for player, _ in verified}
    missing = {key for key, row in records().items() if not row.get("retired") and not row.get("disconnected")} - online
    if not missing:
        return False
    candidates = {}
    for entry in devices:
        if entry.get("dhcp") is not True:
            continue
        label = entry.get("label", "")
        if not re.fullmatch(r"fluxo-[0-9]{4}", label) or label[6:] not in missing:
            continue
        address = player_admin.lan_address(site, entry["address"])
        if not os.path.lexists(player_admin.REGISTRY / address):
            candidates.setdefault(label[6:], set()).add(address)
    # Bound work per status tick, even with many offline screens or spoofed names.
    choices = sorted((device, next(iter(ips))) for device, ips in candidates.items() if len(ips) == 1)
    if not choices:
        return False
    device, address = choices[(now // 30) % len(choices)]
    return enrollment.call(dict(device=device, address=address, screen="relocate")).get("assigned") is True


def _relocate(site, device, address, pin, *, poll):
    """Called under the enrollment lock. Never move an occupied address or change a pin."""
    from . import lan_access
    registry = player_admin.REGISTRY
    target = registry / address
    with locked(registry / ".lock"):
        matches = [p for p in registry.glob("[0-9]*") if read_regular(p, 256).decode().strip() == pin]
        if not matches and poll:
            return False
        if len(matches) != 1 or os.path.lexists(target):
            raise ValueError("Ambiguous PLAYER registration.")
        previous = matches[0]
        if player_admin.probe(player_admin.lan_address(site, previous.name), pin):
            raise ValueError("Previous PLAYER address is still active.")
        # A poll already proved possession during mutual TLS. An already paired
        # PLAYER no longer polls, so verify its pinned health endpoint instead.
        if not poll:
            player = player_admin.probe(address, pin)
            if not player or player.get("id") != device or not player.get("managed_key"):
                raise ValueError("PLAYER identity not confirmed.")
        previous.rename(target)
        try:
            lan_access.withdraw_for_player(site, address)
        except Exception:
            target.rename(previous)
            raise
        logging.info("Verified PLAYER %s moved from %s to %s", device, previous.name, address)
        return True


def claim(site, request, *, relocate=False):
    device = request["device"]
    row = records().get(device)
    if not row or row.get("disconnected") or row.get("retired") or row["server"] != site.device_id or row["ca"] != root_pin():
        raise ValueError("Unassigned PLAYER.")
    pin = row["pin"]
    if not re.fullmatch(r"[a-f0-9]{64}", pin) or (not relocate and request.get("fingerprint") != pin):
        raise ValueError("Unassigned PLAYER.")
    address = player_admin.lan_address(site, request["address"])
    target = player_admin.REGISTRY / address
    if relocate:
        _relocate(site, device, address, pin, poll=False)
    elif not target.exists():
        if not _relocate(site, device, address, pin, poll=True):
            player_admin.register(site, address, pin, new_only=True)
        subprocess.run(["systemctl", "start", "--no-block", "fluxo-status.service"], check=False)
    elif read_regular(target, 256).decode().strip() != pin:
        raise ValueError("Address already assigned.")
    return {"assigned":True}
