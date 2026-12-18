"""PLAYER site CA. Only the button watcher needs access to block devices."""
import fcntl
import getpass
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import logging
import os
from pathlib import Path
import re
import socket
import secrets
import ssl
import subprocess
import sys
import tempfile
import time

PIN_FILE = Path("/etc/fluxo-r1-pin")
SITE = Path("/etc/fluxo-r1-site.json")
LIMIT = 4096
PORT = 18765
ASSETS = Path("/usr/lib/fluxo-r1")
CONTROL = Path("/run/fluxo-r1/config.sock")
CURSOR_SOCKET = Path("/run/fluxo-r1/cursor.sock")
START_URL = Path("/usr/lib/fluxo-r1/start-url")


def site():
    profile = json.loads(SITE.read_text())
    name, host, digest = (profile[k] for k in ("name", "host", "sha256"))
    if (not re.fullmatch("fluxo-[0-9]{4}", name) or host not in (name, name + ".local")
            or not re.fullmatch("[0-9a-f]{64}", digest)):
        raise ValueError("Check the approved site profile.")
    return name + "-ca.crt", host, digest


def verify(data, host, digest, *, workshop=False):
    if not 0 < len(data) <= LIMIT:
        raise ValueError("Choose one public certificate up to 4 KiB.")
    der = data
    if data.lstrip().startswith(b"-----"):
        try:
            if not re.fullmatch(rb"-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\s]+-----END CERTIFICATE-----", data.strip()):
                raise ValueError
            der = ssl.PEM_cert_to_DER_cert(data.decode("ascii").strip())
        except (ValueError, UnicodeError):
            raise ValueError("Invalid public certificate.") from None
    if hashlib.sha256(der).hexdigest() != digest:
        raise ValueError("Certificate does not match the approved SERVER.")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_verify_locations(cadata=der)
    if tls.cert_store_stats()["x509_ca"] != 1:
        raise ValueError("A CA certificate is required.")
    if workshop:
        # Only the local, root-provisioned setup file may supply an offline CA.
        if data != json.loads(SITE.read_text())["workshopCA"].encode("ascii"):
            raise ValueError("Unexpected workshop certificate.")
        return der
    conn = http.client.HTTPSConnection(host, timeout=5, context=tls)
    try:
        conn.request("GET", "/.well-known/fluxo-health")
        response = conn.getresponse()
        if response.status != 200 or response.read(3) != b"ok":
            raise ValueError("SERVER did not confirm playback HTTPS.")
    finally:
        conn.close()
    return der


def kiosk_db():
    home = Path.home()
    legacy = home / ".pki/nssdb"
    modern = home / ".local/share/pki/nssdb"
    return modern if modern.exists() and not legacy.exists() else legacy


def nss(db, *args, content=b"", check=True):
    return subprocess.run(["certutil", "-d", "sql:" + str(db), *args], input=content,
                          capture_output=True, timeout=6, check=check)


def installed(db, digest):
    if not (db / "cert9.db").is_file():
        return False
    label = "Fluxo " + digest
    result = nss(db, "-L", "-n", label, "-r", check=False)
    if result.returncode:
        return False
    if hashlib.sha256(result.stdout).hexdigest() != digest:
        raise ValueError("Conflicting certificate in the kiosk profile.")
    listing = nss(db, "-L").stdout.decode(errors="replace")
    if not re.search(r"^" + re.escape(label) + r"[ \t]+[^,\s]*C[^,\s]*,", listing, re.MULTILINE):
        raise ValueError("The kiosk profile does not trust this CA for HTTPS.")
    return True


