"""Verify HTTPS delivery to the appliance using a disposable CMS hub fixture."""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from fluxo import approval, cli, cms, host
from fluxo.config import Site
from smoke_https import free_port
from test_phase7 import agent, assets, manifest


def main():
    first = assets(1, "First CMS page")
    first["media/Grüße 🖥.txt"] = b"Portable CMS filenames"
    second = assets(2, "Second CMS page")
    versions = {1: manifest(1, first), 2: manifest(2, second)}
    versions[2]["files"]["player/player.js"]["v"] = 1
    manifest_class = Path(__file__).resolve().parents[2] / "src/Export/Manifest.php"
    for version in versions.values():
        version["contentHash"] = subprocess.check_output(
            ["php", "-r", r'require $argv[1]; $m = new Systopic\Signage\Export\Manifest();'
             r'foreach (json_decode(stream_get_contents(STDIN), true) as $path => $file) {'
             r'$m->add($path,$file["sha256"],$file["size"],$file["v"]); }'
             r'echo $m->contentHash(); echo "\n"; $m->meta = json_decode($argv[2], true); echo $m->toJson();',
             str(manifest_class), json.dumps({key: value for key, value in version.items() if key != "files"})],
            input=json.dumps(version["files"]), text=True,
        )
        checksum, document = version["contentHash"].split("\n", 1)
        version["files"] = json.loads(document)["files"]
        version["contentHash"] = checksum
    blobs = {versions[i]["files"][name]["sha256"]: content
             for i, files in ((1, first), (2, second)) for name, content in files.items()}
    key = "1234567890abcdefabcdef1234567890"
    instructions = {"protocol": 1, "server": {"id": 73, "name": "Fixture server"},
                    "deliver": {"version": 1, "contentHash": versions[1]["contentHash"]},
                    "activate": 1, "versions": [1, 2]}
    reports = []
    requested = []
    online = True

    class Hub(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("X-Signage-Key") != key:
                self.send_error(403)
                return
            if not online:
                self.send_error(503)
                return
            try:
                call = self.path.removeprefix("/signage/hub/v1/")
                requested.append(call)
                if call == "status":
                    body = json.dumps(instructions).encode()
                elif call.startswith("manifest/"):
                    body = json.dumps(versions[int(call.split("/")[-1])]).encode()
                else:
                    body = blobs[call.split("/")[-1]]
            except (KeyError, ValueError):
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.headers.get("X-Signage-Key") == key:
                reports.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.do_GET()

        def log_message(self, *_):
            pass

    with (tempfile.TemporaryDirectory(prefix="fluxo-cms-smoke-") as work,
          ThreadingHTTPServer(("127.0.0.1", 0), Hub) as hub):
        threading.Thread(target=hub.serve_forever, daemon=True).start()
        path = Path(work)
        signing_key = path / "fixture.key"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", signing_key], check=True)
        public = subprocess.check_output(["openssl", "pkey", "-in", signing_key, "-pubout", "-outform", "DER"])
        issued = 0

        def approve(action, number):
            nonlocal issued
            issued = max(int(time.time()), issued + 1)
            row = dict(purpose="signage.publication", action=action, actor=5, version=number,
                       target=hashlib.sha256(key.encode()).hexdigest(), contentHash=versions[number]["contentHash"],
                       issued=issued, expires=issued + 120, id=os.urandom(16).hex())
            body = json.dumps(row).encode()
            message = path / "message"
            message.write_bytes(b"fluxo-approval-v1\n" + body)
            signature = subprocess.check_output(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey",
                                                 signing_key, "-in", message])
            instructions["publicationApproval"] = {"payload": base64.b64encode(body).decode(), "approval": signature.hex()}

        hub_port, site_port = free_port(), free_port()
        site = Site("1001", "Fixture", "", "eth0", "eth1", "isoliert", "127.0.0.1/24")
        site_url = f"https://fluxo-1001.local:{site_port}"
        hub_url = f"https://localhost:{hub_port}/signage/hub/v1/"
        cms_site = path / "cms" / "site"
        settings = path / "Caddyfile"
        settings.write_text(
            host.caddy_config(site, path / "manual", path / "device.html", path / "status.json",
                              path / "contacts.jsonl", cms_site,
                              https_port=site_port, settings_https_port=free_port())
            + f"\nhttps://localhost:{hub_port} {{\n bind 127.0.0.1\n tls internal\n"
            + f" reverse_proxy 127.0.0.1:{hub.server_port}\n}}\n"
        )
        log = path / "caddy.log"
        def start_web():
            with log.open("ab") as stream:
                return subprocess.Popen(
                    [shutil.which("caddy") or "caddy", "run", "--adapter", "caddyfile", "--config", str(settings)],
                    env=os.environ | {"XDG_DATA_HOME": str(path / "data"), "XDG_CONFIG_HOME": str(path / "config")},
                    stdout=stream, stderr=stream,
                )

        caddy = start_web()
        ca = path / "data/caddy/pki/authorities/local/root.crt"

        def served(route):
            return subprocess.check_output(
                ["curl", "--noproxy", "*", "-fsS", "--cacert", str(ca), "--max-time", "3",
                 "--resolve", f"fluxo-1001.local:{site_port}:127.0.0.1", site_url + route],
                text=True,
            )

        def wait_for_web():
            for _ in range(60):
                if caddy.poll() is not None:
                    break
                if ca.is_file():
                    try:
                        served("/.well-known/fluxo-health")
                        return
                    except subprocess.CalledProcessError:
                        pass
                time.sleep(0.1)
            raise RuntimeError("The CMS HTTPS fixture did not start.\n" + log.read_text())

        try:
            with (patch.dict(os.environ, {"SSL_CERT_FILE": str(ca), "no_proxy": "localhost,127.0.0.1"}),
                  patch.object(approval, "PUBLIC", path / "approval.pub")):
                cli.setup_project_key(public[-32:].hex())
                config = cms.settings(json.dumps({"hub": hub_url, "key": key})) | {"data": str(cms_site.parent)}
                wait_for_web()
                assert cms.verify_hub(config)["id"] == 73
                try:
                    cms.verify_hub(config | {"key": "wrong-server-key"})
                except ValueError as error:
                    assert "403" in str(error)
                else:
                    raise AssertionError("The hub accepted a wrong key.")
                instance = agent.Agent(config)
                batch = {'id': 'a'*64, 'rows': [[int(time.time()*1e6), 'ssh', '192.0.2.1']],
                         'next': 123, 'paired': 456}
                local = {'integrity': 'changed', 'lan_mode': 'kundennetz', 'vpn_address':'10.26.5.12'}
                with (patch.object(instance.security_log, 'pending', return_value=batch),
                      patch.object(instance.security_log, 'ACK', path/'receipt'),
                      patch.object(instance, 'local_status', return_value=local)):
                    instance.report()
                    assert reports[-1]['projectFingerprint'] == hashlib.sha256(public[-32:]).hexdigest()
                    assert reports[-1]['integrity'] == 'changed'
                    assert reports[-1]['vpnAddress'] == '10.26.5.12'
                    assert reports[-1]['denials'] == {'id': batch['id'], 'rows': batch['rows']}
                    assert not (path/'receipt').exists()
                    instructions['denialsAck'] = batch['id']
                    instance.report()
                    assert instance.security_log.acknowledged() == {'id': batch['id'], 'next': 123}
                    del instructions['denialsAck']
                instance.round()
                assert instance.require_approval and instance.active() is None and not instance.held()
                approve("publish", 1)
                instance.round()
                assert json.loads(served("/current.json"))["version"] == 1
                assert json.loads(served("/current.json"))["pollOnly"] is True
                assert "First CMS page" in served("/v1/layers/8.json")
                instructions.update(deliver={"version": 2, "contentHash": versions[2]["contentHash"]})
                approve("deliver", 2)
                original = versions[2]["files"]["index.html"]["size"]
                versions[2]["files"]["index.html"]["size"] = original + 1
                try:
                    instance.round()
                except agent.HubError as error:
                    assert "file list checksum differs" in str(error)
                else:
                    raise AssertionError("The agent accepted a damaged CMS manifest.")
                assert json.loads(served("/current.json"))["version"] == 1
                versions[2]["files"]["index.html"]["size"] = original
                instance.round()
                assert json.loads(served("/current.json"))["version"] == 1
                assert 2 in reports[-1]["versions"]
                instructions.update(activate=2)
                approve("publish", 2)
                instance.round()
                assert reports[-1]["active"] == 2
                assert reports[-1]["versions"] == [2]
                assert json.loads(served("/current.json"))["structure"] == "/v2/structure.json"
                assert json.loads(served("/current.json"))["player"] == "/v1/player/player.js"
                assert served("/v1/player/player.js") == first["player/player.js"].decode()
                assert not (cms_site / "v1" / "site style.css").exists()
                online = False
                previous_ca = ca.read_bytes()
                caddy.terminate()
                caddy.wait(timeout=10)
                caddy = start_web()
                wait_for_web()
                assert ca.read_bytes() == previous_ca
                instance = agent.Agent(config)
                assert instance.run(once=True) == 1
                assert json.loads(served("/current.json"))["version"] == 2
                assert "Second CMS page" in served("/v2/layers/8.json")
                online = True
                requested.clear()
                instructions.update(deliver={"version": 1, "contentHash": versions[1]["contentHash"]}, activate=1)
                instance.round()
                assert json.loads(served("/current.json"))["version"] == 2
                approve("publish", 1)
                instance.round()
                assert "manifest/1" in requested
                assert "file/" + versions[1]["files"]["player/player.js"]["sha256"] not in requested
                assert json.loads(served("/current.json"))["version"] == 1
                assert served("/v1/site%20style.css") == first["site style.css"].decode()
                assert reports[-1]["versions"] == [1]
                assert not (cms_site / "v2").exists()
        finally:
            caddy.terminate()
            caddy.wait(timeout=10)
            hub.shutdown()
    print("PASS CMS HTTPS: verified activation, one active cache, shared assets, restart offline and rollback by refetch.")


if __name__ == "__main__":
    main()
