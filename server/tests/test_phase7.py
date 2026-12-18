"""Regression coverage for the CMS manifest boundary on the two server paths."""
import hashlib
import importlib.util
import io
import json
import tempfile
import time
from unittest.mock import patch
import unittest
from pathlib import Path

from fluxo import __version__
from fluxo.media import active_version, publish

SERVER = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("signage_agent", SERVER / "agent/signage-agent.py")
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


def assets(version, label):
    loader = (SERVER.parent / "public/player/index.html").read_bytes()
    script = (SERVER.parent / "public/player/player.js").read_bytes()
    base = f"/v{version}/"
    structure = {
        "start": "/lobby/",
        "urls": {"/lobby/": 8, "/other/": 9},
        "pages": {"8": {"layer": base + "layers/8.json"}, "9": {"layer": base + "layers/9.json"}},
        "players": {"lobby": {"url": "/lobby/", "pages": [8]}, "unassigned": {"url": None, "pages": []}},
        "assets": {"css": [base + "site%20style.css?v=1"], "js": [], "meta": []},
    }
    return {
        "index.html": loader, "player/index.html": loader, "player/player.js": script,
        "structure.json": json.dumps(structure).encode(),
        "layers/8.json": json.dumps({"body": f"<p>{label}</p>"}).encode(),
        "layers/9.json": b'{"body":"<p>Other Player</p>"}', "site style.css": b"body{color:navy}",
    }


def manifest(version, files):
    return {"format": 2, "version": version, "contentHash": "fixture",
            "files": {name: {"v": version, "sha256": hashlib.sha256(body).hexdigest(),
                             "size": len(body)} for name, body in files.items()}}


