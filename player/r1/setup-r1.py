"""Install the fluxo PLAYER on the reference PLAYER or a fresh Armbian eMMC."""
import argparse
import base64
import getpass
import hashlib
import ipaddress
import json
import lzma
import os
import re
import secrets
import shlex
import socket
import shutil
import ssl
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import time
from pathlib import Path

import certificate
import flash_r1
import preflight

HERE = Path(__file__).resolve().parent
DEB = "fluxo-r1_0.1.26_arm64.deb"
PACKAGE_HASH = "7cc5c4d99597b6aa672895fd6e174a399cdec3f45572597dba0850f7c2fc64ef"
REFERENCE = "192.168.10.217"


def new_password():
    alphabet = "23456789abcdefghjkmnpqrstuvwxyz"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(4))


def identity():
    while True:
        number = input("Vier Ziffern auf dem PLAYER-Etikett     fluxo-").strip().lower()
        match = re.fullmatch(r"(?:fluxo-)?([0-9]{4})", number)
        if match:
            return "fluxo-" + match[1]
        print("Bitte genau vier Ziffern eingeben. Die Nummer muss für diesen PLAYER reserviert sein.")


def suggest_address(user):
    try:
        leases = Path("/var/db/dhcpd_leases").read_text(errors="replace")
    except OSError:
        return ""
    found = set()
    for record in re.findall(r"\{([^{}]*)\}", leases):
        fields = dict(re.findall(r"^\s*([a-z_]+)=(\S+)", record, re.MULTILINE))
        if fields.get("name") not in ("youyeetoo-r1-v3", user):
            continue
        try:
            if int(fields["lease"], 0) > time.time():
                found.add(target(fields["ip_address"]))
        except (KeyError, ValueError):
            continue
    return next(iter(found)) if len(found) == 1 else ""


