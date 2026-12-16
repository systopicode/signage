"""One-time setup on the PLAYER. Sent over SSH, with all answers on a separate pipe."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys

LOGIN = Path('/usr/lib/armbian/armbian-firstlogin')
PIN_FILE = Path('/etc/fluxo-r1-pin')
MARKER = Path('/root/.not_logged_in_yet')
# Armbian 26.11.3 vendor minimal. Other versions keep the interactive path.
LOGIN_HASH = '43f1209bd0e0f8036f90d9395a68952549db32ed4dff33c6921228cf0afb4b54'


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def preflight(user):
    require(re.fullmatch(r'fluxo-[0-9]{4}', user), 'Ungültige Geräte-ID.')
    require(os.getuid() == 0 and
            'BOARD=youyeetoo-r1-v3' in Path('/etc/armbian-release').read_text().splitlines() and
            b'youyeetoo,r1' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0') and
            'VERSION_CODENAME=resolute' in Path('/etc/os-release').read_text().splitlines(),
            'Hier läuft kein PLAYER mit Armbian Ubuntu 26.04.')
    root = output('findmnt', '-rno', 'SOURCE', '-T', '/')
    require(root == '/dev/mmcblk0p1' and Path('/sys/block/mmcblk0/device/type').read_text().strip() == 'MMC'
            and output('findmnt', '-rno', 'SOURCE', '-T', '/boot/armbianEnv.txt') == root,
            'Der PLAYER muss vom internen Speicher starten.')
    require(MARKER.is_file() and not MARKER.is_symlink() and MARKER.stat().st_size == 0
            and not Path('/root/provisioning.sh').exists() and not Path('/run/armbian-firstlogin-preset.conf').exists()
            and output('hostname') == 'youyeetoo-r1-v3'
            and hashlib.sha256(LOGIN.read_bytes()).hexdigest() == LOGIN_HASH,
            'Keine frische, unterstützte Installation. Bei vorhandenem Konto mit W fortsetzen.')
    require(subprocess.run(['flock', '-n', '/run/armbian-firstlogin.lock', 'true']).returncode == 0,
            'Die alte Anmeldung ist noch offen. Schließe das alte Ubuntu-Fenster und starte erneut.')
    require(not output('getent', 'group', 'sudo').split(':')[-1] and
            subprocess.run(['id', '-u', user], capture_output=True).returncode == 1
            and not os.path.lexists('/home/' + user), 'Es existiert bereits ein Administrator.')


def first_login(user, admin_password):
    # Armbian requires an initial root secret. It never leaves this process tree.
    root_password = secrets.token_hex(32)
    # The vendor script checks tty -s. Only give it an empty terminal after
    # reading both values into unexported shell variables from stdin.
    master, slave = os.openpty()
    try:
        script = """
        set +x
        IFS= read -r PRESET_ROOT_PASSWORD || exit 1
        IFS= read -r PRESET_USER_PASSWORD || exit 1
        PRESET_USER_NAME=$1
        PRESET_USER_SHELL=bash
        PRESET_KEYBOARD_LAYOUT=de
        PRESET_TIMEZONE=Europe/Berlin
        PRESET_LOCALE=de_DE.UTF-8
        exec 0<&"$2"
        . "$3"
        """
        result = subprocess.run(['/bin/bash', '-c', script, 'fluxo', user, str(slave), str(LOGIN)],
                                pass_fds=(slave,), input=(root_password+'\n'+admin_password+'\n').encode(),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
        require(not result.returncode and not MARKER.exists(),
                'Armbian konnte die Anmeldung nicht abschließen. Gerätezugang prüfen.')
    finally:
        os.close(slave)
        os.close(master)


def provision(user, answers):
    require(isinstance(answers,list) and len(answers)==5,'Unvollständige Zugangsdaten.')
    admin, key, label, record, web = answers
    web_file = PIN_FILE.with_name("fluxo-r1-web")
    require(re.fullmatch('[a-f0-9]{32}:[a-f0-9]{64}', web) and web != record and not os.path.lexists(web_file),
            'Web-Adminpasswort fehlt oder wurde bereits eingerichtet.')
    require(re.fullmatch(r'[!-~]{16,96}', admin) and not admin.startswith('-'), 'Ungültiges Wartungspasswort.')
    require(re.fullmatch('[a-f0-9]{32}:[a-f0-9]{64}', record) and not os.path.lexists(PIN_FILE),
            'Player-PIN fehlt oder wurde bereits eingerichtet.')
    require(re.fullmatch(r'ssh-ed25519 [A-Za-z0-9+/]{68}', key) and
            subprocess.run(['ssh-keygen', '-lf', '-'], input=(key+'\n').encode(), capture_output=True).returncode == 0,
            'Ungültiger öffentlicher Schlüssel.')
    require(label.isprintable() and len(label) <= 64, 'Ungültiger Anzeigename.')
    first_login(user, admin)
    require('sudo' in output('id', '-Gn', user).split() and
            all(output('passwd', '-S', name).split()[1] == 'P' for name in ('root', user)),
            'Armbian hat die Konten nicht vollständig eingerichtet.')
    # Write as the account owner. Never follow or overwrite an existing key file as root.
    subprocess.run(['runuser', '-u', user, '--', '/bin/sh', '-ec',
                    'umask 077; cd "$HOME"; mkdir -p .ssh; set -C; cat > .ssh/authorized_keys'],
                   input=(key+'\n').encode(), check=True)
    subprocess.run(['hostnamectl', 'set-hostname', user], check=True)
    subprocess.run(['sed', '-i', 's/\\<youyeetoo-r1-v3\\>/' + user + '/g', '/etc/hosts'], check=True)
    with os.fdopen(os.open(PIN_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as stream:
        stream.write(record)
    with os.fdopen(os.open(web_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as stream:
        stream.write(web)
    if label:
        subprocess.run(['hostnamectl', '--pretty', 'set-hostname', '--', label], check=True)
    require(output('hostname') == user, 'Gerätename wurde nicht übernommen.')


if __name__ == '__main__':
    os.umask(0o022)
    preflight(sys.argv[1])
    if sys.argv[2] == 'apply':
        provision(sys.argv[1], json.load(sys.stdin))
