"""Install the Insel 02 preview on the reference R1 or a fresh Armbian eMMC."""
import argparse
import base64
import hashlib
import ipaddress
import json
import lzma
import re
import shlex
import subprocess
import sys
from pathlib import Path

import flash_r1

HERE = Path(__file__).resolve().parent
DEB = "fluxo-r1-preview_0.1.0~preview1_arm64.deb"
PACKAGE_HASH = "408777a012d035e209b3ea5bcbb5ef6b94a2047c2ac510f4202afa93f9a3d453"
REFERENCE = "192.168.10.217"


def target(address):
    ip = ipaddress.IPv4Address(address)
    if not any(ip in ipaddress.ip_network(net) for net in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")):
        raise ValueError("Bitte die lokale IPv4-Adresse des R1 eingeben.")
    return str(ip)


def ssh_options(mode):
    known = HERE / "r1.known_hosts" if mode == "reference" else HERE / "emmc.known_hosts"
    if mode == "reference" and not known.is_file():
        raise ValueError("Der bestätigte SSH-Geräteschlüssel fehlt. Bitte zuerst die Geräteidentität prüfen.")
    if mode == "reference":
        info = subprocess.check_output(["ssh-keygen", "-lf", str(known)], text=True).splitlines()
        if len(info) != 1 or info[0].split()[1] != "SHA256:QRRuOp35ow9ky+oQ49okEZSyMELCx3m8IBilqm2EcBY":
            raise ValueError("Die Gerätekennung des Referenzgeräts stimmt nicht.")
    strict = "yes" if mode == "reference" else "ask"
    options = ["ssh", "-F", "/dev/null", "-o", "StrictHostKeyChecking=" + strict,
               "-o", "UserKnownHostsFile=" + json.dumps(str(known), ensure_ascii=False), "-o", "GlobalKnownHostsFile=/dev/null",
               "-o", "UpdateHostKeys=no", "-o", "HostKeyAlgorithms=ssh-ed25519",
               "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes",
               "-o", "ConnectTimeout=8", "-o", "NumberOfPasswordPrompts=2"]
    if mode == "reference":
        # A new DHCP address must still authenticate as the same board.
        options += ["-o", "HostKeyAlias=" + REFERENCE]
    return options


def install(mode, address, user, package):
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", user):
        raise ValueError("Ungültiger Benutzername.")
    options = ssh_options(mode)
    if hashlib.sha256(package).hexdigest() != PACKAGE_HASH:
        raise ValueError("Das Paket wurde nach der Prüfung verändert.")
    encoded = base64.b64encode(package).decode("ascii")
    script = (HERE / "install-r1.sh").read_text(encoding="utf-8")
    command = shlex.join(["/bin/bash", "-c", script, "fluxo-r1", mode, PACKAGE_HASH, encoded])
    if user != "root":
        command = "sudo " + command
    print("2/4  Verbinde mit dem R1. Beim Tippen bleibt das Passwort unsichtbar.", flush=True)
    result = subprocess.run([*options, "-t", user + "@" + target(address), command])
    if result.returncode == 255:
        raise ValueError("Verbindung unterbrochen oder abgelehnt. LAN, IP und Geräteschlüssel prüfen. "
                         "Bei einer Unterbrechung den Gerätestand kontrollieren.")
    if result.returncode:
        raise ValueError("Einrichtung nicht bestätigt. Bitte die Meldung darüber prüfen.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="nur lokale Dateien prüfen")
    args = parser.parse_args()
    print("\n  Fluxo R1   ·   Insel 02   ·   Grafiktest\n")
    package = HERE / DEB
    flash_r1.check(package, PACKAGE_HASH)
    subprocess.run(["/bin/bash", "-n", str(HERE / "install-r1.sh")], check=True)
    print("1/4  Installationspaket geprüft.")
    if args.check:
        flash_r1.prepare(HERE)
        print("DEB, USB-Werkzeug, Loader und Armbian geprüft. Kein Gerät verbunden.")
        return
    print("\n  1   Vorschau auf dem laufenden R1 starten (LAN)")
    print("  2   R1 über USB neu aufsetzen (inklusive Sicherung)")
    print("  3   Nach dem Neustart Grafik und Autostart einrichten (LAN)")
    print("  0   Beenden\n")
    choice = input("Auswahl [1]  ").strip() or "1"
    if choice == "0":
        return
    if choice == "2":
        if not flash_r1.setup(HERE):
            return
        choice = "3"
    if choice not in ("1", "3"):
        raise ValueError("Bitte 1, 2 oder 3 wählen.")
    print("Monitor, Strom und LAN anschließen. Für Insel 02 wird Internet benötigt.")
    if choice == "1":
        address = target(input(f"R1-Adresse [Eingabetaste für {REFERENCE}]  ").strip() or REFERENCE)
        user = "root"
        print("Die Vorschau wird installiert und gestartet. Ein laufender Insel-02-Test wird abgelöst.")
    else:
        address = target(input("IP des neuen R1  ").strip())
        print("Für den Erststart nur eine direkte LAN-Verbindung zum Mac oder ein isoliertes Testnetz verwenden.")
        if input("Armbian-Erstanmeldung auf diesem Mac öffnen? [j/N]  ").strip().lower() in ("ja", "j"):
            print("Nur die Identität des direkt angeschlossenen R1 bestätigen.")
            print("Armbian fragt nach dem Erstpasswort und neuen Zugangsdaten.")
            print("Einen Administrator anlegen. Den Namen signage freilassen. Zum Abschluss exit eingeben.")
            session = subprocess.run([*ssh_options("emmc"), "-t", "root@" + address])
            if session.returncode:
                raise ValueError("Erstanmeldung beendet. Nach der Einrichtung mit Option 3 fortsetzen.")
        user = input("Neuer Armbian-Administrator  ").strip()
        print("Auf dem frisch installierten R1 werden Grafik, Vorschau und automatischer Start eingerichtet.")
        print("Bei einem unerwarteten SSH-Fingerabdruck abbrechen.")
    print("Die LAN-Einrichtung formatiert keinen Speicher.")
    if input(f"Auf {address} einrichten? [j/N]  ").strip().lower() not in ("j", "ja"):
        print("Abgebrochen. Keine Verbindung hergestellt.")
        return
    install("reference" if choice == "1" else "emmc", address, user, package.read_bytes())


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nAbgebrochen.")
    except subprocess.TimeoutExpired:
        sys.exit("Zeitlimit erreicht. Bei laufender Neuinstallation Strom und USB angeschlossen lassen.")
    except (ValueError, OSError, subprocess.CalledProcessError, lzma.LZMAError) as error:
        sys.exit(f"Stopp – {error}")
