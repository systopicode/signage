"""Verified HTTPS configuration links for manually provisioned LAN PLAYERS."""
import concurrent.futures
import hashlib
import hmac
import http.client
import ipaddress
import json
import re
import ssl
from collections import Counter

from . import host
from .media import atomic_write, locked, read_regular

REGISTRY = host.DATA / "player-admin"
PORT = 8765
MAX_PLAYERS = 32


def lan_address(site, value):
    address = ipaddress.IPv4Address(value)
    if (address not in site.subnet or address.is_loopback or address.is_link_local
            or address.is_multicast or address.is_unspecified
            or address in {site.subnet.network_address, site.subnet.broadcast_address}
            or str(address) == site.lan_ip):
        raise ValueError("The PLAYER address must be on the PLAYER LAN.")
    return str(address)


def register(site, address, fingerprint, *, new_only=False):
    from . import assignment
    if not new_only and assignment.enabled():
        raise ValueError("This SERVER requires signed assignments.")
    address = lan_address(site, address)
    if not re.fullmatch(r"[a-f0-9]{64}", fingerprint):
        raise ValueError("Enter the PLAYER certificate SHA-256 fingerprint.")
    with locked(REGISTRY / ".lock"):
        path = REGISTRY / address
        if new_only and (path.exists() or any(p.read_text().strip() == fingerprint for p in REGISTRY.glob("[0-9]*"))):
            raise ValueError("Already registered.")
        if not path.exists() and len(list(REGISTRY.glob("[0-9]*"))) >= MAX_PLAYERS:
            raise ValueError("The managed PLAYER list is full.")
        atomic_write(path, fingerprint + "\n")
        # A registered Player must never inherit an unrestricted LAN grant.
        from . import lan_access
        lan_access.withdraw_for_player(site, address)


def remove(site, address):
    with locked(REGISTRY / ".lock"):
        (REGISTRY / lan_address(site, address)).unlink(missing_ok=True)


def probe(address, fingerprint):
    connection = pinned_connection(address, timeout=1.5)
    try:
        if not connect_verified(connection, fingerprint):
            return None
        connection.request("GET", "/health", headers={"Connection": "close"})
        response = connection.getresponse()
        if response.status != 200:
            return None
        body = response.read(16385)
        if len(body) > 16384:
            return None
        state = json.loads(body)
        if not isinstance(state, dict) or state.get("service") != "fluxo-player":
            return None
        number = state.get("id")
        label = state.get("label")
        if number is not None and (not isinstance(number, str) or not re.fullmatch(r"[0-9]{4}", number)):
            return None
        if not isinstance(label, str) or len(label) > 80:
            return None
        player = {"address": address, "id": number, "label": label}
        if state.get("config") == "/config/":
            player["prefix"] = "/config"
            if isinstance(state.get("usbInputs"), list):
                player["usbInputs"] = state["usbInputs"][:12]
            project = state.get("projectFingerprint")
            if isinstance(project, str) and re.fullmatch("missing|[a-f0-9]{64}", project):
                player["projectFingerprint"] = project
            if state.get("siteMaintenance") is True:
                player["site_maintenance"] = True
            for key in ("display", "rotation"):
                value = state.get(key)
                if isinstance(value, str) and 0 < len(value) <= 80 and value.isprintable():
                    player[key] = value
            if state.get("playbackControls") is True:
                player["playback_controls"] = True
            if isinstance(state.get("pointerVisible"), bool):
                player["pointer_visible"] = state["pointerVisible"]
            if isinstance(state.get("pageScrolling"), bool):
                player["page_scrolling"] = state["pageScrolling"]
            if state.get("integrity") in ("unchanged", "changed", "unverified"):
                player["integrity"] = state["integrity"]
            version = state.get("softwareVersion")
            if isinstance(version, str) and re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}(?:-debug)?", version):
                player["softwareVersion"] = version
                if state.get("softwarePackage") in ("DEB", "APK"):
                    player["softwarePackage"] = state["softwarePackage"]
            hardware = state.get("hardware")
            if isinstance(hardware, dict):
                player["hardware"] = {key: hardware[key] for key in "board architecture kernel os output monitor vendor product preferred dimensions year".split()
                                      if isinstance(hardware.get(key), str)
                                      and re.fullmatch(r"[a-zA-Z0-9 ._+()/:~-]{1,80}", hardware[key])}
            overview = state.get("overview")
            if isinstance(overview, dict):
                player["overview"] = {k: overview[k] for k in ("uptime", "memory", "usb")
                                      if isinstance(overview.get(k), str) and len(overview[k]) <= 256}
            temperature = state.get("temperatureC")
            if type(temperature) is int and -40 <= temperature <= 150:
                player["temperatureC"] = temperature
            disk = state.get("disk")
            if (isinstance(disk, dict) and all(type(disk.get(k)) is int for k in ("total", "used", "free"))
                    and 0 < disk["total"] <= 2**53 - 1 and min(disk["free"], disk["used"]) >= 0
                    and disk["used"] + disk["free"] <= disk["total"]):
                player["disk"] = {k: disk[k] for k in ("total", "used", "free")}
            area = state.get("playbackArea")
            if (isinstance(area, dict) and all(type(area.get(key)) is int and 1 <= area[key] <= 16384
                                               for key in ("width", "height"))):
                player["playback_area"] = {key: area[key] for key in ("width", "height")}
            modes = state.get("displayModes")
            if isinstance(modes, list):
                player["display_modes"] = [mode for mode in modes[:64] if isinstance(mode, dict)
                    and isinstance(mode.get("key"), str) and re.fullmatch(r"[1-9][0-9]{0,4}x[1-9][0-9]{0,4}:[1-9][0-9]{0,9}", mode["key"])
                    and all(type(mode.get(key)) is int and 1 <= mode[key] <= limit
                            for key, limit in (("width", 16384), ("height", 16384), ("millihertz", 1000000)))]
                selected = state.get("preferredDisplayMode")
                if any(mode["key"] == selected for mode in player["display_modes"]):
                    player["preferred_display_mode"] = selected
            rotation = state.get("displayRotation")
            if type(rotation) is int and 0 <= rotation <= 3:
                player["display_rotation"] = rotation
        if state.get("config") == "/config/" and state.get("registrationPending") is True:
            player["registration_pending"] = True
        managed = state.get("managedPlayer")
        if (state.get("config") == "/config/" and isinstance(managed, str)
                and re.fullmatch(r"fx-[0-9a-f]{28}", managed)):
            player["managed_key"] = managed
        cms_key_hash = state.get("cmsKeyHash")
        if (state.get("config") == "/config/" and state.get("screenshot") is True
                and isinstance(cms_key_hash, str) and re.fullmatch(r"[a-f0-9]{64}", cms_key_hash)):
            player["screenshot_key_hash"] = cms_key_hash
            page = state.get("cmsPage", state.get("managedPage"))
            if (isinstance(page, str) and len(page) <= 255 and page.startswith("/")
                    and not page.startswith("//") and not any(c in page for c in ("?", "#", "\\"))
                    and page.isprintable()):
                player["cms_page"] = page
            version = state.get("cmsVersion")
            if type(version) is int and 0 < version <= 2_147_483_647:
                player["cms_version"] = version
        return player
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def pinned_connection(address, timeout):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # The registered leaf is the trust anchor for this Player.
    tls.check_hostname = False
    tls.verify_mode = ssl.CERT_NONE
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    return http.client.HTTPSConnection(address, PORT, context=tls, timeout=timeout)


