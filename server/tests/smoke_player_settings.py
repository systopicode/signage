"""Exercise the two HTTPS settings origins against a pinned Player fixture."""
import base64
import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from fluxo import host, player_admin, player_settings
from fluxo.config import Site
from smoke_https import free_port


class Player(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path == "/playback-status":
            self.send_response(200)
            self.send_header("Content-Type", self.server.status_type)
            self.end_headers()
            self.wfile.write(b'{"label":"Current"}')
        elif self.path == "/player-ui.css":
            self.send_response(200)
            self.send_header("Content-Type", "text/css")
            self.end_headers()
            self.wfile.write(b"body { color: navy; }")
        elif self.path == "/player-ui.js":
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.end_headers()
            self.wfile.write(b'window.history.replaceState(null, "", window.location.pathname);')
        else:
            self.send_response(200)
            self.send_header("Content-Type", self.server.page_type)
            self.end_headers()
            if self.headers.get("Cookie") == "__Host-fluxo=" + "a" * 43:
                self.wfile.write(b"<h1>Player settings authenticated</h1>")
            self.wfile.write(b'<link rel="stylesheet" href="/player-ui.css"><form action="/login" method="post"></form>')

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.received.append((self.path, self.headers["Origin"]))
        if self.path == "/screenshot":
            assert self.headers.get("Cookie") == "__Host-fluxo=" + "a" * 43
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.end_headers()
            self.wfile.write(self.server.screenshot)
            return
        self.send_response(303)
        self.send_header("Location", "/")
        self.send_header("Set-Cookie", "__Host-fluxo=" + "a"*43 + "; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=" + str(self.server.session_seconds))
        self.end_headers()


class FixturePlayerServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionResetError):
            super().handle_error(request, client_address)


