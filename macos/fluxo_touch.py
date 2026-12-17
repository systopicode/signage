"""Optional macOS Touch ID for signing and pinned SSH maintenance."""
import getpass
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

HOME = Path.home() / "Library/Application Support/Fluxo/TouchID"
TOOL = HOME / "touch"
SSH = "/usr/bin/ssh"
SSL = next((p for p in ("/opt/homebrew/opt/openssl@3/bin/openssl",
                        "/usr/local/opt/openssl@3/bin/openssl") if Path(p).exists()), None)


def enabled():
    return (sys.platform == "darwin" and os.geteuid() != 0 and TOOL.is_file()
            and not os.getenv("FLUXO_MANUAL") and sys.stdin.isatty())


def vault(action, name, data):
    result = sp.run([TOOL, action, name], input=data, stdout=sp.PIPE)
    if result.returncode or not result.stdout:
        raise ValueError("Touch ID nicht freigegeben. Keine automatische Wiederholung.")
    return result.stdout


def display_name(name):
    return {"R1-Signatur": "PLAYER-Signatur", "Server-Signatur": "SERVER-Signatur"}.get(name, name)


def credential(name, import_service=None):
    label = display_name(name)
    path = HOME / (name + ".box")
    if path.exists():
        secret = vault("open", name, path.read_bytes())
        new = None
    else:
        if import_service:
            secret = sp.check_output(["/usr/bin/security", "find-generic-password",
                                      "-s", import_service, "-w"]).removesuffix(b"\n")
        else:
            if not sys.stdin.isatty():
                raise ValueError("Bitte im Terminal starten.")
            secret = getpass.getpass(label[:10] + " · einmalig Passwort für Touch ID: ").encode()
        new = vault("seal", name, secret)
    if not secret or any(c in secret for c in (b"\r", b"\n", b"\0")):
        raise ValueError("Ungültige Eingabe.")

    def save():
        if new is not None:
            with os.fdopen(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "wb") as file:
                file.write(new)
            print("Touch ID eingerichtet · " + label[:21], flush=True)
    return secret + b"\n", save


def pin(options, target):
    # Resolve local SSH configuration only. No network discovery or key acceptance.
    text = sp.check_output([SSH, "-G", *options[1:], target], text=True, stderr=sp.DEVNULL)
    config = dict(line.split(" ", 1) for line in text.splitlines() if " " in line)
    user = config["user"]
    if not re.fullmatch("fluxo-[0-9]{4}", user) or user != target.split("@")[0]:
        raise ValueError("Wartungskonto prüfen.")
    # A PLAYER reached by ID has no local IP. Keep the explicit transport
    # supplied by setup-r1, never a ProxyCommand inherited from ssh_config.
    via = any(opt.startswith("-oProxyCommand=") for opt in options)
    address = user if via and config["hostname"] == user else str(ipaddress.IPv4Address(config["hostname"]))
    port = str(int(config["port"]))
    alias = config.get("hostkeyalias", address if port == "22" else f"[{address}]:{port}")
    known = Path(config["userknownhostsfile"]).expanduser()
    result = sp.check_output(["/usr/bin/ssh-keygen", "-F", alias, "-f", known], text=True)
    keys = [r.split()[2] for r in result.splitlines() if not r.startswith(("#","@"))
            and len(r.split()) >= 3 and r.split()[1] == "ssh-ed25519"]
    if len(keys) != 1:
        raise ValueError("Kein eindeutiger SSH-Geräteschlüssel.")
    key = keys[0]
    name = user + "-" + hashlib.sha256(key.encode()).hexdigest()
    return name, key, user, address, port, Path(config["identityfile"]).expanduser()