class Phase7Test(unittest.TestCase):
    def test_regular_server_with_a_project_key_refuses_unsigned_content(self):
        with tempfile.TemporaryDirectory() as work:
            instance=agent.Agent({"hub":"https://localhost/", "key":"fixture", "data":work, "require_approval":True})
            instance.report=lambda:{"activate":1, "deliver":{"version":1}}
            with patch.object(instance,"stage") as stage, patch.object(instance,"activate") as activate:
                instance.round()
                stage.assert_not_called()
                activate.assert_not_called()

    def test_signed_publication_is_bound_and_cannot_replay(self):
        import base64, subprocess
        from fluxo import approval
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            instance=agent.Agent({"hub":"https://127.0.0.1/","key":"fixture","data":work,"content_only":True})
            key=root/"key.pem"
            subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",key],check=True)
            public=subprocess.check_output(["openssl","pkey","-in",key,"-pubout","-outform","DER"])
            (root/"approval.pub").write_text(public[-32:].hex())
            self.enterContext(patch.object(approval,"PUBLIC",root/"approval.pub"))
            files=assets(1,"Approved")
            doc=manifest(1,files)
            doc["contentHash"]=agent.content_hash(doc["files"])
            bodies={hashlib.sha256(v).hexdigest():v for v in files.values()}
            class Response(io.BytesIO):
                status=200
            def request(call,**_):
                kind,value=call.split("/")
                return Response(json.dumps(doc).encode() if kind=="manifest" else bodies[value])
            instance.request=request
            instance.maybe_report=lambda:None
            now=int(time.time())
            def proof(**values):
                row=dict(purpose="signage.publication",action="publish",actor=5,version=1,
                         target=hashlib.sha256(b"fixture").hexdigest(),contentHash=doc["contentHash"],
                         issued=now,expires=now+120,id="1"*32)
                body=json.dumps(row|values).encode()
                (root/"body").write_bytes(b"fluxo-approval-v1\n"+body)
                sig=subprocess.check_output(["openssl","pkeyutl","-sign","-rawin","-inkey",key,"-in",root/"body"])
                return {"publicationApproval":{"payload":base64.b64encode(body).decode(),"approval":sig.hex()}}
            self.assertFalse(instance.approved_publication({"activate":1}))
            for bad in (proof(target="a"*64),proof(expires=now-1),proof(contentHash="3"*64)):
                with self.assertRaises(agent.HubError):
                    instance.approved_publication(bad)
            self.assertIsNone(instance.active())
            good=proof()
            self.assertTrue(instance.approved_publication(good))
            self.assertEqual(instance.active(),1)
            self.assertFalse(instance.approved_publication(good))
            with self.assertRaises(agent.HubError):
                instance.approved_publication(proof(issued=now-1,expires=now+30))
            self.assertEqual(instance.active(),1)

    def test_playback_report_accepts_active_manual_key_and_omits_ambiguous_players(self):
        digest = hashlib.sha256(b"lobby").hexdigest()
        manual = {"screenshot_key_hash": digest, "cms_page": "/lobby/", "cms_version": 7, "pointer_visible": False}
        automatic_key = "fx-" + "1" * 28
        automatic = {"pointer_visible": True, "managed_key": automatic_key, "id": "1002", "label": "Foyer"}
        managed, playback = agent.Agent.managed_players({"player_admin": [manual, automatic]}, {digest: "lobby"})
        self.assertEqual(managed, {automatic_key: {"id": "1002", "name": "Foyer"}})
        self.assertIs(playback["lobby"]["pointer_visible"], False)
        self.assertIs(playback[automatic_key]["pointer_visible"], True)
        self.assertEqual((playback["lobby"]["url"], playback["lobby"]["version"]), ("/lobby/", 7))
        self.assertEqual(agent.Agent.managed_players({"player_admin": [manual]}, {}), ({}, {}))
        self.assertEqual(agent.Agent.managed_players({"player_admin": [manual, manual]}, {digest: "lobby"}), ({}, {}))

    def test_screenshot_routes_require_an_active_key_and_a_unique_verified_player(self):
        digest = hashlib.sha256(b"lobby").hexdigest()
        player = {"id": "1002", "settings_id": "1002", "screenshot_key_hash": digest}
        report = {"lan_mode": "isoliert", "device_id": "1001", "updated_at": time.time(),
                  "player_admin": [player, {"id": "1003", "settings_id": "1003", "screenshot_key_hash": "0"*64}]}
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "device.json"
            instance = agent.Agent({"hub": "https://127.0.0.1/", "key": "fixture",
                                    "data": work, "content_only": True})
            with patch.object(agent, "DEVICE_REPORT", path), patch.object(instance, "player_keys", return_value={"lobby"}):
                path.write_text(json.dumps(report))
                self.assertEqual(instance.screenshot_routes(instance.local_status(), {digest: "lobby"}), {"server": "1001", "players": {digest: "1002"}})
                path.write_text(json.dumps(report | {"player_admin": [player, player | {"id": "1003", "settings_id": "1003"}]}))
                self.assertEqual(instance.screenshot_routes(instance.local_status(), {digest: "lobby"}), {"server": "1001", "players": {}})
                path.write_text(json.dumps(report | {"updated_at": time.time() - 150}))
                self.assertIsNone(instance.local_status())

    def test_customer_network_reports_only_server_metrics(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "device.json"
            path.write_text(json.dumps({"lan_mode": "kundennetz", "device_id": "1001", "updated_at": time.time(),
                                        "temperatureC": 47, "player_admin": [{"managed_key": "fx-" + "1" * 28}]}))
            instance = agent.Agent({"hub": "https://127.0.0.1/", "key": "fixture",
                                    "data": work, "content_only": True})
            with (patch.object(agent, "DEVICE_REPORT", path),
                  patch.object(instance, "request", return_value=io.StringIO("{}")) as request):
                instance.report()
            report = request.call_args.args[1]
            self.assertEqual(report["temperatureC"], 47)
            self.assertEqual(report["players"], {})
            self.assertEqual(report["managedPlayers"], {})
            self.assertNotIn("playerHints", report)
            self.assertIsNone(report["screenshotRoutes"])

    def test_appliance_report_reads_active_player_keys_once_and_skips_stale_discovery(self):
        digest = hashlib.sha256(b"lobby").hexdigest()
        local = {"device_id": "1001", "lan_mode": "isoliert", "temperatureC": 47, "player_admin": [
            {"id": "1002", "settings_id": "1002", "screenshot_key_hash": digest,
             "softwareVersion": "0.1.21", "softwarePackage": "DEB", "temperatureC": 53, "disk": {"total": 100, "used": 35, "free": 60}},
        ]}
        device = {"address": "172.27.73.76", "dhcp": True, "label": "fluxo-1003"}
        local.update(vpn_address="10.26.5.12", wireguard="connected")
        local["player_admin"][0]["address"] = "172.27.73.75"
        local["lan_devices"] = [device, device, device | {"label": "fluxo-1001"},
                                device | {"address": "172.27.73.75", "label": "fluxo-1002"},
                                device | {"label": "other"}, device | {"label": "fluxo-1004", "dhcp": False}]
        with tempfile.TemporaryDirectory() as work:
            instance = agent.Agent({"hub": "https://127.0.0.1/", "key": "fixture",
                                    "data": work, "content_only": True})
            replies = [io.StringIO("{}"), io.StringIO("{}")]
            with (patch.object(instance, "local_status", side_effect=[local, None]),
                  patch.object(instance, "player_keys", return_value={"lobby"}) as player_keys,
                  patch.object(instance, "request", side_effect=replies) as request):
                instance.report()
                instance.report()
            player_keys.assert_called_once_with()
            first, second = [call.args[1] for call in request.call_args_list]
            self.assertEqual(first["screenshotRoutes"]["players"], {digest: "1002"})
            self.assertEqual(first["playerHints"], ["fluxo-1003"])
            self.assertNotIn("playerHints", second)
            self.assertEqual(first["managedPlayers"], {})
            self.assertIn("lobby", first["players"])
            self.assertEqual(first["players"]["lobby"]["temperatureC"], 53)
            self.assertEqual(first["players"]["lobby"]["disk"]["used"], 35)
            self.assertEqual(first["wireguard"], "connected")
            self.assertNotIn("wireguard", second)
            self.assertEqual(first["temperatureC"], 47)
            self.assertEqual(first["softwareVersion"], __version__)
            self.assertEqual(second["softwareVersion"], __version__)
            self.assertEqual(first["players"]["lobby"]["softwareVersion"], "0.1.21")
            self.assertEqual(first["players"]["lobby"]["softwarePackage"], "DEB")
            self.assertNotIn("temperatureC", second)
            self.assertIn("used", first["disk"])
            self.assertEqual(second["players"], {})
            self.assertIsNone(second["screenshotRoutes"])

    def test_complete_export_activates_and_bad_export_preserves_active_version(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            content, source = root / "content", root / "source"
            for name, body in (files := assets(7, "Lobby")).items():
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
            record = manifest(7, files)
            (source / "manifest.json").write_text(json.dumps(record))
            (source / "source.json").write_text("private build input")
            (source / "changes.txt").write_text("change log")
            publish(content, source, "lobby-v7")
            publish(content, source, "lobby-v7")
            current = content / "current"
            self.assertEqual(active_version(content), "lobby-v7")
            self.assertEqual(json.loads((current / "current.json").read_text()), {
                "version": 7, "structure": "/v7/structure.json", "player": "/v7/player/player.js",
            })
            self.assertEqual((current / "player/index.html").read_bytes(), files["index.html"])
            self.assertEqual((current / "v7/site style.css").read_bytes(), files["site style.css"])
            self.assertFalse(any(current.rglob("source.json")))
            record["files"]["site style.css"]["v"] = 6
            (source / "manifest.json").write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "Consolidate"):
                publish(content, source, "incomplete", cms_export=True)
            self.assertEqual(active_version(content), "lobby-v7")

    def test_agent_stages_incremental_version_and_keeps_previous_playback(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            legacy = root / "versions"
            legacy.mkdir()
            (legacy / "older-export").write_text("already at the site")
            instance = agent.Agent({"hub": "http://127.0.0.1/", "key": "fixture", "data": work})
            self.assertTrue((legacy / "older-export").is_file())
            one, two = assets(1, "First"), assets(2, "Second")
            v1, v2 = manifest(1, one), manifest(2, two)
            v2["files"]["player/player.js"]["v"] = 1
            invalid = manifest(3, assets(3, "Unverified"))
            invalid["files"]["index.html"]["sha256"] = "invalid"
            conflict = manifest(4, assets(4, "Conflicting"))
            conflict["files"]["layers/8.json"]["v"] = 1
            payloads = {hashlib.sha256(body).hexdigest(): body for body in [*one.values(), *two.values()]}
            requests = []

            class Response(io.BytesIO):
                status = 200

            def request(call, **_):
                requests.append(call)
                kind, identifier = call.split("/")
                if kind == "manifest":
                    document = {1: v1, 2: v2, 3: invalid, 4: conflict}[int(identifier)]
                    return Response(json.dumps(document).encode())
                return Response(payloads[identifier])

            instance.request = request
            instance.maybe_report = lambda: None
            with self.assertRaisesRegex(agent.HubError, "delivery instruction"):
                instance.stage({"version": 1, "contentHash": "different"})
            self.assertEqual(instance.held(), [])
            instance.stage({"version": 1})
            instance.activate(1)
            requests.clear()
            instance.stage({"version": 2})
            self.assertEqual(instance.active(), 1)
            self.assertNotIn("file/" + v1["files"]["player/player.js"]["sha256"], requests)
            instance.activate(2)
            self.assertEqual(instance.current()["player"], "/v1/player/player.js")
            self.assertEqual(instance.current()["structure"], "/v2/structure.json")
            with self.assertRaises(agent.HubError):
                instance.stage({"version": 3})
            self.assertEqual(instance.active(), 2)
            with self.assertRaisesRegex(agent.HubError, "immutable"):
                instance.stage({"version": 4})
            self.assertEqual((Path(instance.site) / "v1/layers/8.json").read_bytes(), one["layers/8.json"])
            stylesheet = Path(instance.site) / "v1/site style.css"
            stylesheet.write_bytes(b"x" * len(one["site style.css"]))
            with self.assertRaisesRegex(agent.IncompleteVersion, "site style.css checksum differs"):
                instance.activate(1)
            self.assertEqual(instance.active(), 2)
            stylesheet.write_bytes(b"incomplete")
            with self.assertRaisesRegex(agent.HubError, "site style.css missing or incomplete"):
                instance.activate(1)
            self.assertEqual(instance.active(), 2)
            instance.stage({"version": 1})
            instance.activate(1)
            self.assertEqual(instance.active(), 1)

    def test_agent_bounds_downloads_and_counts_restarted_transfers_once(self):
        class Response(io.BytesIO):
            status = 200

        content = b"fixture media"
        checksum = hashlib.sha256(content).hexdigest()
        with tempfile.TemporaryDirectory() as work:
            instance = agent.Agent({"hub": "https://localhost/", "key": "fixture", "data": work, "content_only": True})
            partial = Path(instance.incoming) / (checksum + ".part")
            instance.maybe_report = lambda: None
            instance.transfer = {"bytesDone": 0}
            with patch.object(instance, "request", return_value=Response(content + b"extra")):
                with self.assertRaisesRegex(agent.HubError, "exceeds its manifest size"):
                    instance.fetch(checksum, len(content))
            self.assertEqual(instance.transfer["bytesDone"], len(content))
            self.assertFalse(partial.exists())
            partial.write_bytes(content[:4])
            instance.transfer = {"bytesDone": 0}
            with patch.object(instance, "request", return_value=Response(content)) as request:
                result = instance.fetch(checksum, len(content))
            request.assert_called_once_with(f"file/{checksum}", headers={"Range": "bytes=4-"}, timeout=120)
            self.assertEqual(Path(result).read_bytes(), content)
            self.assertEqual(instance.transfer["bytesDone"], len(content))

    def test_agent_cleanup_preserves_unmanaged_files(self):
        with tempfile.TemporaryDirectory() as work:
            instance = agent.Agent({"hub": "https://localhost/", "key": "fixture", "data": work, "content_only": True})
            external = Path(work) / "unmanaged"
            external.mkdir()
            retained = external / "retained.txt"
            retained.write_text("keep this file")
            (Path(instance.site) / "v9").symlink_to(external, target_is_directory=True)
            scratch = Path(instance.incoming) / ("a" * 64 + ".part")
            scratch.touch()
            (Path(instance.incoming) / "unmanaged").mkdir()
            instance.tidy({})
            self.assertFalse(scratch.exists())
            self.assertTrue((Path(instance.incoming) / "unmanaged").is_dir())
            self.assertEqual(retained.read_text(), "keep this file")

    def test_production_agent_requires_https_and_has_no_privileged_commands(self):
        with tempfile.TemporaryDirectory() as work:
            for config in ({"hub": "http://localhost/"}, {"hub": "https://localhost/", "insecure": True}):
                with self.assertRaisesRegex(ValueError, "verified HTTPS"):
                    agent.Agent({**config, "key": "fixture", "data": work, "content_only": True})
            instance = agent.Agent({"hub": "https://localhost/", "key": "fixture", "data": work, "content_only": True})
            with patch.object(instance, "system") as system:
                self.assertFalse(instance.execute("reboot", None)[0])
                self.assertFalse(instance.execute("reload", "lobby")[0])
                system.assert_not_called()
            version = assets(1, "Production")
            record = manifest(1, version)
            for name, body in version.items():
                target = Path(instance.site) / "v1" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(body)
            (Path(instance.manifests) / "v1.json").write_text(json.dumps(record))
            instance.activate(1)
            self.assertEqual(instance.current()["version"], 1)
            self.assertTrue(instance.current()["pollOnly"])

    def test_device_commands_expire_and_require_a_valid_target(self):
        with tempfile.TemporaryDirectory() as work:
            instance = agent.Agent({"hub": "https://localhost/", "key": "fixture", "data": work})
            now = int(time.time())
            valid = {"id": 4, "command": "identify", "created": now, "player": "lobby"}
            with patch.object(instance, "execute", return_value=(True, "sent")) as execute:
                instance.carry_out([
                    {**valid, "id": 1, "created": now - 301},
                    {**valid, "id": 2, "created": now + 31},
                    {**valid, "id": 3, "player": []},
                    valid,
                ])
                execute.assert_called_once_with("identify", "lobby", valid)
            self.assertEqual([item["ok"] for item in instance.commands["done"]], [False, False, False, True])

    def test_interrupted_device_command_is_recorded_before_execution_and_not_replayed(self):
        with tempfile.TemporaryDirectory() as work:
            config = {"hub": "https://localhost/", "key": "fixture", "data": work}
            instance = agent.Agent(config)
            command = {"id": 1, "command": "restart", "player": None, "created": int(time.time())}

            def interrupted(*args):
                saved = json.loads(Path(instance.commands_file).read_text())
                self.assertEqual(saved["executed"], [1])
                self.assertIn("Outcome unknown", saved["done"][0]["message"])
                raise InterruptedError()

            with patch.object(instance, "execute", side_effect=interrupted):
                with self.assertRaises(InterruptedError):
                    instance.carry_out([command])
            restarted = agent.Agent(config)
            with patch.object(restarted, "execute") as execute:
                restarted.carry_out([command])
                execute.assert_not_called()
            self.assertFalse(restarted.commands["done"][0]["ok"])

    def test_agent_materializes_only_managed_page_loader_folders(self):
        with tempfile.TemporaryDirectory() as work:
            instance = agent.Agent({"hub": "https://localhost/", "key": "fixture", "data": work})
            root, site = Path(work), Path(instance.site)
            external = root / "unmanaged"
            external.mkdir()
            (external / "index.html").write_text("unmanaged")
            (site / "linked").symlink_to(external, target_is_directory=True)
            (site / "v1").mkdir()
            loader = site / "index.html"
            loader.write_text("loader")
            structure = site / "v1/structure.json"
            structure.write_text(json.dumps({"client": {"scripts": []}, "urls": {
                "/foyer/erste%20seite/": 1, "/status/": 2, "/linked/": 3,
            }}))
            instance.page_loaders({"structure.json": {"v": 1}})
            self.assertEqual((site / "foyer/erste seite/index.html").read_text(), "loader")
            self.assertEqual((external / "index.html").read_text(), "unmanaged")
            self.assertFalse((site / "status").exists())
            structure.write_text(json.dumps({"client": {"scripts": []}, "urls": {"/foyer/": 1}}))
            instance.page_loaders({"structure.json": {"v": 1}})
            self.assertFalse((site / "foyer/erste seite").exists())
            self.assertEqual((site / "foyer/index.html").read_text(), "loader")

    def test_appliance_keeps_active_pointer_if_new_content_cannot_be_synced(self):
        with tempfile.TemporaryDirectory() as work:
            instance = agent.Agent({"hub": "https://localhost/", "key": "fixture", "data": work, "content_only": True})
            for number in (1, 2):
                files = assets(number, f"Version {number}")
                for name, body in files.items():
                    path = Path(instance.site) / f"v{number}" / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(body)
                (Path(instance.manifests) / f"v{number}.json").write_text(json.dumps(manifest(number, files)))
            instance.activate(1)
            with patch.object(agent, "sync_published", side_effect=OSError("storage fixture")):
                with self.assertRaises(OSError):
                    instance.activate(2)
            self.assertEqual(instance.active(), 1)
            instance.activate(2)
            self.assertEqual(instance.active(), 2)
