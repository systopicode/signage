"""Password-protected Server Config on the maintenance HTTPS origin."""
import hmac
import json
import re
import secrets
import threading
import time
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs

from . import host
from .media import atomic_write

COOKIE = "__Secure-fluxo-server-config"
LIFETIME = 900
HEADERS = {
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Frame-Options": "DENY",
}


def json_reply(request, status, body):
    return request.reply(status, json.dumps(body).encode(), HEADERS, "application/json")


def json_input(request):
    length = request.headers.get("Content-Length", "")
    if (request.headers.get("Transfer-Encoding") or request.headers.get_content_type() != "application/json"
            or not re.fullmatch(r"[1-9][0-9]{0,3}", length) or int(length) > 4096):
        raise ValueError("Invalid request data.")
    body = request.rfile.read(int(length))
    if len(body) != int(length):
        raise ValueError("Incomplete request data.")
    return json.loads(body)


class ServerConfig:
    def __init__(self, password, network_pin=None, network=None, *, display_name=None, name_file=None):
        self.password = password.encode()
        self.lock = threading.Lock()
        self.sessions = {}
        self.next_attempt = 0
        self.next_admin_attempt = 0
        self.network_pin = network_pin
        self.network = network
        self.display_name = display_name
        self.name_file = name_file

    def serve(self, request, url):
        action = url.path.removeprefix(host.CONFIG_URL_PATH)
        if url.query or url.fragment:
            return request.reply(404, b"Page not found.")
        try:
            cookies = SimpleCookie(request.headers.get("Cookie", ""))
        except CookieError:
            return request.reply(400, b"Invalid session data.")
        session = cookies[COOKIE].value if COOKIE in cookies else ""
        with self.lock:
            now = time.monotonic()
            self.sessions = {key: expiry for key, expiry in self.sessions.items() if expiry > now}
            signed_in = session in self.sessions
        if action == "network" and self.network is not None:
            if not signed_in:
                return request.reply(401, b"Sign in to Server Config.", HEADERS)
            return self.network_settings(request)
        if action == "device-name" and self.name_file is not None:
            if not signed_in:
                return request.reply(401, b"Sign in to Server Config.", HEADERS)
            return self.device_name(request)

        if request.command == "GET":
            if action == "":
                return self.page(request, signed_in)
            if action == "status.json":
                if not signed_in:
                    return request.reply(401, b"Sign in to Server Config.", HEADERS)
                try:
                    data = host.DEVICE_STATUS.read_bytes()
                except OSError:
                    return request.reply(503, b"Server status is unavailable.", HEADERS)
                return request.reply(200, data, HEADERS, "application/json")
        if request.command == "POST" and action in {"login", "logout"}:
            if request.headers.get("Origin") != "https://" + request.headers.get("Host", ""):
                return request.reply(403, b"Invalid request origin.", HEADERS)
            if action == "logout":
                with self.lock:
                    self.sessions.pop(session, None)
                return self.redirect(request, "", 0)
            length = request.headers.get("Content-Length", "")
            if (request.headers.get("Transfer-Encoding") or request.headers.get_content_type() !=
                    "application/x-www-form-urlencoded" or not re.fullmatch(r"[1-9][0-9]{0,3}", length)
                    or int(length) > 2048):
                return self.page(request, False, 400, "Enter your Server password.")
            try:
                body = request.rfile.read(int(length))
                if len(body) != int(length):
                    raise ValueError("Incomplete form")
                fields = parse_qs(body.decode("ascii"), strict_parsing=True, errors="strict", max_num_fields=1)
                supplied = (fields.get("password") or fields["pin"])[0].encode()
            except (ValueError, KeyError):
                return self.page(request, False, 400, "Enter your Server password.")
            with self.lock:
                now = time.monotonic()
                if now < self.next_attempt:
                    result = 429
                elif not hmac.compare_digest(supplied, self.password):
                    self.next_attempt = now + 3
                    result = 401
                else:
                    if len(self.sessions) >= 24:
                        del self.sessions[next(iter(self.sessions))]
                    key = secrets.token_urlsafe(32)
                    self.sessions[key] = now + LIFETIME
                    result = 303
            if result == 303:
                return self.redirect(request, key, LIFETIME)
            return self.page(request, False, result,
                             "Wait a moment and try again." if result == 429 else "Incorrect Server password.")
        return request.reply(404, b"Page not found.", HEADERS)

    def device_name(self, request):
        if request.command == "GET":
            try:
                name = self.name_file.read_text()
            except FileNotFoundError:
                name = self.display_name
            except (OSError, UnicodeError):
                return json_reply(request, 503, {"error": "Device name is unavailable."})
            return json_reply(request, 200, {"name": name})
        if request.command != "POST":
            return json_reply(request, 405, {"error": "Unsupported method."})
        if request.headers.get("Origin") != "https://" + request.headers.get("Host", ""):
            return json_reply(request, 403, {"error": "Invalid request origin."})
        try:
            values = json_input(request)
        except (ValueError, RecursionError):
            return json_reply(request, 400, {"error": "Invalid request data."})
        name = values.get("name") if isinstance(values, dict) else None
        if (not isinstance(name, str) or len(name) > 80
                or (name and not name.isprintable())):
            return json_reply(request, 400, {"error": "Use up to 80 printable characters."})
        name = name.strip()
        try:
            atomic_write(self.name_file, name)
        except OSError:
            return json_reply(request, 503, {"error": "Could not save the device name."})
        return json_reply(request, 200, {"name": name})

    def network_settings(self, request):
        def result(status, body):
            return json_reply(request, status, body)

        if request.command == "GET":
            return result(200, self.network.snapshot())
        if request.command != "POST":
            return result(405, {"error": "Unsupported method."})
        if request.headers.get("Origin") != "https://" + request.headers.get("Host", ""):
            return result(403, {"error": "Invalid request origin."})
        try:
            supplied = json_input(request)
        except (ValueError, RecursionError):
            return result(400, {"error": "Invalid settings request."})
        if not isinstance(supplied, dict) or not re.fullmatch(r"[0-9]{16}", str(supplied.get("pin", ""))):
            return result(400, {"error": "Enter the 16-digit network admin PIN."})
        with self.lock:
            now = time.monotonic()
            wait = now < self.next_admin_attempt
            approved = hmac.compare_digest(str(supplied.pop("pin")), self.network_pin or "") and not wait
            if not approved and not wait:
                self.next_admin_attempt = now + 3
        if not approved:
            return result(429 if wait else 403, {"error": "Try again in a moment." if wait else
                                                  "Incorrect network admin PIN."})
        try:
            self.network.update(supplied.get("operation"), supplied)
        except (ValueError, TypeError, AttributeError) as error:
            return result(400, {"error": str(error)})
        return result(200, self.network.snapshot())

    @staticmethod
    def redirect(request, session, max_age):
        cookie = (f"{COOKIE}={session}; Path=/config/; Secure; HttpOnly; "
                  f"SameSite=Strict; Max-Age={max_age}")
        return request.reply(303, b"", HEADERS | {"Set-Cookie": cookie, "Location": host.CONFIG_URL_PATH})

    @staticmethod
    def page(request, signed_in, status=200, error=""):
        try:
            html = host.DEVICE_PAGE.read_bytes()
        except OSError:
            return request.reply(503, b"Server Config is unavailable.", HEADERS)
        if not signed_in:
            # The fixed header contains the shared CSS and logo. The protected body stays on the server.
            feedback = f'<p class="status-error" role="status">{error}</p>' if error else ""
            _, footer_start, footer_and_rest = html.partition(b"<footer>")
            footer_content, footer_end, _ = footer_and_rest.partition(b"</footer>")
            html = html.partition(b"<main>")[0] + f"""
  <main>
    <h1>Sign in to Server</h1>
    {feedback}
    <form method="post" action="./login">
      <label>Server password<input name="password" type="password" maxlength="128"
                                  required autofocus autocomplete="current-password"></label>
      <button class="primary">Sign in</button>
    </form>
  </main>
""".encode() + footer_start + footer_content + footer_end + b"\n</body></html>"
        return request.reply(status, html, HEADERS, "text/html", server_page=True)
