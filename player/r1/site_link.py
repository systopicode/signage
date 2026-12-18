"""Opt-in SERVER link. Only the pinned site can issue short-lived orders."""
import secrets
import hashlib
import http.client
from http.server import HTTPServer, BaseHTTPRequestHandler
import ipaddress
import json
from pathlib import Path
import queue
import re
import socket
import ssl
import subprocess
import threading
from types import SimpleNamespace
import time

import certificate
import approval
import device_metrics
import usb_controls
import display

ROOT = Path("/etc/fluxo-r1-cms")

# The package builder writes the DEB version next to the running controller.
try:
    SOFTWARE_VERSION = Path(__file__).with_name("version").read_text(encoding="ascii").strip()
except (OSError, UnicodeError):
    SOFTWARE_VERSION = None


def modes(screen):
    choices = {}
    for size, rates in screen["modes"].items():
        width, height = map(int, size.split("x"))
        for rate in rates:
            hz = round(float(rate)*1000)
            if hz and len(choices) < 64:
                key = f"{size}:{hz}"
                choices[key] = (dict(key=key, width=width, height=height, millihertz=hz), size+"@"+rate)
    return choices


def health(player, device, key):
    project = approval.project_fingerprint()
    ready = project != 'missing'
    state = dict(service="fluxo-player", id=device, config="/config/", label=player.settings.get("label",player.label),
                 managedPlayer=key, cmsKeyHash=hashlib.sha256(key.encode()).hexdigest(),
                 playbackControls=ready, screenshot=True, siteMaintenance=ready, projectFingerprint=project,
                 pageScrolling=player.settings.get("scroll",True), overview=device_metrics.overview(),
                 temperatureC=device_metrics.temperature_c(), disk=device_metrics.storage("/"),
                 integrity="unchanged" if player.integrity=="Package verified at startup" else "changed")
    if ready:
        state["usbInputs"] = usb_controls.request()
        try:
            state["pointerVisible"] = certificate.cursor()
        except OSError:
            pass
    if SOFTWARE_VERSION:
        state.update(softwareVersion=SOFTWARE_VERSION, softwarePackage="DEB")
    if not player.local and not player.demo and player.retry_page is None and player.link:
        try:
            expression = """location.origin === %s ? [window.signagePlayer?.state?.url, window.signageCurrent?.version] : null""" % json.dumps("https://"+player.link.host)
            page,version = player.browser.call("Runtime.evaluate", expression=expression,
                                               returnByValue=True, timeout=300)["result"]["value"]
            if (isinstance(page,str) and page.startswith("/") and not page.startswith("//")
                    and len(page)<=255 and page.isprintable() and not any(c in page for c in ("?", "#", chr(92)))):
                state["cmsPage"]=page
                if type(version) is int and 0<version<=2147483647:
                    state["cmsVersion"]=version
        except (ValueError,TypeError,KeyError,OSError):
            pass
    try:
        screen = display.read()
        options = modes(screen)
        state["hardware"] = display.hardware(screen.get("output", ""))
        state.update(display=screen["mode"], rotation=screen["rotation"],
                     displayRotation=display.ROTATIONS.index(screen["rotation"]),
                     displayModes=[m for m,_ in options.values()])
        for name, (entry, actual) in options.items():
            if actual == screen["mode"]:
                state["preferredDisplayMode"] = name
                w,h = entry["width"],entry["height"]
                if state["displayRotation"]%2:
                    w,h = h,w
                state["playbackArea"] = dict(width=w,height=h)
    except (ValueError,OSError,subprocess.SubprocessError):
        pass
    return state