def main():
    site = Site("1001", "Fixture", "dekarium", "eth0", "eth1", "isoliert", "127.0.0.1/24")
    names = site.mdns_names
    canonical = "fluxo-1001.local"
    with (tempfile.TemporaryDirectory(prefix="fluxo-settings-") as work,
          FixturePlayerServer(("127.0.0.1", 0), Player) as player,
          player_settings.SettingsServer(("127.0.0.1", 0), player_settings.SettingsHandler) as relay):
        folder = Path(work)
        key, cert, config, routes = (folder / name for name in ("key.pem", "cert.pem", "Caddyfile", "routes.json"))
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=Player fixture", "-keyout", str(key), "-out", str(cert)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        peer = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        peer.load_cert_chain(cert, key)
        player.socket = peer.wrap_socket(player.socket, server_side=True)
        player.received = []
        player.screenshot = b"\xff\xd8fixture\xff\xd9"
        player.page_type, player.status_type = "text/html", "application/json"
        pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
        registered = {"address": "127.0.0.1", "fingerprint": pin}
        content_port, settings_port = free_port(), free_port()
        settings_hosts = [f"{name}:{settings_port}" for name in names]
        routes.write_text(json.dumps({"updated_at": time.time(), "hosts": settings_hosts,
                                     "routes": {"1002": registered}}))
        content = folder / "content"
        playback = content / "current/players/1002/settings/index.html"
        playback.parent.mkdir(parents=True)
        playback.write_text("Independent playback URL")
        (content / "current/index.html").write_text("Playback homepage")
        status_page = folder / "status.html"
        status_page.write_text(host.device_page_html(site, Path(__file__).resolve().parents[1] / "status.html"))
        resources = player_settings.server_resources()
        for tag in ("script", "style"):
            block = status_page.read_bytes().split(f"<{tag}>".encode())[1].split(f"</{tag}>".encode())[0]
            digest = base64.b64encode(hashlib.sha256(block).digest()).decode()
            assert f"{tag}-src 'sha256-{digest}'" in resources
        assert "unsafe-inline" not in resources
        config.write_text(host.caddy_config(
            site, content, status_page, folder / "status.json",
            folder / "contacts.jsonl", folder / "cms", relay.server_port,
            https_port=content_port, settings_https_port=settings_port))
        ca = folder / "caddy/pki/authorities/local/root.crt"

        def request(name, path, *args, port=settings_port):
            return subprocess.run(["curl", "--noproxy", "*", "-sS", "-i", "--max-time", "4", "--cacert", str(ca),
                                   "--resolve", f"{name}:{port}:127.0.0.1", *args, f"https://{name}:{port}{path}"],
                                  text=True, errors="replace", capture_output=True, check=True).stdout

        for server in (player, relay):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        with (folder / "caddy.log").open("wb") as log:
            caddy = subprocess.Popen(["caddy", "run", "--adapter", "caddyfile", "--config", str(config)],
                                     env=os.environ | {"XDG_DATA_HOME": str(folder), "XDG_CONFIG_HOME": str(folder)},
                                     stdout=log, stderr=log)
        playback_route = "/players/1002/settings/"
        entry = "/config/1002"
        prefix = entry + "/"
        try:
            for _ in range(60):
                if caddy.poll() is not None:
                    raise RuntimeError((folder / "caddy.log").read_text())
                if ca.is_file():
                    try:
                        if "Independent playback URL" in request(canonical, playback_route, port=content_port):
                            break
                    except subprocess.CalledProcessError:
                        pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Settings fixture did not start")
            with patch.object(host, "PLAYER_SETTINGS_ROUTES", routes), patch.object(player_admin, "PORT", player.server_port):
                def check_client(*args):
                    return request(canonical, "/.well-known/fluxo-enroll",
                        "-H", "X-Fluxo-Enroll: 1", "-H", "Content-Type: application/json",
                        "-H", "X-Fluxo-TLS-Pin: " + pin,
                        "-d", json.dumps(dict(device="1002", fingerprint=pin, check=True)),
                        *args, port=content_port)
                assert "403" in check_client().splitlines()[0]
                reply = check_client("--cert", str(cert), "--key", str(key))
                assert "200" in reply.splitlines()[0] and json.loads(reply.splitlines()[-1])["ok"], reply
                # Exercise the actual TLS/request boundary. Substitute only the
                # appliance's privileged socket and the isolated LAN address.
                from fluxo import enrollment, assignment
                from types import SimpleNamespace
                import importlib
                import shutil
                office = importlib.import_module("assign-screen")
                isolated = Site("1001","Fixture","","eth0","eth1","isoliert","172.27.73.1/24")
                private, public = folder/"office.pem", folder/"assignment.pub"
                subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",private],check=True)
                subprocess.run(["openssl","pkey","-in",private,"-pubout","-out",public],check=True)
                def dispatch(data):
                    assert data["address"] == "127.0.0.1"
                    return enrollment.process(isolated,dict(data,address="172.27.73.76"))
                def poll(device):
                    return request(canonical,"/.well-known/fluxo-enroll","--cert",str(cert),"--key",str(key),
                         "-H","X-Fluxo-Enroll: 1","-H","Content-Type: application/json",
                         "-d",json.dumps(dict(device=device,poll="b"*32,fingerprint=pin)),port=content_port)
                with (patch.multiple(host,CONFIG=folder,CA=ca,load_site=lambda:isolated),
                      patch.object(enrollment,"STATE",folder/"state"),
                      patch.object(enrollment,"call",side_effect=dispatch),
                      patch.object(assignment.release,"OPENSSL",shutil.which("openssl")),
                      patch.object(player_admin,"REGISTRY",folder/"registry"),
                      patch("fluxo.lan_access.withdraw_for_player")):
                    assert "403" in poll("1002").splitlines()[0]
                    order = folder/"order.json"
                    sig = office.sign("openssl",private,order,office.order("1001",assignment.root_pin(),"1002",pin))
                    assignment.install(SimpleNamespace(order=order,signature=sig))
                    assert "403" in poll("1003").splitlines()[0]
                    with patch.object(assignment,"subprocess") as services:
                        accepted = poll("1002")
                        assert json.loads(accepted.splitlines()[-1]) == {"assigned":True,"address":"127.0.0.1"}
                        services.run.assert_called_once()
                for name in names:
                    assert "Independent playback URL" in request(name, playback_route, port=content_port)
                    assert "Playback homepage" in request(name, "/", port=content_port)
                    for alias in ("/", "/config"):
                        status_link = request(name, alias)
                        assert re.match(r"HTTP/[\d.]+ 302\b", status_link), status_link
                        assert "location: /config/" in status_link.lower(), status_link
                        assert "cache-control: no-store" in status_link.lower(), status_link
                    redirected = request(name, "/", "-L")
                    assert "404" in redirected and status_page.read_text() not in redirected, redirected
                    link = request(name, entry, port=content_port)
                    assert re.match(r"HTTP/[\d.]+ 302\b", link), link
                    assert f"location: https://{name}:{settings_port}{prefix}" in link.lower(), link
                    assert "action=" not in link
                    assert "ok" in request(name, "/.well-known/fluxo-player-settings-health")
                    page = request(name, prefix)
                    assert "access-control-allow-origin" not in page.lower()
                    assert "referrer-policy: same-origin" in page.lower(), page
                    scope = f"https://{name}:{settings_port}{prefix}"
                    assert f"script-src {scope}player-ui.js;" in page and f"form-action {scope}" in page
                    assert "x-content-type-options: nosniff" in page.lower()
                    assert 'action="./login"' in page and 'href="./player-ui.css"' in page, page
                    player.page_type = "application/javascript"
                    assert "Unexpected Player response type" in request(name, prefix)
                    player.page_type = "text/html"
                    posts = len(player.received)
                    commands = ("save", "demo", "play", "reload", "display-output", "display-rotation",
                                "playback-scroll", "certificate", "logout")
                    for action in ("login", *commands):
                        from_history = request(name, prefix + action)
                        assert re.match(r"HTTP/[\d.]+ 303\b", from_history), from_history
                        assert f"location: {prefix}" in from_history.lower(), from_history
                        assert 'action="./login"' in request(name, prefix + action, "-L")
                    invalid_page = request(name, prefix + "missing")
                    assert re.match(r"HTTP/[\d.]+ 404\b", invalid_page), invalid_page
                    assert len(player.received) == posts
                    relay.assets = {}
                    for asset in ("player-ui.css", "player-ui.js"):
                        assert re.match(r"HTTP/[\d.]+ 503\b", request(name, prefix + asset))
                    relay.assets = player_settings.player_config_assets()
                    assert f"font-src {scope}inter.woff2;" in page
                    font_file = folder / "inter.woff2"
                    request(name, prefix + "inter.woff2", "-o", str(font_file))
                    assert font_file.read_bytes().endswith(relay.assets["inter.woff2"])
                    for asset in ("player-ui.css", "player-ui.js"):
                        resource = request(name, prefix + asset)
                        assert resource.endswith(relay.assets[asset].decode())
                    denied = request(name, prefix + "login", "-d", "code=fixture",
                                     "-H", f"Origin: https://{name}:{content_port}")
                    assert re.match(r"HTTP/[\d.]+ 403\b", denied), denied
                    with patch.object(player_settings.denials, "record") as denied_event:
                        opaque = request(name, prefix + "login", "-d", "code=fixture", "-H", "Origin: null",
                                         "-H", "X-Fluxo-LAN-Peer: 192.0.2.6")
                        denied_event.assert_called_once_with("127.0.0.1", 403)
                    assert re.match(r"HTTP/[\d.]+ 403\b", opaque), opaque
                    player.session_seconds = 600
                    login = request(name, prefix + "login", "-d", "code=fixture", "-H", f"Origin: https://{name}:{settings_port}")
                    assert f"location: {prefix}" in login.lower(), login
                    assert f"path={prefix}; secure; httponly; samesite=strict" in login.lower(), login
                    assert "max-age=600" in login.lower(), login
                    player.session_seconds = 900
                    legacy = request(name, prefix + "login", "-d", "code=fixture", "-H", f"Origin: https://{name}:{settings_port}")
                    assert "max-age=600" in legacy.lower(), legacy
                    session = "__Secure-fluxo-player=" + "a" * 43
                    assert "Player settings authenticated" in request(name, prefix, "--cookie", session)
                    assert '"label":"Current"' in request(name, prefix + "playback-status", "--cookie", session)
                    player.status_type = "text/html"
                    assert "Unexpected Player response type" in request(name, prefix + "playback-status", "--cookie", session)
                    player.status_type = "application/json"
                    screenshot = prefix + "screenshot"
                    same_origin = ("-H", f"Origin: https://{name}:{settings_port}")
                    assert re.match(r"HTTP/[\d.]+ 404\b", request(name, screenshot))
                    assert re.match(r"HTTP/[\d.]+ 401\b", request(name, screenshot, *same_origin, "-d", "_submission=fixture"))
                    assert re.match(r"HTTP/[\d.]+ 403\b", request(name, screenshot, "-d", "_submission=fixture", "--cookie", session))
                    image = request(name, screenshot, *same_origin, "-d", "_submission=fixture", "--cookie", session)
                    assert re.match(r"HTTP/[\d.]+ 200\b", image), image
                    assert "content-type: image/jpeg" in image.lower() and "cache-control: no-store" in image.lower()
                    posts = len(player.received)
                    server_cookie = "__Secure-fluxo-server-config=" + "a" * 43
                    for action in commands:
                        not_signed_in = request(name, prefix + action, *same_origin, "-d", "_submission=fixture",
                                                "--cookie", server_cookie)
                        assert re.match(r"HTTP/[\d.]+ 303\b", not_signed_in), not_signed_in
                        assert f"location: {prefix}" in not_signed_in.lower(), not_signed_in
                    assert len(player.received) == posts
                    saved = request(name, prefix + "save", *same_origin, "-d", "_submission=fixture", "--cookie", session)
                    assert re.match(r"HTTP/[\d.]+ 303\b", saved) and len(player.received) == posts + 1
                    for length, expected in ((5500, 303), (8193, 400)):
                        upload = request(name, prefix + "certificate", *same_origin, "-d", "certificate=" + "a"*length,
                                         "--cookie", session)
                        assert upload.startswith(("HTTP/2 " + str(expected), "HTTP/1.1 " + str(expected))), upload
                    not_registered = request(name, "/config/9999/")
                    assert re.match(r"HTTP/[\d.]+ 404\b", not_registered), not_registered
                assert len(player.received) == 10  # includes both legacy and current logins on both names
                assert all(origin == f"https://127.0.0.1:{player.server_port}" for _, origin in player.received)
                routes.write_text(json.dumps({"updated_at": time.time(), "hosts": settings_hosts,
                                              "routes": {"1002": registered | {"fingerprint": "0" * 64}}}))
                assert "could not be verified" in request(names[-1], prefix)
        finally:
            caddy.terminate()
            caddy.wait(timeout=10)
            player.shutdown()
            relay.shutdown()
    print("PASS Player HTTPS settings: both names, pinned TLS, read-only GET, scoped sign-in and protected actions.")


if __name__ == "__main__":
    main()