def connect_verified(connection, fingerprint):
    connection.connect()
    peer = hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest()
    return hmac.compare_digest(peer, fingerprint)


def players(site, *, with_fingerprints=False):
    entries = []
    for path in sorted(REGISTRY.glob("[0-9]*"))[:MAX_PLAYERS]:
        try:
            address = lan_address(site, path.name)
            fingerprint = path.read_text().strip()
            if re.fullmatch(r"[a-f0-9]{64}", fingerprint):
                entries.append((address, fingerprint))
        except (OSError, ValueError):
            continue
    if not entries:
        return []
    from . import assignment
    assigned = assignment.records() if assignment.enabled() else None
    if assigned:
        ca = assignment.root_pin()
        assigned = {k:v for k,v in assigned.items() if not v.get("retired") and
                    v["ca"] == ca and v["server"] == site.device_id}
    def verified(entry):
        if assigned is not None and not any(not r.get("retired") and r["pin"] == entry[1] for r in assigned.values()):
            return None
        player = probe(*entry)
        if assigned is not None and player:
            row = assigned.get(player.get("id"))
            if not row or row.get("retired") or row["pin"] != entry[1] or not player.get("managed_key"):
                return None
        return (player, entry[1]) if player is not None else None

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        rows = [player for player in pool.map(verified, entries) if player is not None]
    return rows if with_fingerprints else [player for player, _ in rows]


def lan_devices(site, now, neighbors, leases_path=None, *, identities=None, fresh=None):
    """Report observed LAN addresses without probing or publishing MAC addresses."""
    if site.mode != "isoliert":
        return []
    devices = {}
    seen = {}

    def observe(address, mac):
        if identities is not None:
            seen.setdefault(address, set()).add(mac.lower() if isinstance(mac, str) else "")
    try:
        # The DHCP daemon owns this directory. Never follow links or read a
        # pipe as the privileged status service.
        data = read_regular(leases_path or host.DHCP_LEASES, 65536, allow_empty=True)
        lines = data.decode("utf-8", "replace").splitlines()
    except FileNotFoundError:
        lines = []
    except (OSError, ValueError):
        if identities is not None:
            raise
        lines = []
    for line in lines:
        fields = line.split()
        if len(fields) < 4:
            continue
        expiry, mac, address, name = fields[:4]
        try:
            address = lan_address(site, address)
            expiry = int(expiry)
        except ValueError:
            continue
        if expiry == 0 or expiry > now:
            observe(address, mac)
            if fresh is not None:
                fresh.add(address)
            label = name if re.fullmatch(r"[a-zA-Z0-9._-]{1,63}", name) else ""
            devices[address] = {"address": address, "label": label, "dhcp": True}
    for neighbor in neighbors if isinstance(neighbors, list) else []:
        if not isinstance(neighbor, dict) or not neighbor.get("lladdr"):
            continue
        if not set(neighbor.get("state", [])) & {"REACHABLE", "STALE", "DELAY", "PROBE"}:
            continue
        try:
            address = lan_address(site, neighbor.get("dst", ""))
        except ValueError:
            continue
        observe(address, neighbor["lladdr"])
        if fresh is not None and "REACHABLE" in neighbor["state"]:
            fresh.add(address)
        devices.setdefault(address, {"address": address, "label": "", "dhcp": False})
    addresses = sorted(devices, key=ipaddress.IPv4Address)[:256]
    if identities is not None:
        counts = Counter(mac for macs in seen.values() for mac in macs)
        for address in addresses:
            if len(seen[address]) != 1 or (REGISTRY / address).exists():
                continue
            mac = next(iter(seen[address]))
            if (counts[mac] == 1 and mac != "00:00:00:00:00:00"
                    and re.fullmatch(r"[a-f0-9][02468ace](?::[a-f0-9]{2}){5}", mac)):
                identities[address] = mac
    return [devices[address] for address in addresses]
