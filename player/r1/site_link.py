"""Opt-in NanoPi link. Only the pinned site can issue short-lived orders."""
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
import time

import certificate
import device_metrics
import display

ROOT = Path("/etc/fluxo-r1-cms")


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
    state = dict(service="fluxo-player", id=device, config="/config/", label=player.settings.get("label",player.label),
                 managedPlayer=key, cmsKeyHash=hashlib.sha256(key.encode()).hexdigest(),
                 playbackControls=True, screenshot=True, siteMaintenance=True,
                 pageScrolling=player.settings.get("scroll",True), overview=device_metrics.overview(),
                 temperatureC=device_metrics.temperature_c(), disk=device_metrics.storage("/"),
                 integrity="unchanged" if player.integrity=="Package verified at startup" else "changed")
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
    elif action in ("scrollOn","scrollOff"):
        player.write(scroll=action=="scrollOn")
        player.play()
    elif action in ("startDemo","endDemo","play"):
        player.play(action=="startDemo")
    elif action=="reload":
        player.action(None,"/reload",b"")
    elif action=="screenshot":
        return player.browser.capture()
    else:
        raise ValueError()
    return b""


class Link(HTTPServer):
    allow_reuse_address=True

    def __init__(self, address, peer, host, device, key, tls, ca):
        self.peer,self.host,self.device,self.key,self.tls,self.ca=peer,host,device,key,tls,ca
        self.url=f"https://{host}/player/?key={key}"
        super().__init__(address, Handler)
        self.reader,self.writer=socket.socketpair()
        self.pending=queue.Queue(1)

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
            result = health(player,self.device,self.key) if order is None else apply_order(player,order,self.device)
            reply.put(result)
        except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError,RuntimeError):
            reply.put(None)

    def claim(self,nonce):
        conn=http.client.HTTPSConnection(self.host,timeout=3,context=self.ca)
        try:
            conn.request("GET","/.well-known/fluxo-maintenance/"+nonce)
            res=conn.getresponse()
            data=res.read(2049)
            if res.status!=200 or len(data)>2048:
                raise ValueError()
            order=json.loads(data)
            if not isinstance(order,dict):
                raise ValueError()
            return order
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
        if self.path!="/health":
            return self.send_error(404)
        self.request_player(None)

    def do_POST(self):
        try:
            if (self.path!="/config/site-maintenance" or self.headers.get("X-Fluxo-Maintenance")!="1"
                    or self.headers.get("Transfer-Encoding") or self.headers.get("Content-Length")!="71"):
                raise ValueError()
            ticket=self.rfile.read(71).decode("ascii")
            if not re.fullmatch(r"ticket=[a-f0-9]{64}",ticket):
                raise ValueError()
            order=self.server.claim(ticket[7:])
        except (ValueError,OSError,http.client.HTTPException):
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
        self.send_response(200 if data else 204)
        if data:
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        if data:
            self.wfile.write(data)


def connect():
    if not (ROOT/"enabled").exists():
        return None
    _,host,digest=certificate.site()
    binding=json.loads((ROOT/"enabled").read_text())
    der=(ROOT/"ca.der").read_bytes()
    device=socket.gethostname()
    if (hashlib.sha256(der).hexdigest()!=digest or not re.fullmatch("fluxo-[0-9]{4}",device)
            or not re.fullmatch("fx-[0-9a-f]{28}",binding["key"])
            or not certificate.installed(certificate.kiosk_db(),digest)):
        raise ValueError("Check site and certificate")
    ca=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ca.load_verify_locations(cadata=der)
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version=ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(ROOT/"player.crt",ROOT/"player.key")
    local,peer=(str(ipaddress.IPv4Address(binding[k])) for k in ("local","peer"))
    link=Link((local,8765),peer,host,device[-4:],binding["key"],tls,ca)
    threading.Thread(target=link.serve_forever,daemon=True).start()
    return link
