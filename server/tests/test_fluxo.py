import base64
import contextlib
import hashlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from argparse import Namespace
from dataclasses import replace
from pathlib import Path
from unittest import mock

from fluxo import access, cli, config, device_metrics, diagnostics, host, player_admin, usb
from fluxo.media import active_version, prune_releases, publish


TEST_HUB_KEY = base64.b64encode(bytes(range(32))).decode("ascii")
SITE = config.Site("5873", "LED-Wand Foyer", "led-wand-foyer", "eth0", "eth1",
                   "isoliert", "172.27.73.1/24", "172.27.73.50", "172.27.73.199")


class ConfigTest(unittest.TestCase):
    def test_device_names_and_default_endpoint(self):
        self.assertEqual(config.suggest_alias("Öffentliche LED-Wand"), "oeffentliche-led-wand")
        self.assertEqual(SITE.verify().names, ["fluxo-5873", "led-wand-foyer"])
        self.assertEqual(SITE.mdns_names, ["fluxo-5873.local", "led-wand-foyer.local"])
        self.assertEqual(replace(SITE, alias="").mdns_names, ["fluxo-5873.local"])
        self.assertEqual(replace(SITE, mode="kundennetz").https_names, SITE.names)
        self.assertEqual(SITE.vpn_endpoint, "vpn.fluxo.systems:51820")
        self.assertEqual(config.default_pool(SITE.lan_address), (SITE.pool_first, SITE.pool_last))

    def test_reject_invalid_names_and_address_overlap(self):
        for alias in ("fluxo-1234", "../alias", "localhost", "1f", "Ende-"):
            with self.subTest(alias=alias), self.assertRaises(ValueError):
                config.hostname(alias)
        for override in ({"pool_first": "172.27.74.50"}, {"pool_first": "172.27.73.1"},
                         {"vpn_endpoint": "example.net:51820\nFoo=bar"}, {"wan": "eth1"}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                replace(SITE, **override).verify()

    def test_hostname_resolves_locally_without_losing_other_hosts(self):
        original = "127.0.0.1 localhost\n127.0.1.1 NanoPi service # local\n192.168.10.2 gateway\n"
        updated = host.hosts_for_hostname(original, "NanoPi", "fluxo-5873")
        expected = "127.0.0.1 localhost\n127.0.1.1\tfluxo-5873 service # local\n192.168.10.2 gateway\n"
        self.assertEqual(updated, expected)
        self.assertEqual(host.hosts_for_hostname(updated, "fluxo-5873", "fluxo-5873"), expected)
        self.assertEqual(host.hosts_for_hostname("127.0.0.1 localhost\n", "NanoPi", "fluxo-5873"),
                         "127.0.0.1 localhost\n127.0.1.1\tfluxo-5873\n")

    def test_settings_access_uses_existing_names_and_configured_networks(self):
        files = host.settings_access_files(SITE)
        rules = files[host.SYSTEMD / host.SETTINGS_FIREWALL]
        self.assertIn("iifname eth1 ip saddr 172.27.73.0/24 ip daddr 172.27.73.1 tcp dport 8443 accept", rules)
        self.assertNotIn("iifname eth0", rules)
        self.assertNotIn("iifname fluxo", rules)
        settings = host.caddy_config(SITE)
        self.assertIn("https://fluxo-5873.local:8443, https://led-wand-foyer.local:8443", settings)
        self.assertNotIn("settings-fluxo-5873.local", settings)

        vpn = replace(SITE, vpn_https=True, vpn_public_key="A" * 43 + "=",
                      vpn_address="10.213.67.2", vpn_gateway="10.213.67.1")
        files = host.settings_access_files(vpn)
        rules = files[host.SYSTEMD / host.SETTINGS_FIREWALL]
        self.assertIn("iifname fluxo ip saddr 10.213.67.1 ip daddr 10.213.67.2 tcp dport 8443 accept", rules)
        self.assertIn("ListenStream=10.213.67.2:8443\nBindToDevice=fluxo",
                      files[host.SYSTEMD / host.VPN_SETTINGS_SOCKET.name])

    def test_device_page_escapes_labels_and_shows_identity(self):
        template = Path(__file__).resolve().parents[1] / "status.html"
        page = host.device_page_html(replace(SITE, label='Foyer <script>'), template)
        self.assertIn("<h1>SERVER Config</h1>", page)
        self.assertIn("Foyer &lt;script&gt;", page)
        self.assertIn("Device ID · fluxo-5873", page)
        self.assertIn("led-wand-foyer.local", page)
        self.assertNotIn("Services and connections", page)

    def test_debian_mirror_migrates_factory_sources_with_one_backup(self):
        original = ("deb https://mirrors.aliyun.com/debian trixie main\n"
                    "deb-src [arch=arm64] https://mirrors.aliyun.com/debian-security trixie-security main\n"
                    "# deb https://mirrors.aliyun.com/debian trixie main\n"
                    "deb https://other.example/debian trixie main\n")
        expected = ("deb https://deb.debian.org/debian trixie main\n"
                    "deb-src [arch=arm64] https://deb.debian.org/debian-security trixie-security main\n"
                    "# deb https://mirrors.aliyun.com/debian trixie main\n"
                    "deb https://other.example/debian trixie main\n")
        with tempfile.TemporaryDirectory() as work:
            sources = Path(work) / "sources.list"
            backup = sources.with_suffix(".list.friendlyelec")
            sources.write_text(original)
            with mock.patch("builtins.print"):
                host.configure_debian_mirror(sources)
                host.configure_debian_mirror(sources)
            self.assertEqual(sources.read_text(), expected)
            self.assertEqual(backup.read_text(), original)

    def test_network_configs_respect_port_boundaries(self):
        dns = host.dns_config(SITE)
        self.assertIn("interface=eth1\n", dns)
        self.assertNotIn("eth0", dns)
        self.assertIn("dhcp-option=option:router\n", dns)
        self.assertIn("dhcp-vendorclass=set:fluxo-android,android-dhcp-\n", dns)
        self.assertIn("dhcp-option=tag:fluxo-android,option:router,172.27.73.1\n", dns)
        self.assertIn("host-record=fluxo-5873,led-wand-foyer,172.27.73.1", dns)
        customer_firewall = host.firewall(replace(SITE, mode="kundennetz"))
        self.assertNotIn('dport 67 accept', customer_firewall)
        self.assertNotIn('5353', customer_firewall)
        lan_rule = host.firewall(SITE)
        self.assertIn('iifname "eth0" ct state new meta l4proto { tcp, udp } fib daddr type local '
                      'limit rate 6/minute burst 10 packets log prefix "fluxo-wan-denied " drop', lan_rule)
        self.assertLess(lan_rule.index('@wan_setup_ipv4 tcp dport 22 accept'), lan_rule.index('fluxo-wan-denied'))
        self.assertIn("type filter hook forward priority filter; policy drop;", lan_rule)
        self.assertIn('iifname "eth1" ip saddr 172.27.73.0/24 tcp dport 443 accept', lan_rule)
        self.assertIn('iifname "eth1" ip saddr 172.27.73.0/24 ip daddr { 224.0.0.251, 172.27.73.1 } '
                      'udp dport 5353 accept', lan_rule)
        self.assertIn('oifname != "eth1" udp sport 5353 drop', lan_rule)
        self.assertIn('iifname "eth0" ip saddr @wan_setup_ipv4 tcp dport 22 accept', lan_rule)
        self.assertIn("flags timeout", lan_rule)
        self.assertIn("flush set inet fluxo_server wan_setup_ipv4", lan_rule)
        self.assertIn('policy drop', lan_rule)
        self.assertEqual(host.mdns_config(SITE), f"PYTHONPATH={host.ZEROCONF_LIBRARY}\n"
                         "FLUXO_MDNS_ADDRESS=172.27.73.1\n"
                         'FLUXO_MDNS_NAMES="fluxo-5873.local led-wand-foyer.local"\n')
        self.assertEqual(lan_rule, host.firewall(replace(SITE, setup_ssh="192.168.2.1")))
        relay = __import__("json").loads(host.relay_config(SITE, {"token": "t", "api": "k"}))
        self.assertEqual(relay["http_server"]["address"], "127.0.0.1")
        self.assertEqual(relay["client"]["allowed_origins"], [
            "https://fluxo-5873", "https://led-wand-foyer", "https://fluxo-5873.local", "https://led-wand-foyer.local",
        ])

    def test_wan_setup_adds_only_a_timed_runtime_element(self):
        state = {"nftables": [{"set": {"name": host.WAN_SETUP_TABLE[-1], "flags": ["timeout"],
                                      "elem": ["192.0.2.4"]}}]}
        with mock.patch.object(host, "run") as run:
            host.open_wan_setup("192.0.2.4")
            run.assert_called_once_with("nft", "add", "element", "inet", "fluxo_server",
                                        "wan_setup_ipv4", "{", "192.0.2.4", "timeout", "30m", "}")
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(state))
            self.assertTrue(host.wan_setup_open(SITE))
            state["nftables"][0]["set"]["elem"].clear()
            run.return_value.stdout = json.dumps(state)
            self.assertFalse(host.wan_setup_open(SITE))
            run.return_value.returncode = 1
            self.assertIsNone(host.wan_setup_open(SITE))

    def test_maintenance_check_requires_a_live_connection_from_the_hub(self):
        site = replace(SITE, vpn_public_key="hub-key", vpn_address="10.213.67.2", vpn_gateway="10.213.67.1")
        connection = {"SUDO_USER": SITE.name, "SSH_CONNECTION": "10.213.67.1 50004 10.213.67.2 22"}
        for socket, result in (
            ("0 0 10.213.67.2:22 10.213.67.1:50004", True),
            ("0 0 [::ffff:10.213.67.2]:22 [::ffff:10.213.67.1]:50004", True),
            ("0 0 10.213.67.2:22 10.213.67.1:50005", False),
            ("", False),
        ):
            with (self.subTest(socket=socket), mock.patch.dict(os.environ, connection, clear=True),
                  mock.patch.object(diagnostics, "command", return_value=socket)):
                self.assertEqual(cli.maintenance_connection(site), result)
        with (mock.patch.dict(os.environ, connection | {"SUDO_USER": "pi"}, clear=True),
              mock.patch.object(diagnostics, "command") as command):
            self.assertFalse(cli.maintenance_connection(site))
            command.assert_not_called()

    def test_check_does_not_pass_for_a_missing_or_open_wan_filter(self):
        args = Namespace(expect_vpn=False, expect_closed_wan=True, from_vpn=False)
        with (mock.patch.object(host, "load_site", return_value=SITE),
              mock.patch.object(cli.lan_access, "snapshot", return_value={"stale": False}),
              mock.patch.object(host, "service_active", return_value=True),
              mock.patch.object(host, "CA", mock.Mock(is_file=lambda: True)),
              mock.patch.object(host, "ca_validity", return_value={"state":"ok", "not_after":"2035-01-01"}),
              mock.patch.object(diagnostics, "https_health", return_value=True),
              mock.patch.object(diagnostics, "CERT_BUTTON_READY", mock.Mock(is_file=lambda: True)),
              mock.patch.object(cli, "check_config_access", return_value=True),
              mock.patch.object(cli, "probe", return_value=True), mock.patch("builtins.print")):
            for wan, filter_loaded, forwards, listener, result in (
                (False, True, False, "127.0.0.1", 0), (False, True, False, "[::1]", 0),
                (False, True, False, None, 0), (False, False, False, None, 1),
                (True, True, False, None, 1), (None, True, False, None, 1),
                (False, True, True, None, 1), (False, True, False, "0.0.0.0", 1),
                (False, True, False, "[::]", 1),
            ):
                sockets = {("tcp", "22", "0.0.0.0")}
                if listener:
                    sockets.add(("tcp", "5037", listener))
                with (self.subTest(wan=wan, filter_loaded=filter_loaded, forwards=forwards, listener=listener),
                      mock.patch.object(host, "wan_setup_open", return_value=wan),
                      mock.patch.object(diagnostics, "firewall_loaded", return_value=filter_loaded),
                      mock.patch.object(diagnostics, "command", side_effect=["0", str(int(forwards))]),
                      mock.patch.object(diagnostics, "listeners", return_value=sockets)):
                    self.assertEqual(cli.check(args), result)
        self.assertFalse(diagnostics.adb_listener_local(set()))

    def test_lan_only_check_does_not_require_a_wireguard_peer(self):
        args = Namespace(lan_only=True, expect_vpn=False, expect_closed_wan=False, from_vpn=False)
        site = replace(SITE, vpn_public_key="hub-key", vpn_address="10.213.67.2", vpn_gateway="10.213.67.1")
        with (mock.patch.object(host, "load_site", return_value=site),
              mock.patch.object(cli.lan_access, "snapshot", return_value={"stale": False}) as permissions,
              mock.patch.object(host, "service_active", return_value=True) as active,
              mock.patch.object(host, "CA", mock.Mock(is_file=lambda: True)),
              mock.patch.object(host, "ca_validity", return_value={"state":"ok", "not_after":"2035-01-01"}) as ca,
              mock.patch.object(diagnostics, "https_health", return_value=True),
              mock.patch.object(diagnostics, "CERT_BUTTON_READY", mock.Mock(is_file=lambda: True)),
              mock.patch.object(cli, "check_config_access", return_value=True),
              mock.patch.object(cli, "probe", return_value=True),
              mock.patch.object(cli, "vpn_ping") as vpn, mock.patch("builtins.print")):
            self.assertEqual(cli.check(args), 0)
            vpn.assert_not_called()
            self.assertNotIn(mock.call("wg-quick@fluxo"), active.call_args_list)
            for state, result in (("renewal_due", 0), ("expired", 1), ("not_yet_valid", 1), ("unavailable", 1)):
                ca.return_value = {"state": state, "not_after": "2035-01-01"}
                self.assertEqual(cli.check(args), result)
            ca.return_value = {"state": "ok", "not_after": "2035-01-01"}
            for unavailable in (None, {"stale": True}):
                permissions.return_value = unavailable
                self.assertEqual(cli.check(args), 1)
            permissions.return_value = {"stale": False}
            active.side_effect = lambda unit: unit != host.INTERNET_UNITS[0]
            self.assertEqual(cli.check(args), 1)

    def test_wan_setup_is_opened_before_a_later_service_can_fail(self):
        events = []

        def system(*command, **_):
            events.append(command)
            if command == ("systemctl", "restart", "fluxo-lan"):
                raise subprocess.CalledProcessError(1, command)
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as work:
            data = Path(work)
            with (mock.patch.object(host, "CONFIG", data),
                  mock.patch.object(host, "DATA", data),
                  mock.patch.object(host, "CONTENT", data / "content"),
                  mock.patch.object(host, "atomic_write") as write,
                  mock.patch.object(host, "relay_keys", return_value={"token": "test", "api": "test"}),
                  mock.patch.object(host, "config_password", return_value="123456789012"),
                  mock.patch.object(host, "device_pin", return_value="1234567890"),
                  mock.patch.object(host, "prepare_lan"),
                  mock.patch.object(host, "set_hostname"),
                  mock.patch("fluxo.assignment.provision") as provision,
                  mock.patch.object(host, "run", side_effect=system)):
                with self.assertRaises(subprocess.CalledProcessError):
                    host.write_runtime(SITE, None, cli.STATIC, "192.0.2.4")
                provision.assert_called_once_with()
        write.assert_any_call(host.WG_SERVICE_OVERRIDE, host.WG_START_POLICY, 0o644)
        self.assertIn(("nft", "add", "element", *host.WAN_SETUP_TABLE,
                       "{", "192.0.2.4", "timeout", "30m", "}"), events[-3:-1])
        self.assertEqual(events[-1], ("systemctl", "restart", "fluxo-lan"))

    def test_wireguard_start_has_a_finite_deadline_and_retries(self):
        self.assertIn("Environment=WG_ENDPOINT_RESOLUTION_RETRIES=3", host.WG_START_POLICY)
        self.assertIn("TimeoutStartSec=30s", host.WG_START_POLICY)
        self.assertIn("Restart=on-failure", host.WG_START_POLICY)
        self.assertIn("RestartSec=30s", host.WG_START_POLICY)

    def test_package_status_reports_pending_installs_and_removals(self):
        plan = "HINWEIS: Dies ist nur eine Simulation.\nInst linux-image-test (6.1 repo [arm64])\nRemv prior [1.0]\n"
        with mock.patch.object(host, "out", return_value=plan) as apt:
            self.assertEqual(host.pending_package_changes(),
                             ["Inst linux-image-test (6.1 repo [arm64])", "Remv prior [1.0]"])
        apt.assert_called_once_with("apt-get", "--simulate", "dist-upgrade")

    def test_relay_rejects_an_archive_without_the_pinned_hash(self):
        with tempfile.TemporaryDirectory() as work:
            binary = Path(work) / "centrifugo"
            with (mock.patch.object(host, "CENTRIFUGO", binary),
                  mock.patch.object(host, "download", side_effect=lambda _, target: target.write_bytes(b"fixture")) as download,
                  mock.patch.object(host, "run") as run,
                  self.assertRaisesRegex(ValueError, "Centrifugo SHA-256")):
                host.install_relay()
            self.assertFalse(binary.exists())
        self.assertEqual(download.call_count, 1)
        run.assert_not_called()

    def test_package_cache_only_accepts_current_hashes(self):
        with tempfile.TemporaryDirectory() as work:
            source = Path(work)
            filename = "fluxo-fixture_2%3a1_all.deb"
            (source / filename).write_bytes(b"fixture")
            (source / "other-fixture_1_all.deb").write_bytes(b"altered")
            digest = hashlib.sha256(b"fixture").hexdigest()
            metadata = (f"Package: fluxo-fixture\nVersion: 2:1\nArchitecture: all\nSHA256: {digest}\n\n"
                        f"Package: other-fixture\nVersion: 1\nArchitecture: all\nSHA256: {digest}\n")
            with (mock.patch.object(host, "run", return_value=subprocess.CompletedProcess([], 0, metadata)),
                  mock.patch.object(host, "atomic_write") as write, mock.patch("builtins.print")):
                host.seed_package_cache(source)
            write.assert_called_once_with(Path("/var/cache/apt/archives") / filename, b"fixture", 0o644)

    def test_mdns_library_rejects_an_unverified_download(self):
        with (tempfile.TemporaryDirectory() as work,
              mock.patch.object(host, "ZEROCONF_LIBRARY", Path(work) / "zeroconf"),
              mock.patch.object(host, "download", side_effect=lambda _, target: target.write_bytes(b"bad wheel")),
              mock.patch.object(host, "run") as run):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                host.install_mdns()
            self.assertFalse(host.ZEROCONF_LIBRARY.exists())
            run.assert_not_called()

    def test_vpn_routes_only_to_hub_and_rejects_lan_overlap(self):
        hub = TEST_HUB_KEY
        site = replace(SITE, vpn_public_key=hub, vpn_address="10.213.67.2", vpn_gateway="10.213.67.1").verify()
        self.assertIn("AllowedIPs = 10.213.67.1/32", host.wireguard_config(site, "fixture"))
        with self.assertRaises(ValueError):
            replace(site, vpn_gateway="172.27.73.2").verify()


