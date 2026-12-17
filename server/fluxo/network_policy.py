"""Local configuration for public HTTPS feeds and isolated PLAYER web access."""
import http.client
import ipaddress
import json
import logging
import re
import socket
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from . import host, lan_access
from .media import atomic_write

MAX_DATA = 64 * 1024
HOSTNAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}")
FEED_NAME = re.compile(r"[a-z][a-z0-9-]{0,31}")
PLAYER_ID = re.compile(r"[0-9]{4}")
FINGERPRINT = re.compile(r"[a-f0-9]{64}")
LOG = logging.getLogger(__name__)


def hostname(value):
    name = value.strip().lower()
    if len(name) > 253 or not HOSTNAME.fullmatch(name) or name.endswith((".local", ".localhost", ".internal")):
        raise ValueError("Enter an exact public DNS name.")
    return name


def https_url(value):
    value = value.strip()
    if len(value) > 1024 or any(ord(char) < 33 or ord(char) > 126 for char in value):
        raise ValueError("Enter a valid HTTPS URL.")
    url = urlsplit(value)
    if (url.scheme != "https" or not url.hostname or url.port not in (443, None)
            or url.username is not None or url.fragment or "\\" in value):
        raise ValueError("Use HTTPS on port 443 with a public DNS name.")
    hostname(url.hostname)
    return url


def public_addresses(name, port):
    answers = socket.getaddrinfo(hostname(name), port, socket.AF_INET, socket.SOCK_STREAM)
    addresses = {ipaddress.IPv4Address(answer[4][0]) for answer in answers}
    if not addresses or any(not item.is_global or item.is_multicast or item.is_reserved for item in addresses):
        raise ValueError("Destination must resolve entirely to public IPv4 addresses.")
    return [(str(address), port) for address in sorted(addresses)]


def connect_public(name, port, timeout=4):
    deadline = time.monotonic() + timeout
    error = None
    for target in public_addresses(name, port):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            return socket.create_connection(target, timeout=remaining)
        except OSError as exc:
            error = exc
    raise error or TimeoutError("No reachable public address.")


class PublicHTTPS(http.client.HTTPSConnection):
    def __init__(self, name):
        super().__init__(name, timeout=4)
        self._create_connection = lambda target, *_: connect_public(*target)


