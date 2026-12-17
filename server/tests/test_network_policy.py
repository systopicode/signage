import json
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fluxo import host
from fluxo.network_policy import NetworkPolicy, https_url, public_addresses


class NetworkPolicyTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.folder = Path(directory)
        self.policy = NetworkPolicy(self.folder, "172.27.73.1", True)
        self.routes = self.folder / "players.json"
        self.write_players("a")
        self.enterContext(patch.object(host, "PLAYER_SETTINGS_ROUTES", self.routes))

    def write_players(self, identity):
        self.routes.write_text(json.dumps({"updated_at": time.time(), "routes": {
            "1002": {"address": "172.27.73.194", "fingerprint": identity * 64},
            "1003": {"address": "172.27.73.195", "fingerprint": "b" * 64},
        }}))

    def test_cms_binding_and_reserved_feed(self):
        self.write_players("a")
        with self.assertRaises(ValueError):
            self.policy.update("player",dict(name="1002",enabled=True,url="https://site.example.org",expected="b"*64))
        self.assertEqual(self.policy.policy()["players"],{})
        with self.assertRaises(ValueError):
            self.policy.update("feed",dict(name="policy",enabled=True,url="https://site.example.org"))
        with self.assertRaises(ValueError):
            self.policy.cache_path("policy")

    def test_explicit_website_scope_and_revocation(self):
        self.assertFalse(self.policy.allows("172.27.73.194", "site.example.org"))
        self.policy.update("player", {"name": "1002", "enabled": True,
                                      "url": "https://site.example.org/start", "hosts": "media.example.net"})
        self.assertTrue(self.policy.allows("172.27.73.194", "site.example.org"))
        self.assertTrue(self.policy.allows("172.27.73.194", "media.example.net"))
        self.assertFalse(self.policy.allows("172.27.73.195", "site.example.org"))
        self.assertFalse(self.policy.allows("172.27.73.194", "other.example.org"))
        self.assertIsNone(self.policy.player_policy("1002", "172.27.73.195"))
        self.assertEqual(self.policy.player_policy("1002", "172.27.73.194")["url"], "https://site.example.org/start")
        with patch.object(self.policy, "players", return_value={}):
            self.policy.update("player", {"name": "1002", "enabled": False})
        self.assertFalse(self.policy.allows("172.27.73.194", "site.example.org"))
        self.policy.isolated = False
        with self.assertRaisesRegex(ValueError, "isolated"):
            self.policy.update("player", {"name": "1002", "enabled": True, "url": "https://site.example.org"})

    def test_existing_rules_require_approval_and_never_transfer_to_a_replacement(self):
        url = "https://site.example.org/start"
        options = {"name": "1002", "enabled": True, "url": url}
        address = "172.27.73.194"
        self.policy.path.write_text(json.dumps({"feeds": {}, "players": {
            "1002": {"url": url, "hosts": ["site.example.org"]},
        }}))
        for approve in (False, True):
            with self.subTest(approved_before_replacement=approve):
                if approve:
                    self.policy.update("player", options)
                    self.assertTrue(self.policy.allows(address, "site.example.org"))
                    self.write_players("c")
                self.assertFalse(self.policy.allows(address, "site.example.org"))
                self.assertIsNone(self.policy.player_policy("1002", address))
                self.assertEqual(self.policy.snapshot()["players"]["1002"], {
                    "url": url, "hosts": ["site.example.org"], "needs_approval": True,
                })
        self.policy.update("player", options)
        self.assertTrue(self.policy.allows(address, "site.example.org"))
        self.assertFalse(self.policy.snapshot()["players"]["1002"]["needs_approval"])

    def test_feed_state_is_local_and_expires(self):
        self.policy.update("feed", {"name": "weather", "enabled": True,
                                   "url": "https://weather.example.org/current", "interval": 300})
        self.assertEqual(self.policy.payload("weather"), b"")
        self.policy.cache_path("weather").write_bytes(b'{"temperature":10}')
        self.assertEqual(self.policy.payload("weather"), b'{"temperature":10}')
        with patch("fluxo.network_policy.time.time", return_value=time.time() + 2000):
            self.assertEqual(self.policy.payload("weather"), b"")
        self.policy.update("feed", {"name": "weather", "enabled": False})
        self.assertIsNone(self.policy.payload("weather"))
        self.assertFalse(self.policy.cache_path("weather").exists())

    def test_public_dns_validation_checks_every_resolved_address(self):
        def answer(address):
            return socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443)

        with patch.object(socket, "getaddrinfo", return_value=[answer("93.184.215.14")]):
            self.assertEqual(public_addresses("www.example.org", 443), [("93.184.215.14", 443)])
        with patch.object(socket, "getaddrinfo", return_value=[answer("93.184.215.14"), answer("127.0.0.1")]):
            with self.assertRaises(ValueError):
                public_addresses("www.example.org", 443)
        for url in ("http://example.org", "https://127.0.0.1", "https://example.org:8080", "https://example.local"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                https_url(url)