class WireGuardSetupTest(unittest.TestCase):
    def test_current_wireguard_configuration_is_not_restarted(self):
        site = replace(SITE, vpn_public_key="hub-key", vpn_address="10.213.67.2", vpn_gateway="10.213.67.1")
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "fluxo.conf"
            path.write_text(host.wireguard_config(site, "fixture"))
            with mock.patch.object(host, "WG_CONFIG", path), mock.patch.object(host, "run") as run:
                host.persist_vpn(site, "fixture")
                host.persist_vpn(replace(site, vpn_endpoint="vpn.example.org:51820"), "fixture")
        self.assertEqual(run.call_args_list, [
            mock.call("modprobe", "wireguard"),
            mock.call("systemctl", "enable", "--now", "wg-quick@fluxo.service"),
            mock.call("modprobe", "wireguard"),
            mock.call("systemctl", "enable", "wg-quick@fluxo.service"),
            mock.call("systemctl", "restart", "wg-quick@fluxo.service"),
        ])

    def test_device_status_requires_recent_handshake_and_wan_route(self):
        site = replace(SITE, vpn_public_key="fixture", vpn_address="10.26.5.12")
        for route, link, handshake, expected in (
            ("eth0", "LOWER_UP", 990, "connected"), ("eth0", "LOWER_UP", 800, "disconnected"),
            ("eth1", "LOWER_UP", 990, "disconnected"), ("eth0", "NO-CARRIER", 990, "disconnected"),
        ):
            def execute(*args):
                if args[0] == "ip":
                    return link if "link" in args else json.dumps([{"dev": route}])
                return "active" if args[0] == "systemctl" else f"other\t999\nfixture\t{handshake}"

            with (self.subTest(route=route, link=link, handshake=handshake),
                  mock.patch.object(host, "load_site", return_value=site),
                  mock.patch.object(diagnostics, "collect", return_value={"checks": {"lan": "ok"}}),
                  mock.patch.object(cli.release, "boot_integrity", return_value="unchanged"),
                  mock.patch.object(cli.lan_access, "refresh", return_value=[]),
                  mock.patch.object(device_metrics, "overview", return_value={"usb": "Input"}),
                  mock.patch.object(device_metrics, "temperature_c", return_value=47),
                  mock.patch.object(device_metrics, "storage", return_value={"total": 1024, "used": 480, "free": 512}),
                  mock.patch.object(diagnostics, "refresh_vpn_endpoint") as refresh,
                  mock.patch.object(diagnostics, "command", side_effect=execute),
                  mock.patch.object(cli.time, "time", return_value=1000), mock.patch.object(cli, "atomic_write") as write):
                cli.write_device_status(None)
                self.assertEqual(refresh.call_count, int(handshake == 800))
                self.assertEqual(json.loads(write.call_args.args[1]),
                    {"device_id": SITE.device_id, "player_lan": SITE.lan, "player_network": SITE.lan_address,
                     "vpn_address": "10.26.5.12", "wireguard": expected, "updated_at": 1000, "checks": {"lan": "ok"},
                                  "integrity": "unchanged", "temperatureC": 47, "overview": {"usb": "Input"}, "storage": {"total": 1024, "used": 480, "free": 512},
                                  "player_contacts": [], "player_admin": [], "lan_devices": [],
                                  "player_settings_port": host.PLAYER_SETTINGS_HTTPS_PORT})

    def test_endpoint_refresh_bounded_and_failure_isolated(self):
        site = replace(SITE, vpn_public_key="fixture", vpn_address="10.26.5.12")
        with (tempfile.TemporaryDirectory() as work,
              mock.patch.object(host, "DEVICE_STATUS", Path(work)/"status.json"),
              mock.patch.object(host, "run", side_effect=subprocess.TimeoutExpired("wg", 3)) as run):
            with self.assertLogs(level="WARNING"):
                diagnostics.refresh_vpn_endpoint(site, 1000)
            last = (Path(work)/"vpn-endpoint-retry").stat().st_mtime
            diagnostics.refresh_vpn_endpoint(site, last + 299)
            run.assert_called_once_with("wg", "set", "fluxo", "peer", "fixture", "endpoint",
                                        site.vpn_endpoint, capture=True, timeout=3)
            run.side_effect = None
            diagnostics.refresh_vpn_endpoint(site, last + 300)
            self.assertEqual(run.call_count, 2)

    def test_device_key_is_shown_before_the_hub_confirmation(self):
        output = io.StringIO()

        def postpone(prompt):
            self.assertIn("Device public key: device-key", output.getvalue())
            self.assertIn("save the peer on the hub", prompt)
            return "nein"

        with (contextlib.redirect_stdout(output), mock.patch.object(host, "ensure_private_key", return_value="private"),
              mock.patch.object(host, "out", return_value="device-key"), mock.patch("builtins.input", side_effect=postpone),
              mock.patch.object(host, "persist_vpn") as persist, mock.patch.object(cli, "atomic_write") as write):
            self.assertEqual(cli.pair_wireguard(SITE, "ja"), 1)
        persist.assert_not_called()
        write.assert_not_called()
        self.assertIn("sudo fluxo-server wireguard", output.getvalue())
        self.assertNotIn("private", output.getvalue())

    def test_reports_failed_handshake_and_keeps_settings_for_retry(self):
        hub_key = TEST_HUB_KEY
        entries = ["yes", "", hub_key, "10.213.67.2", "10.213.67.1"]
        output = io.StringIO()
        with (contextlib.redirect_stdout(output), mock.patch.object(host, "ensure_private_key", return_value="private"),
              mock.patch.object(host, "out", return_value="device-key"), mock.patch("builtins.input", side_effect=entries),
              mock.patch.object(host, "verify_network"), mock.patch.object(host, "persist_vpn") as persist,
              mock.patch.object(cli, "atomic_write") as write, mock.patch.object(cli, "vpn_ping", return_value=False),
              mock.patch.object(cli, "latest_handshake", return_value=0)):
            self.assertEqual(cli.pair_wireguard(SITE, "ja"), 1)
        site = replace(SITE, vpn_public_key=hub_key, vpn_address="10.213.67.2", vpn_gateway="10.213.67.1")
        persist.assert_called_once_with(site, "private")
        write.assert_called_once_with(host.CONFIG / "site.json", site.json())
        self.assertIn("FAIL WireGuard handshake", output.getvalue())
        self.assertIn("sudo fluxo-server check --expect-vpn", output.getvalue())


