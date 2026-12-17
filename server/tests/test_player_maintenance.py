"""PLAYER maintenance uses only a recent verified address on the isolated link."""
import json
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from fluxo import player_maintenance as maintenance


class Remote(unittest.TestCase):
    def setUp(self):
        self.row = dict(id="1002", address="172.27.73.77", softwarePackage="DEB")
        self.status = dict(updated_at=int(time.time()), device_id="1001", checks={"lan":"ok"},
                           lan_mode="isoliert", player_network="172.27.73.1/24",
                           player_lan="eth1", player_admin=[self.row])

    def resolve(self, **fields):
        return maintenance.destination(dict(self.status, **fields), "fluxo-1001", "1002")

    def test_require_current_unique_registered_player(self):
        for changes in (dict(updated_at=0), dict(updated_at=int(time.time())+600), dict(device_id="9999"),
                        dict(lan_mode="kundennetz"), dict(checks={}), dict(player_admin=[]),
                        dict(player_admin=[self.row]*2),
                        dict(player_admin=[dict(self.row, softwarePackage="APK")]),
                        dict(player_admin=[dict(self.row, id="1003")])):
            with self.subTest(changes=changes):
                self.assertRaises(ValueError, self.resolve, **changes)

    def test_address_changes_only_on_direct_device_lan(self):
        with patch.object(maintenance.subprocess, "check_output") as ip:
            route = dict(dev="eth1", prefsrc="172.27.73.1")
            ip.return_value = json.dumps([route])
            for address in ("172.27.73.77", "172.27.73.120"):
                self.row["address"] = address
                self.assertEqual(self.resolve(), (address, "172.27.73.1"))
                self.assertEqual(ip.call_args.args[0][-1], address)
            for change in (dict(dev="eth0"),dict(gateway="172.27.73.2"),dict(prefsrc="192.168.0.1")):
                ip.return_value = json.dumps([dict(route, **change)])
                self.assertRaises(ValueError, self.resolve)
            ip.reset_mock()
            for address in ("172.27.73.1", "172.27.73.0", "172.27.73.255", "127.0.0.1", "192.168.2.5"):
                self.row["address"] = address
                self.assertRaises(ValueError, self.resolve)
            ip.assert_not_called()

    def test_full_duplex_and_half_close(self):
        local, remote = socket.socketpair()
        with local, remote:
            proc = subprocess.Popen([sys.executable, "-B", "-c",
                "import socket,sys; from fluxo.player_maintenance import transport; "
                "transport(socket.socket(fileno=int(sys.argv[1])))", str(local.fileno())],
                pass_fds=(local.fileno(),), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            with proc:
                self.addCleanup(lambda: proc.poll() is None and proc.kill())
                remote.settimeout(4)
                remote.sendall(b"hello")
                proc.stdin.write(b"request")
                proc.stdin.close()
                self.assertEqual(remote.recv(7, socket.MSG_WAITALL), b"request")
                self.assertEqual(remote.recv(1), b"")
                remote.sendall(b" reply")
                remote.shutdown(socket.SHUT_WR)
                self.assertEqual(proc.wait(timeout=4), 0)
                self.assertEqual(proc.stdout.read(), b"hello reply")
