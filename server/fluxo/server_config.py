"""PIN-protected Server Config on the maintenance HTTPS origin."""
import hmac
import secrets
import threading
import time
from http.cookies import CookieError, SimpleCookie

from . import host

COOKIE = "__Secure-fluxo-server-config"
LIFETIME = 900
HEADERS = {
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Frame-Options": "DENY",
}


class ServerConfig:
    def __init__(self, pin):
        self.pin = pin
        self.lock = threading.Lock()
        self.sessions = {}
        self.next_attempt = 0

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

        if request.command == "GET":
            if action == "":
                return self.page(request, signed_in)
            if action == "status.json":
                if not signed_in:
                    return request.reply(401, b"Enter the Server PIN.", HEADERS)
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
            if (request.headers.get("Transfer-Encoding") or request.headers.get_content_type() !=
                    "application/x-www-form-urlencoded" or request.headers.get("Content-Length") != "16"):
                return self.page(request, False, 400, "Enter your 12-digit Server PIN.")
            supplied = request.rfile.read(16)
            with self.lock:
                now = time.monotonic()
                if now < self.next_attempt:
                    result = 429
                elif not hmac.compare_digest(supplied, b"pin=" + self.pin.encode("ascii")):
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
                             "Wait a moment and try again." if result == 429 else "Incorrect Server PIN.")
        return request.reply(404, b"Page not found.", HEADERS)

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
            feedback = f'<p class="fault" role="status">{error}</p>' if error else ""
            html = html.partition(b"<main>")[0] + f"""
  <main>
    <h1>Sign in to Server</h1>
    {feedback}
    <form method="post" action="./login">
      <label>Server PIN<input name="pin" type="password" inputmode="numeric" pattern="[0-9]{{12}}"
                             maxlength="12" required autofocus autocomplete="current-password"></label>
      <button class="primary">Sign in</button>
    </form>
  </main>
  <footer>fluxo SERVER</footer>
</body></html>""".encode()
        return request.reply(status, html, HEADERS, "text/html", server_page=True)
