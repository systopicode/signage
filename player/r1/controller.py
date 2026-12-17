"""Temporary loopback sessions, opened by the SSH helper or seven taps."""
import hashlib
import http.client
import ssl
import shlex
import secrets
import threading
import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from browser import Browser, HERE
import certificate as config
import device_metrics
import site_link
import display


def check_playback(address, result):
    # No cookies, credentials, redirects or response body. Never relax TLS.
    try:
        url = urlsplit(address)
        if url.scheme != "https" or not url.hostname:
            return
        tls = ssl.create_default_context()
        if config.SITE.is_file():
            _, host, digest = config.site()
            if url.hostname == host:
                der = config.nss(config.kiosk_db(), "-L", "-n", "Fluxo "+digest, "-r").stdout
                if hashlib.sha256(der).hexdigest() != digest:
                    return
                tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                tls.load_verify_locations(cadata=der)
        conn = http.client.HTTPSConnection(url.hostname, url.port, timeout=5, context=tls)
        try:
            conn.request("HEAD", (url.path or "/") + ("?"+url.query if url.query else ""))
            status = conn.getresponse().status
            if 200 <= status < 400 or status == 405:
                result.set()
        finally:
            conn.close()
    except (OSError, ValueError, http.client.HTTPException, subprocess.SubprocessError):
        pass


def metrics():
    temp = device_metrics.temperature_c()
    disk = device_metrics.storage("/")
    return dict(**device_metrics.overview(), temperature=f"{temp} °C" if temp is not None else None,
                storage=("%.1f / %.1f GB" % (disk["used"]/1e9, disk["total"]/1e9)) if disk else None)