def maintenance(options, target, action, *, relay=None):
    if not enabled():
        return False
    try:
        name, key, user, address, port, identity = pin(options, target)
    except (OSError, KeyError, ValueError, sp.CalledProcessError):
        print("Touch ID für diesen SSH-Zugang nicht eingerichtet. Manuelle Anmeldung.")
        return False
    label = "PLAYER Config" if relay else ("Wartungszugang prüfen" if action is None else "Update")
    if action and "fluxo-r1 verify" in action and "fluxo-r1 update" not in action:
        label = "Dateivergleich"
    target_label = user if user == address else f"{user} auf {address}"
    print(f"fluxo · {target_label} · {label}", flush=True)
    with tempfile.TemporaryDirectory() as folder:
        known = Path(folder) / "host"
        known.write_text(f"{user} ssh-ed25519 {key}\n")
        cmd = [SSH, "-F", "/dev/null", "-T", "-oBatchMode=yes", "-oIdentitiesOnly=yes",
               "-oStrictHostKeyChecking=yes", "-oGlobalKnownHostsFile=/dev/null",
               "-oHostKeyAlgorithms=ssh-ed25519", "-oHostKeyAlias="+user, "-oConnectTimeout=8",
               '-oUserKnownHostsFile="' + str(known) + '"', "-i", identity, "-p", port]
        if address == user:
            cmd.append(next(opt for opt in options if opt.startswith("-oProxyCommand=")))
        if relay:
            cmd += ["-oExitOnForwardFailure=yes", "-L", "127.0.0.1:18765:127.0.0.1:18765"]
        cmd += [user + "@" + address]
        if action is not None and "sudo " not in action:
            raise ValueError("Keine Wartungsaktion.")
        password, save = credential(name)
        # Verify the password before saving. No PTY, no cached sudo ticket, one try.
        if action is None or not (HOME / (name + ".box")).exists():
            sp.run([*cmd, "sudo -k -S -p '' -v"], input=password, check=True, timeout=30)
            save()
            if action is None:
                return True
        cmd.append(action.replace("sudo ", "sudo -k -S -p '' -- ", 1))
        if relay:
            with sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.PIPE) as proc:
                try:
                    proc.stdin.write(password)
                    proc.stdin.close()
                    relay(proc.stdout)
                except BaseException:
                    proc.terminate()
                    raise
                if proc.wait():
                    raise ValueError("PLAYER Config beendet. Für die erste PIN bitte manuell öffnen.")
        else:
            sp.run(cmd, input=password, check=True)
        return True


def sign(product, keys, package, output=None, pin_file=None):
    if product not in ("r1", "server", "player"):
        raise ValueError("Unbekanntes Produkt.")
    name = {"r1":"R1-Signatur", "server":"Server-Signatur", "player":"APK-Signatur"}[product]
    print(display_name(name) + " · " + package.name, flush=True)
    if not package.is_file():
        raise ValueError("Paket fehlt.")
    secret, save = credential(name, None if product == "r1" else f"systems.fluxo.{product}.release")
    output = output or Path(str(package)+".sig")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        asset = Path(tmp) / output.name
        if product == "player":
            if output.suffix != ".apk" or output == package:
                raise ValueError("Separate APK-Zieldatei angeben.")
            tool = Path(os.environ["ANDROID_HOME"]) / "build-tools/36.0.0/apksigner"
            sp.run([tool, "sign", "--ks", keys/"fluxo-player-release.p12", "--ks-pass", "stdin",
                    "--out", asset, package], input=secret, check=True)
            result = sp.check_output([tool, "verify", "--print-certs", asset], text=True)
            if "Signer #1 certificate SHA-256 digest: ed9c7d44b24326bd3b98d8d0562b085a88e5639e745fbb897a6a520114392e96" not in result:
                raise ValueError("APK-Zertifikat prüfen.")
        else:
            if not SSL or output != Path(str(package)+".sig"):
                raise ValueError("OpenSSL 3 und gültiger Signaturpfad erforderlich.")
            public = pin_file or (package.parent/"fluxo-r1-release.pub" if product == "r1"
                      else keys/"nanopi-release-public.pem")
            sp.run([SSL, "pkeyutl", "-sign", "-rawin", "-inkey", keys/f"fluxo-{product}-release.key.pem",
                    "-passin", "stdin", "-in", package, "-out", asset], input=secret, check=True)
            sp.run([SSL, "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", public,
                    "-in", package, "-sigfile", asset], check=True)
        save()
        asset.replace(output)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sign(sys.argv[1], *map(Path, sys.argv[2:]))
    except (ValueError, KeyError, OSError, sp.CalledProcessError) as error:
        sys.exit(str(error))
