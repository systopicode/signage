"""Install the Insel 02 preview on the reference R1 or a separate Armbian SD."""
import argparse
import base64
import hashlib
import json
import ipaddress
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEB = "fluxo-r1-preview_0.1.0~preview1_arm64.deb"
PACKAGE_HASH = "408777a012d035e209b3ea5bcbb5ef6b94a2047c2ac510f4202afa93f9a3d453"
IMAGE = "Armbian_26.11.3_Youyeetoo-r1-v3_trixie_vendor_6.1.172_minimal.img.xz"
IMAGE_HASH = "3f89a3ce4436294e1ae5ce4e2d6e6d0fe744eb438efea131a2bfb9b3b2337747"
REFERENCE = "192.168.10.217"
IMAGER = "Armbian.Imager_2.5.1_aarch64.dmg"
IMAGER_HASH = "d3467929bd95006b459ab97e0d321609660c36d8c183a75a85959ae77fd3d1c0"


def check(path, expected):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"{path.name} ist verändert. Bitte das geprüfte Paket erneut kopieren.")


def target(address):
    ip = ipaddress.IPv4Address(address)
    if not any(ip in ipaddress.ip_network(net) for net in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")):
        raise ValueError("Bitte die lokale IPv4-Adresse des R1 eingeben.")
    return str(ip)


def install(mode, address, user, package):
    known = HERE / "r1.known_hosts" if mode == "reference" else HERE / "sd.known_hosts"
    if mode == "reference" and not known.is_file():
        raise ValueError("Der bestätigte SSH-Geräteschlüssel fehlt. Bitte zuerst die Geräteidentität prüfen.")
    if mode == "reference":
        info = subprocess.check_output(["ssh-keygen", "-lf", str(known)], text=True).splitlines()
        if len(info) != 1 or info[0].split()[1] != "SHA256:QRRuOp35ow9ky+oQ49okEZSyMELCx3m8IBilqm2EcBY":
            raise ValueError("Die Gerätekennung des Referenzgeräts stimmt nicht.")
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", user):
        raise ValueError("Ungültiger Benutzername.")
    strict = "yes" if mode == "reference" else "ask"
    options = ["ssh", "-F", "/dev/null", "-o", "StrictHostKeyChecking=" + strict,
               "-o", "UserKnownHostsFile=" + json.dumps(str(known), ensure_ascii=False), "-o", "GlobalKnownHostsFile=/dev/null",
               "-o", "UpdateHostKeys=no", "-o", "HostKeyAlgorithms=ssh-ed25519",
               "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes",
               "-o", "ConnectTimeout=8", "-o", "NumberOfPasswordPrompts=2"]
    if mode == "reference":
        # A new DHCP address must still authenticate as the same board.
        options += ["-o", "HostKeyAlias=" + REFERENCE]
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
    check(package, PACKAGE_HASH)
    subprocess.run(["/bin/bash", "-n", str(HERE / "install-r1.sh")], check=True)
    print("1/4  Installationspaket geprüft.")
    if args.check:
        print("Lokaler Test bestanden. Kein Gerät verbunden.")
        return
    print("\n  1   Vorhandenen R1 starten (empfohlen)")
    print("  2   Neue microSD vorbereiten")
    print("  3   Vorschau auf einem frisch von microSD gestarteten R1 einrichten")
    print("  0   Beenden\n")
    choice = input("Auswahl [1]  ").strip() or "1"
    if choice == "0":
        return
    if choice == "2":
        image = HERE / IMAGE
        if not image.exists():
            image = Path.home() / "Downloads/Fluxo-Archiv/R1-2026-12-15" / IMAGE
        check(image, IMAGE_HASH)
        imager = HERE / IMAGER
        check(imager, IMAGER_HASH)
        print("Image geprüft. Im Armbian Imager diese Datei als lokales Image wählen.")
        print(image)
        print("Nur eine leere microSD wählen. Schreiben löscht die Karte. Prüfung abwarten.")
        print("Erststart und Geräteprüfung siehe EINRICHTUNG.md. Danach diesen Starter mit 3 öffnen.")
        subprocess.run(["open", "-R", str(image)], check=True)
        if Path("/Applications/Armbian Imager.app").is_dir():
            subprocess.run(["open", "/Applications/Armbian Imager.app"], check=True)
        else:
            print("Im geöffneten Fenster Armbian Imager in Programme ziehen und starten.")
            subprocess.run(["open", str(imager)], check=True)
        return
    if choice not in ("1", "3"):
        raise ValueError("Bitte 1, 2 oder 3 wählen.")
    print("Monitor, Strom und LAN anschließen. Für Insel 02 wird Internet benötigt.")
    if choice == "1":
        address = target(input(f"R1-Adresse [Eingabetaste für {REFERENCE}]  ").strip() or REFERENCE)
        user = "root"
        print("Die Vorschau wird installiert und gestartet. Ein laufender Insel-02-Test wird abgelöst.")
    else:
        address = target(input("IP des neuen R1  ").strip())
        user = input("Administrator auf der neuen Karte  ").strip()
        print("Auf der neuen Karte werden Grafik, Vorschau und automatischer Start eingerichtet.")
        print("Den neuen SSH-Fingerabdruck zuerst am R1 vergleichen. Bei Abweichung abbrechen.")
    print("Der Assistent formatiert keinen Speicher.")
    if input(f"Auf {address} einrichten? [j/N]  ").strip().lower() not in ("j", "ja"):
        print("Abgebrochen. Keine Verbindung hergestellt.")
        return
    install("reference" if choice == "1" else "sd", address, user, package.read_bytes())


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nAbgebrochen.")
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Stopp – {error}")
