"""Verified HTTPS configuration links for manually provisioned LAN players."""
import concurrent.futures
import hashlib
import hmac
import http.client
import ipaddress
import json
import re
import ssl

from . import host
from .media import atomic_write, locked

REGISTRY = host.DATA / "player-admin"
PORT = 8765
MAX_PLAYERS = 32


def lan_address(site, value):
    address = ipaddress.IPv4Address(value)
    if (address not in site.subnet or address.is_loopback or address.is_link_local
            or address.is_multicast or address.is_unspecified
            or address in {site.subnet.network_address, site.subnet.broadcast_address}
            or str(address) == site.lan_ip):
        raise ValueError("Die Player-Adresse muss im Player-LAN liegen.")
    return str(address)


def register(site, address, fingerprint):
    address = lan_address(site, address)
    if not re.fullmatch(r"[a-f0-9]{64}", fingerprint):
        raise ValueError("SHA-256-Fingerabdruck des Player-Zertifikats erwartet.")
    with locked(REGISTRY / ".lock"):
        path = REGISTRY / address
        if not path.exists() and len(list(REGISTRY.glob("[0-9]*"))) >= MAX_PLAYERS:
            raise ValueError("Die Liste der verwalteten Player ist voll.")
        atomic_write(path, fingerprint + "\n")


def remove(site, address):
    with locked(REGISTRY / ".lock"):
        (REGISTRY / lan_address(site, address)).unlink(missing_ok=True)


def probe(address, fingerprint):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # Authenticate the provisioned leaf before sending any HTTP request.
    tls.check_hostname = False
    tls.verify_mode = ssl.CERT_NONE
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    connection = http.client.HTTPSConnection(address, PORT, context=tls, timeout=1.5)
    try:
        connection.connect()
        peer = hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest()
        if not hmac.compare_digest(peer, fingerprint):
            return None
        connection.request("GET", "/health", headers={"Connection": "close"})
        response = connection.getresponse()
        if response.status != 200:
            return None
        body = response.read(4097)
        if len(body) > 4096:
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
        return {"address": address, "id": number, "label": label}
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def players(site):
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
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        return [player for player in pool.map(lambda entry: probe(*entry), entries) if player is not None]