def apply_order(player, order, device):
    now = time.time()
    expires = order["expires"]
    uid = order["id"]
    if (type(expires) is not int or not now < expires <= now+40 or order["device"] != device
            or not re.fullmatch("[a-f0-9]{32}",uid) or player.local or player.trial.previous):
        raise ValueError("Invalid or busy")
    recent = {k:v for k,v in player.settings.get("orders",{}).items() if v>now}
    if uid in recent or len(recent)>=64:
        raise ValueError("Repeated order")
    recent[uid]=expires
    player.write(orders=recent)
    action, params = order["action"], order["parameters"]
    if action == "signage.manage":
        if (params.get("role") != "PLAYER" or usb_controls.request(order["envelope"]) is not True):
            raise ValueError("USB input unavailable")
        return b""
    if not isinstance(params,dict) or (params and action not in ("label","display")):
        raise ValueError()
    if action=="label":
        name = params["name"]
        if not isinstance(name,str) or not name.isprintable() or not 1<=len(name)<=80:
            raise ValueError()
        player.write(label=name)
    elif action=="display":
        screen=display.read()
        mode=params["mode"]
        actual="auto" if mode=="auto" else modes(screen)[mode][1]
        rotation=screen["rotation"]
        if "rotation" in params:
            if params["rotation"] not in ("0","1","2","3"):
                raise ValueError()
            rotation=display.ROTATIONS[int(params["rotation"])]
        player.trial.change(actual,rotation)
        try:
            player.action(None,"/keep",b"")
        except Exception:
            player.revert()
            raise
    elif action in ("pointerOn","pointerOff"):
        if player.pairing is not None:
            raise ValueError("Pointer changes disabled during pairing.")
        certificate.set_cursor(player, b"1" if action=="pointerOn" else b"0")
    elif action in ("scrollOn","scrollOff"):
        player.write(scroll=action=="scrollOn")
        player.play()
    elif action in ("startDemo","endDemo","play"):
        player.play(action=="startDemo")
    elif action=="reload":
        player.action(None,"/reload",b"")
    elif action=="screenshot":
        if player.pairing is not None:
            raise ValueError("Screenshots disabled during pairing.")
        return player.browser.capture()
    else:
        raise ValueError()
    return b""


CONFIG_ACTIONS = {"login", "resume", "lock", "usb", "certificate", "unlock", "logout", "play", "demo", "reload", "cursor",
                  "scroll", "status", "save", "output", "keep", "restore", "screenshot"}


class SiteConfig(certificate.Config):
    """Run the same PIN, admin password and action checks on the controller thread."""
    def __init__(self, action, session, data):
        self.path = "/" + action
        self.session = session
        self.data = data

    def reply(self, status, message, mime="text/plain"):
        self.result = (status, message if isinstance(message, bytes) else message.encode(), mime)

    def process(self, link, player):
        if player.local or player.pairing:
            return 409, b"Close settings or pairing on the PLAYER first.", "text/plain"
        if self.path == "/login":
            self.server = SimpleNamespace(player=player, local=False, session=None, admin_until=0,
                                          deadline=time.monotonic() + 600)
        else:
            state = link.config_session
            if (not state or not state.session or state.player is not player
                    or time.monotonic() >= state.deadline or not secrets.compare_digest(state.session, self.session)):
                return 403, b"Sign in to PLAYER Config again.", "text/plain"
            self.server = state
        self.apply_action(self.data)
        if self.path == "/login" and self.result[0] == 200:
            link.config_session = self.server
        return self.result


class Link(HTTPServer):
    allow_reuse_address=True

    def __init__(self, address, peer, host, device, key, tls, ca):
        self.peer,self.host,self.device,self.key,self.tls,self.ca=peer,host,device,key,tls,ca
        self.url=f"https://{host}/player/?key={key}"
        super().__init__(address, Handler)
        self.reader,self.writer=socket.socketpair()
        self.pending=queue.Queue(1)
        self.config_session = None

    def get_request(self):
        client, addr=self.socket.accept()
        client.settimeout(3)
        if addr[0]!=self.peer:
            client.close()
            raise OSError()
        return self.tls.wrap_socket(client,server_side=True),addr

    def dispatch(self,player):
        self.reader.recv(1)
        order,reply=self.pending.get_nowait()
        try:
            if isinstance(order, SiteConfig):
                result = order.process(self, player)
            else:
                result = health(player,self.device,self.key) if order is None else apply_order(player,order,self.device)
            reply.put(result)
        except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError,RuntimeError):
            reply.put(None)

    def claim(self,nonce):
        conn=http.client.HTTPSConnection(self.host,timeout=3,context=self.ca)
        try:
            conn.request("GET","/.well-known/fluxo-maintenance/"+nonce)
            res=conn.getresponse()
            data=res.read(4097)
            if res.status!=200 or len(data)>4096:
                raise ValueError()
            row = approval.verify(json.loads(data), self.device, self.key)
            if (type(row.get("server")) is not int or row["server"] < 1
                    or not isinstance(row.get("parameters"), dict)
                    or not all(isinstance(row.get(k), str) and re.fullmatch("[a-f0-9]{32}", row[k])
                               for k in ("grant", "id"))
                    or row["expires"] <= row["issued"] or row["expires"] > time.time() + 40):
                raise ValueError("Invalid maintenance order")
            if row["action"] == "signage.manage":
                row["envelope"] = json.loads(data)
            return row
        finally:
            conn.close()


