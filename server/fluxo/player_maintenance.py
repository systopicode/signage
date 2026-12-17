"""One registered PLAYER's SSH transport on an authenticated maintenance session."""
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import syslog
import threading
import time

STATUS = Path("/run/fluxo-status/status.json")


def destination(status, server, player):
    stamp = status.get("updated_at")
    if type(stamp) is not int or not 0 <= time.time() - stamp <= 95:
        raise ValueError("SERVER-Status veraltet. Bitte auf die nächste Gerätemeldung warten.")
    if (server != "fluxo-" + str(status.get("device_id")) or status.get("lan_mode") != "isoliert"
            or status.get("checks", {}).get("lan") != "ok"):
        raise ValueError("SERVER oder isoliertes PLAYER-LAN nicht bestätigt.")
    rows = [p for p in status["player_admin"] if p.get("id") == player]
    if len(rows) != 1:
        raise ValueError("PLAYER nicht eindeutig online. Anschluss und Registrierung am SERVER prüfen.")
    if rows[0].get("softwarePackage") == "APK":
        raise ValueError("Android-PLAYER bitte mit update-player.py über diesen SERVER aktualisieren.")
    ip = ipaddress.IPv4Address(rows[0]["address"])
    lan = ipaddress.IPv4Interface(status["player_network"])
    if ip not in lan.network or ip in (lan.ip, lan.network.network_address, lan.network.broadcast_address):
        raise ValueError("PLAYER liegt außerhalb des Geräte-LANs.")
    routes = json.loads(subprocess.check_output(
        ["/usr/sbin/ip", "-j", "-4", "route", "get", str(ip)], timeout=4))
    if (len(routes) != 1 or routes[0].get("dev") != status["player_lan"]
            or routes[0].get("prefsrc") != str(lan.ip) or "gateway" in routes[0]):
        raise ValueError("Keine direkte Route im PLAYER-LAN.")
    return str(ip), str(lan.ip)


def transport(conn):
    # The maintenance workstation and PLAYER authenticate each other end to end.
    def upload():
        try:
            while data := os.read(0, 65536):
                conn.sendall(data)
            conn.shutdown(socket.SHUT_WR)
        except OSError:
            conn.close()

    threading.Thread(target=upload, daemon=True).start()
    while data := conn.recv(65536):
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()


def main(server, player):
    if (not re.fullmatch(r"fluxo-[0-9]{4}", server) or not re.fullmatch(r"[0-9]{4}", player)
            or socket.gethostname() != server or os.getuid() == 0):
        raise ValueError("SERVER- und PLAYER-ID prüfen.")
    address, source = destination(json.loads(STATUS.read_text()), server, player)
    with socket.create_connection((address, 22), timeout=5, source_address=(source, 0)) as conn:
        conn.settimeout(None)
        syslog.syslog(syslog.LOG_NOTICE, f"PLAYER maintenance {server} -> fluxo-{player} uid={os.getuid()}")
        transport(conn)


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"PLAYER-Wartung nicht möglich: {error}")
