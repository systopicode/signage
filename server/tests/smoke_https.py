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
from unittest.mock import patch

from fluxo import host
from fluxo.config import Site
from fluxo.diagnostics import player_contacts
from fluxo.host import PLAYER_CONTACT_PATH, caddy_config, device_page_html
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


def main(lan_client=False):
    caddy = shutil.which("caddy")
    if not caddy:
        raise SystemExit("Caddy fehlt. Der HTTPS-Test wurde nicht ausgeführt.")
    with (tempfile.TemporaryDirectory(prefix="fluxo-smoke-") as directory,
          ThreadingHTTPServer(("127.0.0.1", 0), Relay) as relay):
        Thread(target=relay.serve_forever, daemon=True).start()
        path = Path(directory)
        content, export, settings = (path / name for name in ("content", "export", "Caddyfile"))
        export.mkdir()
        (export / "index.html").write_text("Fluxo static content")
        media = bytes(range(256)) * 4096
        (export / "video-fixture.mp4").write_bytes(media)
        publish(content, export, "smoke")
        port = free_port()
        lan = "127.0.0.2/24" if lan_client else "127.0.0.1/24"
        site = Site("5873", "Foyer", "foyer", "eth0", "eth1", "isoliert", lan)
        device_page = path / "device" / "status.html"
        device_status = device_page.with_name("status.json")
        device_page.parent.mkdir()
        device_page.write_text(device_page_html(site, Path(__file__).resolve().parents[1] / "status.html"))
        device_status.write_text('{"wireguard":"connected","updated_at":1}\n')
        hosts = ", ".join(f"https://{name}" for name in site.https_names)
        test_hosts = ", ".join(f"https://{name}:{port}" for name in site.https_names)
        contact_log = path / "player-contact.jsonl"
        cms_site = path / "cms" / "site"
        settings.write_text(caddy_config(site, content, device_page, device_status, contact_log, cms_site)
                            .replace(hosts, test_hosts, 1)
                            .replace(f"{site.player_settings_host},", f"{site.player_settings_host}:{port},")
                            .replace(f"{site.player_settings_lan_host} {{", f"{site.player_settings_lan_host}:{port} {{")
                            .replace(f"bind {site.lan_ip}", "bind 127.0.0.1")
                            .replace("127.0.0.1:8100", f"127.0.0.1:{relay.server_port}"))
        env = os.environ | {"XDG_DATA_HOME": str(path / "data"), "XDG_CONFIG_HOME": str(path / "config")}
        log = path / "caddy.log"
        with log.open("wb") as file:
            process = subprocess.Popen([caddy, "run", "--adapter", "caddyfile", "--config", str(settings)],
                                       env=env, stdout=file, stderr=file)
        ca = path / "data/caddy/pki/authorities/local/root.crt"
        def request(name, url, *options):
            return subprocess.run(
                ["curl", "--noproxy", "*", "-fsS", "--max-time", "2", "--cacert", str(ca),
                 "--resolve", f"{name}:{port}:127.0.0.1", *options, f"https://{name}:{port}{url}"],
                capture_output=True, text=True)
        try:
            for _ in range(40):
                if process.poll() is not None:
                    raise RuntimeError(log.read_text())
                if ca.is_file() and request("fluxo-5873", "/.well-known/fluxo-health").returncode == 0:
                    break
                time.sleep(0.1)
            public = device_status.with_name("public-root.crt")
            mixed = path / "mixed.crt"
            mixed.write_bytes(ca.read_bytes() + b"-----BEGIN PRIVATE KEY-----\nfixture\n")
            link = path / "linked.crt"
            link.symlink_to(ca)
            with patch.object(host, "DEVICE_STATUS", device_status):
                for invalid in (mixed, link):
                    public.write_text("stale certificate")
                    with patch.object(host, "CA", invalid):
                        host.publish_ca()
                        assert not public.exists()
                with patch.object(host, "CA", ca):
                    host.publish_ca()
                assert public.read_bytes() == ca.read_bytes()
            (device_status.parent / "private-fixture.key").write_text("private fixture")
            for name in site.https_names:
                certificate = request(name, f"/{site.ca_filename}", "-i")
                assert certificate.returncode == 0, certificate.stderr
                assert "content-disposition: attachment" in certificate.stdout.lower()
                assert certificate.stdout.endswith(ca.read_text())
                for private_path in ("/private-fixture.key", "/public-root.crt", "/status.json"):
                    assert request(name, private_path).returncode != 0, private_path
                for url, expected in (("/", "Fluxo static content"),
                                      ("/.well-known/fluxo-health", "ok"),
                                      ("/status.html", device_page.read_text()),
                                      ("/.well-known/fluxo-device", device_page.read_text()),
                                      ("/.well-known/fluxo-device-status", device_status.read_text()),
                                      ("/connection/websocket/", "relay-path-ok")):
                    result = request(name, url)
                    assert result.returncode == 0 and result.stdout == expected, (name, url, result.stderr, log.read_text())
            assert request("foyer.local", PLAYER_CONTACT_PATH + "1004", "-X", "POST").returncode != 0
            capabilities = request("foyer.local", "/.well-known/fluxo-health", "-i")
            assert "x-fluxo-player-display: 1" in capabilities.stdout.lower()
            status_access = request("foyer.local", "/.well-known/fluxo-device-status", "-i",
                                    "-H", "X-Forwarded-For: 127.0.0.99")
            assert status_access.returncode == 0, status_access.stderr
            assert ("x-fluxo-player-settings: lan" in status_access.stdout.lower()) is lan_client
            contact = request("foyer.local", PLAYER_CONTACT_PATH + "1003?display=3840x2160@59940", "-X", "POST",
                              "-H", "X-Fluxo-Player-Contact: 1", "-H", "X-Private: fixture",
                              "-w", "%{http_code}")
            assert contact.returncode == 0 and contact.stdout == "204", (contact, log.read_text())
            entries = player_contacts(int(time.time()), contact_log)
            assert [entry["id"] for entry in entries] == ["1003"], (entries, log.read_text())
            assert entries[0]["display"] == {"width": 3840, "height": 2160, "refresh_millihertz": 59940}
            raw_log = contact_log.read_text()
            assert len(raw_log.splitlines()) == 1 and "fixture" not in raw_log and "remote_ip" not in raw_log
            downloaded = path / "partial-video"
            partial = request("foyer.local", "/video-fixture.mp4", "--range", "100003-104098",
                              "--output", str(downloaded), "--write-out", "%{http_code}")
            assert partial.returncode == 0 and partial.stdout == "206", (partial, log.read_text())
            assert downloaded.read_bytes() == media[100003:104099]
            (export / "index.html").write_text("Neue Inhaltsversion")
            (export / "status.html").write_text("Statusdatei aus dem Export")
            publish(content, export, "smoke-next")
            assert request("foyer.local", "/").stdout == "Neue Inhaltsversion"
            assert request("foyer.local", "/status.html").stdout == device_page.read_text()
            cms_site.mkdir(parents=True)
            (cms_site.parent / "secret.json").write_text("private CMS credentials")
            (cms_site / "index.html").write_text("CMS content")
            assert request("foyer.local", "/").stdout == "Neue Inhaltsversion"
            (cms_site / "current.json").write_text('{"version":7,"pollOnly":true}')
            assert request("foyer.local", "/").stdout == "CMS content"
            assert request("foyer.local", "/current.json").stdout == '{"version":7,"pollOnly":true}'
            assert request("foyer.local", "/status.html").stdout == device_page.read_text()
            assert request("foyer.local", "/secret.json").returncode != 0
            assert request("foyer.local", "/video-fixture.mp4").returncode != 0
            print("PASS Caddy HTTPS: byte ranges, relay, status, contact and separate CMS content root.")
        finally:
            process.terminate()
            process.wait(timeout=10)
            relay.shutdown()


if __name__ == "__main__":
    main()
    main(lan_client=True)
