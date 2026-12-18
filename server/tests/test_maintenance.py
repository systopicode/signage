"""Regression tests for the SSH update and its filesystem rollback."""
import hashlib
import importlib.util
import io
import json
import shutil
import ssl
import subprocess
import tarfile
import time
import tempfile
import unittest
import zipfile
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fluxo import cms, diagnostics, host, release
from fluxo.config import Site

SERVER = Path(__file__).resolve().parents[1]
PLAYER = SERVER.parent / "player"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MaintenanceTest(unittest.TestCase):
    def test_android_admin_migration(self):
        update = load("update_player", PLAYER / "update-player.py")
        with patch.object(update, "output", return_value="no owners") as owners:
            update.check_admin_migration(75, 76, ("adb",), None)
            owners.assert_not_called()
            with self.assertRaisesRegex(ValueError, "managed migration"):
                update.check_admin_migration(72, 75, ("adb",), None)
            owners.return_value = "admin=systems.fluxo.player/.FluxoDeviceAdmin,DeviceOwner"
            update.check_admin_migration(72, 75, ("adb",), None)

    def test_pairing_confirms_the_server_before_saving_and_supports_the_legacy_reply(self):
        link = "https://cms.example/signage/hub/v1/#7-" + "a" * 48
        key = "fixture-device-key"
        for reply, verifies, saves in (
            ({"key": key, "protocol": 1, "server": {"id": 7}}, False, True),
            ({"key": key}, True, True),
            ({"key": key, "protocol": 1, "server": {"id": 7, "controlKey":"a"*64}}, False, True),
            ({"key": key, "protocol": 1, "server": {"id": 8}}, False, False),
        ):
            with self.subTest(reply=reply):
                opener = SimpleNamespace(open=lambda *_a, **_kw: io.BytesIO(json.dumps(reply).encode()))
                with (tempfile.TemporaryDirectory() as work,
                      patch.object(host, "CMS_PAIRED_CONFIG", Path(work)/"agent.json"),
                      patch.object(cms, "pairing_lock", nullcontext),
                      patch.object(cms, "registered_config", return_value=None),
                      patch.object(cms.urllib.request, "build_opener", return_value=opener),
                      patch.object(cms, "verify_hub", return_value={"id": 7}) as verify,
                      patch.object(cms, "atomic_write") as write):
                    if saves:
                        self.assertEqual(cms.pair_browser(link), {"connected": True})
                        self.assertEqual(json.loads(write.call_args.args[1])["key"], key)
                        self.assertEqual(cms.maintenance.control().get("key"), reply.get("server", {}).get("controlKey"))
                    else:
                        with self.assertRaisesRegex(cms.PairingError, "different SERVER"):
                            cms.pair_browser(link)
                        write.assert_not_called()
                    self.assertEqual(verify.called, verifies)

    def test_player_setup_installs_only_the_verified_apk_snapshot(self):
        setup = load("setup_player", PLAYER / "setup-player.py")
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "fixture.apk"
            approved = b"Approved APK fixture"
            source.write_bytes(approved)
            expected = hashlib.sha256(approved).hexdigest()
            with setup.verified_apk(source, expected.upper()) as (snapshot, used_hash):
                self.assertEqual(used_hash, expected)
                self.assertNotEqual(snapshot, source)
                source.write_bytes(b"Replacement fixture")
                self.assertEqual(snapshot.read_bytes(), approved)
            self.assertFalse(snapshot.exists())
            with self.assertRaisesRegex(ValueError, "does not match"):
                with setup.verified_apk(source, expected):
                    self.fail("Unapproved bytes reached the installer")
            with self.assertRaisesRegex(ValueError, "64-character"):
                with setup.verified_apk(source, ""):
                    self.fail("APK approval was optional")
            new_hash = hashlib.sha256(source.read_bytes()).hexdigest()
            with setup.verified_apk(source, expected, reapprove=lambda: new_hash) as (snapshot, used_hash):
                self.assertEqual(used_hash, new_hash)
                self.assertEqual(snapshot.read_bytes(), b"Replacement fixture")

    def test_setup_verifies_settings_on_the_status_hostname_and_separate_port(self):
        setup = load("setup_player", PLAYER / "setup-player.py")
        report = {"lan_mode": "isoliert", "updated_at": time.time(), "player_settings_port": 8443,
                  "player_admin": [{"address": "172.27.73.194", "id": "1002",
                                    "label": "Office", "settings_id": "1002"}]}
        for name in ("fluxo-1001.local", "dekarium.local"):
            with self.subTest(name=name):
                status_url = f"https://{name}/config/"
                expected = f"https://{name}:8443/1002/config/"
                with patch.object(setup, "request_site", side_effect=[
                    ({"Location": expected}, b""),
                    ({}, b'<form method="post" action="./login">'),
                    ({}, b"body {}"),
                ]) as requests:
                    url = setup.verify_settings(status_url, None, "172.27.73.194", report)
                self.assertEqual(url, expected)
                self.assertEqual([call.args[0] for call in requests.call_args_list],
                                 [f"https://{name}/1002/config",
                                  expected, expected + "player-ui.css"])
        with patch.object(setup, "request_site", side_effect=[
            ({"Location": "https://fluxo-1001.local:8443/1002/config/"}, b""),
            ({}, b"Something other than the Player login"),
        ]):
            with self.assertRaisesRegex(ValueError, "--verify-only"):
                setup.verify_settings("https://fluxo-1001.local/config/", None, "172.27.73.194", report)

    def test_handover_uses_the_server_config_password_field(self):
        setup = load("setup_player", PLAYER / "setup-player.py")
        url = "https://fluxo-1001.local/config/"
        page = b'<label>Server password<input name="password" type="password"></label>'
        report = {"player_settings_port": 8443}
        with patch.object(setup, "request_site", side_effect=[
            ({}, page),
            ({"Set-Cookie": "__Secure-fluxo-server-config=" + "a" * 43 + "; Secure"}, b""),
            ({}, json.dumps(report).encode()),
            ({}, b""),
        ]) as requests, patch.object(setup.sys.stdin, "isatty", return_value=True), \
                patch.object(setup.getpass, "getpass", return_value="A password +&"):
            self.assertEqual(setup.settings_report(url, None), (report, "https://fluxo-1001.local:8443"))
        self.assertEqual(requests.call_args_list[1].kwargs["form"], "password=A+password+%2B%26")
        self.assertEqual(requests.call_args_list[-1].args[0], "https://fluxo-1001.local:8443/config/logout")

    def test_handover_requires_offline_access_active_content_and_recent_player_contact(self):
        setup = load("setup_player", PLAYER / "setup-player.py")
        status_url = "https://fluxo-1001.local/config/"
        address = "172.27.73.194"
        now = time.time()
        report = {"updated_at": now, "wireguard": "disconnected", "content_version": "CMS v2",
                  "player_admin": [{"id": "1002", "address": address}],
                  "player_contacts": [{"id": "1002", "last_seen": now - 2}]}
        with (patch.object(setup, "settings_report", return_value=(report, None)),
              patch.object(setup, "verify_settings") as verify):
            for wrong, message in (({"wireguard": "connected"}, "Disconnect WAN"),
                                   ({"content_version": None}, "Activate"),
                                   ({"player_contacts": [{"id": "1002", "last_seen": now - 121}]}, "checked in")):
                with self.subTest(wrong=wrong), patch.dict(report, wrong), self.assertRaisesRegex(ValueError, message):
                    setup.verify_handover(status_url, None, address)
            verify.assert_not_called()
            setup.verify_handover(status_url, None, address)
            verify.assert_called_once_with(status_url, None, address, report)

    def test_repeated_android_setup_checks_the_installed_project_before_install(self):
        setup = load("setup_player", PLAYER / "setup-player.py")
        host, digest, key = "fluxo-1001.local", "a"*64, "b"*64
        adb = ("adb", "-s", "fixture")
        for old_host, old_digest, old_key in [(host, digest, key), (host, digest, "c"*64),
                                               (host, "c"*64, key), ("fluxo-1003.local", digest, key)]:
            def read(*cmd):
                if "list" in cmd:
                    return ("package:" + setup.PACKAGE).encode()
                if "path" in cmd:
                    return b"package:/data/app/base.apk"
                self.assertIn("pull", cmd)
                with zipfile.ZipFile(cmd[-1], "w") as archive:
                    archive.writestr("assets/approval-key.txt", old_key)
                    archive.writestr("assets/site-import.txt", old_host + " " + old_digest)
            with self.subTest(old_host=old_host, old_key=old_key, old_digest=old_digest), \
                    patch.object(setup, "run", side_effect=read):
                if (old_host, old_digest, old_key) == (host, digest, key):
                    setup.check_installed_site(adb, host, digest, key)
                else:
                    with self.assertRaisesRegex(ValueError, "Nothing was installed"):
                        setup.check_installed_site(adb, host, digest, key)
        for replies in ([b"Error"], [("package:" + setup.PACKAGE).encode(), b""]):
            with patch.object(setup, "run", side_effect=replies), self.assertRaises(ValueError):
                setup.check_installed_site(adb, host, digest, key)

    def test_second_player_reuses_the_approved_apk_and_registers_in_one_ssh_call(self):
        setup = load("setup_player", PLAYER / "setup-player.py")
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            apk = folder / "release.apk"
            with zipfile.ZipFile(apk, "w") as archive:
                archive.writestr("classes.dex", b"approved package")
                archive.writestr("assets/site-bundled.txt", "fluxo-1001.local " + hashlib.sha256(b"fixture certificate").hexdigest())
                archive.writestr("assets/approval-key.txt", "a" * 64)
            tls = SimpleNamespace(get_ca_certs=lambda binary_form: [b"fixture certificate"])
            with self.assertRaisesRegex(ValueError, "SERVER name"):
                setup.check_site_import(apk, "fluxo-1002.local", hashlib.sha256(b"fixture certificate").hexdigest(), False, "a"*64)
            digest = hashlib.sha256(apk.read_bytes()).hexdigest()
            defaults = {"server": "fluxo-1001", "apk": str(apk.resolve()), "apk_sha256": digest}
            (folder / "setup.json").write_text(json.dumps(defaults))
            status_url = "https://fluxo-1001.local/config/"
            with patch.object(setup.sys, "argv", ["setup-player.py", "--ca-directory", work,
                                                  "--apk", str(apk), "--adb", "adb"]), \
                    patch.object(setup, "site_identity", return_value=("fluxo-1001", tls)), \
                    patch.object(setup, "select_status_url", return_value=status_url), \
                    patch.object(setup, "settings_report", return_value=({}, "https://fluxo-1001.local:8443")), \
                    patch.object(setup, "request_site"), patch.object(setup, "prepare_office"), patch.object(setup, "ensure_host_tools"), \
                    patch.object(setup, "authorized_devices", return_value=["orbsmart"]), \
                    patch.object(setup, "known_addresses", return_value=["172.27.73.195"]), \
                    patch.object(setup, "office_ca", return_value=(None, None)), \
                    patch.object(setup, "profile", return_value=("profile", "a" * 64, "fixture-code")) as profile, \
                    patch.object(setup, "install_profile"), patch.object(setup, "subprocess") as transport, \
                    patch.object(setup, "run", side_effect=lambda *cmd: b"" if "packages" in cmd else
                                 b"systems.fluxo.player/admin DeviceOwner") as adb, \
                    patch.object(setup, "wait_for_player_report"), patch.object(setup, "verify_settings") as verify, \
                    patch.object(setup, "open_status") as browser, patch.object(setup, "choose") as ask:
                with patch.object(setup, "read_remote", side_effect=['{"lan_mode":"isoliert","player_settings_port":8443}', "a"*64]):
                    setup.main()
                    transport.run.assert_not_called()
                    browser.assert_called_once_with(status_url)
                transport.run.reset_mock()
                browser.reset_mock()
                with patch.object(setup, "read_remote", side_effect=['{"player_settings_port":8443}', "a"*64]):
                    setup.main()
            ask.assert_not_called()
            self.assertEqual(profile.call_args.args[-4:], ("fluxo-1001", hashlib.sha256(b"fixture certificate").hexdigest(), False, b"fixture certificate"))
            self.assertIn("packages", adb.call_args_list[0].args)
            self.assertIn("install", adb.call_args_list[1].args)
            transport.run.assert_called_once()
            self.assertIn("register-player 172.27.73.195", transport.run.call_args.args[0][-1])
            self.assertIn("systemctl start fluxo-status.service", transport.run.call_args.args[0][-1])
            self.assertEqual(verify.call_args.args[2], "172.27.73.195")
            browser.assert_called_once_with(status_url)

    def test_remote_player_update_rejects_unauthenticated_adb(self):
        update = load("update_player", PLAYER / "update-player.py")
        with patch.object(update, "output", side_effect=["device", "0"]) as command:
            with self.assertRaisesRegex(ValueError, "authenticated ADB"):
                update.check_update(SimpleNamespace(), ("ssh", "fluxo-1001", "adb", "-s", "fixture"), True)
            self.assertEqual(command.call_count, 2)

    def test_player_update_preserves_site_trust(self):
        update = load("update_player", PLAYER / "update-player.py")
        resources = """    resource 0x7f090000 raw/fluxo_site_ca
      () (file) res/short.der
    resource 0x7f0d0002 xml/network_security
      () (file) res/short.xml type=XML
"""
        tree = """          A: includeSubdomains=false
            T: 'fluxo-1001.local'
              A: src=@0x7f090000
"""
        with tempfile.TemporaryDirectory() as work:
            site = Path(work) / "site.apk"
            generic = Path(work) / "generic.apk"
            with zipfile.ZipFile(generic, "w") as archive:
                archive.writestr("classes.dex", b"fixture")
            with zipfile.ZipFile(site, "w") as archive:
                archive.writestr("res/short.der", b"fixture certificate")
                archive.writestr("assets/approval-key.txt", "a" * 64)

            def read(*command):
                if command[-1] == "/etc/fluxo-approval.pub":
                    return server_key
                if command[:2] == ("ssh", "fluxo-1001"):
                    return "-----BEGIN CERTIFICATE-----\nZml4dHVyZSBjZXJ0aWZpY2F0ZQ==\n-----END CERTIFICATE-----\n"
                if command[-1] == str(generic):
                    return ""
                return resources if command[2] == "resources" else tree

            with patch.object(update, "output", side_effect=read):
                self.assertEqual(update.site_trust("aapt2", site)[0], "fluxo-1001.local")
                with self.assertRaisesRegex(ValueError, "must keep the private HTTPS trust"):
                    update.verify_site_trust("aapt2", site, generic, None)
                with self.assertRaisesRegex(ValueError, "setup or --via"):
                    update.verify_site_trust("aapt2", generic, site, None)
                server_key = "b" * 64
                with self.assertRaisesRegex(ValueError, "project key does not match"):
                    update.verify_site_trust("aapt2", generic, site, ([], "fluxo-1001", "fixture"))
                server_key = "a" * 64
                self.assertEqual(update.verify_site_trust("aapt2", generic, site, ([], "fluxo-1001", "fixture"))[0],
                                 "fluxo-1001.local")

    def test_import_only_site_must_match_before_install_and_during_update(self):
        setup = load("setup_player", PLAYER / "setup-player.py")
        update = load("update_player", PLAYER / "update-player.py")
        host = "fluxo-1001.local"
        digest = "a" * 64
        with tempfile.TemporaryDirectory() as work:
            apk = Path(work) / "import.apk"
            generic = Path(work) / "generic.apk"
            with zipfile.ZipFile(apk, "w") as archive:
                archive.writestr("assets/site-import.txt", host + " " + digest)
                archive.writestr("assets/approval-key.txt", "a" * 64)
            with zipfile.ZipFile(generic, "w") as archive:
                archive.writestr("classes.dex", b"fixture")
            setup.check_site_import(apk, host, digest, True, "a"*64)
            with self.assertRaisesRegex(ValueError, "project approval key"):
                setup.check_site_import(apk, host, digest, True, "b"*64)
            with self.assertRaises(ValueError):
                setup.check_site_import(generic, host, digest, False, "a"*64)
            with zipfile.ZipFile(generic, "a") as archive:
                archive.writestr("assets/approval-key.txt", "b" * 64)
            with patch.object(update, "site_trust", return_value=(host,digest)):
                with self.assertRaisesRegex(ValueError,"changed approval key"):
                    update.verify_site_trust("aapt2",apk,generic,None)
            for args in [(apk, host, "b" * 64), (apk, "fluxo-1002.local", digest), (generic, host, digest)]:
                with self.assertRaises(ValueError):
                    setup.check_site_import(*args, True, "a"*64)
            resources = "    resource 0x7f0d0002 xml/network_security\n      () (file) res/short.xml type=XML"
            tree = """          A: includeSubdomains=false
            T: 'fluxo-1001.local'
              A: src="user"
            E: pin-set (line=10)
"""
            def read(*command):
                return resources if command[2] == "resources" else tree
            with patch.object(update, "output", side_effect=read):
                self.assertEqual(update.verify_site_trust("aapt2", apk, apk, None), (host, digest, "import"))
                for old, new in [(generic, apk), (apk, generic)]:
                    with self.assertRaises(ValueError):
                        update.verify_site_trust("aapt2", old, new, None)

    def test_player_update_waits_for_existing_cms_playback(self):
        update = load("update_player", PLAYER / "update-player.py")
        contact = {"id": "1002", "last_seen": 120}
        pending = {"player_contacts": [contact], "player_admin": [{"id": "1002"}]}
        playing = {"player_contacts": [contact], "player_admin": [{"id": "1002", "cms_page": "/island/"}]}
        with (patch.object(update, "output", side_effect=[json.dumps(pending), json.dumps(playing)]) as status,
              patch.object(update.time, "sleep")):
            update.wait_for_player_contact(([], "fluxo-1001", "fixture"), "1002", 120, True)
            self.assertEqual(status.call_count, 2)

    def test_server_status_checks_the_configured_content_event_route(self):
        site = Site("1001", "Fixture", "", "eth0", "eth1", "isoliert", "172.27.73.1/24")
        with tempfile.TemporaryDirectory() as work, patch.object(host, "CONFIG", Path(work)):
            keys = {"token": "token-fixture", "api": "api-fixture"}
            (host.CONFIG / "relay.json").write_text(host.relay_config(site, keys))
            caddyfile = host.CONFIG / "Caddyfile"
            caddyfile.write_text(host.caddy_config(site, relay_secret=keys["token"]))
            self.assertTrue(diagnostics.caddy_matches(site))
            caddyfile.write_text(host.caddy_config(site))
            self.assertFalse(diagnostics.caddy_matches(site))

    def test_remote_player_update_uses_only_a_unique_fresh_registration(self):
        update = load("update_player", PLAYER / "update-player.py")
        status = {"updated_at": 200, "lan_mode": "isoliert",
                  "player_admin": [{"id": "1002", "address": "172.27.73.194"}]}
        with patch.object(update, "output", side_effect=lambda *args: json.dumps(status)), \
                patch.object(update.time, "time", return_value=210):
            self.assertEqual(update.registered_address(["ssh", "fluxo-1001"], "1002"), "172.27.73.194")
            status["player_admin"].append({"id": "1002", "address": "172.27.73.195"})
            with self.assertRaisesRegex(ValueError, "exactly once"):
                update.registered_address(["ssh", "fluxo-1001"], "1002")
            status["updated_at"] = 100
            with self.assertRaisesRegex(ValueError, "out of date"):
                update.registered_address(["ssh", "fluxo-1001"], "1002")

    def test_signed_ssh_update_passes_paths_from_the_remote_upload_directory(self):
        setup_host = load("setup_host", SERVER / "setup-host.py")
        with tempfile.TemporaryDirectory() as work:
            archive, signature = Path(work) / "release.tar.gz", Path(work) / "release.sig"
            archive.write_bytes(b"fixture archive")
            signature.write_bytes(b"fixture signature")
            args = SimpleNamespace(target="fluxo-1001", release=archive, signature=signature,
                                   ssh_config=None, from_checkout=False)
            with patch.object(setup_host.sys.stdin, "isatty", return_value=False), patch.object(setup_host.subprocess, "run") as transport:
                setup_host.update(args)
            remote_command = transport.call_args_list[2].args[0][-1]
            self.assertRegex(remote_command, r"^cd \.fluxo-update-[0-9a-f]{32} && ")
            self.assertTrue(remote_command.endswith(
                'sudo /usr/local/bin/fluxo-server apply-release "$PWD/server.tar.gz" "$PWD/server.tar.gz.sig"'
            ))

    def test_combined_update_checks_the_same_apk_before_and_after_the_server(self):
        setup_host = load("setup_host", SERVER / "setup-host.py")
        with tempfile.TemporaryDirectory() as work:
            apk = Path(work) / "player.apk"
            apk.write_bytes(b"approved APK")
            args = SimpleNamespace(target="fluxo-1001", player_apk=apk, player_id="1002", ssh_config=None)
            events = []

            def player(command, *, check):
                self.assertTrue(check)
                self.assertEqual(Path(command[3]).read_bytes(), b"approved APK")
                self.assertEqual(command[4:8], ["--via", "fluxo-1001", "--player-id", "1002"])
                events.append("apply" if "--apply" in command else "preflight")

            def server(_):
                events.append("server")
                apk.write_bytes(b"new local bytes during update")

            with (patch.object(setup_host.subprocess, "run", side_effect=player),
                  patch.object(setup_host, "update", side_effect=server)):
                setup_host.update_site(args)
            self.assertEqual(events, ["preflight", "server", "apply"])

            apk.write_bytes(b"approved APK")
            events.clear()
            error = subprocess.CalledProcessError(1, ["ssh"])
            with (patch.object(setup_host.subprocess, "run", side_effect=player),
                  patch.object(setup_host, "update", side_effect=error),
                  self.assertRaises(subprocess.CalledProcessError)):
                setup_host.update_site(args)
            self.assertEqual(events, ["preflight"])

    def test_signed_release_checks_provenance_before_starting_the_updater(self):
        openssl = shutil.which("openssl")
        if not openssl or not subprocess.check_output([openssl, "version"]).startswith(b"OpenSSL 3."):
            self.skipTest("OpenSSL 3 is required for raw Ed25519 signatures")
        setup_host = load("setup_host", SERVER / "setup-host.py")
        run = subprocess.run
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            public_keys = []
            archive = folder / "release.tar.gz"
            signature = folder / "release.sig"
            setup_host.pack_release(SimpleNamespace(archive=archive))
            for name in ("approved", "different"):
                private = folder / f"{name}.key"
                public = folder / f"{name}.pem"
                run([openssl, "genpkey", "-algorithm", "ED25519", "-out", str(private)], check=True)
                run([openssl, "pkey", "-in", str(private), "-pubout", "-out", str(public)], check=True)
                public_keys.append(public)
            private = folder / "approved.key"
            sign = [openssl, "pkeyutl", "-sign", "-rawin", "-inkey", str(private),
                    "-in", str(archive), "-out", str(signature)]
            run(sign, check=True)
            activations = []

            def execute(command, **kwargs):
                if command[0] == openssl:
                    return run(command, **kwargs)
                self.assertEqual(command[-1], "--signed-release")
                entry_point = Path(command[-2])
                self.assertEqual(entry_point.name, "update_runtime.py")
                self.assertEqual(entry_point.read_bytes(), (SERVER / "maintenance/update_runtime.py").read_bytes())
                activations.append(entry_point)

            args = SimpleNamespace(command="apply-release", archive=archive, signature=signature)
            config = folder / "config"
            with (patch.object(host, "CONFIG", config), patch.object(release, "LOCK", folder / "release.lock"),
                  patch.object(release, "OPENSSL", openssl), patch.object(release.signal, "signal"),
                  patch.object(subprocess, "run", side_effect=execute)):
                with self.assertRaisesRegex(ValueError, "Install the approved public release key"):
                    release.apply_release(args)
                release.trust_key(public_keys[0])
                with self.assertRaisesRegex(ValueError, "different release key"):
                    release.trust_key(public_keys[1])
                release.apply_release(args)
                self.assertFalse(activations[0].exists())
                runtime = folder / "runtime"
                release.unpack_release(archive, runtime)
                args.command = "verify-release"
                with patch.object(release, "__file__", str(runtime / "fluxo/release.py")):
                    release.apply_release(args)
                    extra = runtime / "agent/extra.py"
                    extra.write_text("extra")
                    with self.assertRaisesRegex(ValueError, "Unexpected"):
                        release.apply_release(args)
                    extra.unlink()
                    (runtime / "fluxo/config.py").write_text("different")
                    with self.assertRaisesRegex(ValueError, "mismatch"):
                        release.apply_release(args)
                self.assertEqual(len(activations), 1)
                args.command = "apply-release"
                release.release_key().write_bytes(public_keys[1].read_bytes())
                with self.assertRaisesRegex(ValueError, "signature does not match"):
                    release.apply_release(args)
                release.release_key().write_bytes(public_keys[0].read_bytes())
                archive.write_bytes(archive.read_bytes() + b"modified")
                with self.assertRaisesRegex(ValueError, "signature does not match"):
                    release.apply_release(args)
                with tarfile.open(archive, "w:gz") as bundle:
                    for name, content in (("fluxo/__init__.py", b'__version__ = "0.0.1"\n'),
                                          ("maintenance/update_runtime.py", b"pass\n")):
                        entry = tarfile.TarInfo(name)
                        entry.size = len(content)
                        bundle.addfile(entry, io.BytesIO(content))
                run(sign, check=True)
                with self.assertRaisesRegex(ValueError, "older SERVER release"):
                    release.apply_release(args)
                self.assertEqual(len(activations), 1)

    def test_signed_runtime_rechecks_version_at_activation(self):
        updater = load("update_runtime", SERVER / "maintenance/update_runtime.py")
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            installed, staged = folder / "installed", folder / "staged"
            for package, version in ((installed, "9.0.0"), (staged, "8.0.0")):
                (package / "fluxo").mkdir(parents=True)
                (package / "fluxo/__init__.py").write_text(f'__version__ = "{version}"\n')
            command = folder / "fluxo-server"
            command.touch()
            with (patch.object(updater, "INSTALL", installed), patch.object(updater, "PACKAGE", staged),
                  patch.object(updater, "COMMAND", command), patch.object(updater, "SETUP_LOCK", folder / "setup.lock"),
                  patch.object(updater.os, "geteuid", return_value=0), patch.object(updater.signal, "signal"),
                  patch("sys.argv", ["update_runtime.py", "--signed-release"]),
                  patch.object(host, "verify_host"), patch.object(host, "load_site"),
                  patch.object(updater, "install_runtime") as install):
                with self.assertRaisesRegex(ValueError, "older SERVER release"):
                    updater.main()
                install.assert_not_called()

    def test_client_pins_the_provided_host_key_and_preserves_existing_files(self):
        client = load("setup_client", SERVER / "maintenance/setup-client.py")
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            key = folder / "test-key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            public = key.with_suffix(".pub")
            expected = subprocess.check_output(["ssh-keygen", "-lf", str(public)], text=True).split()[1]
            profile = folder / "profile"
            args = ["setup-client.py", "fluxo-1001", "--hub-ip", "10.213.67.1", "--ssh-port",
                    "21001", "--host-key", str(public), "--fingerprint", expected, "--directory", str(profile)]
            with patch("sys.argv", args):
                client.main()
                client.main()
            config = profile / "fluxo-1001.conf"
            effective = subprocess.check_output(["ssh", "-F", str(config), "-G", "fluxo-1001"], text=True)
            self.assertIn("stricthostkeychecking true", effective)
            self.assertIn("hostname 10.213.67.1", effective)
            self.assertIn("port 21001", effective)
            with self.assertRaises(ValueError):
                client.ssh_public_key(public, "SHA256:wrong")
            with self.assertRaises(ValueError):
                client.write_private(config, "different")
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)

    def test_upgrade_requires_managed_firewall_before_any_live_changes(self):
        updater = load("update_runtime", SERVER / "maintenance/update_runtime.py")
        # Digests of the 0.1.51 templates for this exact fixture.
        with (tempfile.TemporaryDirectory() as work, patch.object(host, "CONFIG", Path(work)),
              patch.object(host, "run") as run, patch.object(host, "config_password") as password):
            rules = Path(work) / "firewall.nft"
            for mode, digest in (
                ("isoliert", "ab64ef5c375cc377dcb7d5c077d26c4d379620bd3ffb81f788e635a8d285d6e9"),
                ("kundennetz", "a19728da518f4edb5d885e7b6fbaa8756ed00aeab8a5c37453a97bba593064ff"),
            ):
                site = Site("1001", "Fixture", "", "eth0", "eth1", mode, "172.27.73.1/24")
                legacy = host.firewall(site, legacy=True).encode()
                self.assertEqual(hashlib.sha256(legacy).hexdigest(), digest)
                for managed in (legacy, host.firewall(site).encode()):
                    rules.write_bytes(managed)
                    rules.chmod(0o640)
                    self.assertEqual(updater.managed_firewall(site, rules)[0], managed)
                rules.chmod(0o666)
                with self.assertRaisesRegex(ValueError, "firewall.nft"):
                    updater.install_runtime(site)
                rules.chmod(0o640)
                custom = legacy + b"# site policy\n"
                rules.write_bytes(custom)
                with self.assertRaisesRegex(ValueError, "firewall.nft"):
                    updater.install_runtime(site)
                self.assertEqual(rules.read_bytes(), custom)
            rules.unlink()
            with self.assertRaisesRegex(ValueError, "firewall.nft"):
                updater.install_runtime(site)
            rules.symlink_to("customer.nft")
            rules.write_bytes(legacy)
            with self.assertRaisesRegex(ValueError, "firewall.nft"):
                updater.install_runtime(site)
            self.assertTrue(rules.is_symlink())
            password.assert_not_called()
            run.assert_not_called()

    def test_runtime_update_keeps_configuration_and_rolls_back_a_failed_restart(self):
        updater = load("update_runtime", SERVER / "maintenance/update_runtime.py")
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            install, config, page, systemd = (folder / name for name in ("runtime", "config", "device.html", "systemd"))
            install.mkdir()
            config.mkdir()
            live_caddy = config / "Caddyfile"
            site_json = config / "site.json"
            relay_config = config / "relay.json"
            content_key = config / "content-events-key"
            previous_relay = {
                "client": {"token": {"hmac_secret_key": "jwt-fixture"}},
                "http_api": {"key": "api-fixture"},
                "health": {"enabled": True},
            }
            relay_config.write_text(json.dumps(previous_relay))
            live_caddy.write_text("old caddy")
            site_json.write_text("old site")
            password_file = config / "config-pin"
            password_file.write_text("Fixture Server password\n")
            old_network_pin = config / "network-pin"
            old_network_pin.write_text("2367789628493057\n")
            page.write_text("old page")
            (install / "old-runtime").write_text("old")
            relay = install / "bin" / "centrifugo"
            relay.parent.mkdir()
            relay.write_text("relay fixture")
            relay_inode = relay.stat().st_ino
            mdns = install / host.ZEROCONF_LIBRARY.name / "zeroconf" / "__init__.py"
            mdns.parent.mkdir(parents=True)
            mdns.write_text("mdns fixture")
            site = Site("1001", "Fixture", "", "eth0", "eth1", "isoliert", "172.27.73.1/24")
            firewall = config / "firewall.nft"
            legacy = host.firewall(site, legacy=True)
            firewall.write_text(legacy)
            firewall.chmod(0o640)
            restart = subprocess.CalledProcessError(1, ["systemctl", "restart"])

            def reject_new_settings_service(*command, **_options):
                if command[:3] == ("systemctl", "restart", host.PLAYER_SETTINGS_UNIT):
                    if content_key.is_file():
                        self.assertEqual(content_key.read_text(), "api-fixture")
                        self.assertTrue(json.loads(relay_config.read_text())["uni_sse"]["enabled"])
                    raise restart

            with (patch.object(updater, "INSTALL", install), patch.object(host, "CONFIG", config),
                  patch.object(host, "DEVICE_PAGE", page), patch.object(host, "SYSTEMD", systemd),
                  patch.object(host, "validate_caddy"), patch.object(host, "prepare_cms_pairing"),
                  patch.object(host, "install_relay") as install_relay, patch.object(host, "install_mdns"),
                  patch.object(host, "run", side_effect=reject_new_settings_service) as run):
                install_relay.side_effect = ValueError("fixture dependency unavailable")
                with self.assertRaisesRegex(ValueError, "fixture dependency unavailable"):
                    updater.install_runtime(site)
                self.assertEqual(relay.read_text(), "relay fixture")
                self.assertEqual(page.read_text(), "old page")
                self.assertEqual(json.loads(relay_config.read_text()), previous_relay)
                self.assertFalse(content_key.exists())
                self.assertTrue(old_network_pin.exists())
                self.assertFalse((systemd / host.PLAYER_SETTINGS_UNIT).exists())
                self.assertEqual(list(folder.glob(".fluxo-upgrade-*")), [])

                install_relay.side_effect = None
                with patch.object(host, "validate_caddy", side_effect=lambda *a, **kw: firewall.write_text(host.firewall(site))):
                    with self.assertRaisesRegex(ValueError, "changed during the update"):
                        updater.install_runtime(site)
                self.assertEqual(firewall.read_text(), host.firewall(site))
                self.assertEqual((install / "old-runtime").read_text(), "old")
                firewall.write_text(legacy)

                def replace_relay(candidate):
                    self.assertTrue(candidate.samefile(relay))
                    host.atomic_write(candidate, "new relay fixture", 0o755)
                    self.assertEqual(relay.read_text(), "relay fixture")

                install_relay.side_effect = replace_relay
                with self.assertRaises(subprocess.CalledProcessError):
                    updater.install_runtime(site)
                self.assertEqual((install / "old-runtime").read_text(), "old")
                self.assertEqual(relay.stat().st_ino, relay_inode)
                self.assertEqual(relay.read_text(), "relay fixture")
                self.assertEqual(live_caddy.read_text(), "old caddy")
                self.assertEqual(firewall.read_text(), legacy)
                self.assertEqual(firewall.stat().st_mode & 0o777, 0o640)
                run.assert_any_call("systemctl", "stop", host.INTERNET_UNITS[0], check=False)
                self.assertEqual(page.read_text(), "old page")
                self.assertEqual(json.loads(relay_config.read_text()), previous_relay)
                self.assertFalse(content_key.exists())
                self.assertTrue(old_network_pin.exists())
                self.assertFalse((systemd / host.TLS_CLOCK_TIMER).exists())
                run.assert_any_call("systemctl", "disable", "--now", host.TLS_CLOCK_TIMER)
                for unit in host.CMS_PAIR_UNITS + host.INTERNET_UNITS:
                    self.assertFalse((systemd / unit).exists())
                install_relay.side_effect = None
                run.side_effect = None
                run.reset_mock()
                updater.install_runtime(site)
                self.assertTrue((install / "fluxo" / "cli.py").is_file())
                self.assertEqual(firewall.read_text(), host.firewall(site))
                self.assertEqual(firewall.stat().st_mode & 0o777, 0o640)
                for unit in host.CMS_PAIR_UNITS + host.INTERNET_UNITS:
                    self.assertTrue((systemd / unit).is_file())
                self.assertIn("Fixture", page.read_text())
                self.assertIn("fluxo-1001", live_caddy.read_text())
                self.assertIn("/.well-known/fluxo-content-events", live_caddy.read_text())
                self.assertEqual(content_key.read_text(), "api-fixture")
                self.assertEqual(content_key.stat().st_mode & 0o777, 0o600)
                self.assertEqual(json.loads(relay_config.read_text()), previous_relay | {"uni_sse": {"enabled": True}})
                self.assertEqual(site_json.read_text(), "old site")
                self.assertEqual(password_file.read_text(), "Fixture Server password\n")
                self.assertFalse(old_network_pin.exists())
                self.assertEqual(relay.read_text(), "relay fixture")
                self.assertEqual(relay.stat().st_ino, relay_inode)
                self.assertEqual(mdns.read_text(), "mdns fixture")
                self.assertEqual(list(folder.glob(".fluxo-upgrade-*")), [])
                systemctl = [call.args for call in run.call_args_list if call.args[0] == "systemctl"]
                self.assertEqual(systemctl, [
                    ("systemctl", "daemon-reload"),
                    ("systemctl", "reload", "fluxo-firewall.service"),
                    ("systemctl", "start", host.CMS_PAIR_UNITS[0], host.CMS_PAIR_UNITS[2], host.CMS_PAIR_UNITS[3]),
                    ("systemctl", "restart", host.PLAYER_SETTINGS_UNIT, "fluxo-web.service", "fluxo-zert.service",
                     "fluxo-mdns.service", "fluxo-dns.service", "fluxo-relay.service"),
                    ("systemctl", "start", "fluxo-status.service", host.TLS_CLOCK_TIMER),
                    ("systemctl", "enable", host.PLAYER_SETTINGS_UNIT, host.TLS_CLOCK_TIMER,
                     host.CMS_PAIR_UNITS[0], host.CMS_PAIR_UNITS[2], host.CMS_PAIR_UNITS[3]),
                ])

                vpn = replace(site, vpn_https=True, vpn_address="10.213.67.2", vpn_gateway="10.213.67.1",
                              vpn_public_key="A" * 43 + "=")
                firewall.write_text(host.firewall(vpn))
                https_socket = systemd / host.VPN_HTTPS_SOCKET.name
                https_socket.write_text("existing pilot socket")
                updater.install_runtime(vpn)
                self.assertEqual(https_socket.read_text(), "existing pilot socket")
                boot = https_socket.with_name(https_socket.name + ".d") / "90-fluxo-boot.conf"
                self.assertIn("DefaultDependencies=no", boot.read_text())
                run.assert_any_call("systemctl", "start", host.VPN_SETTINGS_SOCKET.name, https_socket.name)
                run.assert_any_call("systemctl", "add-wants", "wg-quick@fluxo.service",
                                    host.VPN_SETTINGS_SOCKET.name, https_socket.name)

                pairing = config / "cms-agent.json"
                pairing.write_text('{"hub":"https://cms.example/signage/hub/v1/","key":"fixture"}')
                with (patch.object(host, "CMS_CONFIG", pairing), patch.object(host, "service_active", return_value=True),
                      patch.object(cms, "verify_hub", side_effect=[{"id": 7}, {"id": 8}])):
                    with self.assertRaisesRegex(ValueError, "previously reachable CMS connection failed"):
                        updater.install_runtime(vpn)
                self.assertIn("cms.example", pairing.read_text())
                self.assertEqual(list(folder.glob(".fluxo-upgrade-*")), [])

    def test_clock_change_restarts_web_only_for_a_certificate_date_error(self):
        site = Site("1001", "Fixture", "fixture", "eth0", "eth1", "isoliert", "172.27.73.1/24")
        with (patch.object(host, "public_ca", return_value=b"fixture CA"),
              patch.object(host.ssl, "SSLContext") as ssl_context,
              patch.object(host.socket, "create_connection") as connect,
              patch.object(host, "run") as run):
            context = ssl_context.return_value
            root = {"notBefore": "Jan  1 00:00:00 2020 GMT", "notAfter": "Jan  1 00:00:00 2040 GMT"}
            context.get_ca_certs.return_value = [root]
            self.assertEqual(host.refresh_web_tls(site), 0)
            run.assert_not_called()
            self.assertEqual(connect.call_count, len(site.https_names))

            error = ssl.SSLCertVerificationError("fixture rejection")
            context.wrap_socket.side_effect = error
            for code in (9, 62):  # Not yet valid and hostname mismatch stay verification errors.
                error.verify_code = code
                with self.assertRaises(ssl.SSLCertVerificationError):
                    host.refresh_web_tls(site)
            run.assert_not_called()

            error.verify_code = 10
            self.assertEqual(host.refresh_web_tls(site), 0)
            run.assert_called_once_with("systemctl", "--no-block", "restart", "fluxo-web.service")
            run.reset_mock()

            root["notAfter"] = "Jan  1 00:00:00 2021 GMT"
            connect.reset_mock()
            with self.assertRaisesRegex(ValueError, "root CA is outside its validity"):
                host.refresh_web_tls(site)
            connect.assert_not_called()
            run.assert_not_called()

    def test_journal_limit_is_installed_once_and_restored_on_restart_failure(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "journald.conf.d" / "60-fluxo-retention.conf"
            with patch.object(host, "JOURNAL_CONFIG", config), patch.object(host, "run") as run:
                host.configure_log_retention()
                host.configure_log_retention()
                run.assert_called_once_with("systemctl", "restart", "systemd-journald.service")
                self.assertIn("SystemMaxUse=64M", config.read_text())
                self.assertIn("RuntimeMaxUse=16M", config.read_text())
                config.write_text("[Journal]\nSystemMaxUse=128M\n")
                run.side_effect = subprocess.CalledProcessError(1, ["systemctl", "restart"])
                with self.assertRaises(subprocess.CalledProcessError):
                    host.configure_log_retention()
                self.assertIn("SystemMaxUse=128M", config.read_text())

    def test_package_storage_preserves_indexes_for_pending_debian_updates(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            config, lists, cache = (folder / name for name in ("apt.conf.d/60-fluxo-storage", "lists", "cache"))
            lists.mkdir()
            cache.mkdir()
            translation = lists / "debian_main_i18n_Translation-en.lz4"
            packages = lists / "debian_main_binary-arm64_Packages.lz4"
            sources = lists / "debian_main_source_Sources.lz4"
            for path in (translation, packages, sources, cache / "pkgcache.bin", cache / "srcpkgcache.bin"):
                path.touch()
            with (patch.object(host, "APT_STORAGE_CONFIG", config), patch.object(host, "APT_LISTS", lists),
                  patch.object(host, "APT_CACHE", cache), patch.object(host, "configure_debian_mirror"),
                  patch.object(host, "run") as run):
                host.prepare_package_install(None)
                self.assertIn('Acquire::Languages "none";', config.read_text())
                run.reset_mock()
                host.clear_package_cache(keep_indexes=True)
                run.assert_called_once_with("apt-get", "clean")
                self.assertFalse(translation.exists())
                self.assertEqual(set(lists.iterdir()), {packages, sources})
                self.assertEqual(list(cache.iterdir()), [])
