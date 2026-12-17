"""Internet permissions use observed identities only, never raw request addresses."""
import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fluxo import diagnostics, host, lan_access, player_admin
from fluxo.network_policy import NetworkPolicy
from fluxo.server_config import ServerConfig

SITE = host.Site("5873", "Test", "", "eth0", "eth1", "isoliert", "172.27.73.1/24")
IP = "172.27.73.52"
MAC = "02:11:22:33:44:55"


class DeviceInternetTest(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("grp.getgrnam", return_value=SimpleNamespace(gr_gid=os.getgid())))
        self.enterContext(patch.multiple(lan_access, STATE=folder / "state", LOCK=folder / "lock",
                                         DISABLED=folder / "disabled",
                                         GRANTS=folder / "permissions"))
        self.enterContext(patch.object(player_admin, "REGISTRY", folder))
        self.enterContext(patch.object(host, "DHCP_LEASES", folder / "leases"))
        self.enterContext(patch.object(host, "INTERNET_HOSTS", folder / "hosts"))
        self.run = self.enterContext(patch.object(host, "run"))
        self.run.return_value.stdout = "[]"
        self.real_apply = lan_access.apply
        self.apply = self.enterContext(patch.object(lan_access, "apply"))
        self.policy = NetworkPolicy(folder, SITE.lan_ip, True)
        host.DHCP_LEASES.write_text(f"0 {MAC} {IP} lobby *\n")
        report = lan_access.refresh(SITE)
        self.key = next(iter(lan_access.snapshot()["available"]))
        self.assertNotIn(MAC, json.dumps([report, lan_access.snapshot()]))
        self.assertEqual(lan_access.STATE.stat().st_mode & 0o777, 0o640)

    def test_persist_revalidate_and_revoke_offline(self):
        lan_access.refresh(SITE, (self.key, True))
        self.apply.assert_called_with(SITE, {IP: MAC})
        lan_access.refresh(SITE)
        self.assertEqual(self.policy.snapshot()["internet"]["grants"], {self.key: IP})
        host.DHCP_LEASES.write_text(f"0 02:00:00:00:00:02 {IP} new *\n")
        lan_access.refresh(SITE)
        self.apply.assert_called_with(SITE, {})
        with self.assertRaises(ValueError):
            lan_access.refresh(SITE, (self.key, True))
        host.DHCP_LEASES.write_text("")
        lan_access.refresh(SITE, (self.key, False))
        self.assertEqual(lan_access.snapshot()["grants"], {})

    def test_reject_player_conflict_unknown_and_customer_network(self):
        self.run.return_value.stdout = json.dumps([dict(dst=IP, lladdr="02:aa:aa:aa:aa:aa", state=["REACHABLE"])])
        with self.assertRaises(ValueError):
            lan_access.refresh(SITE, (self.key, True))
        self.run.return_value.stdout = "[]"
        (player_admin.REGISTRY / IP).write_text("a" * 64)
        with self.assertRaises(ValueError):
            lan_access.refresh(SITE, (self.key, True))
        with self.assertRaises(ValueError):
            lan_access.refresh(replace(SITE, mode="kundennetz"), (self.key, True))
        for value in (IP, "a" * 64, None):
            with self.assertRaises(ValueError):
                lan_access.refresh(SITE, (value, True))
        self.apply.assert_not_called()

    def test_failed_apply_does_not_grant_or_restore_access(self):
        for enabled in (True, False):
            if not enabled:
                lan_access.refresh(SITE, (self.key, True))
            self.apply.side_effect = [OSError("DHCP reload failed"), None]
            with self.assertRaises(OSError):
                lan_access.refresh(SITE, (self.key, enabled))
            self.apply.assert_called_with(SITE, {})
            self.apply.side_effect = None
            lan_access.refresh(SITE)
            self.assertEqual(lan_access.snapshot()["grants"], {})

    def test_revocation_survives_discovery_failure(self):
        lan_access.refresh(SITE, (self.key, True))
        self.run.side_effect = OSError("no neighbours")
        with self.assertRaises(OSError):
            lan_access.refresh(SITE, (self.key, False))
        self.apply.assert_called_with(SITE, {})
        self.assertEqual(lan_access.read_grants(), {})
        self.assertTrue(lan_access.snapshot()["stale"])
        self.run.side_effect = None
        lan_access.refresh(SITE)
        self.assertEqual(lan_access.snapshot()["grants"], {})

    def test_ambiguous_or_stale_identity_cannot_receive_new_grant(self):
        for addr, state in (("172.27.73.98", "REACHABLE"), (IP, "STALE")):
            if addr == IP:
                host.DHCP_LEASES.write_text("")
            self.run.return_value.stdout = json.dumps([dict(dst=addr, lladdr=MAC, state=[state])])
            lan_access.refresh(SITE)
            self.assertEqual(lan_access.snapshot()["available"], {})
            with self.assertRaises(ValueError):
                lan_access.refresh(SITE, (self.key, True))
        self.run.return_value.stdout = json.dumps([dict(dst=IP, lladdr=MAC, state=["REACHABLE"])])
        lan_access.refresh(SITE, (self.key, True))
        self.apply.assert_called_with(SITE, {IP: MAC})

    def test_registration_revokes_prior_grants(self):
        lan_access.refresh(SITE, (self.key, True))
        player_admin.register(SITE, IP, "a" * 64)
        self.apply.assert_called_with(SITE, {})
        player_admin.remove(SITE, IP)
        lan_access.refresh(SITE)
        self.assertNotIn(self.key, lan_access.snapshot()["grants"])

    def test_site_lock_blocks_existing_and_new_permissions_but_not_revocation(self):
        lan_access.refresh(SITE, (self.key, True))
        lan_access.DISABLED.touch()
        lan_access.refresh(SITE)
        self.apply.assert_called_with(SITE, {})
        self.assertTrue(lan_access.snapshot()["disabled"])
        with self.assertRaises(ValueError):
            lan_access.refresh(SITE, (self.key, True))
        lan_access.refresh(SITE, (self.key, False))
        self.assertEqual(lan_access.read_grants(), {})

    def test_corrupt_storage_closes_access(self):
        for bad in ([], {self.key: "invalid"}, {"bad": IP}):
            lan_access.GRANTS.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                lan_access.refresh(SITE)
            self.apply.assert_called_with(SITE, {})
            self.assertTrue(lan_access.snapshot()["stale"])

    def test_require_regular_input_files(self):
        for path in (host.DHCP_LEASES, lan_access.GRANTS):
            target = path.with_suffix(".data")
            target.write_bytes(b"{}")
            path.unlink(missing_ok=True)
            path.symlink_to(target)
            with self.assertRaises(OSError):
                lan_access.refresh(SITE)
            self.apply.assert_called_with(SITE, {})
            path.unlink()

    def test_strict_check_requires_empty_sets_no_forwarding_and_site_policy(self):
        lan_access.DISABLED.touch()
        lan_access.refresh(SITE)
        sets = [{"set": {"name": name}} for name in ("internet_clients", "internet_replies")]
        with (patch.object(diagnostics, "config_matches", return_value=True),
              patch.object(diagnostics, "firewall_loaded", return_value=True),
              patch.object(diagnostics, "command") as command,
              patch.object(Path, "read_text", return_value="0") as flag):
            command.return_value = json.dumps({"nftables": sets})
            self.assertTrue(diagnostics.device_internet_locked(SITE))
            flag.return_value = "1"
            self.assertFalse(diagnostics.device_internet_locked(SITE))
            flag.return_value = "0"
            lan_access.GRANTS.write_text(json.dumps({self.key: IP}))
            self.assertFalse(diagnostics.device_internet_locked(SITE))
            lan_access.GRANTS.unlink()
            sets[0]["set"]["elem"] = [IP]
            command.return_value = json.dumps({"nftables": sets})
            self.assertFalse(diagnostics.device_internet_locked(SITE))
            command.return_value = ""
            self.assertFalse(diagnostics.device_internet_locked(SITE))

    def test_fallback_if_nft_unavailable(self):
        self.run.side_effect = OSError("no nft")
        with patch.object(lan_access, "forwarding") as forward:
            with self.assertRaises(OSError):
                self.real_apply(SITE, {})
            forward.assert_called_once_with(SITE, False)

    def test_public_only_and_expiring(self):
        self.run.return_value.stdout = json.dumps([{"dst": "default"}, {"dst": "11.20.30.0/24"}])
        rules = lan_access.rules({IP: MAC})
        self.assertIn("11.20.30.0/24", rules)
        self.assertIn("192.168.0.0/16", rules)
        self.assertIn(IP + " . " + MAC, rules)
        self.assertNotIn("add element", lan_access.rules({}))
        self.assertIn("timeout 90s", host.firewall(SITE))
        self.assertNotIn("masquerade", host.firewall(replace(SITE, mode="kundennetz")))

    def test_reject_invalid_requests_before_socket(self):
        with patch("socket.socket") as connect:
            for name in (IP, "x" * 64, "", ["attack"]):
                with self.assertRaises(ValueError):
                    self.policy.update("device", dict(name=name, enabled=True))
            self.policy.isolated = False
            with self.assertRaises(ValueError):
                self.policy.update("device", dict(name=self.key, enabled=True))
            connect.assert_not_called()

    def test_session_levels_rotate_and_deny_pin_usb(self):
        from email.message import Message
        from io import BytesIO
        from urllib.parse import urlsplit
        cfg = ServerConfig("admin-fixture-secret", pin="0123456789")
        cookie = ""
        def post(action, data):
            nonlocal cookie
            payload = (data if isinstance(data, str) else json.dumps(data)).encode()
            headers = Message()
            headers["Host"] = "fixture.local"
            headers["Origin"] = "https://fixture.local"
            headers["Cookie"] = cookie
            headers["Content-Type"] = "application/x-www-form-urlencoded" if action=="login" else "application/json"
            headers["Content-Length"] = str(len(payload))
            def reply(code, body, response, *args, **kwargs):
                nonlocal cookie
                if "Set-Cookie" in response:
                    cookie = response["Set-Cookie"].split(";")[0]
                return code
            req = SimpleNamespace(command="POST", headers=headers, rfile=BytesIO(payload), reply=reply)
            return cfg.serve(req,urlsplit(host.CONFIG_URL_PATH+action))
        self.assertEqual(post("login","password=0123456789"),303)
        basic = cookie
        usb = dict(operation="Allow USB input", instance="a"*64, password="session")
        with patch("fluxo.usb_controls.request", side_effect=[True,[]]) as apply:
            self.assertEqual(post("usb",usb),403)
            apply.assert_not_called()
            self.assertEqual(post("unlock",dict(password="admin-fixture-secret")),303)
            admin = cookie
            self.assertNotEqual(basic,admin)
            self.assertEqual(post("usb",usb),200)
            self.assertEqual(post("lock",{}),303)
            self.assertEqual(post("usb",usb),403)
            for stale in (basic,admin):
                cookie = stale
                self.assertEqual(post("usb",usb),401)
            self.assertEqual(apply.call_count,2)

    def test_password_limit_never_prevents_revoke_or_enters_audit(self):
        config = ServerConfig("fixture-admin-9", self.policy)
        request = Mock()
        request.peer_address.return_value = "192.0.2.1"
        request.reply.side_effect = lambda status, *args: status
        grant = {"name": self.key, "enabled": True}
        with (self.assertLogs(level="INFO") as audit, patch.object(lan_access, "request_change") as send):
            self.assertEqual(config.device_access(request, grant | {"password": "other-test-value"}), 403)
            self.assertEqual(config.device_access(request, grant | {"password": "fixture-admin-9"}), 429)
            send.assert_not_called()
            self.assertEqual(config.device_access(request, grant | {"enabled": False}), 200)
            send.assert_called_once_with(self.key, False)
        log = " ".join(audit.output)
        self.assertIn("peer=192.0.2.1", log)
        self.assertIn("action=revoke status=200", log)
        for secret in ("other-test-value", "fixture-admin-9", self.key, MAC):
            self.assertNotIn(secret, log)