def wait_for_address(user, timeout=90):
    if sys.platform.startswith("linux"):
        return ""
    print("Suche den PLAYER. LAN anschließen und Internetfreigabe am Mac einschalten.", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        address = suggest_address(user)
        if address:
            try:
                with socket.create_connection((address, 22), timeout=1):
                    return address
            except OSError:
                pass
        time.sleep(2)
    return ""


def player_address(user):
    default = wait_for_address(user)
    while True:
        prompt = (f"PLAYER erreichbar. Enter zum Bestätigen oder IP eingeben [{default}]  " if default else
                  "Kein eindeutiger PLAYER erreichbar. Enter für neue Suche oder IP eingeben  ")
        entry = input(prompt).strip() or default
        if not entry:
            default = wait_for_address(user)
            continue
        try:
            return target(entry)
        except ValueError:
            print("Bitte die lokale IPv4-Adresse des PLAYER eingeben.")


def choose_credentials(user):
    print("\n2 · Zugang für " + user)
    print("Wartungspasswort für das Gerät und separate PIN für PLAYER Config.")
    print("Zusätzlich erhält PLAYER Config ein eigenes Adminpasswort. Alle drei Einträge privat in Passbolt sichern.")
    choice = input("Enter für Vorschläge oder E für eigene Eingaben  ").strip().lower()
    if choice == "e":
        while True:
            admin = getpass.getpass("Wartungspasswort  ")
            if not re.fullmatch(r"[!-~]{16,96}", admin) or admin.startswith("-"):
                print("16 bis 96 druckbare ASCII-Zeichen, ohne Leerzeichen und ohne Minus am Anfang.")
            elif admin == getpass.getpass("Passwort wiederholen  "):
                break
            else:
                print("Die Eingaben stimmen nicht überein.")
        pin = certificate.ask_pin()
    elif not choice:
        admin = new_password()
        pin = f"{secrets.randbelow(10**8):08d}"
    else:
        raise ValueError("Keine Zugangsdaten gesetzt.")
    web = secrets.token_urlsafe(18)
    print("\033[?1049h\033[2J\033[H", end="", flush=True)
    try:
        print(f"fluxo PLAYER · {user} · In Passbolt sichern\n")
        if not choice:
            print(f"Wartungspasswort   {admin}")
            print(f"PLAYER-PIN         {pin}\n")
        print(f"Web-Adminpasswort   {web}")
        if input("Wartungspasswort, PIN und Web-Adminpasswort gespeichert? [j/N]  ").strip().lower() not in ("j", "ja"):
            raise ValueError("Keine Zugangsdaten gesetzt.")
        return admin, certificate.pin_record(pin.encode()), certificate.web_record(web.encode())
    finally:
        print("\033[2J\033[H\033[?1049l", end="", flush=True)


def identity_path():
    # Prefer the original R1 key. The NanoPi guide also uses fluxo_admin.
    folder = Path.home() / ".ssh"
    for name in ("id_ed25519", "fluxo_admin"):
        if (folder/name).is_file() and (folder/(name+".pub")).is_file():
            return folder/name
    raise ValueError("Persönliches Schlüsselpaar fehlt. In ~/.ssh id_ed25519 oder fluxo_admin mit .pub prüfen.")


def public_key():
    private = identity_path()
    path = private.with_suffix(".pub")
    fields = path.read_text().split()
    if len(fields) < 2 or fields[0] != "ssh-ed25519":
        raise ValueError("Kein gültiger öffentlicher Ed25519-Schlüssel.")
    key = " ".join(fields[:2])
    info = subprocess.check_output(["ssh-keygen", "-lf", "-"], input=key+"\n", text=True)
    fingerprint = info.split()[1]
    if subprocess.check_output(["ssh-keygen", "-lf", str(private)], text=True).split()[1] != fingerprint:
        raise ValueError("Die Dateien des Wartungsschlüssels passen nicht zusammen.")
    print(f"Wartungsschlüssel dieses Rechners  {private.name} · {fingerprint}")
    return key


def start_page(keep=False):
    default = "bisherige Adresse behalten" if keep else "lokale Einrichtung"
    while True:
        url = input(f"Start-URL (HTTPS ohne Zugangsdaten, Enter für {default})  ").strip()
        if not url:
            return ""
        try:
            parts = urlsplit(url)
            if (len(url) <= 2048 and url.startswith("https://") and url.isascii()
                    and url.isprintable() and " " not in url and "\\" not in url
                    and parts.hostname and parts.username is None and parts.port != 0
                    and "%" not in parts.netloc and not parts.netloc.endswith(":")):
                return url
        except ValueError:
            pass
        print("Bitte eine gültige https://-Adresse ohne Leerzeichen oder Zugangsdaten eingeben.")


def guided(package, resume=False):
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError("Bitte den PLAYER-Assistenten direkt im Terminal starten.")
    print("\n1 · PLAYER auswählen\nNur den PLAYER per LAN am Rechner anschließen. Monitor und Strom anlassen.")
    user = identity()
    label = ""
    if not resume:
        while True:
            label = input("Anzeigename, z. B. Insel 03 (Enter zum Überspringen)  ").strip()
            if len(label) <= 64 and label.isprintable():
                break
            print("Bitte einen Namen mit maximal 64 druckbaren Zeichen wählen.")
    url = start_page(keep=resume)
    address = player_address(user)
    key = public_key()
    print(f"\n{user}  ·  {label or 'PLAYER'}  ·  {address}")
    print("Für SSH brauchst du anschließend diesen Schlüssel. Wartungspasswort für Konsole und sudo.")
    print("Geräteschlüssel bei erster Verbindung am PLAYER vergleichen. An der Konsole hilft")
    print("ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub")
    print("fluxo installiert die PLAYER-Software, prüft sie und startet den PLAYER neu.")
    if input("Diesen PLAYER jetzt einrichten? [j/N]  ").strip().lower() not in ("j", "ja"):
        return
    if not resume:
        admin = first_login(address, user, label, key)
    else:
        print("\n2 · Bestehendes Konto verwenden. Wartungspasswort und bestehende PIN bleiben erhalten.")
        admin = getpass.getpass(f"Wartungspasswort für {user}  ")
    finish_setup(address, user, package, admin, url)


def first_login(address, user, label, key):
    script = (HERE / "first_boot.py").read_text()
    def command(action):
        return shlex.join(["python3", "-BI", "-c", script, user, action])

    print("Beim frischen PLAYER einmal das Startpasswort 1234 eingeben. Gerätekennung am Direktanschluss prüfen.")
    with tempfile.TemporaryDirectory(prefix="r1-", dir="/tmp") as directory:
        socket = str(Path(directory) / "login")
        host = "root@" + address
        ssh = [*ssh_options("emmc", enrolled=True), "-S", socket, "-o", "BatchMode=yes"]
        try:
            probe = [*ssh_options("emmc"), "-M", "-S", socket, "-o", "ControlPersist=10m", "-T"]
            if subprocess.run([*probe, host, command("check")]).returncode:
                raise ValueError("Der PLAYER ist noch nicht bereit. Es wurde kein Konto angelegt.")
            admin, record, web = choose_credentials(user)
            print("Der PLAYER richtet den Wartungszugang ein. Das kann einige Minuten dauern.", flush=True)
            data = json.dumps([admin, key, label, record, web]).encode()
            if subprocess.run([*ssh, "-T", host, command("apply")], input=data).returncode:
                raise ValueError("Erstanmeldung nicht abgeschlossen. Konten prüfen, bevor du fortfährst.")
            return admin
        finally:
            if Path(socket).is_socket():
                subprocess.run([*ssh, "-O", "exit", host], stderr=subprocess.DEVNULL)


def maintenance_ssh(*, forward=False):
    return [*ssh_options("emmc", enrolled=True, forward=forward), "-o", "PreferredAuthentications=publickey",
            "-o", "IdentitiesOnly=yes", "-i", str(identity_path())]


def player_pin(user):
    if not re.fullmatch(r"fluxo-[0-9]{4}", user):
        raise ValueError("Vierstellige PLAYER-ID prüfen.")
    return Path.home() / ".ssh/fluxo-maintenance/players" / (user + ".known_hosts")


def remember_player(user, address):
    """Keep the original, locally verified key when the PLAYER changes networks."""
    path = player_pin(user)
    known = HERE / "emmc.known_hosts"
    rows = subprocess.check_output(["ssh-keygen", "-F", target(address), "-f", str(known)], text=True)
    keys = {parts[2] for line in rows.splitlines() if not line.startswith(("#", "@"))
            and len(parts := line.split()) >= 3 and parts[1] == "ssh-ed25519"}
    if len(keys) != 1:
        raise ValueError("SSH-Geräteschlüssel am Direktanschluss nicht eindeutig.")
    entry = f"{user} ssh-ed25519 {keys.pop()}\n"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with path.open("x") as output:
            output.write(entry)
    except FileExistsError:
        if path.read_text().strip() != entry.strip():
            raise ValueError("Andere SSH-Gerätekennung für diese PLAYER-ID. Zuordnung vor Ort prüfen.")
    print("Öffentliche Gerätekennung für die Fernwartung gesichert:", path)


def via_server(server, player, action):
    server = re.sub("^fluxo-", "", server)
    player = re.sub("^fluxo-", "", player)
    if not all(re.fullmatch(r"[0-9]{4}", value) for value in (server, player)) or server == player:
        raise ValueError("Zwei unterschiedliche vierstellige IDs angeben.")
    via, user = "fluxo-" + server, "fluxo-" + player
    known = player_pin(user)
    if not known.is_file():
        raise ValueError(f"Geprüfte Gerätekennung aus der Einrichtung fehlt: {known}")
    config = known.parent.parent / (via + ".conf")
    gateway = ["/usr/bin/ssh", "-T", "-a", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
               "-oClearAllForwardings=yes", "-oConnectTimeout=8"]
    if config.is_file():
        gateway += ["-F", str(config)]
    server_options = gateway.copy()
    gateway += [via, "/usr/bin/python3", "-BI", "/usr/local/lib/fluxo-server/fluxo/player_maintenance.py", via, player]
    # No target address or port is supplied to the SERVER. Only the verified ID.
    proxy = "-oProxyCommand=" + shlex.join(gateway).replace("%", "%%")
    options = ["ssh", "-F", "/dev/null", "-a", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
               "-oGlobalKnownHostsFile=/dev/null", "-oHostKeyAlgorithms=ssh-ed25519",
               "-oUserKnownHostsFile=" + json.dumps(str(known), ensure_ascii=False),
               "-oHostKeyAlias=" + user, "-oIdentitiesOnly=yes", "-i", str(identity_path()),
               "-oConnectTimeout=18", "-oServerAliveInterval=15", "-oServerAliveCountMax=3", proxy]
    destination = user + "@" + user
    print(f"SERVER {via} → PLAYER {user}", flush=True)
    check = ('test "$(hostname)" = ' + user + ' && test "$(id -un)" = ' + user)
    if action == "check":
        check += " && { dpkg-query -W fluxo-r1 && systemctl is-active fluxo-r1 || exit 12; }"
    result = subprocess.run([*options, "-T", destination, check], timeout=30)
    if result.returncode == 12:
        raise ValueError("PLAYER erreicht. Paket oder Wiedergabedienst prüfen.")
    if result.returncode:
        raise ValueError("PLAYER nicht bestätigt. Tunnel, SERVER ab 0.1.74, Anmeldung und Geräte-ID prüfen.")
    if action == "check":
        if project_key(options, destination, user) != project_key(server_options, via, via):
            raise ValueError("SERVER und PLAYER haben unterschiedliche Projektschlüssel. Installation prüfen.")
        print("Projektschlüssel auf SERVER und PLAYER stimmen überein.")
    if action in ("update", "verify"):
        open_config(options, destination, user, checked_package().read_bytes(),
                    update_only=True, verify_only=action == "verify")
    elif action == "shell":
        subprocess.run([*options, "-t", destination], check=True)
    elif action != "check":
        raise ValueError("Ungültige Wartungsaktion.")


def maintenance_menu():
    server = input("SERVER-ID  ").strip()
    player = input("PLAYER-ID  ").strip()
    print("  1   Verbindung und Version prüfen\n  2   Signierte PLAYER-Software installieren\n  3   SSH-Anmeldung\n  4   Installierte Dateien mit der signierten DEB vergleichen")
    choice = input("Auswahl [1]  ").strip() or "1"
    if choice == "2":
        print(f"SERVER {server} → PLAYER {player} · {DEB}")
        if input("Wiedergabe startet kurz neu. Jetzt aktualisieren? [j/N]  ").strip().lower() not in ("j", "ja"):
            return
    action = {"1": "check", "2": "update", "3": "shell", "4": "verify"}.get(choice)
    if action is None:
        raise ValueError("Unbekannte Auswahl.")
    via_server(server, player, action)


def handover_command(package, user, address):
    helper = hashlib.sha256((HERE/"certificate.py").read_bytes()).hexdigest()
    script, digest, encoded = install_args(package)
    return shlex.join(["/bin/bash", "-c", script, "fluxo-r1", "handover", digest, encoded,
                       (HERE/"secure-access.sh").read_text(), user, helper, address])


def after_reboot(ssh, host, boot, command, password, timeout=120):
    print("\n5 · Warte auf den Neustart. Danach prüfe ich Gerät, Zugang und Grafikdienst.", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(4)
        # Only send the sudo input once the same pinned host reports a new boot.
        probe = subprocess.run([*ssh, "-T", host, "cat /proc/sys/kernel/random/boot_id"],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        if probe.returncode == 255:
            if any(word in probe.stderr.lower() for word in (b"host key", b"identification has changed", b"permission denied")):
                raise ValueError("Geräteschlüssel oder Wartungszugang prüfen. Danach Menü 4 wählen.")
            continue
        current = probe.stdout.strip()
        if probe.returncode or not valid_boot(current):
            raise ValueError("Startkennung fehlt. Nach dem Neustart mit Menü 4 prüfen.")
        if current == boot:
            continue
        if subprocess.run([*ssh, "-T", host, command], input=password).returncode:
            raise ValueError("Übergabe noch offen. Meldung prüfen und Menü 4 wiederholen.")
        return
    raise ValueError("Neustart noch nicht bestätigt. LAN und IP prüfen, dann Menü 4 wählen. Kein erneutes Flashen nötig.")


def valid_boot(value):
    return re.fullmatch(rb"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", value)


INSTALL_CONFIG = """helper=$(mktemp /usr/local/lib/.fluxo-config.XXXXXX)
trap 'unlink "$helper"' EXIT
sha256sum --strict --quiet -c /etc/fluxo-r1.sha256
cp /usr/lib/fluxo-r1/certificate.py "$helper"
/usr/bin/python3 -BI "$helper" check
chmod 644 "$helper"
mv -f "$helper" /usr/local/lib/fluxo-r1-certificate.py
trap - EXIT
sync -f /usr/local/lib/fluxo-r1-certificate.py
# Recover a failed, enabled watcher after replacing a damaged helper.
# Respect a deliberately stopped or disabled installation.
cert=fluxo-r1-cert.service
if [ -f "/etc/systemd/system/$cert" ] && {
    systemctl is-active --quiet "$cert" ||
    { systemctl is-failed --quiet "$cert" && systemctl is-enabled --quiet "$cert"; }
}; then
    systemctl restart "$cert"
    sleep 1
    systemctl is-active --quiet "$cert" || { echo 'CERT-Dienst nicht gestartet.' >&2; exit 1; }
fi
"""


def finish_setup(address, user, package, admin, url=""):
    print("\n3 · Wartungszugang testen")
    ssh = maintenance_ssh()
    host = user + "@" + address
    guard = ('test "$(hostname)" = ' + user + ' && test "$(id -un)" = ' + user +
             ' && grep -qx BOARD=youyeetoo-r1-v3 /etc/armbian-release && '
             'test "$(findmnt -rno SOURCE -T /)" = /dev/mmcblk0p1')
    secure = shlex.join(["/bin/bash", "-c", (HERE/"secure-access.sh").read_text(), "fluxo", user])
    password = (admin + "\n").encode()
    prefix = guard + " && sudo -k -S -p '' "
    access = subprocess.run([*ssh, "-T", host, prefix + secure], input=password, stdout=subprocess.PIPE)
    if access.returncode or not valid_boot(access.stdout.strip()):
        raise ValueError("Wartungszugang nicht bestätigt. Bitte Benutzer, Schlüssel und Passwort prüfen.")
    remember_player(user, address)
    stage_package(ssh, host, package)
    print("\n4 · Grafik und Autostart installieren. Bitte Strom und LAN angeschlossen lassen.")
    script = """set -eu
exec </dev/null
test "$SUDO_USER" = "$(hostname)"
passwd -l root
test "$(passwd -S root | cut -d' ' -f2)" = L
echo 'Wartungszugang bestätigt. Root ist gesperrt.'
/bin/bash -c "$1" fluxo-r1 emmc "$2" "$3" "$5"
/bin/bash -c "$1" fluxo-r1 verify "$2" "$3"
""" + INSTALL_CONFIG + """systemctl is-enabled lightdm
systemctl is-enabled fluxo-r1.timer
sha256sum --strict -c /etc/fluxo-r1.sha256
sync
echo 'fluxo geprüft. Der PLAYER startet neu.'
systemctl reboot --no-block
"""
    command = shlex.join(["/bin/bash", "-c", script, "fluxo", *install_args(package),
                          "signed", url])
    result = subprocess.run([*ssh, "-T", host, prefix + command], input=password)
    if result.returncode not in (0, 255):
        raise ValueError("Installation nicht bestätigt. Nach Prüfung des PLAYER mit W fortsetzen.")
    # The reboot can close the SSH channel before the status reaches the Mac.
    after_reboot(ssh, host, access.stdout.strip(), prefix + handover_command(package, user, address), password)


def target(address):
    ip = ipaddress.IPv4Address(address)
    if not any(ip in ipaddress.ip_network(net) for net in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")):
        raise ValueError("Bitte die lokale IPv4-Adresse des PLAYER eingeben.")
    return str(ip)


def ssh_options(mode, *, enrolled=False, forward=False):
    known = HERE / "r1.known_hosts" if mode == "reference" else HERE / "emmc.known_hosts"
    if mode == "reference" and not known.is_file():
        raise ValueError("Der bestätigte SSH-Geräteschlüssel fehlt. Bitte zuerst die Geräteidentität prüfen.")
    if mode == "reference":
        info = subprocess.check_output(["ssh-keygen", "-lf", str(known)], text=True).splitlines()
        if len(info) != 1 or info[0].split()[1] != "SHA256:QRRuOp35ow9ky+oQ49okEZSyMELCx3m8IBilqm2EcBY":
            raise ValueError("Die Gerätekennung des Referenzgeräts stimmt nicht.")
    strict = "ask" if mode == "emmc" and not enrolled else "yes"
    options = ["ssh", "-F", "/dev/null", "-o", "StrictHostKeyChecking=" + strict,
               "-o", "UserKnownHostsFile=" + json.dumps(str(known), ensure_ascii=False), "-o", "GlobalKnownHostsFile=/dev/null",
               "-o", "UpdateHostKeys=no", "-o", "HostKeyAlgorithms=ssh-ed25519",
               "-o", "ForwardAgent=no", "-o", "ExitOnForwardFailure=yes" if forward else "ClearAllForwardings=yes",
               "-o", "ConnectTimeout=8", "-o", "NumberOfPasswordPrompts=2"]
    if mode == "reference":
        # A new DHCP address must still authenticate as the same board.
        options += ["-o", "HostKeyAlias=" + REFERENCE]
    return options


def stage_package(options, destination, package):
    # The APK demo video exceeds the remote shell argument limit. Transfer
    # bytes on stdin as the maintenance user, then verify again as root.
    if len(package) <= 60000:
        return
    install_args(package)
    script = """set -eu
umask 077
file=$(mktemp "$HOME/.fluxo.XXXXXXXX")
trap 'rm -f -- "$file"' EXIT
cat > "$file"
printf '%s  %s\n' "$1" "$file" | sha256sum --status -c -
mv -fT "$file" "$HOME/.fluxo-$1.deb"
"""
    subprocess.run([*options, "-T", destination, shlex.join(["sh","-c",script,"stage",PACKAGE_HASH])],
                   input=package, check=True, timeout=90)


def install_args(package):
    if hashlib.sha256(package).hexdigest() != PACKAGE_HASH:
        raise ValueError("Das Paket wurde nach der Prüfung verändert.")
    public = (HERE / "fluxo-r1-release.pub").read_bytes()
    signature = (HERE / (DEB + ".sig")).read_bytes()
    if len(signature) != 64 or len(public) > 256:
        raise ValueError("Signatur oder Schlüssel ungültig.")
    script = (HERE / "install-r1.sh").read_text()
    script = script.replace("@R1_PUBLIC@", base64.b64encode(public).decode())
    script = script.replace("@R1_SIGNATURE@", base64.b64encode(signature).decode())
    return [script, PACKAGE_HASH, "staged" if len(package)>60000 else base64.b64encode(package).decode("ascii")]


def install(mode, address, user, package, url=""):
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", user):
        raise ValueError("Ungültiger Benutzername.")
    if mode == "verify" and re.fullmatch("fluxo-[0-9]{4}", user):
        options = maintenance_ssh()
        command = handover_command(package, user, target(address))
    else:
        options = ssh_options(mode)
        script, digest, encoded = install_args(package)
        command = shlex.join(["/bin/bash", "-c", script, "fluxo-r1", mode, digest, encoded, *([url] if url else [])])
    if user != "root":
        command = "sudo " + command
    stage_package(options, user+"@"+target(address), package)
    print("Verbinde mit dem PLAYER. Beim Tippen bleibt das Passwort unsichtbar.", flush=True)
    result = subprocess.run([*options, "-t", user + "@" + target(address), command])
    if result.returncode == 255:
        raise ValueError("Verbindung unterbrochen oder abgelehnt. LAN, IP und Geräteschlüssel prüfen. "
                         "Bei einer Unterbrechung den Gerätestand kontrollieren.")
    if result.returncode:
        raise ValueError("Einrichtung nicht bestätigt. Bitte die Meldung darüber prüfen.")


def project_key(options, destination, expected):
    try:
        key = subprocess.check_output([*options, "-T", destination,
            'test "$(hostname)" = ' + shlex.quote(expected) + ' && cat /etc/fluxo-approval.pub'],
            text=True, timeout=30, stderr=subprocess.PIPE).strip()
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"{expected} prüfen. Wartungszugang und öffentlicher Projektschlüssel (trust-project) erforderlich.") from exc
    if not re.fullmatch("[0-9a-f]{64}", key) or key == "0" * 64:
        raise ValueError(f"Ungültiger Projektschlüssel auf {expected}.")
    return key


def pair_cms():
    user=identity()
    address=target(input("IP des PLAYER im Standortnetz  ").strip())
    options=maintenance_ssh()
    destination=user+"@"+address
    command=["sudo","/bin/bash","/usr/lib/fluxo-r1/pair-cms.sh"]
    server=input("SERVER-ID (fluxo-1234) oder AUS zum Trennen  ").strip()
    if server.lower()=="aus":
        return subprocess.run([*options,"-t",destination,shlex.join(command+["off"])],check=True)
    if not re.fullmatch("fluxo-[0-9]{4}",server):
        raise ValueError("Ungültige SERVER-ID.")
    ssh=["ssh","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=8"]
    config=Path.home()/".ssh/fluxo-maintenance"/(server+".conf")
    if config.is_file():
        ssh+=["-F",str(config)]
    if project_key(options, destination, user) != project_key(ssh, server, server):
        raise ValueError("PLAYER und SERVER gehören zu verschiedenen Projekten. Kopplung abgebrochen.")
    peer=target(input("LAN-IP des SERVER im PLAYER-Netz  ").strip())
    if input(f"{user} mit {server} verbinden und CMS-Wiedergabe starten? [j/N]  ").lower() not in ("j","ja"):
        return
    subprocess.run([*options,"-t",destination,shlex.join(command+[server,address,peer])],check=True)
    fingerprint=subprocess.check_output([*options,"-T",destination,
        "openssl x509 -in /etc/fluxo-r1-cms/player.crt -outform DER | sha256sum"],text=True).split()[0]
    if not re.fullmatch("[a-f0-9]{64}",fingerprint) or fingerprint==hashlib.sha256(b"").hexdigest():
        raise ValueError("PLAYER-Zertifikat fehlt.")
    register=shlex.join(["sudo","fluxo-server","register-player",address,fingerprint])
    subprocess.run([*ssh,"-t",server,"test $(hostname) = "+server+" && "+register],check=True)
    print("Zertifikat registriert. Im CMS unter Discovered PLAYERS die Geräte-ID prüfen.")


def certificates(configure):
    reference = input("Bisheriges Debian-Referenzgerät? [j/N]  ").strip().lower() in ("ja", "j")
    mode = "reference" if reference else "emmc"
    address = target(input("IP des PLAYER  ").strip())
    user = "root" if reference else input("Wartungskonto, z. B. fluxo-1002  ").strip()
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", user):
        raise ValueError("Ungültiger Benutzername.")
    options = (maintenance_ssh(forward=not configure) if re.fullmatch("fluxo-[0-9]{4}", user) else
               ssh_options(mode, enrolled=True, forward=not configure))
    destination = user + "@" + address
    if configure:
        server = input("SERVER aus der bestätigten SSH-Einrichtung (fluxo-1234)  ").strip()
        if not re.fullmatch("fluxo-[0-9]{4}", server):
            raise ValueError("Ungültige SERVER-ID.")
        config = Path.home() / ".ssh/fluxo-maintenance" / (server + ".conf")
        ssh = ["ssh", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=8"]
        if config.is_file():
            ssh += ["-F", str(config)]
        result = subprocess.check_output([*ssh, server, "hostname && cat /run/fluxo-status/public-root.crt"], text=True)
        name, certificate = result.split("\n", 1)
        if name != server:
            raise ValueError("Der SERVER hat eine andere Geräte-ID.")
        key = project_key(ssh, server, server)
        digest = hashlib.sha256(ssl.PEM_cert_to_DER_cert(certificate.strip())).hexdigest()
        host = input(f"Wiedergabe-Host [{name}.local]  ").strip() or name + ".local"
        if host not in (name, name + ".local"):
            raise ValueError("Bitte den bestätigten SERVER-Namen verwenden.")
        print(f"SERVER {host} · HTTPS SHA-256 {digest}")
        print("CMS-Projektschlüssel · SHA-256 " + hashlib.sha256(bytes.fromhex(key)).hexdigest())
        if input("Standort bestätigen und Projektschlüssel und CERT einrichten? [j/N]  ").strip().lower() not in ("ja", "j"):
            return
        profile = json.dumps(dict(name=name, host=host, sha256=digest, workshopCA=certificate)).encode()
        command = shlex.join(["/bin/bash", "-c", (HERE/"install-cert.sh").read_text(), "fluxo-cert",
                              "signed",
                              base64.b64encode(profile).decode(), key])
        subprocess.run([*options, "-t", destination, ("sudo " if user != "root" else "") + command], check=True)
    else:
        open_config(options, destination, user)


def mac_maintenance(options, destination, launch, **kwargs):
    if sys.platform != "darwin" or not sys.stdin.isatty():
        return False
    import runpy
    for helper in (HERE/"fluxo_touch.py", HERE.parent.parent/"macos"/"fluxo_touch.py"):
        if helper.is_file():
            return runpy.run_path(str(helper))["maintenance"](options, destination, launch, **kwargs)
    return False


def open_config(options, destination, user, package=None, url="", *, update_only=False, verify_only=False):
    script = ""
    args = []
    if package is not None:
        if not re.fullmatch("fluxo-[0-9]{4}", user):
            raise ValueError("Für Updates das Wartungskonto des eingerichteten PLAYERS verwenden.")
        script = 'test "$SUDO_USER" = "$(hostname)"\n'
        if not verify_only:
            script += '/bin/bash -c "$1" fluxo-r1 update "$2" "$3" "$5"\n'
        script += '/bin/bash -c "$1" fluxo-r1 verify "$2" "$3"\n'
        if not verify_only:
            script += INSTALL_CONFIG
        stage_package(options, destination, package)
        args = [*install_args(package), "signed", url]
        print("Prüfe die installierten Dateien ohne Neustart." if verify_only else
              "Update der PLAYER-Software. Nur die Wiedergabe startet kurz neu.")
    if update_only:
        if not package or destination.split("@")[0]!=user:
            raise ValueError("Update benötigt das Paket und das passende Wartungskonto.")
        launch=shlex.join(["sudo","/bin/bash","-ec",script,"fluxo",*args])
        if not mac_maintenance(options, destination, launch):
            subprocess.run([*options,"-t",destination,launch],check=True)
        print("Dateivergleich erfolgreich." if verify_only else "Update und Dateivergleich erfolgreich.")
        return
    # Only the unprivileged kiosk account runs HTTP.
    script += """
helper=/usr/local/lib/fluxo-r1-certificate.py
/usr/bin/python3 -BI "$helper" enroll
exec runuser -u signage -- /usr/bin/python3 -BI "$helper" web < /etc/fluxo-r1-pin
"""
    launch = shlex.join(["/bin/bash", "-ec", script, "fluxo", *args])
    if user != "root":
        launch = "sudo " + launch
        if mac_maintenance(options, destination, launch, relay=relay_config):
            return
        print("Wartungspasswort im Terminal eingeben. Beim Tippen bleibt es unsichtbar.")
    print("Im Browser die PLAYER-PIN eingeben. Strg+C schließt die Verbindung.", flush=True)
    command = [*options, "-t", "-L", "127.0.0.1:18765:127.0.0.1:18765", destination, launch]
    if sys.platform == "darwin" and sys.stdout.isatty():
        with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
            relay_config(process.stdout)
            code = process.wait()
    else:
        code = subprocess.run(command).returncode
    if code:
        raise ValueError("PLAYER Config beendet. Bei einem Fehler die Meldung darüber prüfen.")


def relay_config(stream):
    # Forward prompts immediately, including sudo's prompt without a newline.
    tail = b""
    opened = False
    while chunk := os.read(stream.fileno(), 4096):
        sys.stdout.buffer.write(chunk)
        sys.stdout.buffer.flush()
        if opened:
            continue
        tail += chunk
        link = re.search(rb"http://127\.0\.0\.1:18765/#[a-zA-Z0-9_-]{43}(?=[\r\n])", tail)
        tail = tail[-128:]
        if link:
            opened = True
            # Keep the one-time token out of command-line arguments.
            result = subprocess.run(["/usr/bin/osascript", "-"],
                                    input=b'open location "' + link[0] + b'"\n')
            if result.returncode:
                print("Den vollständigen lokalen Link mit ⌘ + Klick öffnen.", flush=True)


def player_config(address, user, update=False, url=""):
    if not re.fullmatch("fluxo-[0-9]{4}", user):
        raise ValueError("Wartungskonto wie fluxo-1002 eingeben.")
    package = checked_package().read_bytes() if update else None
    open_config(maintenance_ssh(forward=True), user + "@" + target(address), user, package, url)


def checked_package():
    package = HERE / DEB
    flash_r1.check(package, PACKAGE_HASH)
    subprocess.run(["/bin/bash", "-n", str(HERE / "install-r1.sh")], check=True)
    openssl = preflight.openssl3()
    subprocess.run([openssl, "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey",
                    str(HERE / "fluxo-r1-release.pub"), "-in", str(package),
                    "-sigfile", str(package)+".sig"], check=True)
    print("Installationspaket und Signatur geprüft.")
    return package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--check", action="store_true", help="nur lokale Dateien prüfen")
    actions.add_argument("--preflight", action="store_true", help="lokale LAN-Voraussetzungen prüfen, ohne Geräteverbindung")
    actions.add_argument("--guided", action="store_true", help="frisches Ubuntu einrichten")
    actions.add_argument("--via", help="Wartung über SERVER-ID oder SSH-Alias")
    actions.add_argument("--maintenance", action="store_true", help="PLAYER-Fernwartung öffnen")
    parser.add_argument("--player-id", help="vierstellige PLAYER-ID")
    parser.add_argument("--operation", choices=("check", "shell", "update", "verify"))
    args = parser.parse_args()
    if args.via is not None:
        if not args.player_id:
            parser.error("--via benötigt --player-id")
        return via_server(args.via, args.player_id, args.operation or "check")
    if args.player_id is not None or args.operation is not None:
        parser.error("--player-id und --operation nur zusammen mit --via")
    if args.maintenance:
        return maintenance_menu()
    if args.preflight:
        report = preflight.inspect()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        parser.exit(0 if report["ok"] else 1)
    print("\n  fluxo PLAYER\n")
    if args.guided:
        return guided(checked_package().read_bytes())
    if args.check:
        compile((HERE/"first_boot.py").read_text(), "first_boot.py", "exec")
        subprocess.run(["/bin/bash", "-n", str(HERE/"secure-access.sh")], check=True)
        checked_package()
        subprocess.run(["/bin/bash", "-n", str(HERE / "install-cert.sh")], check=True)
        compile((HERE / "certificate.py").read_text(), "certificate.py", "exec")
        flash_r1.prepare(HERE)
        print("DEB, USB-Werkzeug, Loader und Ubuntu 26.04 geprüft. Kein Gerät verbunden.")
        return
    print("\n  3   Neuer PLAYER mit Ubuntu · ID, Wartungspasswort, PLAYER-PIN und fluxo einrichten")
    print("  W   Einrichtung mit bestehender fluxo-ID fortsetzen")
    print("  2   Ubuntu über USB neu installieren · ersetzt das bisherige System")
    print("  4   Installation prüfen und Geräteübergabe anzeigen")
    print("  5   SERVER bestätigen, Projektschlüssel übernehmen und CERT einrichten")
    print("      Danach den PLAYER im Hauptmenü unter 5 für diesen SERVER freigeben.")
    print("  C   Alternative per SSH · CMS verbinden oder trennen")
    print("  6   PLAYER Config · Start-URL ansehen, Mauszeiger und Zertifikat")
    print("  F   Fernwartung über SERVER · Version, Update oder SSH")
    print("  U   Start-URL ändern oder PLAYER-Software aktualisieren und PLAYER Config öffnen")
    print("  M   Manuelle Anmeldung für andere Armbian-Versionen")
    print("  1   Debian-Referenz · PLAYER starten")
    print("  0   Beenden\n")
    choice = input("Enter für neuen PLAYER oder Auswahl  ").strip().lower() or "3"
    if choice == "0":
        return
    if choice == "c":
        return pair_cms()
    if choice == "f":
        return maintenance_menu()
    if choice == "u":
        return player_config(input("IP des PLAYER  ").strip(), input("Wartungskonto, z. B. fluxo-1002  ").strip(), True, start_page(keep=True))
    if choice in ("5", "6"):
        return certificates(choice == "5")
    if choice not in ("1", "2", "3", "4", "w", "m"):
        raise ValueError("Bitte eine der angezeigten Nummern wählen.")
    package = checked_package()
    if choice == "4":
        if not (HERE / "emmc.known_hosts").is_file():
            raise ValueError("Der bestätigte Geräteschlüssel der Einrichtung fehlt.")
        install("verify", target(input("IP des PLAYER  ").strip()), input("Wartungskonto, z. B. fluxo-1002  ").strip(), package.read_bytes())
        return
    if choice == "2":
        if not flash_r1.setup(HERE):
            return
        input("Sobald Monitor, LAN und Strom angeschlossen sind, Enter drücken. ")
        choice = "3"
    if choice in ("3", "w"):
        return guided(package.read_bytes(), resume=choice == "w")
    print("Monitor, Strom und LAN anschließen. Für Insel 02 wird Internet benötigt.")
    if choice == "1":
        address = target(input(f"PLAYER-Adresse [Eingabetaste für {REFERENCE}]  ").strip() or REFERENCE)
        user = "root"
        print("Die PLAYER-Software wird installiert und gestartet. Ein laufender Insel-02-Test wird abgelöst.")
    else:
        address = target(input("IP des neuen PLAYER  ").strip())
        print("Für den Erststart nur eine direkte LAN-Verbindung zum Rechner oder ein isoliertes Testnetz verwenden.")
        if input("Armbian-Erstanmeldung auf diesem Rechner öffnen? [j/N]  ").strip().lower() in ("ja", "j"):
            print("Nur die Identität des direkt angeschlossenen PLAYER bestätigen.")
            print("Bei einem frischen Armbian ist das Startpasswort 1234. Danach das neue Root-Passwort zweimal eingeben.")
            print("Einen Administrator anlegen. Den Namen signage freilassen. Zum Abschluss exit eingeben.")
            session = subprocess.run([*ssh_options("emmc"), "-t", "root@" + address])
            if session.returncode:
                raise ValueError("Erstanmeldung beendet. Nach der Einrichtung mit M fortsetzen.")
        user = input("Neuer Armbian-Administrator  ").strip()
        print("Auf dem frisch installierten PLAYER werden Grafik, PLAYER-Software und automatischer Start eingerichtet.")
        print("Bei einem unerwarteten SSH-Fingerabdruck abbrechen.")
    url = start_page()
    print("Die LAN-Einrichtung formatiert keinen Speicher.")
    if input(f"Auf {address} einrichten? [j/N]  ").strip().lower() not in ("j", "ja"):
        print("Abgebrochen. Keine Verbindung hergestellt.")
        return
    install("reference" if choice == "1" else "emmc", address, user, package.read_bytes(), url)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nAbgebrochen.")
    except subprocess.TimeoutExpired:
        sys.exit("Zeitlimit erreicht. Bei laufender Neuinstallation Strom und USB angeschlossen lassen.")
    except (ValueError, OSError, subprocess.CalledProcessError, lzma.LZMAError) as error:
        sys.exit(f"Stopp – {error}")