class Handler(BaseHTTPRequestHandler):
    def handle(self):
        try:
            super().handle()
        except (ConnectionError,ssl.SSLError):
            # A peer can end the TLS connection after checking the fingerprint.
            return

    def log_message(self,*args):
        pass

    def do_GET(self):
        if self.path == "/config/" and not getattr(self.server, "pairing", False):
            return self.respond(200, b'{"config":"fluxo-r1"}', "application/json")
        if self.path!="/health":
            return self.send_error(404)
        if getattr(self.server, "pairing", False):
            data = json.dumps(dict(service="fluxo-player", id=self.server.device, label="",
                                   config="/config/", registrationPending=True)).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.request_player(None)

    def do_POST(self):
        if getattr(self.server, "pairing", False):
            return self.send_error(403)
        if self.path.startswith("/config/device-"):
            action = self.path.removeprefix("/config/device-")
            session = self.headers.get("X-Fluxo-Session", "")
            size = self.headers.get("Content-Length", "")
            if (action not in CONFIG_ACTIONS or self.headers.get("X-Fluxo-Config") != "1"
                    or "Origin" in self.headers or "Transfer-Encoding" in self.headers
                    or self.headers.get_content_type() != "application/octet-stream"
                    or not re.fullmatch("[1-9][0-9]{0,3}", size) or int(size) > 4096
                    or (action != "login" and not re.fullmatch("[A-Za-z0-9_-]{43}", session))):
                return self.respond(403, b"Invalid PLAYER request.", "text/plain")
            data = self.rfile.read(int(size))
            if len(data) != int(size):
                return self.respond(400, b"Incomplete PLAYER request.", "text/plain")
            return self.request_player(SiteConfig(action, session, data))
        try:
            if (self.path!="/config/site-maintenance" or self.headers.get("X-Fluxo-Maintenance")!="1"
                    or self.headers.get("Transfer-Encoding") or self.headers.get("Content-Length")!="71"):
                raise ValueError()
            ticket=self.rfile.read(71).decode("ascii")
            if not re.fullmatch(r"ticket=[a-f0-9]{64}",ticket):
                raise ValueError()
            order=self.server.claim(ticket[7:])
        except (ValueError,OSError,http.client.HTTPException,subprocess.SubprocessError):
            return self.send_error(403)
        self.request_player(order)

    def request_player(self,order):
        reply=queue.Queue(1)
        try:
            self.server.pending.put_nowait((order,reply))
            self.server.writer.sendall(b"x")
            data=reply.get(timeout=10)
        except (queue.Empty,queue.Full):
            return self.send_error(503)
        if data is None:
            return self.send_error(409)
        kind="image/jpeg"
        if isinstance(data,dict):
            data=json.dumps(data).encode()
            kind="application/json"
        if isinstance(order, SiteConfig):
            return self.respond(*data)
        self.respond(200 if data else 204, data, kind)

    def respond(self, status, data, kind):
        self.send_response(status)
        if data:
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        if data:
            self.wfile.write(data)


def connect(folder=None):
    if folder is None:
        folder = ROOT if (ROOT/"enabled").exists() else profile()
    if not (folder/"enabled").exists():
        return None
    _,host,digest=certificate.site()
    binding=json.loads((folder/"enabled").read_text())
    der=(folder/"ca.der").read_bytes()
    device=socket.gethostname()
    if (hashlib.sha256(der).hexdigest()!=digest or not re.fullmatch("fluxo-[0-9]{4}",device)
            or not re.fullmatch("fx-[0-9a-f]{28}",binding["key"])
            or not certificate.installed(certificate.kiosk_db(),digest)):
        raise ValueError("Check site and certificate")
    ca=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ca.load_verify_locations(cadata=der)
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version=ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(folder/"player.crt",folder/"player.key")
    if folder != ROOT:
        local, peer = route(host)
    else:
        local,peer=(str(ipaddress.IPv4Address(binding[k])) for k in ("local","peer"))
    link=Link((local,8765),peer,host,device[-4:],binding["key"],tls,ca)
    threading.Thread(target=link.serve_forever,daemon=True).start()
    return link


def profile():
    return Path.home()/".config/fluxo-r1/cms"


def route(host):
    peer = str(ipaddress.IPv4Address(socket.gethostbyname(host)))
    info = json.loads(subprocess.check_output(["ip","-j","route","get",peer],timeout=2))[0]
    local = str(ipaddress.IPv4Address(info["prefsrc"]))
    if "gateway" in info or local == peer or not ipaddress.IPv4Address(peer).is_private:
        raise ValueError("Connect to the PLAYER LAN first.")
    return local, peer


