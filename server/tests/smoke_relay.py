"""Prüft die generierte Konfiguration mit einem echten Centrifugo-Binary."""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from fluxo.config import Site
from fluxo.host import relay_config
from smoke_https import free_port


def main():
    binary = sys.argv[1]
    fixture = Site("5873", "Foyer", "foyer", "eth0", "eth1", "kundennetz", "172.27.73.1/24")
    keys = {"token": "a" * 64, "api": "b" * 48}
    browser, api = free_port(), free_port()
    while browser == api:
        api = free_port()
    with tempfile.TemporaryDirectory(prefix="fluxo-centrifugo-") as directory:
        path = Path(directory)
        data = json.loads(relay_config(fixture, keys))
        data["http_server"].update(port=browser, internal_port=str(api))
        cfg, log = path / "config.json", path / "centrifugo.log"
        cfg.write_text(json.dumps(data))
        subprocess.run([binary, "checkconfig", "-c", str(cfg)], check=True)
        with log.open("wb") as file:
            process = subprocess.Popen([binary, "-c", str(cfg)], stdout=file, stderr=file)
        try:
            def request(port, route, *opts):
                return subprocess.run(
                    ["curl", "--noproxy", "*", "-sS", "--max-time", "2",
                     *opts, f"http://127.0.0.1:{port}{route}"], capture_output=True, text=True)
            for _ in range(40):
                if process.poll() is not None:
                    raise RuntimeError(log.read_text())
                response = request(api, "/health", "-f")
                if response.returncode == 0:
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError(log.read_text())
            reply = request(api, "/api/publish", "-f", "-H", f"X-API-Key: {keys['api']}",
                            "-H", "Content-Type: application/json", "-d",
                            '{"channel":"state:smoke","data":{"playing":true}}')
            assert reply.returncode == 0 and "result" in json.loads(reply.stdout), reply
            ws = request(browser, "/connection/websocket", "-i", "--http1.1",
                         "-H", "Origin: https://fluxo-5873", "-H", "Connection: Upgrade",
                         "-H", "Upgrade: websocket", "-H", "Sec-WebSocket-Version: 13",
                         "-H", "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==")
            assert "101 Switching Protocols" in ws.stdout, (ws, log.read_text())
            denied = request(browser, "/connection/websocket", "-i", "--http1.1",
                             "-H", "Origin: https://fremd.example", "-H", "Connection: Upgrade",
                             "-H", "Upgrade: websocket", "-H", "Sec-WebSocket-Version: 13",
                             "-H", "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==")
            assert "403 Forbidden" in denied.stdout, (denied, log.read_text())
            print("PASS Centrifugo: Konfiguration, Health, Publizieren, WebSocket und Origin-Prüfung.")
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
