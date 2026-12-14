"""Serve registered Player settings on the appliance's dedicated HTTPS origin."""
import http.client
import json
import logging
import os
import re
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import host, network_policy, player_admin
from .egress import EgressServer
from .server_config import ServerConfig
from .theme import player_config_assets

ASSETS = {"/player-ui.css": "text/css", "/player-ui.js": "application/javascript"}
ACTIONS = {"/login", "/logout", "/save", "/demo", "/play", "/reload",
           "/display-output", "/display-rotation", "/playback-scroll"}
SCREENSHOT = "/screenshot"
PLAYBACK_STATUS = "/playback-status"
PATH = re.compile(r"(/config/([0-9.]{4,15}))(/[^/]*)?")
ATTR = re.compile(rb'\b(href|src|action|formaction)="(/[a-z.-]+)"')
NOTICE = re.compile(r"notice=[a-zA-Z0-9_-]{22}")
SESSION = re.compile(r"[a-zA-Z0-9_-]{43}")
COOKIE = "__Secure-fluxo-player"
PLAYER_COOKIE = "__Host-fluxo"
MAX_BODY = 256 * 1024
MAX_SCREENSHOT = 768 * 1024
MAX_FORM = 4096


class SettingsServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler, config=None, network=None, *, assets=None):
        super().__init__(address, handler)
        self.slots = threading.BoundedSemaphore(12)
        self.config = config
        self.network = network
        self.assets = assets or {}

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class SettingsHandler(BaseHTTPRequestHandler):
    timeout = 8

    def log_message(self, *_):
        pass

    def do_GET(self):
        self.serve()

    def do_POST(self):
        self.serve()

    def serve(self):
        url = urlsplit(self.path)
        match = PATH.fullmatch(url.path)
        if url.netloc or url.scheme or url.fragment:
            return self.reply(404, b"Page not found.")
        if not match:
            if url.path.startswith(host.CONFIG_URL_PATH) and self.server.config is not None:
                return self.server.config.serve(self, url)
            if self.server.network is not None and self.command == "GET" and not url.query:
                return self.network_resource(url.path)
            return self.reply(404, b"Page not found.")
        prefix, player, path = match.groups()
        try:
            registry = json.loads(host.PLAYER_SETTINGS_ROUTES.read_text())
        except (OSError, ValueError):
            return self.reply(503, b"Player settings are unavailable.")
        authority = self.headers.get("Host")
        route = registry["routes"].get(player)
        if authority not in registry["hosts"] or route is None:
            return self.reply(404, b"Player settings are unavailable.")
        if abs(time.time() - registry["updated_at"]) > 95:
            return self.reply(503, b"Player status is out of date.")
        if path is None and self.command == "GET" and not url.query:
            return self.reply(308, b"", {"Location": prefix + "/"})
        if self.command == "GET" and path in ACTIONS and not url.query:
            return self.reply(303, b"", {"Location": prefix + "/"})
        body = None
        headers = {"Connection": "close"}
        if self.command == "POST":
            if self.headers.get("Origin") != f"https://{authority}":
                return self.reply(403, b"Invalid request origin.")
            length = self.headers.get("Content-Length", "")
            media_type = self.headers.get_content_type()
            if (self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[1-9][0-9]{0,3}", length)
                    or int(length) > MAX_FORM or media_type != "application/x-www-form-urlencoded"):
                return self.reply(400, b"Invalid form data.")
            if (path not in ACTIONS and path != SCREENSHOT) or url.query:
                return self.reply(404, b"Unknown Player action.")
            body = self.rfile.read(int(length))
            if len(body) != int(length):
                return self.reply(400, b"Incomplete form data.")
            headers.update({"Origin": f"https://{route['address']}:{player_admin.PORT}", "Content-Type": media_type})
        elif not ((path == "/" and (not url.query or NOTICE.fullmatch(url.query)))
                  or ((path in ASSETS or path == PLAYBACK_STATUS) and not url.query)):
            return self.reply(404, b"Unknown Player settings page.")
        if self.command == "GET" and path in ASSETS:
            asset = self.server.assets.get(path.lstrip("/"))
            if asset is not None:
                return self.reply(200, asset, kind=ASSETS[path])
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return self.reply(400, b"Invalid session data.")
        if COOKIE in cookies and SESSION.fullmatch(cookies[COOKIE].value):
            headers["Cookie"] = f"{PLAYER_COOKIE}={cookies[COOKIE].value}"
        if path in {SCREENSHOT, PLAYBACK_STATUS} and "Cookie" not in headers:
            return self.reply(401, b"Sign in to Player Config.")
        if self.command == "POST" and path != "/login" and "Cookie" not in headers:
            return self.reply(303, b"", {"Location": prefix + "/"})
        upstream = player_admin.pinned_connection(route["address"], timeout=32 if body is not None else 4)
        try:
            if not player_admin.connect_verified(upstream, route["fingerprint"]):
                return self.reply(502, b"The Player certificate could not be verified.")
            upstream_prefix = route.get("prefix", "")
            upstream.request(self.command, upstream_prefix + path + (f"?{url.query}" if url.query else ""),
                             body=body, headers=headers)
            response = upstream.getresponse()
            screenshot = path == SCREENSHOT and response.status == 200
            limit = MAX_SCREENSHOT if screenshot else MAX_BODY
            content = response.read(limit + 1)
            if len(content) > limit:
                return self.reply(502, b"The Player response exceeds the settings page size limit.")
            if screenshot and (response.headers.get_content_type() != "image/jpeg" or
                               not content.startswith(b"\xff\xd8") or not content.endswith(b"\xff\xd9")):
                return self.reply(502, b"The Player returned an invalid screenshot.")
            return self.from_player(response, content, prefix, upstream_prefix)
        except (OSError, http.client.HTTPException):
            return self.reply(502, b"The Player settings could not be reached.")
        finally:
            upstream.close()

    def network_resource(self, path):
        prefix, _, name = path.rpartition("/")
        policy = self.server.network
        if prefix == "/.well-known/fluxo-live" and network_policy.FEED_NAME.fullmatch(name):
            payload = policy.payload(name)
            if payload is not None:
                return self.reply(200, payload, kind="application/json") if payload else self.reply(503, b"Feed unavailable.")
        if prefix == "/.well-known/fluxo-playback-policy" and network_policy.PLAYER_ID.fullmatch(name):
            entry = policy.player_policy(name, self.headers.get("X-Fluxo-LAN-Peer"))
            if entry is not None:
                data = json.dumps(entry | {"proxy_port": host.PLAYER_EGRESS_PORT}).encode()
                return self.reply(200, data, kind="application/json")
        return self.reply(404, b"Page not found.")

    def from_player(self, response, content, prefix, upstream_prefix):
        headers = {}
        if response.status == 303:
            location = response.getheader("Location", "").removeprefix(upstream_prefix)
            if location != "/" and not (location.startswith("/?") and NOTICE.fullmatch(location[2:])):
                return self.reply(502, b"Unexpected Player redirect.")
            headers["Location"] = prefix + location
        cookie = response.getheader("Set-Cookie", "")
        session = re.fullmatch(r"__Host-fluxo=([a-zA-Z0-9_-]{43}|); Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=(900|0)", cookie)
        if session is not None:
            headers["Set-Cookie"] = (f"{COOKIE}={session[1]}; Path={prefix}/; Secure; HttpOnly; "
                                     f"SameSite=Strict; Max-Age={session[2]}")
        kind = response.headers.get_content_type()
        if kind == "text/html" and not upstream_prefix:
            def relative(match):
                path = match[2].decode()
                return match[1] + b'=".' + match[2] + b'"' if path in ASSETS or path in ACTIONS else match[0]
            content = ATTR.sub(relative, content)
        return self.reply(response.status, content, headers, kind)

    def reply(self, status, content, headers=None, kind="text/plain", *, server_page=False):
        self.send_response(status)
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # Safari needs an explicit same-origin policy to send Origin on form POSTs.
        self.send_header("Referrer-Policy", "same-origin")
        resources = ("style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self';"
                     if server_page else "style-src 'self'; script-src 'self'; img-src 'self' blob:; connect-src 'self';")
        self.send_header("Content-Security-Policy", "default-src 'none'; " + resources
                         + " frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    password = (credentials / "config-password").read_text().removesuffix("\n")
    site = host.Site(**json.loads((credentials / "site").read_text())).verify()
    policy = network_policy.NetworkPolicy(os.environ["STATE_DIRECTORY"], site.lan_ip, site.mode == "isoliert")
    threading.Thread(target=policy.refresh, daemon=True).start()
    if policy.isolated:
        egress = EgressServer((site.lan_ip, host.PLAYER_EGRESS_PORT), policy)
        threading.Thread(target=egress.serve_forever, daemon=True).start()
    with SettingsServer(("127.0.0.1", host.PLAYER_SETTINGS_PORT), SettingsHandler,
                        ServerConfig(password, policy, display_name=site.label,
                                     name_file=policy.directory / "device-name"), policy,
                        assets=player_config_assets()) as server:
        server.serve_forever()
