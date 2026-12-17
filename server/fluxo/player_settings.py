"""Serve registered PLAYER settings on the appliance's dedicated HTTPS origin."""
import base64
import hashlib
import http.client
import ipaddress
import json
import logging
import os
import re
import threading
import time
from functools import cache
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from urllib.parse import urlsplit

from . import host, network_policy, player_admin
from .egress import EgressServer
from .server_config import ServerConfig
from .theme import config_template, player_config_assets

ASSETS = {"/inter.woff2": "font/woff2", "/player-ui.css": "text/css", "/player-ui.js": "application/javascript"}
ASSETS.update({"/config.js": "application/javascript", "/config.css": "text/css", "/fluxo-logo.svg": "image/svg+xml"})
LINUX_ACTIONS = {"/device-" + name for name in (
    "login", "resume", "lock", "usb", "certificate", "unlock", "logout", "play", "demo", "reload", "cursor", "scroll", "status",
    "save", "output", "keep", "restore", "screenshot")}
LINUX_COOKIE = "__Secure-fluxo-linux"
ACTIONS = {"/lock", "/unlock", "/certificate", "/login", "/logout", "/save", "/demo", "/play", "/reload",
           "/display-output", "/display-rotation", "/playback-scroll"}
SCREENSHOT = "/screenshot"
PLAYBACK_STATUS = "/playback-status"
PATH = re.compile(r"(/([0-9.]{4,15})/config)(/[^/]*)?")
ATTR = re.compile(rb'\b(href|src|action|formaction)="(/[a-z.-]+)"')
NOTICE = re.compile(r"notice=[a-zA-Z0-9_-]{22}")
SESSION = re.compile(r"[a-zA-Z0-9_-]{43}")
COOKIE = "__Secure-fluxo-player"
PLAYER_COOKIE = "__Host-fluxo"
MAX_BODY = 256 * 1024
MAX_SCREENSHOT = 768 * 1024
MAX_FORM = 4096


@cache
def server_resources():
    # Only authorize the two fixed blocks from the installed template. Device
    # values are outside them. Template expansion unescapes literal dollars.
    template = config_template(Path(__file__).resolve().parents[1] / "status.html")
    page = Template(template).safe_substitute()

    def digest(tag):
        body = page.partition(f"<{tag}>")[2].partition(f"</{tag}>")[0]
        return "'sha256-" + base64.b64encode(hashlib.sha256(body.encode()).digest()).decode() + "'"

    return (f"style-src {digest('style')}; script-src {digest('script')}; "
            "font-src 'self'; img-src data:; connect-src 'self'; form-action 'self'")


def clean_address(peer):
    try:
        return str(ipaddress.ip_address(peer)) if isinstance(peer, str) and "%" not in peer else "unknown"
    except ValueError:
        return "unknown"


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


class DenialLog:
    """One budget per service, independent of the number of source addresses."""
    def __init__(self):
        self.lock = threading.Lock()
        self.start = None
        self.count = 0

    def record(self, peer, status):
        with self.lock:
            now = time.monotonic()
            if self.start is None or now - self.start >= 60:
                self.start, self.count = now, 0
            if self.count >= 12:
                return
            self.count += 1
        logging.warning("fluxo-config-denied peer=%s status=%s", clean_address(peer), status)


denials = DenialLog()


