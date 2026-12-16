"""Office only. Provision a screen or replace its hardware via a known SSH alias."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import ssl
import subprocess
import sys
import tempfile


def number(value):
    value = value.strip().removeprefix("fluxo-")
    if not re.fullmatch("[0-9]{4}", value):
        raise ValueError("Vier Ziffern eingeben.")
    return value


def order(server, ca, device, pin, retire=""):
    if (server == device or not re.fullmatch("[a-f0-9]{64}", pin)
            or not re.fullmatch("[a-f0-9]{64}", ca)):
        raise ValueError("SERVER, PLAYER und SHA-256 prüfen.")
    if retire and (number(retire) != retire or retire in (server,device)):
        raise ValueError("Für das Ersatzgerät eine neue ID eingeben.")
    return dict(purpose="fluxo-screen-v1", server=server, ca=ca, device=device, pin=pin, retire=retire)


def sign(openssl, private, path, row):
    signature = path.with_suffix(".sig")
    path.write_text(json.dumps(row, sort_keys=True), encoding="ascii")
    subprocess.run([openssl,"pkeyutl","-sign","-inkey",str(private),"-rawin",
                    "-in",str(path),"-out",str(signature)],check=True)
    return signature


def initialize(openssl, private):
    public = private.with_suffix(".pub")
    if private.exists() or public.exists():
        raise ValueError("Schlüssel vorhanden. Kein Überschreiben.")
    if not sys.stdin.isatty():
        raise ValueError("Bitte direkt im Terminal starten.")
    while True:
        password = getpass.getpass("Neues Passwort aus Passbolt (mindestens 20 Zeichen)  ")
        if len(password) < 20:
            print("Zu kurz. Bitte in Passbolt mindestens 20 Zeichen erzeugen.")
        elif password != getpass.getpass("Zur Kontrolle erneut eingeben  "):
            print("Eingaben stimmen nicht überein. Bitte beide Eingaben wiederholen.")
        else:
            break
    with tempfile.TemporaryDirectory(dir=private.parent) as tmp:
        key = Path(tmp)/"secret"
        secret = (password+"\n").encode()
        subprocess.run([openssl,"genpkey","-algorithm","ED25519","-aes-256-cbc","-pass","stdin",
                        "-out",str(key)],input=secret,check=True)
        pem = subprocess.check_output([openssl,"pkey","-in",str(key),"-passin","stdin","-pubout"],input=secret)
        with private.open("xb") as out:
            out.write(key.read_bytes())
        with public.open("xb") as out:
            out.write(pem)
    print("Öffentlicher Schlüssel · SHA-256",hashlib.sha256(pem).hexdigest())


def prepare_cert(root, target, ca, openssl, private):
    root = root.expanduser().resolve(strict=True)
    if not os.path.ismount(root) or root == root.parent and os.name != "nt":
        raise ValueError("Das Stammverzeichnis des eingehängten USB-Sticks auswählen.")
    dest = root / "fluxo-cert.sig"
    with tempfile.TemporaryDirectory() as work:
        data, sig = Path(work)/"request", Path(work)/"signature"
        data.write_bytes(f"fluxo-cert-v1 {target} {ca}".encode("ascii"))
        subprocess.run([openssl,"pkeyutl","-sign","-inkey",str(private),"-rawin",
                        "-in",str(data),"-out",str(sig)],check=True)
        proof = sig.read_bytes()
        if len(proof) != 64:
            raise ValueError("Ungültige Signatur.")
        with dest.open("xb") as out:
            out.write(proof)
            out.flush()
            os.fsync(out.fileno())
    print("Stick auswerfen, am SERVER einstecken und CERT drücken. Drei LED-Pulse bestätigen den Export.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", type=Path, help="Encrypted assignment key outside the checkout")
    parser.add_argument("--ssh-config", type=Path)
    parser.add_argument("--openssl", default="openssl")
    parser.add_argument("--init",action="store_true")
    parser.add_argument("--cert", action="store_true", help="Standort-Stick für CERT vorbereiten")
    args = parser.parse_args()
    if os.name == "posix":
        os.umask(0o077)
    if args.key is None:
        directory = Path.home()/"Library/CloudStorage/Nextcloud-nc.systopic.cloud-LarsSabietzki/PROJECTS/fluxo/signage/Signierung"
        candidate = Path(os.environ.get("FLUXO_KEYS",directory))/"fluxo-assignment.pem"
        args.key = candidate if candidate.is_file() else Path(input("Pfad zur verschlüsselten fluxo-assignment.pem  ").strip()).expanduser()
    if sys.platform == "darwin" and args.openssl == "openssl":
        args.openssl = next((str(x) for x in (Path("/opt/homebrew/opt/openssl@3/bin/openssl"),
                            Path("/usr/local/opt/openssl@3/bin/openssl")) if x.is_file()), "openssl")
    if args.init:
        return initialize(args.openssl,args.key)
    if not args.key.is_file() or args.key.read_bytes().splitlines()[:1] != [b"-----BEGIN ENCRYPTED PRIVATE KEY-----"]:
        raise ValueError("Verschlüsselten Werksfreigabeschlüssel auswählen.")
    server = number(input("SERVER · fluxo-"))
    if not args.cert:
        device = number(input("Neuer PLAYER · fluxo-"))
        pin = input("SHA-256 vom neuen PLAYER aus dem Setup  ").strip()
    target = "fluxo-"+server
    options = ["-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=8"]
    config = args.ssh_config or Path.home()/".ssh"/"fluxo-maintenance"/(target+".conf")
    if config.is_file():
        options += ["-F",str(config)]
    ssh = ["ssh",*options,target]
    result = subprocess.check_output([*ssh,"hostname && cat /run/fluxo-status/public-root.crt"],text=True)
    name, pem = result.split("\n",1)
    if name != target:
        raise ValueError("Falscher SERVER.")
    ca = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem.strip())).hexdigest()
    if args.cert:
        root = Path(input("FAT32-Stick FLUXO am Bürorechner · Pfad zum Laufwerk  ").strip())
        print(target, ca, root)
        if input("SERVER, SHA-256 und Laufwerk geprüft? CERT-Freigabe schreiben? [j/N] ").lower() == "j":
            prepare_cert(root, target, ca, args.openssl, args.key)
        return
    directory = args.key.parent / "assignments" / ca
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    saved = directory/(device+".json")
    old = input("Bisherige PLAYER-ID zum Sperren (Enter für neues Gerät)  ").strip()
    row = order(server, ca, device, pin, number(old) if old else "")
    if saved.exists() and json.loads(saved.read_text()) != row:
        raise ValueError("Diese PLAYER-ID ist bereits vergeben.")
    print(f"SERVER {target} · CA {ca}\nPLAYER fluxo-{device} · {pin}")
    if old:
        print(f"Die Freigabe für fluxo-{number(old)} endet sofort. Im CMS den neuen PLAYER separat hinzufügen.")
    if input("Standort und Fingerabdruck geprüft? Freigabe signieren und übertragen? [j/N] ").lower() != "j":
        return
    with tempfile.TemporaryDirectory(dir=directory) as work:
        path = Path(work)/"order.json"
        sig = sign(args.openssl, args.key, path, row)
        remote = subprocess.check_output([*ssh,"umask 077; mktemp -d /tmp/fluxo-office.XXXXXXXX"],text=True).strip()
        if not re.fullmatch("/tmp/fluxo-office[.][a-zA-Z0-9]{8}",remote):
            raise ValueError("Ungültiges Ziel.")
        try:
            subprocess.run(["scp",*options,str(path),str(sig),target+":"+remote+"/"],check=True)
            command = ["sudo","fluxo-server","assign-screen",remote+"/order.json",remote+"/order.sig"]
            helper = Path(__file__).resolve().parents[1]/"macos/fluxo_touch.py"
            if sys.platform == "darwin" and helper.is_file():
                import runpy
                done = runpy.run_path(str(helper))["maintenance"](ssh[:-1],target,shlex.join(command))
            else:
                done = False
            if not done:
                subprocess.run([*ssh[:-1],"-t",target,shlex.join(command)],check=True)
            os.replace(path, saved)
            os.replace(sig, saved.with_suffix(".sig"))
        finally:
            subprocess.run([*ssh,"rm -f "+remote+"/order.json "+remote+"/order.sig && rmdir "+remote],check=False)
    print("Freigabe hinterlegt. PLAYER anschließen und im CMS die Wiedergabe prüfen.")


if __name__ == "__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as error:
        sys.exit(f"Freigabe prüfen: {error}")
