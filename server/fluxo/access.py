"""Voraussetzungen für den administrativen Zugang auf dem Debian-Image."""
import ctypes
import os
import pwd
import shlex
import subprocess
import tempfile
from pathlib import Path

from . import host
from .media import atomic_write

SSH_DROP_IN = Path("/etc/ssh/sshd_config.d/00-fluxo-server.conf")
LOGIN_PROFILE = Path("/etc/profile.d/90-fluxo-server.sh")
SSH_SETTINGS = {
    "permitrootlogin": "no",
    "passwordauthentication": "no",
    "kbdinteractiveauthentication": "no",
    "permitemptypasswords": "no",
    "pubkeyauthentication": "yes",
    "authenticationmethods": "publickey",
    "disableforwarding": "yes",
    "allowagentforwarding": "no",
    "allowtcpforwarding": "no",
    "allowstreamlocalforwarding": "no",
    "permittunnel": "no",
    "x11forwarding": "no",
}

LOGO = "\n".join((
    "      0101010101",
    "    010101010101",
    "  010101          fluxo SERVER",
    " 0101     010101",
    "       010101",
    "       010101",
))

SSH_BANNER = r'''case "$-" in
    *i*)
        if [ -n "${SSH_TTY:-}" ]; then
            printf '\n%s\n' ''' + shlex.quote(LOGO) + r'''
            printf '                  %s\n\n' "$(hostname)"
        fi
        ;;
esac
'''


def install_banner():
    atomic_write(LOGIN_PROFILE, SSH_BANNER, 0o644)


def ensure_account(user):
    try:
        pwd.getpwnam(user)
    except KeyError:
        host.run("useradd", "--create-home", "--shell", "/bin/bash", "--groups", "sudo", user)
    if "sudo" not in host.out("id", "-nG", user).split():
        raise ValueError(f"Das Debian-Konto {user} gehört nicht zur Gruppe sudo.")


def password_hash(user):
    entry = host.out("getent", "shadow", user)
    return entry.split(":")[1]


def locked(value):
    return value.startswith(("!", "*"))


def matches_username(user, value):
    crypt = ctypes.CDLL("libcrypt.so.1").crypt
    crypt.argtypes = (ctypes.c_char_p, ctypes.c_char_p)
    crypt.restype = ctypes.c_char_p
    encoded = value.encode()
    result = crypt(user.encode(), encoded)
    if not result or result.startswith(b"*"):
        raise ValueError(f"Passwortstatus für {user} nicht prüfbar.")
    return result == encoded


def needs_password(user):
    value = password_hash(user)
    return not value or locked(value) or any(
        matches_username(candidate, value) for candidate in {user, "root", "pi"}
    )


def lock_factory_accounts():
    for user in ("root", "pi"):
        if host.run("getent", "passwd", user, capture=True, check=False).returncode == 0:
            if not locked(password_hash(user)):
                host.run("passwd", "-l", user)


def key_path(user):
    return Path(pwd.getpwnam(user).pw_dir) / ".ssh" / "authorized_keys"


def has_key(user):
    path = key_path(user)
    return path.is_file() and host.run(
        "ssh-keygen", "-l", "-f", str(path), capture=True, check=False,
    ).returncode == 0


def add_key(user, key):
    fields = key.split(maxsplit=2)
    if len(fields) < 2 or not fields[0].startswith(("ssh-", "ecdsa-", "sk-")) or "\n" in key:
        raise ValueError("Eine einzelne Zeile mit einem öffentlichen OpenSSH-Schlüssel eingeben.")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as candidate:
        candidate.write(key + "\n")
        candidate.flush()
        if host.run("ssh-keygen", "-l", "-f", candidate.name, capture=True, check=False).returncode:
            raise ValueError("Der öffentliche SSH-Schlüssel ist ungültig.")
    account = pwd.getpwnam(user)
    path = key_path(user)
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError("SSH-Schlüsselpfad enthält eine symbolische Verknüpfung.")
    path.parent.mkdir(mode=0o700, exist_ok=True)
    os.chown(path.parent, account.pw_uid, account.pw_gid)
    os.chmod(path.parent, 0o700)
    current = path.read_text().splitlines() if path.exists() else []
    if not any(line.split()[:2] == fields[:2] for line in current):
        atomic_write(path, "\n".join([*current, key]) + "\n", 0o600)
        os.chown(path, account.pw_uid, account.pw_gid)


def verify(user):
    if needs_password(user):
        raise ValueError("Das Debian-Konto braucht ein eigenes Passwort. "
                         "Mit fluxo-server passwort einen Vorschlag erzeugen, im Team-Tresor ablegen "
                         "und mit passwd setzen. Danach den Assistenten neu starten.")


def harden_ssh(user):
    if not has_key(user):
        raise ValueError("Für dieses Konto fehlt ein gültiger SSH-Schlüssel in authorized_keys.")
    if not SSH_DROP_IN.parent.is_dir():
        raise ValueError("Das Debian-Verzeichnis für OpenSSH-Konfigurationen fehlt.")
    expected = SSH_SETTINGS | {"allowusers": user}
    previous = SSH_DROP_IN.read_bytes() if SSH_DROP_IN.exists() else None
    settings = "".join(f"{key} {value}\n" for key, value in expected.items())
    atomic_write(SSH_DROP_IN, settings, 0o644)
    try:
        host.run("/usr/sbin/sshd", "-t")
        lines = [(key.lower(), value) for key, value in
                 (line.split(maxsplit=1) for line in host.out("/usr/sbin/sshd", "-T").splitlines())]
        current = dict(lines)
        allowed = [value for key, value in lines if key == "allowusers"]
        if allowed != [user] or any(current.get(key) != value for key, value in expected.items()):
            raise ValueError("Eine andere SSH-Konfiguration überschreibt die vorgesehenen Einstellungen.")
        host.run("systemctl", "reload", "ssh.service")
    except (OSError, ValueError, subprocess.SubprocessError):
        if previous is None:
            SSH_DROP_IN.unlink(missing_ok=True)
        else:
            atomic_write(SSH_DROP_IN, previous, 0o644)
        raise