class SettingsHandler(BaseHTTPRequestHandler):
    timeout = 8

    def log_message(self, *_):
        pass

    def peer_address(self):
        source = self.client_address[0]
        if source == "127.0.0.1":
            # Caddy overwrites this field with the direct peer on /config/.
            source = self.headers.get("X-Fluxo-LAN-Peer")
        return clean_address(source)

    def do_GET(self):
        self.serve()

    def do_POST(self):
        self.serve()

    def serve(self):
        url = urlsplit(self.path)
        match = PATH.fullmatch(url.path)
        if url.netloc or url.scheme or url.fragment:
            return self.reply(404, b"Page not found.")
        if (self.command == "POST" and self.path == "/.well-known/fluxo-enroll"
                and self.client_address[0] == "127.0.0.1" and self.headers.get("X-Fluxo-Enroll") == "1"
                and not self.headers.get("Origin")):
            from . import enrollment
            from .server_config import json_input, json_reply
            try:
                payload = json_input(self)
                if not isinstance(payload, dict):
                    raise ValueError()
                # Only the loopback proxy sets this value, from the TLS handshake.
                pins = self.headers.get_all("X-Fluxo-TLS-Pin", [])
                if (len(pins) != 1 or not re.fullmatch("[a-f0-9]{64}", pins[0])
                        or pins[0] != payload.get("fingerprint")):
                    raise ValueError()
                if "poll" in payload:
                    result = enrollment.call(dict(address=self.peer_address(), device=payload["device"],
                                                  screen="poll", id=payload["poll"], fingerprint=pins[0]))
                    if result.get("assigned") is True:
                        return json_reply(self, 200, {"assigned":True,"address":self.peer_address()})
                    return json_reply(self, 200, {"start":result.get("start") is True})
                if payload.get("check") is True:
                    routes = json.loads(host.PLAYER_SETTINGS_ROUTES.read_text())
                    route = routes["routes"].get(payload["device"], {})
                    ok = (0 <= time.time()-routes["updated_at"] < 95 and route.get("address") == self.peer_address()
                          and route.get("fingerprint") == payload["fingerprint"])
                    return json_reply(self, 200, {"ok": ok})
                result = enrollment.call(dict(address=self.peer_address(), device=payload["device"],
                                              fingerprint=payload["fingerprint"]))
                if "code" in result:
                    return json_reply(self, 200, result)
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                pass
            return json_reply(self, 403, {"error": "Pairing unavailable."})
        if not match:
            old = re.fullmatch(r"/config/([0-9]{4}|[0-9]{1,3}(?:[.][0-9]{1,3}){3})/?", self.path)
            if old and self.command == "GET":
                return self.reply(302, b"", {"Location": f"/{old[1]}/config/"})
            if self.command == "GET" and self.path == host.CONFIG_URL_PATH + "inter.woff2" and self.server.config is not None:
                font = self.server.assets.get("inter.woff2")
                if not font:
                    return self.reply(503, b"Configuration font unavailable.")
                return self.reply(200, font, kind="font/woff2")
            if url.path.startswith(host.CONFIG_URL_PATH) and self.server.config is not None:
                return self.server.config.serve(self, url)
            if self.server.network is not None and self.command == "GET" and not url.query:
                return self.network_resource(url.path)
            return self.reply(404, b"Page not found.")
        prefix, player, path = match.groups()
        try:
            registry = json.loads(host.PLAYER_SETTINGS_ROUTES.read_text())
        except (OSError, ValueError):
            return self.reply(503, b"PLAYER settings are unavailable.")
        authority = self.headers.get("Host")
        route = registry["routes"].get(player)
        if authority not in registry["hosts"] or route is None:
            return self.reply(404, b"PLAYER settings are unavailable.")
        if abs(time.time() - registry["updated_at"]) > 95:
            return self.reply(503, b"PLAYER status is out of date.")
        if path is None and self.command == "GET" and not url.query:
            return self.reply(308, b"", {"Location": prefix + "/"})
        if self.command == "GET" and path in ACTIONS and not url.query:
            return self.reply(303, b"", {"Location": prefix + "/"})
        linux = path in LINUX_ACTIONS
        body = None
        headers = {"Connection": "close"}
        if self.command == "POST":
            if self.headers.get("Origin") != f"https://{authority}":
                return self.reply(403, b"Invalid request origin.")
            length = self.headers.get("Content-Length", "")
            media_type = self.headers.get_content_type()
            if (self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[1-9][0-9]{0,3}", length)
                    or int(length) > (8192 if path == "/certificate" else MAX_FORM) or media_type != (
                        "application/octet-stream" if linux else "application/x-www-form-urlencoded")):
                return self.reply(400, b"Invalid form data.")
            if (not linux and path not in ACTIONS and path != SCREENSHOT) or url.query:
                return self.reply(404, b"Unknown PLAYER action.")
            body = self.rfile.read(int(length))
            if len(body) != int(length):
                return self.reply(400, b"Incomplete form data.")
            headers.update({"Origin": f"https://{route['address']}:{player_admin.PORT}", "Content-Type": media_type})
        elif not ((path == "/" and (not url.query or NOTICE.fullmatch(url.query)))
                  or ((path in ASSETS or path == PLAYBACK_STATUS) and not url.query)):
            return self.reply(404, b"Unknown PLAYER settings page.")
        if self.command == "GET" and path in ASSETS:
            asset = self.server.assets.get(path.lstrip("/"))
            if asset is None:
                return self.reply(503, b"Local PLAYER settings assets are unavailable.")
            return self.reply(200, asset, kind=ASSETS[path])
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return self.reply(400, b"Invalid session data.")
        if linux:
            headers.pop("Origin")
            headers["X-Fluxo-Config"] = "1"
            if path != "/device-login":
                if LINUX_COOKIE not in cookies or not SESSION.fullmatch(cookies[LINUX_COOKIE].value):
                    return self.reply(401, b"Sign in to PLAYER Config again.")
                headers["X-Fluxo-Session"] = cookies[LINUX_COOKIE].value
        elif COOKIE in cookies and SESSION.fullmatch(cookies[COOKIE].value):
            headers["Cookie"] = f"{PLAYER_COOKIE}={cookies[COOKIE].value}"
        if path in {SCREENSHOT, PLAYBACK_STATUS} and "Cookie" not in headers:
            return self.reply(401, b"Sign in to PLAYER Config.")
        if self.command == "POST" and not linux and path != "/login" and "Cookie" not in headers:
            return self.reply(303, b"", {"Location": prefix + "/"})
        upstream = player_admin.pinned_connection(route["address"], timeout=32 if body is not None else 4)
        try:
            if not player_admin.connect_verified(upstream, route["fingerprint"]):
                return self.reply(502, b"The PLAYER certificate could not be verified.")
            upstream_prefix = route.get("prefix", "")
            upstream.request(self.command, upstream_prefix + path + (f"?{url.query}" if url.query else ""),
                             body=body, headers=headers)
            response = upstream.getresponse()
            screenshot = path in (SCREENSHOT, "/device-screenshot") and response.status == 200
            limit = MAX_SCREENSHOT if screenshot else MAX_BODY
            content = response.read(limit + 1)
            if len(content) > limit:
                return self.reply(502, b"The PLAYER response exceeds the settings page size limit.")
            if screenshot and (response.headers.get_content_type() != "image/jpeg" or
                               not content.startswith(b"\xff\xd8") or not content.endswith(b"\xff\xd9")):
                return self.reply(502, b"The PLAYER returned an invalid screenshot.")
            if linux:
                return self.linux_reply(response, content, prefix, path)
            if path == "/" and response.status in (404, 501):
                return self.reply(502, b"PLAYER Config is unavailable. Check the PLAYER software version and update the PLAYER.")
            if (path == "/" and response.status == 200 and response.headers.get_content_type() == "application/json"
                    and content == b'{"config":"fluxo-r1"}'):
                page = self.server.assets.get("r1.html")
                if not page:
                    return self.reply(503, b"Missing PLAYER Config files on this SERVER.")
                return self.reply(200, page, kind="text/html", player_prefix=prefix, linux=True)
            return self.from_player(response, content, prefix, upstream_prefix, path)
        except (OSError, http.client.HTTPException):
            return self.reply(502, b"The PLAYER settings could not be reached.")
        finally:
            upstream.close()

    def linux_reply(self, response, content, prefix, path):
        kind = response.headers.get_content_type()
        if response.status in (400, 403, 409, 429, 503) and kind == "text/plain":
            return self.reply(response.status, content)
        if response.status == 200 and path == "/device-certificate" and kind == "text/plain":
            return self.reply(200, content)
        if response.status == 200 and path == "/device-screenshot":
            return self.reply(200, content, kind="image/jpeg")
        if response.status != 200 or kind != "application/json":
            return self.reply(502, b"Could not confirm the PLAYER action.")
        headers = {}
        try:
            result = json.loads(content)
            if path in ("/device-login", "/device-unlock", "/device-lock", "/device-logout"):
                token = "" if path == "/device-logout" else result.pop("session")
                if path != "/device-logout" and not SESSION.fullmatch(token):
                    raise ValueError
                headers["Set-Cookie"] = (f"{LINUX_COOKIE}={token}; Path={prefix}/; Secure; HttpOnly; "
                                         f"SameSite=Strict; Max-Age={600 if token else 0}")
                content = json.dumps(result).encode()
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return self.reply(502, b"Invalid PLAYER settings response.")
        return self.reply(200, content, headers, kind)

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

    def from_player(self, response, content, prefix, upstream_prefix, path):
        headers = {}
        # The Player shares the Server Config origin. Only the local asset
        # routes can return executable content, even for a pinned Player.
        kind = "text/plain"
        if response.status == 200:
            kind = {"/": "text/html", PLAYBACK_STATUS: "application/json", SCREENSHOT: "image/jpeg"}.get(path, kind)
        if response.headers.get_content_type() != kind:
            return self.reply(502, b"Unexpected PLAYER response type.")
        if response.status == 303:
            location = response.getheader("Location", "").removeprefix(upstream_prefix)
            if location != "/" and not (location.startswith("/?") and NOTICE.fullmatch(location[2:])):
                return self.reply(502, b"Unexpected PLAYER redirect.")
            headers["Location"] = prefix + location
        cookie = response.getheader("Set-Cookie", "")
        session = re.fullmatch(r"__Host-fluxo=([a-zA-Z0-9_-]{43}|); Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=(600|900|0)", cookie)
        if session is not None:
            # Older players advertise 15 minutes. Never extend the maintenance window.
            lifetime = 600 if session[1] and session[2] != "0" else 0
            headers["Set-Cookie"] = (f"{COOKIE}={session[1]}; Path={prefix}/; Secure; HttpOnly; "
                                     f"SameSite=Strict; Max-Age={lifetime}")
        if kind == "text/html" and not upstream_prefix:
            def relative(match):
                target = match[2].decode()
                return match[1] + b'=".' + match[2] + b'"' if target in ASSETS or target in ACTIONS else match[0]
            content = ATTR.sub(relative, content)
        return self.reply(response.status, content, headers, kind, player_prefix=prefix)

    def reply(self, status, content, headers=None, kind="text/plain", *, server_page=False, player_prefix=None, linux=False):
        # Android reports an unsuccessful login with a redirect but no new session.
        failed_login = (status == 303 and self.command == "POST" and self.path.endswith("/login")
                        and not (headers or {}).get("Set-Cookie", "").endswith("Max-Age=600"))
        if status in (401, 403, 429) or failed_login:
            denials.record(self.peer_address(), 401 if failed_login else status)
        self.send_response(status)
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # Safari needs an explicit same-origin policy to send Origin on form POSTs.
        self.send_header("Referrer-Policy", "same-origin")
        resources = "form-action 'none'"
        if server_page:
            resources = server_resources()
        elif player_prefix and kind == "text/html":
            # Both host and prefix were checked against the route registry.
            scope = f"https://{self.headers['Host']}{player_prefix}/"
            resources = (f"style-src {scope}player-ui.css; script-src {scope}player-ui.js; "
                         f"font-src {scope}inter.woff2; img-src blob: data:; connect-src {scope}; form-action {scope}")
            if linux:
                resources = (f"style-src {scope}player-ui.css {scope}config.css; script-src {scope}config.js; "
                             f"font-src {scope}inter.woff2; img-src blob: data: {scope}fluxo-logo.svg; "
                             f"connect-src {scope}; form-action 'none'")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
                         + resources)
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
    config = ServerConfig(password, policy, pin=(credentials / "device-pin").read_text().strip(), display_name=site.label, name_file=policy.directory / "device-name")
    if policy.isolated:
        from . import config_orders
        threading.Thread(target=config_orders.serve, args=(config, site.device_id), daemon=True).start()
    with SettingsServer(("127.0.0.1", host.PLAYER_SETTINGS_PORT), SettingsHandler,
                        config, policy, assets=player_config_assets()) as server:
        server.serve_forever()
