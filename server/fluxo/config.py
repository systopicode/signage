"""Eingaben und gespeicherte Standortkonfiguration."""
import base64
import ipaddress
import json
import re
import unicodedata
from dataclasses import asdict, dataclass

ENDPOINT = "vpn.fluxo.systems:51820"
LAN_DEFAULT = "172.27.73.1/24"
RESERVED = {"localhost", "localhost6", "local", "broadcast", "ip6-localhost"}


def ipv4(text):
    return ipaddress.IPv4Interface(text)


def hostname(text):
    if (re.fullmatch(r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?", text) is None
            or text in RESERVED or re.fullmatch(r"fluxo-[0-9]{4}", text)):
        raise ValueError("Alias: 1–63 Zeichen, Kleinbuchstaben, Zahlen und Bindestriche. Mit Buchstaben beginnen.")
    return text


def suggest_alias(label):
    label = label.lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
    label = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", label).strip("-")[:63].rstrip("-")


def endpoint(text):
    host, sep, port = text.rpartition(":")
    if not sep or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError("Endpunkt bitte als Hostname:Port eingeben.")
    if host.startswith("[") and host.endswith("]"):
        ipaddress.IPv6Address(host[1:-1])
    else:
        labels = host.rstrip(".").split(".")
        if len(host) > 253 or not all(
            re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
            for part in labels
        ):
            raise ValueError("Ungültiger Hostname oder ungültige IP am WireGuard-Endpunkt.")
    return text


def public_key(text):
    if len(text) != 44 or len(base64.b64decode(text, validate=True)) != 32:
        raise ValueError("WireGuard erwartet einen öffentlichen Schlüssel mit 44 Zeichen.")
    return text


@dataclass(frozen=True)
class Site:
    device_id: str
    label: str
    alias: str
    wan: str
    lan: str
    mode: str
    lan_address: str
    pool_first: str = ""
    pool_last: str = ""
    vpn_endpoint: str = ENDPOINT
    vpn_address: str = ""
    vpn_gateway: str = ""
    vpn_public_key: str = ""
    setup_ssh: str = ""

    @property
    def name(self):
        return "fluxo-" + self.device_id

    @property
    def names(self):
        return [self.name, self.alias] if self.alias else [self.name]

    @property
    def mdns_names(self):
        return [f"{name}.local" for name in self.names] if self.mode == "isoliert" else []

    @property
    def https_names(self):
        return self.names + self.mdns_names

    @property
    def subnet(self):
        return ipv4(self.lan_address).network

    @property
    def lan_ip(self):
        return str(ipv4(self.lan_address).ip)

    @property
    def vpn_enabled(self):
        return bool(self.vpn_public_key)

    def verify(self):
        if not re.fullmatch(r"[0-9]{4}", self.device_id):
            raise ValueError("Die Geräte-ID muss aus genau vier Ziffern bestehen.")
        if self.alias:
            hostname(self.alias)
        if self.wan == self.lan or any(
            not re.fullmatch(r"[a-zA-Z0-9_.-]{1,15}", name) or name in {"lo", "fluxo"}
            for name in (self.wan, self.lan)
        ):
            raise ValueError("WAN und LAN brauchen zwei verschiedene Ethernet-Schnittstellen.")
        lan = ipv4(self.lan_address)
        if lan.ip in {lan.network.network_address, lan.network.broadcast_address}:
            raise ValueError("Die LAN-Adresse muss eine verwendbare IPv4-Hostadresse sein.")
        if self.mode not in {"isoliert", "kundennetz"}:
            raise ValueError("LAN-Modus muss isoliert oder kundennetz sein.")
        if self.mode == "isoliert":
            first, last = map(ipaddress.IPv4Address, (self.pool_first, self.pool_last))
            if not (lan.network.network_address < first <= last < lan.network.broadcast_address):
                raise ValueError("Der DHCP-Bereich muss vollständig im LAN-Subnetz liegen.")
            if first <= lan.ip <= last:
                raise ValueError("Die feste LAN-Adresse darf nicht im DHCP-Bereich liegen.")
        endpoint(self.vpn_endpoint)
        if self.setup_ssh:
            ipaddress.ip_address(self.setup_ssh)
        if self.vpn_enabled:
            public_key(self.vpn_public_key)
            tunnel, gateway = map(ipaddress.IPv4Address, (self.vpn_address, self.vpn_gateway))
            if tunnel == gateway or tunnel in self.subnet or gateway in self.subnet:
                raise ValueError("Die VPN-Adressen müssen unterschiedlich sein und außerhalb des LAN liegen.")
        elif self.vpn_address or self.vpn_gateway:
            raise ValueError("VPN-Adresse, VPN-Gateway und öffentlicher Schlüssel gemeinsam angeben.")
        return self

    def json(self):
        return json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n"


def default_pool(address):
    network = ipv4(address).network
    host = ipv4(address).ip
    if network.num_addresses >= 256 and not network[50] <= host <= network[199]:
        return str(network[50]), str(network[199])
    first, last = network[1], network[-2]
    if first <= host <= last:
        if int(host) - int(first) >= int(last) - int(host):
            last = host - 1
        else:
            first = host + 1
    return (str(first), str(last)) if first <= last else ("", "")
