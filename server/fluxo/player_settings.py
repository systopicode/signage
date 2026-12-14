"""Serve registered Player settings on the appliance's dedicated HTTPS origin."""
import http.client
import json
import re
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import host, player_admin

ASSETS = {"/fluxo-logo.png", "/player-ui.css", "/player-ui.js"}
ACTIONS = {"/login", "/logout", "/save", "/demo", "/play", "/reload",
           "/display-output", "/display-rotation", "/playback-scroll"}
PATH = re.compile(r"(/([0-9.]{4,15})/settings)(/[^/]*)?")
ATTR = re.compile(rb'\b(href|src|action|formaction)="(/[a-z.-]+)"')
NOTICE = re.compile(r"notice=[a-zA-Z0-9_-]{22}")
SESSION = re.compile(r"[a-zA-Z0-9_-]{43}")
COOKIE = "__Secure-fluxo-player"
PLAYER_COOKIE = "__Host-fluxo"
MAX_BODY = 256 * 1024
MAX_FORM = 4096


class SettingsServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.slots = threading.BoundedSemaphore(12)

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
        if not match or url.netloc or url.scheme or url.fragment:
            return self.reply(404, b"Unknown Player settings page.")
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
            if path not in ACTIONS or url.query:
                return self.reply(404, b"Unknown Player action.")
            body = self.rfile.read(int(length))
            if len(body) != int(length):
                return self.reply(400, b"Incomplete form data.")
            headers.update({"Origin": f"https://{route['address']}:{player_admin.PORT}", "Content-Type": media_type})
        elif not ((path == "/" and (not url.query or NOTICE.fullmatch(url.query)))
                  or (path in ASSETS and not url.query)):
            return self.reply(404, b"Unknown Player settings page.")
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return self.reply(400, b"Invalid session data.")
        if COOKIE in cookies and SESSION.fullmatch(cookies[COOKIE].value):
            headers["Cookie"] = f"{PLAYER_COOKIE}={cookies[COOKIE].value}"
        upstream = player_admin.pinned_connection(route["address"], timeout=32 if body is not None else 4)
        try:
            if not player_admin.connect_verified(upstream, route["fingerprint"]):
                return self.reply(502, b"The Player certificate could not be verified.")
            upstream.request(self.command, path + (f"?{url.query}" if url.query else ""), body=body, headers=headers)
            response = upstream.getresponse()
            content = response.read(MAX_BODY + 1)
            if len(content) > MAX_BODY:
                return self.reply(502, b"The Player response exceeds the settings page size limit.")
            return self.from_player(response, content, prefix, path)
        except (OSError, http.client.HTTPException):
            return self.reply(502, b"The Player settings could not be reached.")
        finally:
            upstream.close()

    def from_player(self, response, content, prefix, path):
        headers = {}
        if response.status == 303:
            location = response.getheader("Location", "")
            if location != "/" and not (location.startswith("/?") and NOTICE.fullmatch(location[2:])):
                return self.reply(502, b"Unexpected Player redirect.")
            headers["Location"] = prefix + location
        cookie = response.getheader("Set-Cookie", "")
        session = re.fullmatch(r"__Host-fluxo=([a-zA-Z0-9_-]{43}|); Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=(900|0)", cookie)
        if session is not None:
            headers["Set-Cookie"] = (f"{COOKIE}={session[1]}; Path={prefix}/; Secure; HttpOnly; "
                                     f"SameSite=Strict; Max-Age={session[2]}")
        kind = response.headers.get_content_type()
        if kind == "text/html":
            def relative(match):
                path = match[2].decode()
                return match[1] + b'=".' + match[2] + b'"' if path in ASSETS or path in ACTIONS else match[0]
            content = ATTR.sub(relative, content)
        elif path == "/player-ui.js":
            # Deployed Players may still clear a notice by navigating to their direct UI root.
            content = content.replace(b'window.history.replaceState(null, "", "/");',
                                      b'window.history.replaceState(null, "", window.location.pathname);')
        return self.reply(response.status, content, headers, kind)

    def reply(self, status, content, headers=None, kind="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # Safari needs an explicit same-origin policy to send Origin on form POSTs.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'; script-src 'self'; "
                         "img-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)


if __name__ == "__main__":
    with SettingsServer(("127.0.0.1", host.PLAYER_SETTINGS_PORT), SettingsHandler) as server:
        server.serve_forever()