def identity(folder, device):
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    key, cert = folder/"player.key", folder/"player.crt"
    if not cert.exists() and not key.exists():
        subprocess.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1",
            "-nodes","-days","1825","-subj","/CN="+device,"-keyout",key,"-out",cert],
            capture_output=True,check=True,timeout=4)
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()


def requested(token):
    from types import SimpleNamespace
    _,host,digest = certificate.site()
    if not certificate.installed(certificate.kiosk_db(),digest):
        return False
    der = certificate.nss(certificate.kiosk_db(),"-L","-n","Fluxo "+digest,"-r").stdout
    if hashlib.sha256(der).hexdigest()!=digest:
        return False
    _,peer=route(host)
    ca=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ca.load_verify_locations(cadata=der)
    device=socket.gethostname()
    if not re.fullmatch("fluxo-[0-9]{4}",device):
        return False
    folder = profile()
    pin = identity(folder, device)
    ca.load_cert_chain(folder/"player.crt",folder/"player.key")
    link=SimpleNamespace(device=device[-4:],host=host,peer=peer,ca=ca,fingerprint=pin)
    result = exchange(link,True,token)
    if result.get("assigned") is True:
        sitekey = folder/(digest+".id")
        if not sitekey.exists():
            sitekey.write_text("fx-"+secrets.token_hex(14))
        (folder/"ca.der").write_bytes(der)
        (folder/"enabled.tmp").write_text(json.dumps({"key": sitekey.read_text()}))
        (folder/"enabled.tmp").replace(folder/"enabled")
        return True
    return result.get("start") is True


def exchange(link, check, poll=None):
    body = json.dumps(dict(device=link.device, fingerprint=link.fingerprint, check=check, **({"poll":poll} if poll else {}))).encode()
    client = http.client.HTTPSConnection(link.host, context=link.ca, timeout=3)
    try:
        client.connect()
        if client.sock.getpeername()[0] != link.peer:
            raise ValueError("Site address changed.")
        client.request("POST","/.well-known/fluxo-enroll",body,
                       {"Content-Type":"application/json","X-Fluxo-Enroll":"1"})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("Check the SERVER version and registration. Retry after 15 seconds.")
        return json.loads(response.read(512))
    except http.client.HTTPException:
        raise ValueError("Check the SERVER connection.") from None
    finally:
        client.close()


def begin():
    folder = profile()
    if (ROOT/"enabled").exists() or (folder/"enabled").exists():
        raise ValueError("Already connected.")
    _, host, digest = certificate.site()
    if not certificate.installed(certificate.kiosk_db(),digest):
        raise ValueError("Import the SERVER certificate under SERVER certificate first.")
    der = certificate.nss(certificate.kiosk_db(),"-L","-n","Fluxo "+digest,"-r").stdout
    if hashlib.sha256(der).hexdigest()!=digest:
        raise ValueError("Import the approved site certificate first.")
    device = socket.gethostname()
    if not re.fullmatch("fluxo-[0-9]{4}",device):
        raise ValueError("Check device ID.")
    local, peer = route(host)
    pin = identity(folder,device)
    key, cert = folder/"player.key", folder/"player.crt"
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(cert,key)
    ca = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ca.load_verify_locations(cadata=der)
    ca.load_cert_chain(cert,key)
    sitekey = folder/(digest+".id")
    if not sitekey.exists():
        sitekey.write_text("fx-"+secrets.token_hex(14))
    link = Link((local,8765),peer,host,device[-4:],sitekey.read_text(),tls,ca)
    link.fingerprint = pin
    link.pairing = True
    link.expires = time.monotonic()+120+90
    link.approved = False
    link.stop = threading.Event()
    try:
        code = exchange(link,False).get("code")
        if not isinstance(code,str) or not re.fullmatch("[0-9]{8}",code):
            raise ValueError("No code available.")
        (folder/"ca.der").write_bytes(der)
    except Exception:
        link.server_close()
        link.reader.close()
        link.writer.close()
        raise

    def wait():
        while not link.stop.wait(1 if time.monotonic() < link.expires-90 else 5) and time.monotonic()<link.expires:
            try:
                if exchange(link,True).get("ok") is True:
                    link.approved=True
                    return
            except (ValueError,OSError,AttributeError):
                continue
    threading.Thread(target=link.serve_forever,daemon=True).start()
    threading.Thread(target=wait,daemon=True).start()
    return link,code


def close_pending(link):
    link.stop.set()
    link.shutdown()
    link.server_close()
    link.reader.close()
    link.writer.close()
