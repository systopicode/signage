"""Password-protected SERVER Config on the maintenance HTTPS origin."""
import hmac
import json
import logging
import re
import secrets
import socket
import threading
import time
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs

from . import approval, host, lan_access
from .media import atomic_write

COOKIE = "__Secure-fluxo-server-config"
LIFETIME = 600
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
    def __init__(self, password, network=None, *, pin=None, display_name=None, name_file=None):
        if pin is not None and (not re.fullmatch("[0-9]{10}", pin) or pin == password):
            raise ValueError("Invalid device PIN")
        self.pin = pin.encode() if pin else None
        self.admin = set()
        self.password = password.encode()
        self.lock = threading.Lock()
        self.sessions = {}
        self.next_attempt = 0
        self.network = network
        self.display_name = display_name
        self.name_file = name_file

    def authenticate(self, supplied, *, login=False):
        # Sign-in and confirmation share the same attempt limit. Never rate
        # limit a signed-in administrator's request to *remove* access.
        with self.lock:
            now = time.monotonic()
            if now < self.next_attempt:
                return 429
            if not hmac.compare_digest(supplied, self.pin if login and self.pin else self.password):
                self.next_attempt = now + 3
                return 401
            return 200

    def serve(self, request, url):
        action = url.path.removeprefix(host.CONFIG_URL_PATH)
        if url.query or url.fragment:
            return request.reply(404, b"Page not found.")
        if request.command == "POST" and request.headers.get("Origin") != "https://" + request.headers.get("Host", ""):
            return request.reply(403, b"Invalid request origin.", HEADERS)
        try:
            cookies = SimpleCookie(request.headers.get("Cookie", ""))
        except CookieError:
            return request.reply(400, b"Invalid session data.")
        session = cookies[COOKIE].value if COOKIE in cookies else ""
        with self.lock:
            now = time.monotonic()
            self.sessions = {key: expiry for key, expiry in self.sessions.items() if expiry > now}
            signed_in = session in self.sessions
            self.admin.intersection_update(self.sessions)
            elevated = signed_in and session in self.admin
        request.admin_config = elevated
        if self.pin and request.command == "POST" and action not in ("login", "logout"):
            if not signed_in:
                return json_reply(request, 401, {"error": "Sign in first."})
            if action in ("unlock", "lock"):
                if action == "unlock":
                    try:
                        data = json_input(request)
                        result = self.confirm_access(data) if isinstance(data, dict) else 403
                    except (ValueError, RecursionError):
                        result = 403
                    if result != 200:
                        return json_reply(request, result, {"error": "Wait and try again." if result == 429 else "Incorrect admin password."})
                with self.lock:
                    if self.sessions.pop(session, 0) <= time.monotonic():
                        return json_reply(request, 401, {"error": "Session expired."})
                    self.admin.discard(session)
                    key = secrets.token_urlsafe(32)
                    self.sessions[key] = time.monotonic() + LIFETIME
                    if action == "unlock":
                        self.admin.add(key)
                logging.info("SERVER Config admin %s", action)
                return self.redirect(request, key, LIFETIME)
            if not elevated:
                return json_reply(request, 403, {"error": "Unlock admin settings first."})
        if action == "enroll" and request.command == "POST":
            if not signed_in:
                return json_reply(request, 401, {"error": "Sign in first."})
            from . import enrollment
            try:
                value = json_input(request)
                if value.get("start") is True:
                    device = value["device"]
                    if device in enrollment.pending():
                        return json_reply(request, 200, {"ok": True, "pending": True})
                    if enrollment.call(dict(screen="start",device=device,id=enrollment.ready()[device])).get("ok"):
                        return json_reply(request, 200, {"ok": True})
                    raise ValueError()
                if enrollment.confirm(value["device"], value["code"]).get("ok"):
                    return json_reply(request, 200, {"ok": True})
            except (OSError, KeyError, TypeError, ValueError, RecursionError):
                pass
            return json_reply(request, 400, {"error": "Check the device ID, code and connection."})
        if action == "cms":
            if not signed_in:
                return json_reply(request, 401, {"error": "Sign in to SERVER Config."})
            return self.cms_connection(request)
        if action == "cms-maintenance":
            if not signed_in:
                return json_reply(request, 401, {"error": "Sign in to SERVER Config."})
            return self.cms_maintenance(request)
        if action == "network" and self.network is not None:
            if not signed_in:
                return request.reply(401, b"Sign in to SERVER Config.", HEADERS)
            return self.network_settings(request)
        if action == "usb":
            if not signed_in:
                return json_reply(request, 401, {"error": "Sign in to SERVER Config."})
            return self.usb(request)
        if action == "device-name" and self.name_file is not None:
            if not signed_in:
                return request.reply(401, b"Sign in to SERVER Config.", HEADERS)
            return self.device_name(request)

        if request.command == "GET":
            if action == "":
                return self.page(request, signed_in)
            if action == "status.json":
                if not signed_in:
                    return request.reply(401, b"Sign in to SERVER Config.", HEADERS)
                try:
                    data = host.DEVICE_STATUS.read_bytes()
                except OSError:
                    return request.reply(503, b"SERVER status is unavailable.", HEADERS)
                return request.reply(200, data, HEADERS, "application/json")
        if request.command == "POST" and action in {"login", "logout"}:
            if action == "logout":
                if not signed_in:
                    return request.reply(401, b"Sign in to SERVER Config.", HEADERS)
                with self.lock:
                    self.sessions.pop(session, None)
                return self.redirect(request, "", 0)
            length = request.headers.get("Content-Length", "")
            if (request.headers.get("Transfer-Encoding") or request.headers.get_content_type() !=
                    "application/x-www-form-urlencoded" or not re.fullmatch(r"[1-9][0-9]{0,3}", length)
                    or int(length) > 2048):
                return self.page(request, False, 400, "Enter your SERVER password.")
            try:
                body = request.rfile.read(int(length))
                if len(body) != int(length):
                    raise ValueError("Incomplete form")
                fields = parse_qs(body.decode("ascii"), strict_parsing=True, errors="strict", max_num_fields=1)
                supplied = (fields.get("password") or fields["pin"])[0].encode()
            except (ValueError, KeyError):
                return self.page(request, False, 400, "Enter your SERVER password.")
            result = self.authenticate(supplied, login=True)
            if result == 200:
                with self.lock:
                    self.sessions.pop(session, None)
                    if len(self.sessions) >= 24:
                        del self.sessions[next(iter(self.sessions))]
                    key = secrets.token_urlsafe(32)
                    self.sessions[key] = time.monotonic() + LIFETIME
                return self.redirect(request, key, LIFETIME)
            return self.page(request, False, result,
                             "Wait a moment and try again." if result == 429 else "Incorrect SERVER password.")
        return request.reply(404, b"Page not found.", HEADERS)

    def confirm_access(self, payload, request=None):
        password = payload.pop("password", None)
        if getattr(request, "admin_config", False) is True:
            return 200
        if not isinstance(password, str) or not 1 <= len(password) <= 128:
            return 403
        result = self.authenticate(password.encode())
        return 403 if result == 401 else result

    def usb(self, request):
        from . import usb_controls
        if request.command == "POST":
            try:
                payload = json_input(request)
                if (not isinstance(payload, dict) or set(payload) != {"operation", "instance", "password"}
                        or payload["operation"] not in (usb_controls.ALLOW, usb_controls.BLOCK)
                        or not re.fullmatch("[0-9a-f]{64}", payload["instance"])):
                    raise ValueError
            except (TypeError, ValueError, RecursionError):
                return json_reply(request, 400, {"error": "Invalid USB selection."})
            status = self.confirm_access(payload, request)
            if status != 200:
                return json_reply(request, status, {"error": "Wait and try again." if status == 429 else "Check your SERVER password."})
            if usb_controls.request(payload, address=usb_controls.CONFIG_SOCKET) is not True:
                return json_reply(request, 409, {"error": "Change not confirmed. Refresh the device list."})
        elif request.command != "GET":
            return json_reply(request, 405, {"error": "Unsupported method."})
        rows = usb_controls.request(address=usb_controls.CONFIG_SOCKET)
        if not isinstance(rows, list):
            return json_reply(request, 503, {"error": "USB control is unavailable. Check USBGuard and the USB input service on this SERVER."})
        return json_reply(request, 200, {"devices": rows})

    def cms_connection(self, request):
        if request.command == "GET":
            values = {"operation": "status"}
        elif request.command == "POST":
            try:
                payload = json_input(request)
            except (ValueError, RecursionError):
                return json_reply(request, 400, {"error": "Invalid request data."})
            if isinstance(payload, dict) and payload.get("operation") == "disconnect":
                password = payload.get("password")
                token = payload.get("connection")
                if not isinstance(password, str) or not isinstance(token, str) or not re.fullmatch("[a-f0-9]{64}", token):
                    return json_reply(request, 400, {"error": "Check the connection and password."})
                status = 200 if getattr(request, "admin_config", False) is True else self.authenticate(password.encode())
                if status != 200:
                    return json_reply(request, 429 if status == 429 else 403,
                                      {"error": "Wait and try again." if status == 429 else "Incorrect SERVER password."})
                return self.cms_helper(request, {"operation": "disconnect", "connection": token})
            link = payload.get("link") if isinstance(payload, dict) else None
            if not isinstance(link, str) or not 1 <= len(link) <= 2048:
                return json_reply(request, 400, {"error": "Paste the complete pairing link from the CMS."})
            status = self.confirm_access(payload, request)
            if status != 200:
                return json_reply(request, status, {"error": "Wait and try again." if status == 429 else "Confirm with your SERVER password."})
            values = {"operation": "connect", "link": link}
        else:
            return json_reply(request, 405, {"error": "Unsupported method."})
        return ServerConfig.cms_helper(request, values)

    def cms_maintenance(self, request):
        if request.command == "GET":
            return ServerConfig.cms_helper(request, {"operation": "maintenance-status"})
        if request.command != "POST":
            return json_reply(request, 405, {"error": "Unsupported method."})
        try:
            payload = json_input(request)
            if not isinstance(payload, dict) or payload.get("operation") not in {"maintenance-on", "maintenance-off", "control-on", "control-off"}:
                raise ValueError("Invalid maintenance request.")
        except (ValueError, RecursionError, TypeError):
            return json_reply(request, 400, {"error": "Invalid maintenance request."})
        if payload["operation"] != "maintenance-off":
            status = self.confirm_access(payload, request)
            if status != 200:
                return json_reply(request, status, {"error": "Wait and try again." if status == 429 else "Confirm with your SERVER password."})
        else:
            payload = {"operation": "maintenance-off"}
        return ServerConfig.cms_helper(request, payload)

    @staticmethod
    def cms_helper(request, values):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as helper:
                disconnect = values["operation"] == "disconnect"
                helper.settimeout(46 if disconnect else 26)
                helper.connect(str(host.DISCONNECT_SOCKET if disconnect else host.CMS_PAIR_SOCKET))
                helper.sendall(json.dumps(values, ensure_ascii=False).encode() + b"\n")
                with helper.makefile("rb") as stream:
                    result = json.loads(stream.readline(2049))
        except (OSError, ValueError):
            return json_reply(request, 503, {"error": "CMS pairing is unavailable. Try again shortly."})
        if values["operation"] in ("status", "connect") and result.get("connected"):
            result["projectFingerprint"] = approval.project_fingerprint()
        return json_reply(request, 400 if "error" in result else 200, result)

    def saved_name(self):
        try:
            return self.name_file.read_text()
        except FileNotFoundError:
            return self.display_name

    def save_name(self, name):
        if not isinstance(name, str) or len(name) > 80 or (name and not name.isprintable()):
            raise ValueError("Use up to 80 printable characters.")
        name = name.strip()
        atomic_write(self.name_file, name)
        return name

    def device_name(self, request):
        if request.command == "GET":
            try:
                name = self.saved_name()
            except (OSError, UnicodeError):
                return json_reply(request, 503, {"error": "Device name is unavailable."})
            return json_reply(request, 200, {"name": name})
        if request.command != "POST":
            return json_reply(request, 405, {"error": "Unsupported method."})
        try:
            values = json_input(request)
        except (ValueError, RecursionError):
            return json_reply(request, 400, {"error": "Invalid request data."})
        name = values.get("name") if isinstance(values, dict) else None
        try:
            name = self.save_name(name)
        except ValueError as error:
            return json_reply(request, 400, {"error": str(error)})
        except OSError:
            return json_reply(request, 503, {"error": "Could not save the device name."})
        return json_reply(request, 200, {"name": name})

    def network_settings(self, request):
        if request.command == "GET":
            return json_reply(request, 200, self.network.snapshot())
        if request.command != "POST":
            return json_reply(request, 405, {"error": "Unsupported method."})
        try:
            supplied = json_input(request)
        except (ValueError, RecursionError):
            return json_reply(request, 400, {"error": "Invalid settings request."})
        if not isinstance(supplied, dict) or type(supplied.get("enabled")) is not bool:
            return json_reply(request, 400, {"error": "Invalid settings request."})
        if supplied.get("operation") == "device":
            return self.device_access(request, supplied)
        try:
            self.network.update(supplied.get("operation"), supplied)
        except OSError:
            return json_reply(request, 503, {"error": "Could not confirm the change. Check the device list again."})
        except (ValueError, TypeError, AttributeError) as error:
            return json_reply(request, 400, {"error": str(error)})
        return json_reply(request, 200, self.network.snapshot())

    def device_access(self, request, supplied):
        key, enabled = supplied.get("name"), supplied["enabled"]
        if not isinstance(key, str) or not lan_access.KEY.fullmatch(key):
            return json_reply(request, 400, {"error": "Invalid device selection."})
        action = "allow" if enabled else "revoke"

        def finish(status, data):
            logging.info("fluxo-internet peer=%s device=%s action=%s status=%d",
                         request.peer_address(), key[:12], action, status)
            return json_reply(request, status, data)

        if enabled and getattr(request, "admin_config", False) is not True:
            password = supplied.pop("password", None)
            if not isinstance(password, str) or not password.isprintable() or not 1 <= len(password) <= 128:
                return finish(403, {"error": "Confirm with your SERVER password."})
            result = self.authenticate(password.encode())
            if result == 429:
                return finish(429, {"error": "Wait a moment and try again."})
            if result != 200:
                return finish(403, {"error": "Incorrect SERVER password."})
        try:
            self.network.update("device", {"name": key, "enabled": enabled})
        except ValueError as error:
            return finish(400, {"error": str(error)})
        except OSError:
            return finish(503, {"error": "Change not confirmed. Check the device list again."})
        return finish(200, self.network.snapshot())

    @staticmethod
    def redirect(request, session, max_age):
        cookie = (f"{COOKIE}={session}; Path=/config/; Secure; HttpOnly; "
                  f"SameSite=Strict; Max-Age={max_age}")
        return request.reply(303, b"", HEADERS | {"Set-Cookie": cookie, "Location": host.CONFIG_URL_PATH})

    def page(self, request, signed_in, status=200, error=""):
        try:
            html = host.DEVICE_PAGE.read_bytes()
        except OSError:
            return request.reply(503, b"SERVER Config is unavailable.", HEADERS)
        if signed_in and self.pin:
            mode = b"admin" if request.admin_config else b"basic"
            html = html.replace(b"<main>", b'<main data-access="' + mode + b'">', 1)
        if not signed_in:
            # The fixed header contains the shared CSS and logo. The protected body stays on the server.
            if self.pin:
                error = error.replace("SERVER password", "device PIN")
            feedback = f'<p class="status-error" role="status">{error}</p>' if error else ""
            _, footer_start, footer_and_rest = html.partition(b"<footer>")
            footer_content, footer_end, _ = footer_and_rest.partition(b"</footer>")
            html = html.partition(b"<main>")[0] + f"""
  <main>
    <div class="config-heading"><h1>SERVER Config</h1></div>
    <section><h2>Sign in</h2>
    {feedback}
    <form method="post" action="./login">
      <label>{'Device PIN' if self.pin else 'SERVER password'}<input name="password" type="password" maxlength="{10 if self.pin else 128}" {'inputmode="numeric" pattern="[0-9]{10}"' if self.pin else ''}
                                  required autofocus autocomplete="current-password"></label>
      <button class="primary">Sign in</button>
    </form></section>
  </main>
""".encode() + footer_start + footer_content + footer_end + b"\n</body></html>"
        return request.reply(status, html, HEADERS, "text/html", server_page=True)
