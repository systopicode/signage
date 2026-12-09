"""Echter TLS-Test mit Caddy, temporären Dateien und einem lokalen Relay-Ersatz."""
import os
import shutil
import socket
import subprocess
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from fluxo.config import Site
from fluxo.host import caddy_config, device_page_html
from fluxo.media import publish


class Relay(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/connection/websocket" else 404)
        self.end_headers()
        self.wfile.write(b"relay-path-ok")

    def log_message(self, *_):
        pass


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    caddy = shutil.which("caddy")
    if not caddy:
        raise SystemExit("Caddy fehlt. Der HTTPS-Test wurde nicht ausgeführt.")
    with tempfile.TemporaryDirectory(prefix="fluxo-smoke-") as directory,             ThreadingHTTPServer(("127.0.0.1", 0), Relay) as relay:
        Thread(target=relay.serve_forever, daemon=True).start()
        path = Path(directory)
        content, export, settings = (path / name for name in ("content", "export", "Caddyfile"))
        export.mkdir()
        (export / "index.html").write_text("Fluxo static content")
        publish(content, export, "smoke")
        port = free_port()
        site = Site("5873", "Foyer", "foyer", "eth0", "eth1", "kundennetz", "127.0.0.1/24")
        device_page = path / "device" / "status.html"
        device_status = device_page.with_name("status.json")
        device_page.parent.mkdir()
        device_page.write_text(device_page_html(site, Path(__file__).resolve().parents[1] / "status.html"))
        device_status.write_text('{"wireguard":"connected","updated_at":1}\n')
        settings.write_text(caddy_config(site, content, device_page, device_status)
                            .replace("https://fluxo-5873", f"https://fluxo-5873:{port}")
                            .replace("https://foyer", f"https://foyer:{port}")
                            .replace("127.0.0.1:8100", f"127.0.0.1:{relay.server_port}"))
        env = os.environ | {"XDG_DATA_HOME": str(path / "data"), "XDG_CONFIG_HOME": str(path / "config")}
        log = path / "caddy.log"
        with log.open("wb") as file:
            process = subprocess.Popen([caddy, "run", "--adapter", "caddyfile", "--config", str(settings)],
                                       env=env, stdout=file, stderr=file)
        ca = path / "data/caddy/pki/authorities/local/root.crt"
        def request(name, url):
            return subprocess.run(
                ["curl", "--noproxy", "*", "-fsS", "--max-time", "2", "--cacert", str(ca),
                 "--resolve", f"{name}:{port}:127.0.0.1", f"https://{name}:{port}{url}"],
                capture_output=True, text=True)
        try:
            for _ in range(40):
                if process.poll() is not None:
                    raise RuntimeError(log.read_text())
                if ca.is_file() and request("fluxo-5873", "/.well-known/fluxo-health").returncode == 0:
                    break
                time.sleep(0.1)
            for name in ("fluxo-5873", "foyer"):
                for url, expected in (("/", "Fluxo static content"),
                                      ("/.well-known/fluxo-health", "ok"),
                                      ("/status.html", device_page.read_text()),
                                      ("/.well-known/fluxo-device", device_page.read_text()),
                                      ("/.well-known/fluxo-device-status", device_status.read_text()),
                                      ("/connection/websocket/", "relay-path-ok")):
                    result = request(name, url)
                    assert result.returncode == 0 and result.stdout == expected, (name, url, result.stderr, log.read_text())
            (export / "index.html").write_text("Neue Inhaltsversion")
            (export / "status.html").write_text("Statusdatei aus dem Export")
            publish(content, export, "smoke-next")
            assert request("foyer", "/").stdout == "Neue Inhaltsversion"
            assert request("foyer", "/status.html").stdout == device_page.read_text()
            print("PASS Caddy: HTTPS, Relay und dauerhafte Statusseite beim Inhaltswechsel.")
        finally:
            process.terminate()
            process.wait(timeout=10)
            relay.shutdown()


if __name__ == "__main__":
    main()