def install(data, *, workshop=False):
    _, host, digest = site()
    der = verify(data, host, digest, workshop=workshop)
    db = kiosk_db()
    db.mkdir(mode=0o700, parents=True, exist_ok=True)
    label = "Fluxo " + digest
    with (db / ".fluxo.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not (db / "cert9.db").is_file():
            nss(db, "-N", "--empty-password")
        if installed(db, digest):
            return "Already imported. Playback HTTPS verified."
        nss(db, "-A", "-n", label, "-t", "C,,", content=der)
        try:
            if not installed(db, digest):
                raise ValueError("Certificate read-back failed.")
        except Exception:
            nss(db, "-D", "-n", label)
            raise
    return "Imported. Restart Chromium to use the certificate."


def usb_device(disks):
    drives = [d for d in disks if d.get("type") == "disk" and d.get("tran") == "usb"]
    if len(drives) != 1:
        return None
    disk = drives[0]
    parts = disk.get("children") or []
    if len(parts) != 1 or disk.get("fstype") or any(disk.get("mountpoints") or []):
        return None
    part = parts[0]
    path = part.get("path", "")
    if (part.get("type") == "part" and part.get("fstype") == "vfat" and not part.get("children")
            and not any(part.get("mountpoints") or []) and re.fullmatch(r"/dev/sd[a-z]+[1-9][0-9]*", path)):
        return path
    return None


def usb_window():
    import runpy
    return runpy.run_path("/usr/lib/fluxo-r1/usb_policy.py")["storage"]()


def from_usb():
    filename, _, _ = site()
    disks = subprocess.check_output(["lsblk", "-J", "-o", "PATH,TYPE,TRAN,LABEL,FSTYPE,MOUNTPOINTS",
                                     "--tree"], timeout=4)
    device = usb_device(json.loads(disks)["blockdevices"])
    if not device:
        return
    folder = Path(tempfile.mkdtemp(dir="/run"))
    try:
        subprocess.run(["mount", "-t", "vfat", "-o", "ro,nosuid,nodev,noexec", device, folder],
                       check=True, timeout=6)
        try:
            with os.fdopen(os.open(Path(folder) / filename, os.O_RDONLY | os.O_NOFOLLOW), "rb") as source:
                data = source.read(LIMIT+1)
        finally:
            subprocess.run(["umount", folder], check=True, timeout=6)
    finally:
        folder.rmdir()  # Never recurse into removable media, even after an unmount failure.
    # Never run the TLS client, user database or web service as root.
    subprocess.run(["runuser", "-u", "signage", "--", "/usr/bin/python3", "-BI", __file__, "import"],
                   input=data, timeout=40, check=True, env={"PATH":"/usr/sbin:/usr/bin:/bin", "HOME":"/home/signage"})


class Button:
    def __init__(self):
        self.idle = False
        self.start = None

    def pressed(self, raw, now):
        if 3500 <= raw <= 4095:
            start, self.start, self.idle = self.start, None, True
            return start is not None and .09 <= now - start <= 1.5
        if 0 <= raw <= 100:
            if self.idle:
                self.start, self.idle = now, False
        else:
            self.idle, self.start = False, None
        return False


def watch():
    channels = [p for p in Path("/sys/bus/iio/devices").glob("iio:device*/in_voltage1_raw")
                if "saradc" in (p.parent / "name").read_text().lower()]
    if len(channels) != 1:
        raise ValueError("No unique PLAYER SARADC. Use PLAYER Config.")
    button = Button()
    while True:
        if button.pressed(int(channels[0].read_text()), time.monotonic()):
            try:
                with usb_window():
                    from_usb()
            except (OSError, ValueError, subprocess.SubprocessError):
                logging.warning("CERT import failed. Check USB drive and site configuration.")
        time.sleep(.1)


def ask_pin():
    while True:
        pin = getpass.getpass("PLAYER-PIN für PLAYER Config (6 bis 10 Ziffern)  ")
        if not re.fullmatch("[0-9]{6,10}", pin):
            print("Bitte 6 bis 10 Ziffern eingeben.")
        elif pin == getpass.getpass("PIN wiederholen  "):
            return pin
        else:
            print("Die Eingaben stimmen nicht überein.")


def pin_record(pin, salt=None):
    if not re.fullmatch(b"[0-9]{6,10}", pin):
        raise ValueError("Invalid PLAYER PIN.")
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.pbkdf2_hmac("sha256", pin, salt, 600000).hex()


def web_record(password, salt=None):
    if not re.fullmatch(b"[!-~]{16,96}", password):
        raise ValueError("Invalid web password.")
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.pbkdf2_hmac("sha256", password, salt, 600000).hex()


def enroll_web():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("Open a maintenance terminal first.")
    path = PIN_FILE.with_name("fluxo-r1-web")
    password = getpass.getpass("Neues separates Web-Adminpasswort aus Passbolt  ")
    if password != getpass.getpass("Passwort wiederholen  "):
        raise SystemExit("Die Eingaben stimmen nicht überein.")
    record = web_record(password.encode())
    with path.open("x") as stream:
        stream.write(record)
    dropin = Path("/etc/systemd/system/fluxo-r1.service.d/21-web.conf")
    with dropin.open("x") as stream:
        stream.write("[Service]\nLoadCredential=player-web:/etc/fluxo-r1-web\n")
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "restart", "fluxo-r1"], check=True)


