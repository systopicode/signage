import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from fluxo import cli, config, host, usb
from fluxo.media import active_version, publish


SITE = config.Site("5873", "LED-Wand Foyer", "led-wand-foyer", "eth0", "eth1",
                   "isoliert", "172.27.73.1/24", "172.27.73.50", "172.27.73.199")


class ConfigTest(unittest.TestCase):
    def test_device_names_and_default_endpoint(self):
        self.assertEqual(config.suggest_alias("Öffentliche LED-Wand"), "oeffentliche-led-wand")
        self.assertEqual(SITE.verify().names, ["fluxo-5873", "led-wand-foyer"])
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

    def test_device_page_escapes_labels_and_shows_identity(self):
        template = Path(__file__).resolve().parents[1] / "status.html"
        page = host.device_page_html(replace(SITE, label='Foyer <script>'), template)
        self.assertIn("Foyer &lt;script&gt;", page)
        self.assertIn("<dd>5873</dd>", page)
        self.assertIn("<dd>led-wand-foyer</dd>", page)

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
        self.assertIn("host-record=fluxo-5873,led-wand-foyer,172.27.73.1", dns)
        self.assertNotIn('dport 67 accept', host.firewall(replace(SITE, mode="kundennetz")))
        lan_rule = host.firewall(SITE)
        self.assertIn('iifname "eth1" ip saddr 172.27.73.0/24 tcp dport 443 accept', lan_rule)
        self.assertNotIn('iifname "eth0" ip saddr', lan_rule)
        self.assertIn('policy drop', lan_rule)
        self.assertIn('iifname "eth0" ip saddr 192.168.2.1 tcp dport 22 accept',
                      host.firewall(replace(SITE, setup_ssh="192.168.2.1")))
        relay = __import__("json").loads(host.relay_config(SITE, {"token": "t", "api": "k"}))
        self.assertEqual(relay["http_server"]["address"], "127.0.0.1")
        self.assertEqual(relay["client"]["allowed_origins"], ["https://fluxo-5873", "https://led-wand-foyer"])

    def test_vpn_routes_only_to_hub_and_rejects_lan_overlap(self):
        hub = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
        site = replace(SITE, vpn_public_key=hub, vpn_address="10.213.67.2", vpn_gateway="10.213.67.1").verify()
        self.assertIn("AllowedIPs = 10.213.67.1/32", host.wireguard_config(site, "fixture"))
        with self.assertRaises(ValueError):
            replace(site, vpn_gateway="172.27.73.2").verify()


class WireGuardSetupTest(unittest.TestCase):
    def test_device_status_requires_recent_handshake_and_wan_route(self):
        site = replace(SITE, vpn_public_key="fixture")
        for route, handshake, expected in (("eth0", 990, "connected"), ("eth0", 800, "disconnected"),
                                           ("", 990, "disconnected")):
            with (self.subTest(route=route, handshake=handshake), mock.patch.object(host, "load_site", return_value=site),
                  mock.patch.object(host, "default_wan", return_value=route),
                  mock.patch.object(host, "service_active", return_value=True),
                  mock.patch.object(cli, "latest_handshake", return_value=handshake),
                  mock.patch.object(cli.time, "time", return_value=1000), mock.patch.object(cli, "atomic_write") as write):
                cli.write_device_status(None)
                self.assertEqual(__import__("json").loads(write.call_args.args[1]),
                                 {"wireguard": expected, "updated_at": 1000})

    def test_device_key_is_shown_before_the_hub_confirmation(self):
        output = io.StringIO()

        def postpone(prompt):
            self.assertIn("Öffentlicher Geräteschlüssel: device-key", output.getvalue())
            self.assertIn("Peer am Hub gespeichert", prompt)
            return "nein"

        with (contextlib.redirect_stdout(output), mock.patch.object(host, "ensure_private_key", return_value="private"),
              mock.patch.object(host, "out", return_value="device-key"), mock.patch("builtins.input", side_effect=postpone),
              mock.patch.object(host, "persist_vpn") as persist, mock.patch.object(cli, "atomic_write") as write):
            self.assertEqual(cli.pair_wireguard(SITE, "ja"), 0)
        persist.assert_not_called()
        write.assert_not_called()
        self.assertIn("sudo fluxo-server wireguard", output.getvalue())
        self.assertNotIn("private", output.getvalue())

    def test_reports_failed_handshake_and_keeps_settings_for_retry(self):
        hub_key = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
        entries = ["ja", "", hub_key, "10.213.67.2", "10.213.67.1"]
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
        self.assertIn("FAIL WireGuard-Handshake", output.getvalue())
        self.assertIn("sudo fluxo-server check --expect-vpn", output.getvalue())


class PublishTest(unittest.TestCase):
    def test_active_content_survives_bad_release_and_conflicting_retries(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            source, content, bad = (root / name for name in ("source", "content", "bad"))
            source.mkdir()
            page = source / "index.html"
            page.write_text("version 1")
            publish(content, source, "v1")
            publish(content, source, "v1")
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
        self.assertEqual(usb.usb_partitions(tree), [target, legacy])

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