def integrity():
    try:
        subprocess.run(["sha256sum", "--quiet", "--strict", "-c", "/etc/fluxo-r1.sha256"],
                       check=True, timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Package verified at startup"
    except (OSError, subprocess.SubprocessError):
        return "Package check failed"


class Player:
    def __init__(self, browser, seed):
        self.browser = browser
        self.probe = None
        self.reachable = threading.Event()
        self.integrity = integrity()
        self.path = Path.home()/".config/fluxo-r1/settings.json"
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.settings = json.loads(self.path.read_text()) if self.path.is_file() else {}
        self.record = self.settings.get("record", seed)
        self.label = ""
        self.demo = False
        self.local = None
        self.last = None
        self.trial = display.Trial()
        self.trial_owner = None
        self.failures = self.retry_at = 0
        self.setup = Path("/etc/fluxo-r1-start-url")
        self.default = self.setup if self.setup.exists() else config.START_URL
        self.generation = self.default.stat().st_mtime_ns if self.setup.exists() else 0
        if self.settings.get("generation") != self.generation:
            self.settings.pop("url", None)
        stored = self.settings.get("display")
        if stored:
            try:
                display.Trial().change(*stored)
            except (OSError, ValueError, subprocess.SubprocessError):
                print("Stored display mode unavailable.", flush=True)
        self.pairing = None
        self.screen = None
        self.invite = threading.Event()
        self.polling = False
        self.poll_at = 0
        self.invite_id = secrets.token_hex(16)
        self.link = None
        self.retry_link = None
        self.connect_site()
        self.play()

    def connect_site(self):
        self.retry_link = None
        try:
            self.link = site_link.connect()
        except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
            self.retry_link = time.monotonic()+15
            print("CMS connection unavailable. Check site binding.",flush=True)

    @property
    def url(self):
        if self.link:
            return self.link.url
        if (site_link.ROOT/"enabled").exists() or (site_link.profile()/"enabled").exists():
            return ""
        return self.settings.get("url") or self.default.read_text().strip()

    def write(self, **changes):
        settings = self.settings | changes
        with tempfile.NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False) as f:
            json.dump(settings, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, self.path)
        self.settings = settings

    def play(self, demo=False):
        self.retry_page = None
        self.reachable = threading.Event()
        address = self.url or (HERE/"welcome.html").as_uri()
        self.browser.show((HERE/"demo.html").as_uri() if demo else address,
                          demo or self.settings.get("scroll", True))
        self.demo = demo

    def poll_invite(self):
        try:
            if site_link.requested(self.invite_id):
                self.invite.set()
        except (OSError,ValueError,KeyError,AttributeError,subprocess.SubprocessError):
            pass
        finally:
            self.polling = False

    def show_code(self):
        if self.link or self.pairing or self.trial.previous:
            raise ValueError("Finish the current operation first.")
        try:
            pending, code = site_link.begin()
        except socket.gaierror:
            raise ValueError("SERVER name unavailable. Check the PLAYER LAN and site profile.") from None
        except subprocess.SubprocessError:
            raise ValueError("Check the SERVER certificate and local key store.") from None
        except OSError:
            raise ValueError("Cannot reach the SERVER. Check network, HTTPS and device time.") from None
        self.pairing = pending
        self.last = self.retry_page = None
        if self.local:
            self.local.deadline = 0
            self.local.session = self.local.token = None
            self.local = None
        try:
            template = (HERE/"pairing.html").read_text()
            with tempfile.NamedTemporaryFile(mode="w",dir=os.environ["RUNTIME_DIRECTORY"],
                                             prefix="pairing-",suffix=".html",delete=False) as f:
                self.screen = Path(f.name)
                f.write(template.replace("DEVICE",pending.device).replace("PAIRCODE",code[:4]+" "+code[4:]))
            self.browser.show(self.screen.as_uri())
        except Exception:
            site_link.close_pending(pending)
            self.pairing = None
            self.finish_screen()
            raise

    def finish_screen(self):
        if self.screen:
            self.screen.unlink(missing_ok=True)
            self.screen = None
        self.play()

    def connection(self, now):
        pending = getattr(self, "pairing", None)
        if pending and pending.approved:
            path = site_link.profile()/"enabled"
            path.with_suffix(".tmp").write_text(json.dumps(dict(key=pending.key)))
            path.with_suffix(".tmp").replace(path)
            pending.stop.set()
            pending.pairing = False
            self.link, self.pairing = pending, None
            self.finish_screen()
        elif pending and now >= pending.expires:
            site_link.close_pending(pending)
            self.pairing = None
            self.finish_screen()
        elif pending:
            if self.screen and now >= pending.expires-90:
                self.finish_screen()
            return
        if not self.link and not self.retry_link and config.SITE.is_file():
            if self.invite.is_set() and not self.trial.previous:
                self.invite.clear()
                if (site_link.profile()/"enabled").exists():
                    self.connect_site()
                    if self.link and not self.local:
                        self.play()
                    return
                try:
                    self.show_code()
                    return
                except (ValueError,OSError):
                    print("Pairing display unavailable.",flush=True)
            if now >= self.poll_at and not self.polling:
                self.poll_at = now+15
                self.polling = True
                threading.Thread(target=self.poll_invite,daemon=True).start()
        if self.retry_link is not None and now >= self.retry_link:
            self.connect_site()
            if self.link and not self.local and not self.demo:
                self.play()
        if self.local or self.demo or not self.url:
            return
        if self.retry_page is not None:
            if self.browser.retry or self.reachable.is_set():
                self.browser.retry = False
                self.play()
            elif now >= self.retry_page:
                self.retry_page = now + 15
                if not self.probe or not self.probe.is_alive():
                    self.probe = threading.Thread(target=check_playback, args=(self.url, self.reachable), daemon=True)
                    self.probe.start()
        elif self.browser.unreachable:
            self.reachable = threading.Event()
            self.browser.show((HERE/"offline.html").as_uri())
            self.retry_page = now + 15

    def status(self):
        try:
            screen = display.read()
        except (OSError, ValueError, subprocess.SubprocessError):
            screen = None
        if self.pairing:
            playback = "Waiting for code entry" if self.screen else "Code expired · checking connection"
        elif self.demo:
            playback = "Test pattern"
        elif self.local:
            playback = "Device settings open"
        elif not self.url:
            playback = "Waiting for setup"
        elif self.retry_page is not None:
            playback = "Page unavailable"
        else:
            frame = self.browser.call("Page.getFrameTree")["frameTree"]["frame"]
            playback = "Page unavailable" if frame.get("unreachableUrl") else "Playback running"
        return dict(**metrics(), pairing=bool(self.pairing), display=screen, playback=playback, good=playback not in ("Page unavailable", "Waiting for setup"),
                    integrity=self.integrity, managed=bool(self.link), url=("https://"+self.link.host+"/player/" if self.link else self.url), scroll=self.settings.get("scroll", True),
                    label=self.settings.get("label", self.label))

    def action(self, server, path, body):
        if path == "/enroll":
            self.show_code()
            return {"ok":True}
        if self.pairing and path not in ("/status","/logout","/cancel"):
            raise ValueError("Screenshots and changes are disabled during pairing.")
        if path == "/status":
            return self.status()
        if path == "/scroll":
            if body not in (b"0", b"1"):
                raise ValueError("Invalid scroll setting.")
            self.write(scroll=body == b"1")
            return self.settings["scroll"]
        if path == "/save":
            fields = json.loads(body)
            if not isinstance(fields,dict):
                raise ValueError()
            url, label, pin, scroll = (fields.get(k) for k in ("url","label","pin","scroll"))
            if not all(isinstance(s,str) for s in (url,label,pin)) or type(scroll) is not bool:
                raise ValueError()
            parsed = urlsplit(url)
            if not (url.startswith("https://") and len(url)<=2048 and url.isascii() and url.isprintable()
                    and " " not in url and "\\" not in url and parsed.hostname and parsed.username is None
                    and parsed.port != 0 and "%" not in parsed.netloc and not parsed.netloc.endswith(":")):
                raise ValueError("Enter an HTTPS URL without credentials.")
            if len(label)>80 or (label and not label.isprintable()):
                raise ValueError("Enter a device name of up to 80 characters.")
            record = config.pin_record(pin.encode()) if pin else self.record
            self.write(**({} if self.link else {"url":url}), generation=self.generation, label=label.strip(), scroll=scroll,
                       **({"record":record} if pin else {}))
            self.record = record
            return dict(label=label.strip())
        if path == "/output":
            fields = json.loads(body)
            if not isinstance(fields,dict) or not all(isinstance(fields.get(k),str) for k in ("mode","rotation")):
                raise ValueError()
            result = self.trial.change(fields["mode"], fields["rotation"])
            self.trial_owner = server
            return result
        if path in ("/keep","/restore"):
            if not self.trial.previous or self.trial_owner != server or time.monotonic() >= self.trial.until:
                raise ValueError("Display confirmation expired.")
            if path == "/keep":
                info = display.read()
                if (info["mode"], info["rotation"]) != self.trial.expected or time.monotonic() >= self.trial.until:
                    self.trial.restore()
                    raise ValueError("Display mode changed or confirmation expired.")
                self.write(display=[info["mode"],info["rotation"]])
                self.trial.previous = None
                return info
            self.trial.restore()
            return display.read()
        if path == "/screenshot":
            return self.last if self.local else self.browser.capture()
        if path in ("/play","/demo","/reload"):
            if self.local and self.local is not server:
                raise ValueError("Close settings on the device first.")
            if path == "/reload" and not self.local and not self.demo and self.retry_page is None:
                self.browser.call("Page.reload", ignoreCache=True)
            else:
                self.play(path == "/demo" and not self.demo)
            if self.local:
                server.deadline = 0
                self.local = None
                self.last = None
            return self.status()
        if path in ("/logout","/cancel"):
            server.session = server.token = None
            server.deadline = 0
            return {}
        raise ValueError("Unknown action.")

    def revert(self):
        try:
            self.trial.restore()
        except (ValueError, OSError, subprocess.SubprocessError):
            print("Check display connection after rollback.", flush=True)

    def serve(self, path):
        info = Path("/etc/machine-info")
        self.label = next((v.split("=",1)[1] for v in shlex.split(info.read_text()) if v.startswith("PRETTY_HOSTNAME=")), "") if info.is_file() else ""
        with socket.socket(socket.AF_UNIX) as control:
            path.unlink(missing_ok=True)
            control.bind(str(path))
            control.listen(1)
            sessions = {}
            refresh = time.monotonic() + 1 if display.offset else None
            while True:
                now = time.monotonic()
                if refresh is not None and now >= refresh:
                    refresh = None
                    try:
                        config.cursor(b"!")
                    except OSError:
                        print("Pointer refresh unavailable.", flush=True)
                if self.trial.previous and now >= self.trial.until:
                    self.revert()
                for server, bridge in list(sessions.items()):
                    if now < server.deadline:
                        continue
                    if self.trial_owner is server:
                        self.revert()
                        self.trial_owner = None
                    if server is self.local:
                        self.local = self.last = None
                        self.play()
                    server.server_close()
                    if bridge:
                        bridge.close()
                    del sessions[server]
                if self.browser.menu:
                    self.browser.menu = False
                    if not self.local and not self.pairing:
                        try:
                            self.last = self.browser.capture()
                        except (OSError, ValueError):
                            self.last = None
                        self.local = config.ConfigServer(0, self.record, self, local=True)
                        sessions[self.local] = None
                        self.browser.show(self.local.link())
                self.connection(now)
                watchers = [control, self.browser.reader, *sessions, *filter(None,sessions.values())]
                if self.link:
                    watchers.append(self.link.reader)
                deadlines = [s.deadline for s in sessions]
                if refresh is not None:
                    deadlines.append(refresh)
                if self.pairing:
                    deadlines.append(now+0.5)
                elif not self.link and config.SITE.is_file():
                    deadlines.append(now+2)
                if self.retry_link is not None:
                    deadlines.append(self.retry_link)
                if self.retry_page is not None and not self.local:
                    deadlines.append(min(self.retry_page, now+1) if self.probe else self.retry_page)
                if self.trial.previous:
                    deadlines.append(self.trial.until)
                timeout = max(0, min(deadlines)-time.monotonic()) if deadlines else None
                for item in select.select(watchers, [], [], timeout)[0]:
                    if item == self.browser.reader:
                        self.browser.receive()
                    elif self.link and item is self.link.reader:
                        self.link.dispatch(self)
                    elif item is control:
                        connection, _ = control.accept()
                        try:
                            server = config.ConfigServer(config.PORT, self.record, self)
                            sessions[server] = connection
                            connection.sendall((server.link()+"\n").encode())
                        except OSError:
                            connection.close()
                            if connection in sessions.values():
                                sessions[server] = None
                                server.deadline = 0
                    elif item in sessions:
                        item.handle_request()
                    else:
                        for server, bridge in sessions.items():
                            if bridge is item:
                                server.deadline = 0


if __name__ == "__main__":
    os.umask(0o077)
    seed = (Path(os.environ["CREDENTIALS_DIRECTORY"])/"player-pin").read_text()
    if not re.fullmatch("[0-9a-f]{32}:[0-9a-f]{64}",seed):
        raise SystemExit("Invalid PIN verifier")
    import portrait
    args = portrait.prepare(sys.argv[1:])
    if os.environ.get("FLUXO_PORTRAIT") == "weston" and not display.offset and os.environ.get("FLUXO_VSYNC","1") == "1":
        try:
            subprocess.run(["picom","--config",str(HERE/"picom.conf"),"-b"], check=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            print("Fluxo display: could not start picom", flush=True)
    player = Player(Browser(args),seed)
    web = Path(os.environ["CREDENTIALS_DIRECTORY"])/"player-web"
    player.web_record = web.read_text() if web.is_file() else ""
    try:
        player.serve(config.CONTROL)
    except EOFError:
        raise SystemExit("Chromium exited. Restarting playback.")