def load_pin():
    # Earlier installations can enroll once via the authenticated SSH terminal.
    if not PIN_FILE.exists() and sys.stdin.isatty():
        print("Erste PLAYER-PIN für dieses Gerät festlegen und in Passbolt sichern.")
        record = pin_record(ask_pin().encode())
        with PIN_FILE.open("x") as stream:
            stream.write(record)
    info = PIN_FILE.lstat()
    if not PIN_FILE.is_file() or PIN_FILE.is_symlink() or info.st_uid or info.st_mode & 0o077:
        raise ValueError("Check PLAYER PIN file permissions.")
    record = PIN_FILE.read_text()
    if not re.fullmatch("[0-9a-f]{32}:[0-9a-f]{64}", record):
        raise ValueError("Invalid PLAYER PIN record.")
    return record


def cursor(command=b"?"):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(2)
        client.connect(str(CURSOR_SOCKET))
        client.sendall(command)
        state = client.recv(1)
        if state not in (b"0", b"1") or (command in (b"0", b"1") and state != command):
            raise OSError("Cursor change not confirmed")
        return state == b"1"


def set_cursor(player, data):
    if data not in (b"0", b"1"):
        raise ValueError("Invalid pointer setting.")
    visible = cursor(data)
    if player:
        player.browser.set_cursor(visible)
        if not visible and os.environ.get("WAYLAND_DISPLAY"):
            cursor(b"!")
    return visible


def config_status():
    data = {"player": socket.gethostname(), "cursor": None}
    url_file = Path("/etc/fluxo-r1-start-url")
    if not url_file.is_file():
        url_file = START_URL
    if url_file.is_file():
        data["url"] = url_file.read_text().strip()
    try:
        data["cursor"] = cursor()
    except OSError:
        pass  # Certificate import is also available when playback is stopped.
    if SITE.exists():
        filename, host, digest = site()
        try:
            state = "Imported" if installed(kiosk_db(), digest) else "Awaiting import"
        except (ValueError, OSError, subprocess.SubprocessError):
            state = "Check the kiosk certificate store"
        data.update(filename=filename, host=host, digest=digest, state=state)
    return data


class ConfigServer(HTTPServer):
    def link(self):
        return f"http://127.0.0.1:{self.server_port}/#{self.token}"

    def __init__(self, port, record, player=None, local=False):
        self.player = player
        self.local = local
        super().__init__(("127.0.0.1", port), Config)
        self.token = secrets.token_urlsafe(32)
        self.record = record
        self.session = None
        self.admin_until = 0
        self.failures = 0
        self.retry_at = 0
        self.deadline = time.monotonic() + (60 if local else 600)
        self.timeout = 1