def fetch_json(value):
    url = https_url(value)
    connection = PublicHTTPS(url.hostname)
    try:
        target = url.path or "/"
        if url.query:
            target += "?" + url.query
        connection.request("GET", target, headers={"Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200 or response.headers.get_content_type() != "application/json":
            raise ValueError("Expected a JSON response with HTTP 200.")
        if response.headers.get("Content-Encoding") not in (None, "identity"):
            raise ValueError("Expected an uncompressed JSON response.")
        deadline = time.monotonic() + 6
        data = bytearray()
        while len(data) <= MAX_DATA:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Feed download timed out.")
            if connection.sock is not None:
                connection.sock.settimeout(min(remaining, 4))
            chunk = response.read1(min(8192, MAX_DATA + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
        if len(data) > MAX_DATA:
            raise ValueError("Response exceeds the feed limit.")
        parsed = json.loads(data)
        if not isinstance(parsed, (dict, list)):
            raise ValueError("Expected a JSON object or list.")
        clean = json.dumps(parsed, allow_nan=False, separators=(",", ":"), ensure_ascii=False).encode()
        if len(clean) > MAX_DATA:
            raise ValueError("Decoded JSON exceeds the feed limit.")
        return clean
    finally:
        connection.close()


class NetworkPolicy:
    def __init__(self, directory, lan_ip, isolated):
        self.directory = Path(directory)
        self.path = self.directory / "policy.json"
        self.lan_ip = lan_ip
        self.isolated = isolated
        self.lock = threading.Lock()
        self.failures = set()
        self.blocked = {}

    def policy(self):
        try:
            return json.loads(self.path.read_text())
        except FileNotFoundError:
            return {"feeds": {}, "players": {}}

    def players(self):
        try:
            report = json.loads(host.PLAYER_SETTINGS_ROUTES.read_text())
            if abs(time.time() - report["updated_at"]) <= 95:
                return {key: (item["address"], item["fingerprint"])
                        for key, item in report["routes"].items()
                        if PLAYER_ID.fullmatch(key) and FINGERPRINT.fullmatch(item["fingerprint"])}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return {}

    def update(self, operation, supplied):
        name = supplied.get("name", "")
        with self.lock:
            if operation == "device":
                if not self.isolated:
                    raise ValueError("Internet access requires the isolated PLAYER LAN.")
                return lan_access.request_change(name, supplied.get("enabled"))
            policy = self.policy()
            if operation == "feed":
                if name == "policy" or not FEED_NAME.fullmatch(name):
                    raise ValueError("Feed names use letters, numbers and hyphens.")
                feeds = policy["feeds"]
                if supplied.get("enabled") is False:
                    feeds.pop(name, None)
                    self.cache_path(name).unlink(missing_ok=True)
                    self.failures.discard(name)
                elif len(feeds) < 8 or name in feeds:
                    url = https_url(supplied.get("url", ""))
                    interval = supplied.get("interval", 600)
                    if type(interval) is not int or not 300 <= interval <= 86400:
                        raise ValueError("Refresh intervals must be between 5 minutes and 24 hours.")
                    previous = feeds.get(name, {})
                    if previous.get("url") != url.geturl():
                        self.cache_path(name).unlink(missing_ok=True)
                    feeds[name] = {"url": url.geturl(), "interval": interval}
                else:
                    raise ValueError("The SERVER supports up to eight live feeds.")
            elif operation == "player":
                if not PLAYER_ID.fullmatch(name):
                    raise ValueError("Select a currently verified PLAYER.")
                if supplied.get("enabled") is False:
                    policy["players"].pop(name, None)
                else:
                    player = self.players().get(name)
                    if player is None or ("expected" in supplied and supplied["expected"] != player[1]):
                        raise ValueError("Select a currently verified PLAYER.")
                    if not self.isolated:
                        raise ValueError("External PLAYER playback requires the isolated PLAYER LAN.")
                    website = https_url(supplied.get("url", ""))
                    hosts = sorted({website.hostname, *(hostname(item) for item in supplied.get("hosts", "").split())})
                    if len(hosts) > 20:
                        raise ValueError("Use up to 20 exact DNS names per PLAYER.")
                    policy["players"][name] = {
                        "url": website.geturl(), "hosts": hosts, "fingerprint": player[1],
                    }
            else:
                raise ValueError("Unknown network setting.")
            atomic_write(self.path, json.dumps(policy) + "\n")
        LOG.info("SERVER Config updated %s %s", operation, name)

    def player_policy(self, player_id, source):
        player = self.players().get(player_id)
        if not self.isolated or player is None or player[0] != source:
            return None
        rule = self.policy()["players"].get(player_id)
        if rule is not None and rule.get("fingerprint") == player[1]:
            return {"url": rule["url"], "hosts": rule["hosts"]}
        return None

    def allows(self, source, name):
        if not self.isolated:
            return False
        for player_id, (address, fingerprint) in self.players().items():
            if address == source:
                settings = self.policy()["players"].get(player_id)
                if settings is not None and settings.get("fingerprint") == fingerprint and name in settings["hosts"]:
                    return True
                with self.lock:
                    if len(self.blocked) >= 64 and player_id not in self.blocked:
                        self.blocked.pop(next(iter(self.blocked)))
                    self.blocked[player_id] = {"host": name, "time": int(time.time())}
                return False
        return False

    def cache_path(self, name):
        if name == "policy":
            raise ValueError("Reserved feed name.")
        return self.directory / (name + ".json")

    def snapshot(self):
        data = self.policy()
        players = self.players()
        with self.lock:
            failed = self.failures.copy()
            blocked = self.blocked.copy()
        return {
            "isolated": self.isolated, "proxy_port": host.PLAYER_EGRESS_PORT,
            "internet": lan_access.snapshot() if self.isolated else None,
            "players": {player_id: {
                "url": rule["url"], "hosts": rule["hosts"],
                "needs_approval": not rule.get("fingerprint") or (
                    player_id in players and players[player_id][1] != rule["fingerprint"]),
            } for player_id, rule in data["players"].items()},
            "blocked": blocked,
            "feeds": {name: {
                **feed, "updated_at": self.updated(name), "failed": name in failed,
                "max_age": max(1800, 3 * feed["interval"]),
            } for name, feed in data["feeds"].items()},
        }

    def updated(self, name):
        try:
            return int(self.cache_path(name).stat().st_mtime)
        except FileNotFoundError:
            return None

    def payload(self, name):
        with self.lock:
            feed = self.policy()["feeds"].get(name)
            if feed is None:
                return None
            updated = self.updated(name)
            if updated is None or not 0 <= time.time() - updated <= max(1800, 3 * feed["interval"]):
                return b""
            return self.cache_path(name).read_bytes()

    def refresh(self):
        attempted = {}
        while True:
            feeds = self.policy()["feeds"]
            attempted = {name: details for name, details in attempted.items() if name in feeds}
            for name, feed in feeds.items():
                previous, until = attempted.get(name, (None, 0))
                updated = self.updated(name)
                due = updated is None or not 0 <= time.time() - updated < feed["interval"]
                if previous == feed and (time.monotonic() < until or not due):
                    continue
                try:
                    data = fetch_json(feed["url"])
                except (OSError, ValueError, http.client.HTTPException, RecursionError):
                    with self.lock:
                        self.failures.add(name)
                    attempted[name] = feed, time.monotonic() + 60
                    continue
                with self.lock:
                    if self.policy()["feeds"].get(name) == feed:
                        atomic_write(self.cache_path(name), data)
                        self.failures.discard(name)
                attempted[name] = feed, time.monotonic() + feed["interval"]
            time.sleep(10)
