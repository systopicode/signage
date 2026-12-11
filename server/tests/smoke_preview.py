"""Exercise the CMS launch and isolated preview via two real HTTPS hosts."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from smoke_https import free_port

SERVER = Path(__file__).resolve().parents[1]
CMS = "cms.example.test"
PREVIEW = "preview.signage.test"


def main():
    with tempfile.TemporaryDirectory(prefix="fluxo-preview-smoke-") as work:
        root = Path(work)
        cms_port, preview_port, backend_port = free_port(), free_port(), free_port()
        cms_origin = f"https://{CMS}:{cms_port}"
        preview_origin = f"https://{PREVIEW}:{preview_port}"
        version = root / "fixture" / "v2"
        inherited = root / "fixture" / "v1"
        loader = (SERVER.parent / "public/player/index.html").read_bytes()
        player = (SERVER.parent / "public/player/player.js").read_bytes()
        layer = json.dumps({"body": "<h1>Isolated Player fixture</h1><a href='/details/'>Details</a>"})
        details = json.dumps({"body": "<h1>Preview details</h1>"})
        structure = {
            "start": "/lobby/", "urls": {"/lobby/": 8, "/details/": 9},
            "pages": {"8": {"layer": "/v2/layers/8.json"}, "9": {"layer": "/v2/layers/9.json"}},
            "players": {"lobby": {"url": "/lobby/", "pages": [8, 9]}},
            "assets": {"css": ["/v2/fixture.css"], "js": ["/v2/fixture.js"], "meta": []},
        }
        script = """
        document.documentElement.dataset.previewCookie = document.cookie || 'empty';
        fetch(CMS_ORIGIN + '/site/admin-fixture', {credentials: 'include'}).then(
            () => document.documentElement.dataset.cmsFetch = 'allowed',
            () => document.documentElement.dataset.cmsFetch = 'blocked'
        );
        """.replace("CMS_ORIGIN", json.dumps(cms_origin))
        files = {
            "index.html": (2, loader), "player/index.html": (2, loader), "player/player.js": (1, player),
            "structure.json": (2, json.dumps(structure).encode()), "layers/8.json": (2, layer.encode()),
            "layers/9.json": (2, details.encode()), "fixture.css": (2, b"h1 { color: navy; }"),
            "fixture.js": (2, script.encode()), "video.mp4": (2, b"fixture-media"),
        }
        for name, (folder, data) in files.items():
            destination = (version if folder == 2 else inherited) / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        (inherited / "source.json").write_text("private build input")
        (inherited / "video.mp4").write_bytes(b"incorrect version")
        (version / "manifest.json").write_text(json.dumps({
            "format": 2, "version": 2,
            "files": {name: {"v": folder, "size": len(data)} for name, (folder, data) in files.items()},
        }))
        # The second version exists for the signature scope test.
        other_version = root / "fixture" / "v3"
        other_version.mkdir()
        (other_version / "manifest.json").write_text('{"format":2,"version":3,"files":{}}')
        preview_config = (SERVER / "caddy/preview.Caddyfile").read_text()
        config = root / "Caddyfile"
        config.write_text(
            "{\n admin off\n skip_install_trust\n auto_https disable_redirects\n}\n"
            f"{cms_origin} {{\n tls internal\n reverse_proxy 127.0.0.1:{backend_port}\n}}\n"
            + preview_config.replace("preview.example.net {", preview_origin + " {\n tls internal")
            .replace("path /signage/preview/*", "path /site/signage/preview/*")
            .replace("127.0.0.1:8080", f"127.0.0.1:{backend_port}")
        )
        php_env = os.environ | {
            "SIGNAGE_PREVIEW_ORIGIN": preview_origin,
            "SIGNAGE_PREVIEW_SIGNING_KEY": os.urandom(32).hex(),
            "PREVIEW_FIXTURE_DATA": str(root),
        }
        with (root / "php.log").open("wb") as php_log, (root / "caddy.log").open("wb") as caddy_log:
            php = subprocess.Popen(
                [shutil.which("php") or "php", "-S", f"127.0.0.1:{backend_port}", str(SERVER / "tests/preview-fixture.php")],
                env=php_env,
                stdout=php_log, stderr=php_log,
            )
            caddy = subprocess.Popen(
                [shutil.which("caddy") or "caddy", "run", "--adapter", "caddyfile", "--config", str(config)],
                env=os.environ | {"XDG_DATA_HOME": str(root / "tls"), "XDG_CONFIG_HOME": str(root / "config")},
                stdout=caddy_log, stderr=caddy_log,
            )
        ca = root / "tls/caddy/pki/authorities/local/root.crt"

        def request(url, *args):
            response = subprocess.run(
                ["curl", "--noproxy", "*", "--silent", "--show-error", "--max-time", "5", "--cacert", str(ca),
                 "--resolve", f"{CMS}:{cms_port}:127.0.0.1", "--resolve", f"{PREVIEW}:{preview_port}:127.0.0.1",
                 "--dump-header", "-", "--output", str(root / "body"), *args, url],
                check=True, capture_output=True, text=True,
            )
            status = re.search(r"^HTTP/[\d.]+ (\d{3})", response.stdout, re.M)
            return int(status[1]), response.stdout, (root / "body").read_bytes()

        try:
            for _ in range(60):
                if caddy.poll() is not None or php.poll() is not None:
                    raise RuntimeError((root / "caddy.log").read_text() + (root / "php.log").read_text())
                if ca.is_file():
                    try:
                        if request(cms_origin + "/site/login-fixture")[0] == 200:
                            break
                    except subprocess.CalledProcessError:
                        pass
                time.sleep(0.1)
            else:
                raise RuntimeError("The TLS preview fixture did not start.")
            launch = cms_origin + "/site/signage/preview/1/2/player/?key=lobby"
            assert request(launch)[0] == 403
            assert request(launch, "--cookie", "cms_session=viewer")[0] == 403
            code, headers, body = request(launch, "--cookie", "cms_session=editor")
            assert code == 302 and body == b"" and "referrer-policy: no-referrer" in headers.lower()
            link = re.search(r"^Location: (.+)\r?$", headers, re.I | re.M)[1].strip()
            assert link.startswith(preview_origin + "/site/signage/preview/1/2/") and link.endswith("?key=lobby")
            base = link.split("player/?", 1)[0]
            assert request(preview_origin + "/site/admin-fixture", "--cookie", "cms_session=editor")[0] == 404
            assert request(launch.replace(cms_origin, preview_origin))[0] == 403
            assert request(link.replace(preview_origin, cms_origin), "--cookie", "cms_session=editor")[0] == 404
            assert request(base.replace("/1/2/", "/1/3/") + "player/")[0] == 403
            assert request(base.replace(re.search(r"/(\d+)\.", base)[1], "1", 1) + "player/")[0] == 403
            expired = subprocess.check_output(
                ["php", "-r", r"""require $argv[1];
                echo \Systopic\Signage\Preview\Access::load()->link('/site/signage/preview/1/2/', time() - 1801);""",
                 str(SERVER.parent / "src/Preview/Access.php")],
                env=php_env, text=True,
            )
            assert request(expired)[0] == 403
            assert request(base + "player/", "--request", "POST")[0] == 405
            code, headers, body = request(link, "--cookie", "cms_session=editor",
                                          "--header", "Authorization: Bearer fixture")
            assert code == 200 and body == loader
            lower = headers.lower()
            assert "set-cookie:" not in lower and "access-control-allow-origin:" not in lower
            assert "x-fixture-received-credentials: no" in lower
            assert "frame-ancestors 'none'" in lower and "connect-src 'self'" in lower
            current = json.loads(request(base + "current.json")[2])
            assert current["player"].endswith("/v1/player/player.js")
            assert current["structure"].startswith(urlsplit(base).path)
            assert request(preview_origin + current["player"])[2] == player
            assert request(base + "v1/source.json")[0] == 404
            assert request(base + "v1/video.mp4")[0] == 404
            assert request(base + "v2/video.mp4", "--range", "0-6")[::2] == (206, b"fixture")
            if os.environ.get("CHROME_BIN"):
                subprocess.run(
                    ["node", str(SERVER / "tests/preview-browser.mjs")],
                    env=os.environ | {
                        "PREVIEW_FIXTURE_CMS": cms_origin, "PREVIEW_FIXTURE_ORIGIN": preview_origin,
                        "PREVIEW_FIXTURE_CA": str(ca),
                    },
                    check=True, timeout=90,
                )
        finally:
            for process in (php, caddy):
                process.terminate()
                process.wait(timeout=10)
        print("PASS isolated HTTPS preview: CMS role, signed version scope, cookie/CORS isolation, manifest assets and video ranges.")


if __name__ == "__main__":
    main()