class DiagnosticsTest(unittest.TestCase):
    def test_overview_excludes_usb_identifiers_and_root_hubs(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            self.assertEqual(device_metrics.overview(root, root/"missing"), {})
            (root/"uptime").write_text("93780.10 0.02")
            (root/"meminfo").write_text("MemAvailable: 524288 kB\nMemTotal: 1048576 kB\n")
            usb = root/"devices"
            for name, cls in (("usb1", "09"), ("1-1", "03"), ("1-2", "08")):
                interface = usb/name/(name+":1.0")
                interface.mkdir(parents=True)
                (interface/"bInterfaceClass").write_text(cls)
                (interface.parent/"serial").write_text("private")
            self.assertEqual(device_metrics.overview(root, usb), {
                "uptime": "1 d 2 h 3 min", "memory": "512 / 1024 MiB", "usb": "Input, Storage"})

    def test_temperature_uses_hottest_valid_cpu_or_soc_zone(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            self.assertIsNone(device_metrics.temperature_c(root))
            for i, (name, value) in enumerate([("gpu", "84000"), ("cpu", "n/a"), ("soc", "190000"),
                                               ("cpu-thermal", "47550"), ("soc-thermal", "46200"),
                                               ("bigcore0-thermal", "51200")]):
                zone = root / f"thermal_zone{i}"
                zone.mkdir()
                (zone / "type").write_text(name)
                (zone / "temp").write_text(value)
            self.assertEqual(device_metrics.temperature_c(root), 51)
            (zone / "temp").unlink()
            self.assertEqual(device_metrics.temperature_c(root), 48)

    def test_storage_separates_used_and_available_space(self):
        with mock.patch.object(device_metrics.shutil, "disk_usage", return_value=(100, 30, 65)):
            self.assertEqual(device_metrics.storage("/data"), {"total": 100, "used": 30, "free": 65})
        with mock.patch.object(device_metrics.shutil, "disk_usage", side_effect=OSError):
            self.assertIsNone(device_metrics.storage("/missing"))

    def test_optional_player_metrics_are_bounded(self):
        with (mock.patch.object(player_admin, "pinned_connection") as connect,
              mock.patch.object(player_admin, "connect_verified", return_value=True)):
            response = connect.return_value.getresponse.return_value
            response.status = 200
            state = {"service": "fluxo-player", "config": "/config/", "id": "1002", "label": "Lobby"}
            disk = {"total": 100, "used": 35, "free": 60}
            for version in ("v9", "<script>", "1.2.3\n", [], 10, "1"*50+".2.3"):
                response.read.return_value = json.dumps(state | {"softwareVersion": version, "softwarePackage": "APK"}).encode()
                probe = player_admin.probe("172.27.73.52", "fixture")
                self.assertNotIn("softwareVersion", probe)
                self.assertNotIn("softwarePackage", probe)
            state.update(softwareVersion="0.1.82-debug", softwarePackage="APK")
            response.read.return_value = json.dumps(state | {"temperatureC": 53, "disk": disk}).encode()
            player = player_admin.probe("172.27.73.52", "fixture")
            self.assertEqual((player["temperatureC"], player["disk"]), (53, disk))
            self.assertEqual((player["softwareVersion"], player["softwarePackage"]), ("0.1.82-debug", "APK"))
            for temp, used in [(True, -1), (200, 41), ("50", True)]:
                response.read.return_value = json.dumps(state | {"temperatureC": temp, "disk": disk | {"used": used}}).encode()
                player = player_admin.probe("172.27.73.52", "fixture")
                self.assertNotIn("temperatureC", player)
                self.assertNotIn("disk", player)

    def test_player_configuration_links_require_a_registered_lan_certificate(self):
        with tempfile.TemporaryDirectory() as work, mock.patch.object(player_admin, "REGISTRY", Path(work)):
            address = str(next(host_address for host_address in SITE.subnet.hosts() if str(host_address) != SITE.lan_ip))
            peer = b"fixture-certificate"
            wanted = hashlib.sha256(peer).hexdigest()
            with self.assertRaises(ValueError):
                player_admin.register(SITE, "127.0.0.1", wanted)
            player_admin.register(SITE, address, wanted)
            with mock.patch.object(player_admin.http.client, "HTTPSConnection") as https:
                connection = https.return_value
                connection.sock.getpeercert.return_value = b"another-certificate"
                self.assertEqual(player_admin.players(SITE), [])
                connection.request.assert_not_called()
                connection.sock.getpeercert.return_value = peer
                connection.getresponse.return_value.status = 200
                connection.getresponse.return_value.read.return_value = b'{"service":"fluxo-player","id":null,"label":""}'
                self.assertEqual(player_admin.players(SITE), [{"address": address, "id": None, "label": ""}])
                connection.request.assert_called_once_with("GET", "/health", headers={"Connection": "close"})
            player_admin.remove(SITE, address)
            self.assertEqual(player_admin.players(SITE), [])

    def test_lan_devices_only_lists_observed_lan_addresses(self):
        with tempfile.TemporaryDirectory() as work:
            leases = Path(work) / "leases"
            leases.write_text("2000 aa 172.27.73.52 lobby-player *\n"
                              "500 bb 172.27.73.53 expired *\n"
                              "2000 cc 192.0.2.90 off-lan *\n"
                              "2000 dd 172.27.73.54 <unsafe> *\n")
            neighbors = [
                {"dst": "172.27.73.52", "lladdr": "aa", "state": ["REACHABLE"]},
                {"dst": "172.27.73.55", "lladdr": "ee", "state": ["STALE"]},
                {"dst": "172.27.73.56", "lladdr": "ff", "state": ["FAILED"]},
            ]
            self.assertEqual(player_admin.lan_devices(SITE, 1000, neighbors, leases), [
                {"address": "172.27.73.52", "label": "lobby-player", "dhcp": True},
                {"address": "172.27.73.54", "label": "", "dhcp": True},
                {"address": "172.27.73.55", "label": "", "dhcp": False},
            ])
            self.assertEqual(player_admin.lan_devices(replace(SITE, mode="kundennetz"), 1000, neighbors, leases), [])

    def test_maintenance_https_is_opt_in_and_bound_to_the_hub(self):
        enabled = replace(SITE, vpn_public_key=TEST_HUB_KEY,
                          vpn_address="10.213.67.2", vpn_gateway="10.213.67.1", vpn_https=True).verify()
        rule = 'iifname "fluxo" ip saddr 10.213.67.1 ip daddr 10.213.67.2 tcp dport 443'
        self.assertIn(rule, host.firewall(enabled))
        self.assertNotIn(rule, host.firewall(replace(enabled, vpn_https=False)))
        socket = host.vpn_https_units(enabled)[host.VPN_HTTPS_SOCKET]
        self.assertIn("DefaultDependencies=no\n", socket)
        for unit, port in [(host.VPN_HTTPS_SOCKET, 443), (host.VPN_SETTINGS_SOCKET, 8443)]:
            config = host.vpn_https_units(enabled, unit, port)[unit]
            self.assertIn("WantedBy=multi-user.target wg-quick@fluxo.service\n", config)
            self.assertIn(f"ListenStream=10.213.67.2:{port}\nBindToDevice=fluxo", config)
        self.assertIn("After=wg-quick@fluxo.service fluxo-firewall.service\n", socket)
        self.assertIn("ListenStream=10.213.67.2:443\nBindToDevice=fluxo", socket)
        with self.assertRaises(ValueError):
            replace(SITE, vpn_https=True).verify()

    def test_player_contacts_expire_and_deduplicate_across_log_rotation(self):
        def entry(ts, path, status=204):
            return json.dumps({"ts": ts, "status": status, "request": {"uri": path}})

        prefix = host.PLAYER_CONTACT_PATH
        with tempfile.TemporaryDirectory() as work:
            log = Path(work) / "player-contact.jsonl"
            rotated = log.with_name("player-contact-older.jsonl")
            rotated.write_text(entry(940, prefix + "1002") + "\n" + entry(945, prefix + "1003"))
            log.write_text("\n".join((
                entry(990, prefix + "1002?display=1920x1080@59940"), entry(870, prefix + "1004"),
                entry(993, prefix + "1005", 405), entry(995, prefix + "1006?test"), "{partial",
                entry(996, prefix + "1007?display=99999x1080@60000"),
                entry(997, prefix + "1008?display=1920x1080@1000001"),
            )))
            self.assertEqual(diagnostics.player_contacts(1000, log),
                             [{"id": "1002", "last_seen": 990, "display": {
                                 "width": 1920, "height": 1080, "refresh_millihertz": 59940}},
                              {"id": "1003", "last_seen": 945}])

    def test_isolated_checks_distinguish_exposed_relay_and_customer_mode(self):
        local = SITE.lan_ip
        ipv6 = "fe80::1"
        sockets = ["tcp LISTEN 0 128 " + local + ":443 0.0.0.0:*",
                   "tcp LISTEN 0 128 127.0.0.1:8100 0.0.0.0:*",
                   "tcp LISTEN 0 128 127.0.0.1:8101 0.0.0.0:*",
                   "udp UNCONN 0 0 0.0.0.0:67 0.0.0.0:*",
                   f"udp UNCONN 0 0 {local}%eth1:53 0.0.0.0:*",
                   f"tcp LISTEN 0 32 {local}%eth1:53 0.0.0.0:*",
                   f"tcp LISTEN 0 32 [{ipv6}%eth1]:53 [::]:*",
                   "udp UNCONN 0 0 0.0.0.0:5353 0.0.0.0:*"]
        firewall = json.dumps({"nftables": [
            {"chain": {"hook": "input", "policy": "drop"}},
            {"chain": {"hook": "forward", "policy": "drop"}},
        ]})

        def execute(*args):
            return {"ss": "\n".join(sockets), "ip": f"2: eth1 inet {SITE.lan_address}",
                    "systemctl": "active", "nft": firewall, "curl": "200"}[args[0]]

        with (tempfile.TemporaryDirectory() as work, mock.patch.object(host, "CONFIG", Path(work)),
              mock.patch.object(host, "CA", Path(work) / "root.crt"),
              mock.patch.object(diagnostics, "CERT_BUTTON_READY", Path(work) / "button"),
              mock.patch.object(diagnostics, "command", side_effect=execute),
              mock.patch.object(host, "wan_setup_open", side_effect=lambda site: bool(site.setup_ssh)),
              mock.patch.object(diagnostics, "https_health", return_value=True) as https):
            host.CA.touch()
            diagnostics.CERT_BUTTON_READY.touch()
            (host.CONFIG / "relay.json").write_text(json.dumps({"uni_sse": {"enabled": False}}))
            for filename, render in (("Caddyfile", host.caddy_config), ("firewall.nft", host.firewall),
                                     ("dnsmasq.conf", host.dns_config), ("mdns.env", host.mdns_config)):
                (host.CONFIG / filename).write_text(render(SITE))
            report = diagnostics.collect(SITE)
            self.assertEqual(set(report["checks"].values()), {"ok"})
            self.assertEqual(len(report["checks"]), 8)
            self.assertEqual(https.call_args_list, [mock.call(SITE, name) for name in SITE.https_names])
            sockets.append("tcp LISTEN 0 128 [::]:8101 [::]:*")
            self.assertEqual(diagnostics.collect(SITE)["checks"]["relay"], "fault")
            (host.CONFIG / "dnsmasq.conf").write_text("wrong interface")
            self.assertEqual(diagnostics.collect(SITE)["checks"]["dhcp"], "fault")
            customer = diagnostics.collect(replace(SITE, mode="kundennetz", setup_ssh="192.0.2.1"))
            self.assertTrue(customer["wan_maintenance"])
            self.assertFalse({"dns", "dhcp", "mdns"} & customer["checks"].keys())


class PasswordTest(unittest.TestCase):
    def test_installer_stops_before_changing_services_with_factory_access(self):
        with (tempfile.TemporaryDirectory() as work,
              mock.patch.object(cli, "SETUP_LOCK", Path(work) / "setup.lock"),
              mock.patch.object(host, "verify_host"),
              mock.patch.object(cli, "prepare_access"),
              mock.patch.object(cli, "collect_identity", return_value=("5873", "Foyer")),
              mock.patch.object(access, "verify", side_effect=ValueError("Zugang zuerst ändern")),
              mock.patch.object(host, "initial_site", return_value=None),
              mock.patch.object(host, "install_dependencies") as install):
            with self.assertRaisesRegex(ValueError, "Zugang zuerst ändern"):
                cli.configure(mock.Mock(provision_ssh=""))
        install.assert_not_called()

    def test_installer_uses_detected_ports_and_default_endpoint(self):
        with (mock.patch.object(host, "ethernet_names", return_value=["eth0", "eth1"]),
              mock.patch.object(host, "default_wan", return_value="eth0"),
              mock.patch("builtins.input", side_effect=["", ""]), mock.patch("builtins.print")):
            self.assertEqual(cli.collect(None, SITE.device_id, SITE.label), SITE)

    def test_remote_first_install_checks_vpn_before_locking_factory_access(self):
        candidate = replace(SITE, vpn_address="10.213.67.2", vpn_gateway="10.213.67.1")
        for attempts, answers, after_preflight in (
            ([False], ["abbrechen"], []),
            ([True, True], ["ja", "nein", "nein", "nein"], ["ssh", "apt", "runtime", "vpn"]),
            ([False, True, True], ["testen", "ja", "nein", "nein", "nein"], ["vpn", "ssh", "apt", "runtime", "vpn"]),
        ):
            events = []
            results = iter(attempts)
            with (self.subTest(attempts=attempts), tempfile.TemporaryDirectory() as work,
                  contextlib.redirect_stdout(io.StringIO()),
                  mock.patch.dict(os.environ, {"SSH_CONNECTION": "192.0.2.4 12345 192.0.2.10 22"}),
                  mock.patch.object(cli, "SETUP_LOCK", Path(work) / "setup.lock"),
                  mock.patch.object(cli, "host") as system,
                  mock.patch.object(cli, "access") as credentials,
                  mock.patch.object(cli, "collect_identity", return_value=(SITE.device_id, SITE.label)),
                  mock.patch.object(cli, "prepare_access"),
                  mock.patch.object(cli, "collect", return_value=SITE),
                  mock.patch("builtins.input", side_effect=["", *answers]),
                  mock.patch.object(cli, "wireguard_candidate", return_value=candidate),
                  mock.patch.object(cli.approval, "PUBLIC", Path(work) / "project.pub"),
                  mock.patch.object(cli, "start_wireguard", return_value="test-key"),
                  mock.patch.object(cli, "verify_wireguard", side_effect=lambda _: events.append("vpn") or next(results)),
                  mock.patch.object(cli, "close_wan_access"),
                  mock.patch.object(cli, "check", return_value=0),
                  mock.patch.object(cli, "handover")):
                system.initial_site.return_value = None
                system.REBOOT_REQUIRED.is_file.return_value = False
                system.LEGACY_VPN_HTTPS_FIREWALL.is_file.return_value = False
                system.pending_package_changes.return_value = []
                credentials.harden_ssh.side_effect = lambda _: events.append("ssh")
                system.write_runtime.side_effect = lambda *_: events.append("runtime")
                system.install_dependencies.side_effect = lambda *_, **_options: events.append("apt")
                self.assertEqual(cli.configure(mock.Mock(provision_ssh="", package_cache=None), project_key="a"*64), 0 if after_preflight else 1)
                self.assertEqual(events, ["vpn", *after_preflight])
                if after_preflight:
                    system.write_runtime.assert_called_once_with(candidate, None, cli.STATIC, "192.0.2.4")
                else:
                    credentials.lock_factory_accounts.assert_not_called()
                    system.persist_vpn.assert_called_once_with(SITE, "test-key")

    def test_installer_reports_explicit_cancellation_before_changing_services(self):
        with (tempfile.TemporaryDirectory() as work,
              contextlib.redirect_stdout(io.StringIO()),
              mock.patch.dict(os.environ, {"SSH_CONNECTION": "192.0.2.4 12345 192.0.2.10 22"}),
              mock.patch.object(cli, "SETUP_LOCK", Path(work) / "setup.lock"),
              mock.patch.object(cli, "host") as system,
              mock.patch.object(cli, "access") as credentials,
              mock.patch.object(cli, "collect_identity", return_value=(SITE.device_id, SITE.label)),
              mock.patch.object(cli, "prepare_access"),
              mock.patch.object(cli, "collect", return_value=SITE),
              mock.patch("builtins.input", return_value="nein")):
            system.initial_site.return_value = None
            self.assertEqual(cli.configure(Namespace(provision_ssh="", package_cache=None)),
                             cli.INSTALL_DECLINED)
            system.install_wireguard_tools.assert_not_called()
            system.install_dependencies.assert_not_called()
            credentials.lock_factory_accounts.assert_not_called()

    def test_installer_guides_usb_export_and_recovery_after_handover(self):
        events = []
        output = io.StringIO()
        system = mock.Mock()
        system.initial_site.return_value = None
        system.REBOOT_REQUIRED.is_file.return_value = False
        system.LEGACY_VPN_HTTPS_FIREWALL.is_file.return_value = False
        system.pending_package_changes.return_value = ["Inst fixture-debian-package"]
        system.config_password.return_value = "123456789012"
        system.install_dependencies.side_effect = lambda *_, **_options: events.append("APT")
        with (tempfile.TemporaryDirectory() as work, contextlib.redirect_stdout(output),
              mock.patch.object(output, "isatty", return_value=True),
              mock.patch.object(cli.sys.stdin, "isatty", return_value=True),
              mock.patch.object(cli, "SETUP_LOCK", Path(work) / "setup.lock"),
              mock.patch.object(cli.approval, "PUBLIC", Path(work) / "project.pub"),
              mock.patch.object(cli, "host", system),
              mock.patch.object(cli, "collect_identity", return_value=(SITE.device_id, SITE.label)),
              mock.patch.object(cli, "prepare_access", side_effect=lambda user, _: events.append(user)),
              mock.patch.object(access, "verify"),
              mock.patch.object(cli, "collect", return_value=SITE),
              mock.patch.object(cli, "ask", side_effect=["ja", "nein", "nein"]),
              mock.patch.object(access, "harden_ssh", side_effect=lambda _: events.append("SSH")),
              mock.patch.object(access, "lock_factory_accounts", side_effect=lambda: events.append("lock")),
              mock.patch.object(access, "install_banner", side_effect=lambda: events.append("banner")),
              mock.patch.object(cli, "pair_wireguard", return_value=0),
              mock.patch.object(cli, "check", return_value=0) as check,
              mock.patch.object(cli, "handover", side_effect=lambda _: print("Geräteübergabe"))):
            self.assertEqual(cli.configure(mock.Mock(provision_ssh="", package_cache=None), project_key="a"*64), 1)
        self.assertEqual(events, ["fluxo-5873", "SSH", "lock", "banner", "APT"])
        self.assertTrue(check.call_args.args[0].expect_vpn)
        message = output.getvalue()
        self.assertTrue(message.startswith(f"\n{access.LOGO}\n"))
        self.assertLess(message.index("Geräteübergabe"), message.index("fluxo-5873-ca.crt"))
        self.assertLess(message.index("SERVER Config password: 123456789012"),
                        message.index("PENDING Debian package changes."))
        system.config_password.assert_called_once_with()
        self.assertIn("Use the device PIN to sign in and the SERVER password to unlock admin settings.", message)
        self.assertIn("The button never formats the drive.", message)
        self.assertIn("sudo fluxo-server recovery", message)

    def test_installer_leaves_wan_handoff_open_if_vpn_is_incomplete(self):
        system = mock.Mock()
        system.initial_site.return_value = None
        system.REBOOT_REQUIRED.is_file.return_value = False
        system.LEGACY_VPN_HTTPS_FIREWALL.is_file.return_value = False
        system.pending_package_changes.return_value = ["Inst waiting"]
        report = io.StringIO()
        with (tempfile.TemporaryDirectory() as work, contextlib.redirect_stdout(report),
              mock.patch.dict(os.environ, {"SSH_CONNECTION": ""}),
              mock.patch.object(cli, "SETUP_LOCK", Path(work) / "setup.lock"),
              mock.patch.object(cli.approval, "PUBLIC", Path(work) / "project.pub"),
              mock.patch.object(cli, "host", system),
              mock.patch.object(cli, "collect_identity", return_value=(SITE.device_id, SITE.label)),
              mock.patch.object(cli, "prepare_access"),
              mock.patch.object(cli, "collect", return_value=SITE),
              mock.patch.object(cli, "ask", side_effect=["ja", "nein", "nein"]) as ask,
              mock.patch.object(cli, "access"),
              mock.patch.object(cli, "pair_wireguard", return_value=1),
              mock.patch.object(cli, "close_wan_access") as close,
              mock.patch.object(cli, "check", return_value=1),
              mock.patch.object(cli, "handover")):
            self.assertEqual(cli.configure(mock.Mock(provision_ssh="192.0.2.4", package_cache=None), project_key="a"*64), 1)
        close.assert_not_called()
        system.clear_package_cache.assert_not_called()
        self.assertEqual(ask.call_count, 3)
        self.assertIn("Inst waiting", report.getvalue())
        self.assertIn("Setup requires follow-up", report.getvalue())

    def test_recovery_command_describes_the_hardware_step(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(cli.recovery(None), 0)
        self.assertIn("Hold MASK", output.getvalue())
        self.assertIn("eMMC", output.getvalue())

    def test_login_banner_keeps_noninteractive_ssh_output_clean(self):
        command = access.SSH_BANNER + "printf payload"
        environment = os.environ | {"SSH_TTY": "/dev/pts/1", "ENV": ""}
        quiet = subprocess.run(["sh", "-c", command], env=environment, capture_output=True, check=True, text=True)
        interactive = subprocess.run(["sh", "-ic", command], env=environment, capture_output=True, check=True, text=True)
        self.assertEqual(quiet.stdout, "payload")
        self.assertIn(access.LOGO, interactive.stdout)
        self.assertTrue(interactive.stdout.endswith("payload"))

    def test_ssh_reload_failure_restores_previous_config(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "00-fluxo-server.conf"
            path.write_text("# previous\n")
            expected = access.SSH_SETTINGS | {"allowusers": SITE.name}
            settings = "\n".join(f"{key} {value}" for key, value in expected.items())
            with (mock.patch.object(access, "SSH_DROP_IN", path),
                  mock.patch.object(access, "has_key", return_value=True),
                  mock.patch.object(host, "out", return_value=settings),
                  mock.patch.object(host, "run", side_effect=[None, subprocess.CalledProcessError(1, ["systemctl"])])):
                with self.assertRaises(subprocess.CalledProcessError):
                    access.harden_ssh(SITE.name)
            self.assertEqual(path.read_text(), "# previous\n")

    def test_account_gate_rejects_empty_and_factory_passwords(self):
        for password, matches, error in (
            ("fixture-hash", "pi", "unique password"),
            ("", None, "unique password"),
            ("fixture-hash", None, None),
        ):
            with (self.subTest(error=error, password=password),
                  mock.patch.object(access, "password_hash", return_value=password),
                  mock.patch.object(access, "matches_username", side_effect=lambda user, _: user == matches)):
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        access.verify(SITE.name)
                else:
                    access.verify(SITE.name)

    def test_handover_contains_operational_fields_but_no_credentials(self):
        output = io.StringIO()
        site = replace(SITE, vpn_public_key="peer-public-key", vpn_address="10.213.67.2")
        with (contextlib.redirect_stdout(output), mock.patch.object(host, "load_site", return_value=site),
              mock.patch.object(host, "wan_setup_open", return_value=False)):
            cli.handover(None)
        summary = output.getvalue()
        self.assertIn("SERVER Config: https://led-wand-foyer.local/config/", summary)
        self.assertIn("Device VPN IP: 10.213.67.2", summary)
        self.assertIn("SSH account: fluxo-5873", summary)
        self.assertNotIn("peer-public-key", summary)

    def test_password_has_four_groups_and_requires_a_terminal(self):
        nonterminal = io.StringIO()
        with contextlib.redirect_stdout(nonterminal), self.assertRaises(ValueError):
            cli.suggest_password(None)
        self.assertEqual(nonterminal.getvalue(), "")
        terminal = io.StringIO()
        terminal.isatty = lambda: True
        with contextlib.redirect_stdout(terminal):
            self.assertEqual(cli.suggest_password(None), 0)
        self.assertRegex(terminal.getvalue().strip(), r"^[2-9a-hjkmnp-z]{5}(?:-[2-9a-hjkmnp-z]{5}){3}$")


class PublishTest(unittest.TestCase):
    def test_publication_keeps_active_and_previous_versions_after_retry(self):
        with tempfile.TemporaryDirectory() as work:
            source, content = (Path(work) / name for name in ("source", "content"))
            source.mkdir()
            releases = content / "releases"
            for version in ("old", "lobby", "current"):
                (source / "index.html").write_text(version)
                publish(content, source, version)
            self.assertEqual({release.name for release in releases.iterdir()}, {"lobby", "current"})
            publish(content, source, "current")
            self.assertEqual({release.name for release in releases.iterdir()}, {"lobby", "current"})
            self.assertEqual((content / "current" / "index.html").read_text(), "current")

    def test_update_prunes_legacy_releases_without_using_an_inactive_candidate(self):
        with tempfile.TemporaryDirectory() as work:
            content = Path(work) / "content"
            releases = content / "releases"
            for stamp, name in enumerate(("v1", "v2", "v3", "interrupted"), start=1):
                release = releases / name
                release.mkdir(parents=True)
                (release / "index.html").write_text(name)
                os.utime(release, (stamp, stamp))
            pointer = content / "current"
            pointer.symlink_to("releases/v3")
            os.utime(pointer, (3, 3), follow_symlinks=False)
            external = Path(work) / "external"
            external.mkdir()
            (external / "index.html").write_text("unmanaged")
            (releases / "linked").symlink_to(external)
            (releases / "notes").mkdir()
            prune_releases(content)
            prune_releases(content)
            self.assertEqual({release.name for release in releases.iterdir()}, {"v2", "v3", "linked", "notes"})
            self.assertEqual((external / "index.html").read_text(), "unmanaged")
            self.assertEqual((pointer / "index.html").read_text(), "v3")

    def test_cms_export_uses_verified_files_and_keeps_previous_release_on_error(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            source, content = root / "export", root / "content"
            files = {
                "index.html": "<html>CMS-Export</html>",
                "player/index.html": "<html>Player</html>",
                "player/player.js": "",
                "layers/8.json": json.dumps({"body": "<main>Foyer</main>"}),
                "video.mp4": "original",
                "structure.json": json.dumps({"pages": {"8": {"layer": "layers/8.json"}},
                                              "urls": {"/foyer/": 8},
                                              "start": "/foyer/",
                                              "assets": {"css": [], "js": [], "meta": []},
                                              "players": {"fixture": {"url": "/foyer/"},
                                                          "future": {"url": None}}}),
            }
            for name, body in files.items():
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(body, encoding="utf-8")

            def write_manifest():
                records = {}
                for name in files:
                    data = (source / name).read_bytes()
                    records[name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                (source / "manifest.json").write_text(json.dumps({
                    "version": 1, "package": {"id": 24}, "contentHash": "test", "files": records,
                }))

            write_manifest()
            publish(content, source, "paket-24-v1", cms_export=True)
            publish(content, source, "paket-24-v1", cms_export=True)
            (source / "video.mp4").write_text("replaced")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                publish(content, source, "paket-24-v2", cms_export=True)
            (source / "video.mp4").unlink()
            with self.assertRaisesRegex(ValueError, "video.mp4"):
                publish(content, source, "paket-24-v2", cms_export=True)
            (source / "video.mp4").write_text(files["video.mp4"])
            (source / "extra.html").write_text("<html>Zusätzliche Datei</html>")
            with self.assertRaisesRegex(ValueError, "extra.html"):
                publish(content, source, "paket-24-v2", cms_export=True)
            (source / "extra.html").unlink()
            structure = json.loads(files["structure.json"])
            structure["players"]["fixture"]["url"] = "/fehlend/"
            (source / "structure.json").write_text(json.dumps(structure))
            write_manifest()
            with self.assertRaisesRegex(ValueError, "PLAYER mapping"):
                publish(content, source, "paket-24-v2")
            for key, value, message in (
                ("start", "/fehlend/", "start page"),
                ("assets", None, "valid CSS"),
                ("assets", {"css": [None], "js": [], "meta": []}, "valid CSS"),
            ):
                with self.subTest(key=key, value=value):
                    structure = json.loads(files["structure.json"])
                    structure[key] = value
                    (source / "structure.json").write_text(json.dumps(structure))
                    write_manifest()
                    with self.assertRaisesRegex(ValueError, message):
                        publish(content, source, "paket-24-v2")
            (source / "structure.json").write_text(files["structure.json"])
            (source / "layers/8.json").write_text("{}")
            write_manifest()
            with self.assertRaisesRegex(ValueError, "no HTML content"):
                publish(content, source, "paket-24-v2")
            (source / "layers/8.json").write_text(files["layers/8.json"])
            write_manifest()
            (source / "player/player.js").unlink()
            with self.assertRaisesRegex(ValueError, "player/player.js"):
                publish(content, source, "paket-24-v2")
            (source / "player/player.js").write_text(files["player/player.js"])
            (source / "manifest.json").unlink()
            with self.assertRaisesRegex(ValueError, "missing manifest.json"):
                publish(content, source, "paket-24-v2")
            self.assertEqual(active_version(content), "paket-24-v1")
            self.assertEqual((content / "current" / "video.mp4").read_text(), "original")

    def test_active_content_survives_bad_release_and_conflicting_retries(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            source, content, bad = (root / name for name in ("source", "content", "bad"))
            source.mkdir()
            page = source / "index.html"
            page.write_text("version 1")
            (source / "manifest.json").write_text('{"name":"Statisches Web-Paket"}')
            publish(content, source, "v1")
            abandoned = content / "releases" / ".incoming-abandoned"
            abandoned.mkdir()
            (abandoned / "interrupted.mp4").write_bytes(b"partial")
            publish(content, source, "v1")
            self.assertFalse(abandoned.exists())
            bad.mkdir()
            (bad / "index.html").symlink_to(page)
            with self.assertRaises(ValueError):
                publish(content, bad, "invalid")
            self.assertEqual(active_version(content), "v1")
            page.write_text("version 2")
            with self.assertRaises(ValueError):
                publish(content, source, "v1")
            with mock.patch("fluxo.media.os.replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    publish(content, source, "v2")
            self.assertEqual((content / "current" / "index.html").read_text(), "version 1")
            publish(content, source, "v2")
            self.assertEqual(active_version(content), "v2")
            self.assertEqual((content / "current" / "index.html").read_text(), "version 2")


class USBTest(unittest.TestCase):
    def test_usb_selection_excludes_system_disk_and_mounted_media(self):
        def part(filesystem="vfat", mountpoints=None, label="fluxo"):
            return {"type": "part", "fstype": filesystem, "label": label,
                    "mountpoints": mountpoints}
        target, legacy = part(), part(label="FLUXO")
        mounted, wrong = part(mountpoints=["/media/existing"]), part(label="FREMD")
        tree = [{"type": "disk", "tran": "mmc", "children": [part()]},
                *({"type": "disk", "tran": "usb", "children": [item]} for item in (target, legacy, mounted, wrong)),
                {"type": "disk", "tran": "usb", "fstype": "iso9660", "children": [part()]}]
        self.assertEqual(usb.usb_partitions(tree), [])
        for item in (target, legacy, wrong, part(label=None)):
            self.assertEqual(usb.usb_partitions([tree[0],dict(type="disk",tran="usb",children=[item])]), [item])
        for item in (mounted, part(filesystem="ext4")):
            self.assertEqual(usb.usb_partitions([dict(type="disk",tran="usb",children=[item])]), [])

    def test_fat32_detection_uses_direct_probe(self):
        partition = Path("/dev/sda1")
        with mock.patch.object(host, "out", side_effect=["FAT32", "FAT16"]) as probe:
            usb.verify_fat32(partition)
            probe.assert_called_once_with("blkid", "-p", "-s", "VERSION", "-o", "value", str(partition))
            with self.assertRaises(ValueError):
                usb.verify_fat32(partition)

    def test_format_only_selects_a_whole_unused_usb_drive(self):
        partition = {"type": "part", "path": "/dev/sda1", "mountpoints": [None]}
        disk = {"type": "disk", "tran": "usb", "path": "/dev/sda", "pttype": "dos", "children": [partition]}
        self.assertEqual(usb.format_target([disk], Path("/dev/sda")), disk)
        with self.assertRaises(ValueError):
            usb.format_target([disk], Path("/dev/sda1"))
        with self.assertRaises(ValueError):
            usb.format_target([disk | {"tran": "mmc"}], Path("/dev/sda"))
        with self.assertRaises(ValueError):
            usb.format_target([disk | {"children": [partition | {"mountpoints": ["/data"]}]}], Path("/dev/sda"))

    def test_format_refuses_missing_confirmation_or_changed_device(self):
        disk = {"model": "Teststick", "size": "8G"}
        for answer, new_sequence in (("nein", "1"), ("FORMAT /dev/sda", "2")):
            with (self.subTest(answer=answer), contextlib.redirect_stdout(io.StringIO()),
                  mock.patch.object(usb, "locked", return_value=contextlib.nullcontext()),
                  mock.patch.object(usb, "format_identity", side_effect=[(disk, "1"), (disk, new_sequence)]),
                  mock.patch("builtins.input", return_value=answer), mock.patch.object(host, "run") as run):
                if new_sequence != "1":
                    with self.assertRaises(ValueError):
                        usb.format_fat32("/dev/sda")
                else:
                    self.assertEqual(usb.format_fat32("/dev/sda"), 0)
                run.assert_not_called()

    def test_led_distinguishes_success_and_failure_and_restores_heartbeat(self):
        with tempfile.TemporaryDirectory() as work:
            led = Path(work) / "sys_led"
            led.mkdir()
            (led / "brightness").write_text("1")
            (led / "max_brightness").write_text("1")
            for fails, expected in ((False, (3, 0.30)), (True, (2, 0.75))):
                (led / "trigger").write_text("none timer [heartbeat]")
                with (mock.patch.object(usb, "LED_ROOT", Path(work)), mock.patch.object(usb.time, "sleep"),
                      mock.patch.object(usb, "led_pulses") as pulses):
                    try:
                        with usb.export_led():
                            self.assertEqual((led / "trigger").read_text(), "timer")
                            self.assertEqual((led / "delay_on").read_text(), "80")
                            if fails:
                                raise ValueError("Testfehler")
                    except ValueError:
                        self.assertTrue(fails)
                    self.assertEqual(pulses.call_args.args[-2:], expected)
                    self.assertEqual((led / "trigger").read_text(), "heartbeat")

    def test_bootstrap_refuses_mac(self):
        if os.uname().sysname != "Darwin":
            self.skipTest("Test für macOS als Nicht-Zielplattform")
        result = subprocess.run(["sh", "bootstrap.sh"], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
