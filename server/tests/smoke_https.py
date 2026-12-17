"""Echter TLS-Test mit Caddy, temporären Dateien und einem lokalen Relay-Ersatz."""
import json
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
from fluxo.network_policy import NetworkPolicy
from fluxo.player_settings import SettingsHandler, SettingsServer
from fluxo.server_config import ServerConfig
from fluxo.theme import player_config_assets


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
        port, admin_port = free_port(), free_port()
        lan = "127.0.0.2/24" if lan_client else "127.0.0.1/24"
        site = Site("5873", "Foyer", "foyer", "eth0", "eth1", "isoliert", lan)
        device_page = path / "device" / "status.html"
        device_status = device_page.with_name("status.json")
        device_page.parent.mkdir()
        device_page.write_text(device_page_html(site, Path(__file__).resolve().parents[1] / "status.html"))
        device_status.write_text('{"wireguard":"connected","updated_at":1}\n')
        contact_log = path / "player-contact.jsonl"
        cms_site = path / "cms" / "site"
        with patch.object(host, "CONFIG", path / "access"):
            generated = host.config_password(create=True)
            assert len(generated) == 24 and host.config_password(create=True) == generated
            password = "Fixture: Lübeck & + % display"
            host.config_password(replace=password)
            assert host.config_password(create=True) == password
            assert ((host.CONFIG / "config-pin").stat().st_mode & 0o777) == 0o600
        name_file = path / "device-name"
        network = NetworkPolicy(path / "network-policy", site.lan_ip, True)
        admin = SettingsServer(("127.0.0.1", 0), SettingsHandler,
                               ServerConfig(password, network, display_name=site.label, name_file=name_file), assets=player_config_assets())
        Thread(target=admin.serve_forever, daemon=True).start()
        page_file = patch.object(host, "DEVICE_PAGE", device_page)
        status_file = patch.object(host, "DEVICE_STATUS", device_status)
        page_file.start()
        status_file.start()
        settings.write_text(caddy_config(site, content, device_page, device_status, contact_log, cms_site,
                                         settings_port=admin.server_port, https_port=port, settings_https_port=admin_port)
                            .replace(f"bind {site.lan_ip}", "bind 127.0.0.1")
                            .replace("127.0.0.1:8100", f"127.0.0.1:{relay.server_port}"))
        env = os.environ | {"XDG_DATA_HOME": str(path / "data"), "XDG_CONFIG_HOME": str(path / "config")}
        log = path / "caddy.log"
        with log.open("wb") as file:
            process = subprocess.Popen([caddy, "run", "--adapter", "caddyfile", "--config", str(settings)],
                                       env=env, stdout=file, stderr=file)
        ca = path / "data/caddy/pki/authorities/local/root.crt"
        def request(name, url, *options, target_port=port):
            return subprocess.run(
                ["curl", "--noproxy", "*", "-fsS", "--max-time", "2", "--cacert", str(ca),
                 "--resolve", f"{name}:{target_port}:127.0.0.1", *options,
                 f"https://{name}:{target_port}{url}"],
                capture_output=True, text=True)
        try:
            endpoints = [(name, port, "/.well-known/fluxo-health") for name in site.https_names]
            endpoints += [(name, admin_port, "/.well-known/fluxo-player-settings-health") for name in site.https_names]
            for _ in range(40):
                if process.poll() is not None:
                    raise RuntimeError(log.read_text())
                if ca.is_file() and all(request(name, route, target_port=target).returncode == 0
                                        for name, target, route in endpoints):
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("Caddy did not finish preparing the HTTPS names.\n" + log.read_text())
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
                    validity = host.ca_validity()
                    assert validity["state"] == "ok", validity
                    assert 3500 < validity["days_remaining"] <= 3600, validity
                assert public.read_bytes() == ca.read_bytes()
            (device_status.parent / "private-fixture.key").write_text("private fixture")
            for name in site.https_names:
                root = request(name, "/", "-i")
                assert root.returncode == 0 and "302" in root.stdout.splitlines()[0], root
                assert f"location: https://{name}:{admin_port}/config/" in root.stdout.lower(), root.stdout
                assert "cache-control: no-store" in root.stdout.lower(), root.stdout
                login = request(name, "/config/", target_port=admin_port).stdout
                font_file = path / "config.woff2"
                assert request(name, "/config/inter.woff2", "-o", str(font_file), target_port=admin_port).returncode == 0
                assert font_file.read_bytes() == player_config_assets()["inter.woff2"]
                assert 'name="password"' in login and "Foyer" not in login
                assert request(name, "/config/status.json", target_port=admin_port).returncode != 0
                assert request(name, "/config/device-name", target_port=admin_port).returncode != 0
                assert request(name, "/config/network", "-w", "%{http_code}", target_port=admin_port).stdout == "401"
                cookie = path / ("session-" + name)
                sign_out = ("--cookie", str(cookie))
                origin = ("-H", f"Origin: https://{name}:{admin_port}")
                entered = request(name, "/config/login", *origin, "--data-urlencode", "password=" + password,
                                  "--cookie-jar", str(cookie), "-i", target_port=admin_port)
                assert "303" in entered.stdout.splitlines()[0] and "HttpOnly" in entered.stdout
                assert request(name, "/config/", *sign_out, target_port=admin_port).stdout == device_page.read_text(), name
                assert request(name, "/config/status.json", *sign_out, target_port=admin_port).stdout == device_status.read_text()
                from fluxo import usb_controls
                def usb(*args):
                    return request(name, "/config/usb", *args, "-w", "%{http_code}", target_port=admin_port).stdout
                row = {"operation": usb_controls.ALLOW, "instance": "1"*64}
                def change(value):
                    return ("-H", "Content-Type: application/json", "--data", json.dumps(dict(row, password=value)))
                with patch.object(usb_controls, "request", side_effect=[[row], True, [], None]) as helper:
                    assert usb() == "401"
                    assert usb(*sign_out, *change(password)) == "403"
                    assert row["instance"] in usb(*sign_out)
                    assert usb(*sign_out, *origin, *change("")) == "403"
                    assert usb(*sign_out, *origin, *change(password)).endswith("200")
                    assert helper.call_args_list[1].args == (row,)
                    assert usb(*sign_out, *origin, *change(password)) == "409"
                name_url = "/config/device-name"
                assert request(name, name_url, *sign_out, target_port=admin_port).returncode == 0
                update = ("-H", "Content-Type: application/json", "--data", '{"name":"Foyer & Halle"}')
                assert request(name, name_url, *sign_out, *update, target_port=admin_port).returncode != 0
                assert request(name, name_url, *origin, *update, target_port=admin_port).returncode != 0
                assert request(name, name_url, *sign_out, *origin, *update, target_port=admin_port).returncode == 0
                assert name_file.read_text() == "Foyer & Halle" and name_file.stat().st_mode & 0o777 == 0o600
                assert "Foyer & Halle" in request(name, name_url, *sign_out, target_port=admin_port).stdout
                network_url = "/config/network"
                change = {"operation": "feed", "enabled": True, "name": "weather",
                          "url": "https://data.example.com/weather.json", "interval": 600}
                update = ("-H", "Content-Type: application/json", "--data", json.dumps(change))
                code = ("-w", "%{http_code}")
                assert request(name, network_url, *origin, *update, *code, target_port=admin_port).stdout == "401"
                assert request(name, network_url, *sign_out, *update, *code, target_port=admin_port).stdout == "403"
                other_origin = ("-H", f"Origin: https://{name}:{port}")
                assert request(name, network_url, *other_origin, *sign_out, *update, *code,
                               target_port=admin_port).stdout == "403"
                status = request(name, network_url, *sign_out, *origin, *update, "-X", "GET", target_port=admin_port)
                assert status.returncode == 0 and json.loads(status.stdout)["feeds"] == {}
                assert network.policy()["feeds"] == {}
                device = {"operation": "device", "enabled": True, "name": "a" * 64}
                grant = ("-H", "Content-Type: application/json", "--data", json.dumps(device))
                with patch("fluxo.lan_access.request_change") as apply_device:
                    for credentials, expected in ((origin, "401"), (sign_out + other_origin, "403"),
                                                  (sign_out + origin, "403")):
                        assert request(name, network_url, *credentials, *grant, *code,
                                       target_port=admin_port).stdout == expected
                    apply_device.assert_not_called()
                    grant = (*grant[:-1], json.dumps(device | {"password": password}))
                    assert request(name, network_url, *origin, *sign_out, *grant, target_port=admin_port).returncode == 0
                    apply_device.assert_called_once_with(device["name"], True)
                    revoke = (*grant[:-1], json.dumps(device | {"enabled": False}))
                    assert request(name, network_url, *origin, *sign_out, *revoke, target_port=admin_port).returncode == 0
                    apply_device.assert_called_with(device["name"], False)
                saved = request(name, network_url, *sign_out, *origin, *update, target_port=admin_port)
                assert saved.returncode == 0 and json.loads(saved.stdout)["feeds"]["weather"]["url"] == change["url"]
                disable = ("-H", "Content-Type: application/json", "--data", json.dumps(change | {"enabled": False}))
                removed = request(name, network_url, *sign_out, *origin, *disable, target_port=admin_port)
                assert removed.returncode == 0 and json.loads(removed.stdout)["feeds"] == {}
                assert request(name, "/config/logout", *sign_out, target_port=admin_port).returncode != 0
                assert request(name, network_url, *sign_out, target_port=admin_port).returncode == 0
                assert "303" in request(name, "/config/logout", *origin, *sign_out, "-X", "POST", "-i",
                                        target_port=admin_port).stdout.splitlines()[0]
                assert request(name, "/config/status.json", *sign_out, target_port=admin_port).returncode != 0
                assert request(name, network_url, *origin, *sign_out, *update, *code,
                               target_port=admin_port).stdout == "401"
                assert network.policy()["feeds"] == {}
                for retired in ("/status", "/status/", "/status.html", "/.well-known/fluxo-device-status",
                                "/.well-known/fluxo-device", "/1002/settings/"):
                    for target in (port, admin_port):
                        assert request(name, retired, target_port=target).returncode != 0
                assert request(name, "/config/status.json").returncode != 0
            name = site.https_names[0]
            outside = request(name, "/config/login", "-H", f"Origin: https://{name}:{port}",
                              "--data-urlencode", "password=" + password, "-w", "%{http_code}", target_port=admin_port)
            assert outside.stdout == "403", outside
            forced = ("-H", f"Origin: https://{name}:{admin_port}", "-w", "%{http_code}")
            assert request(name, "/config/login", *forced, "--data", "password=incorrect",
                           target_port=admin_port).stdout == "401"
            assert request(name, "/config/login", *forced, "--data-urlencode", "password=" + password,
                           target_port=admin_port).stdout == "429"
            publish(content, export, "smoke")
            for name in site.https_names:
                certificate = request(name, f"/{site.ca_filename}", "-i")
                assert certificate.returncode == 0, certificate.stderr
                assert "content-disposition: attachment" in certificate.stdout.lower()
                assert certificate.stdout.endswith(ca.read_text())
                for private_path in ("/private-fixture.key", "/public-root.crt", "/status.json"):
                    assert request(name, private_path).returncode != 0, private_path
                for url, expected in (("/", "Fluxo static content"),
                                      ("/.well-known/fluxo-health", "ok"),
                                      ("/connection/websocket/", "relay-path-ok")):
                    result = request(name, url)
                    assert result.returncode == 0 and result.stdout == expected, (name, url, result.stderr, log.read_text())
            assert request("foyer.local", PLAYER_CONTACT_PATH + "1004", "-X", "POST").returncode != 0
            capabilities = request("foyer.local", "/.well-known/fluxo-health", "-i")
            assert "x-fluxo-player-display: 1" in capabilities.stdout.lower()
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
            assert 'name="password"' in request("foyer.local", "/config/", target_port=admin_port).stdout
            assert request("foyer.local", "/status.html").stdout == "Statusdatei aus dem Export"
            cms_site.mkdir(parents=True)
            (cms_site.parent / "secret.json").write_text("private CMS credentials")
            (cms_site / "index.html").write_text("CMS content")
            assert request("foyer.local", "/").stdout == "Neue Inhaltsversion"
            (cms_site / "current.json").write_text('{"version":7}')
            assert request("foyer.local", "/").stdout == "CMS content"
            assert request("foyer.local", "/current.json").stdout == '{"version":7}'
            assert 'name="password"' in request("foyer.local", "/config/", target_port=admin_port).stdout
            assert request("foyer.local", "/secret.json").returncode != 0
            assert request("foyer.local", "/video-fixture.mp4").returncode != 0
            print("PASS Caddy HTTPS: byte ranges, relay, status, contact and separate CMS content root.")
        finally:
            process.terminate()
            process.wait(timeout=10)
            relay.shutdown()
            admin.shutdown()
            admin.server_close()
            status_file.stop()
            page_file.stop()


if __name__ == "__main__":
    main()
    main(lan_client=True)