class Config(BaseHTTPRequestHandler):
    timeout = 8

    def log_message(self, *_):
        pass

    def reply(self, status, message, mime="text/plain"):
        body = message if isinstance(message,bytes) else message.encode()
        self.send_response(status)
        self.send_header("Content-Type", mime if mime.startswith(("image/", "font/")) else mime+"; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
                         "img-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def valid(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.valid():
            return self.reply(403, "Invalid address.")
        if self.path == "/favicon.ico":
            return self.reply(204, "")
        if self.path == "/inter.woff2":
            return self.reply(200, (ASSETS/"inter.woff2").read_bytes(), "font/woff2")
        files = {"/":"config.html", "/player-ui.css":"player-ui.css", "/config.css":"config.css",
                 "/config.js":"config.js", "/keyboard.js":"keyboard.js", "/fluxo-logo.svg":"fluxo-logo.svg"}
        if self.path not in files:
            return self.reply(404, "Not found.")
        asset = ASSETS/files[self.path]
        body = asset.read_text()
        if self.path == "/":
            body = body.replace("__VERSION__", (ASSETS/"version").read_text().strip())
            if self.server.local:
                body = body.replace("<body>", "<body data-local>")
        self.reply(200, body, {".html":"text/html",".css":"text/css",".js":"application/javascript",
                              ".svg":"image/svg+xml"}[asset.suffix])

    def login(self, pin):
        server = self.server
        auth = server.player or server
        if time.monotonic() < auth.retry_at:
            return self.reply(429, "Too many attempts. Wait one minute.")
        if not re.fullmatch(b"[0-9]{6,10}", pin) or not secrets.compare_digest(
                auth.record, pin_record(pin, bytes.fromhex(auth.record[:32]))):
            auth.failures += 1
            if auth.failures >= 5:
                auth.retry_at = time.monotonic() + 60
                auth.failures = 0
                return self.reply(429, "Too many attempts. Wait one minute.")
            return self.reply(403, "Incorrect PLAYER PIN.")
        try:
            data = config_status()
            if server.player:
                data.update(server.player.status())
            auth.failures = 0
        except (OSError, ValueError, KeyError):
            return self.reply(503, "Check the approved SERVER in setup step 5.")
        if server.local:
            server.deadline = time.monotonic()+180
        data.pop("url", None)
        server.token = None
        server.session = secrets.token_urlsafe(32)
        self.reply(200, json.dumps(dict(data, session=server.session)), "application/json")

    def unlock(self, password):
        server = self.server
        auth = server.player or server
        if time.monotonic() < auth.retry_at:
            return self.reply(429, "Wait before trying again.")
        record = getattr(auth, "web_record", "")
        if not re.fullmatch("[0-9a-f]{32}:[0-9a-f]{64}", record):
            return self.reply(403, "Set the web admin password in the maintenance terminal.")
        if not re.fullmatch(b"[!-~]{16,96}", password) or not secrets.compare_digest(
                record, web_record(password, bytes.fromhex(record[:32]))):
            auth.retry_at = time.monotonic() + 3
            logging.warning("PLAYER maintenance access denied")
            return self.reply(403, "Incorrect admin password.")
        data = config_status()
        if server.player:
            data.update(server.player.status())
        server.session = secrets.token_urlsafe(32)
        server.admin_until = server.deadline = time.monotonic() + 600
        logging.info("PLAYER maintenance access granted")
        self.reply(200, json.dumps(dict(data, session=server.session)), "application/json")

    def do_POST(self):
        login = self.path in ("/login", "/cancel")
        expected = self.server.token if login else self.server.session
        if (not self.valid() or not expected or self.path not in ("/resume", "/lock", "/usb", "/unlock", "/enroll", "/login", "/certificate", "/cursor","/scroll", "/status", "/play", "/demo", "/screenshot", "/reload", "/save", "/logout", "/cancel", "/output", "/keep", "/restore")
                or time.monotonic() >= self.server.deadline
                or self.headers.get("Origin") != f"http://127.0.0.1:{self.server.server_port}"
                or not secrets.compare_digest(self.headers.get("Authorization", "").encode(),
                                              ("Bearer " + expected).encode())):
            return self.reply(403, "Open PLAYER Config from the setup assistant.")
        length = self.headers.get("Content-Length", "")
        if (not re.fullmatch("[1-9][0-9]{0,3}", length) or int(length) > LIMIT
                or self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/octet-stream"):
            return self.reply(400, "Choose one public certificate up to 4 KiB.")
        data = self.rfile.read(int(length))
        if len(data) != int(length):
            return self.reply(400, "Incomplete upload.")
        return self.apply_action(data)

    def apply_action(self, data):
        if self.path == "/login":
            return self.login(data)
        if time.monotonic() >= self.server.deadline:
            return self.reply(403, "Session expired.")
        if self.path == "/unlock":
            try:
                return self.unlock(data)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                return self.reply(503, "Unable to load the current settings.")
        admin = time.monotonic() < self.server.admin_until
        if self.path in ("/resume", "/lock"):
            server = self.server
            try:
                state = config_status()
                if server.player:
                    state.update(server.player.status())
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                return self.reply(503, "Unable to load the current settings.")
            if self.path == "/lock":
                server.admin_until = 0
                if server.local:
                    server.deadline = time.monotonic() + 180
                server.session = state["session"] = secrets.token_urlsafe(32)
                admin = False
            if not admin:
                state.pop("url", None)
            state["admin"] = admin
            state["remaining"] = max(0, server.deadline - time.monotonic())
            return self.reply(200, json.dumps(state), "application/json")
        if self.path == "/logout":
            self.server.session = None
            self.server.admin_until = self.server.deadline = 0
            if not self.server.player:
                return self.reply(200, "{}", "application/json")
        basic_output = False
        if not admin and self.path == "/output":
            try:
                fields = json.loads(data)
                # display.apply checks standard modes against the live connector.
                basic_output = (isinstance(fields, dict) and set(fields) == {"mode", "rotation"}
                                and isinstance(fields["mode"], str)
                                and re.fullmatch(r"current|auto|[1-9][0-9]{0,4}x[1-9][0-9]{0,4}@[0-9]{1,4}(?:\.[0-9]{1,3})?", fields["mode"])
                                and fields["rotation"] in ("normal", "left", "right", "inverted"))
            except (ValueError, RecursionError):
                pass
        if self.path in ("/keep", "/restore"):
            basic_output = getattr(self.server, "basic_trial", None) == self.server.session and bool(self.server.session)
        if not admin and not basic_output and self.path not in ("/screenshot","/logout","/cancel","/play","/reload","/status","/cursor","/scroll","/demo","/certificate"):
            return self.reply(403, "Sign in for maintenance first.")
        if self.path == "/usb":
            import usb_controls
            try:
                decision = json.loads(data)
                if decision is not None and not isinstance(decision, dict):
                    raise ValueError()
            except (ValueError, RecursionError):
                return self.reply(400, "Invalid USB request.")
            result = usb_controls.request(decision, address=usb_controls.CONFIG_SOCKET)
            if result is None:
                return self.reply(409, "Check USB protection and refresh the device list.")
            return self.reply(200, json.dumps(result), "application/json")
        if self.path not in ("/certificate","/cursor"):
            if not self.server.player:
                return self.reply(503, "Start the PLAYER first.")
            try:
                result = self.server.player.action(self.server, self.path, data)
                if self.path in ("/output", "/keep", "/restore"):
                    self.server.basic_trial = self.server.session if self.path == "/output" and basic_output else None
                if not admin and isinstance(result, dict):
                    result.pop("url", None)
                if self.path == "/screenshot":
                    if not result:
                        raise ValueError("No image available.")
                    return self.reply(200,result,"image/jpeg")
                return self.reply(200,json.dumps(result),"application/json")
            except ValueError as exc:
                return self.reply(400,str(exc) or "Invalid setting.")
            except (OSError, KeyError, subprocess.SubprocessError):
                return self.reply(503,"Could not apply the change. Check the PLAYER.")
        if self.path == "/cursor":
            if data not in (b"0", b"1"):
                return self.reply(400, "Invalid pointer setting.")
            try:
                visible = set_cursor(self.server.player, data)
            except (OSError, ValueError):
                return self.reply(503, "Reconnect when the PLAYER is running.")
            return self.reply(200, json.dumps(visible), "application/json")
        if not SITE.exists():
            return self.reply(409, "Confirm the SERVER in setup step 5 first.")
        try:
            result = install(data)
        except ValueError as exc:
            return self.reply(400, str(exc))
        except (OSError, http.client.HTTPException, subprocess.SubprocessError):
            return self.reply(503, "Check the SERVER, device clock and kiosk certificate store.")
        self.reply(200, result)


def web():
    if CONTROL.exists():
        with socket.socket(socket.AF_UNIX) as bridge:
            bridge.connect(str(CONTROL))
            with bridge.makefile("rb") as stream:
                link = stream.readline(160).decode().strip()
                if not re.fullmatch(r"http://127[.]0[.]0[.]1:18765/#[a-zA-Z0-9_-]{43}",link):
                    raise SystemExit("Close the previous PLAYER Config session first.")
                print("PLAYER Config · 10 min · "+link, flush=True)
                stream.read(1)
        return
    if (ASSETS/"controller.py").exists():
        raise SystemExit("PLAYER Config is starting. Check playback and retry.")
    record = sys.stdin.read(98)
    if not re.fullmatch("[0-9a-f]{32}:[0-9a-f]{64}", record):
        raise ValueError("Invalid PLAYER PIN record.")
    with ConfigServer(PORT, record) as server:
        print(f"PLAYER Config · 10 min · http://127.0.0.1:{PORT}/#{server.token}", flush=True)
        while time.monotonic() < server.deadline:
            server.handle_request()


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["watch"] and os.geteuid() == 0:
        watch()
    elif sys.argv[1:] == ["import"] and os.geteuid() != 0:
        print(install(sys.stdin.buffer.read(LIMIT+1)), flush=True)
    elif sys.argv[1:] == ["check"]:
        load_pin() if PIN_FILE.exists() else print("PLAYER-PIN beim ersten Aufruf von Menü 6 festlegen.")
    elif sys.argv[1:] == ["enroll-web"] and os.geteuid() == 0:
        enroll_web()
    elif sys.argv[1:] == ["enroll"] and os.geteuid() == 0:
        load_pin()
    elif sys.argv[1:] == ["web"] and os.geteuid() != 0:
        web()
    else:
        sys.exit("Use the setup assistant.")
