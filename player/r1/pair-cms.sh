#!/bin/bash
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
test "$(hostname)" = "$SUDO_USER"
dir=/etc/fluxo-r1-cms
if [ "$1" = off ]; then
    rm -f "$dir/enabled"
    runuser -u signage -- rm -f /home/signage/.config/fluxo-r1/cms/enabled
    systemctl restart fluxo-r1
    exit
fi
sha256sum --strict --quiet -c /etc/fluxo-r1.sha256
install -d -o root -g signage -m 751 "$dir"
cd "$dir"
if [ ! -f player.key ]; then
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1825 -subj "/CN=$SUDO_USER" -keyout player.key -out player.crt
fi
chgrp signage player.key player.crt
chmod 640 player.key player.crt
chmod 644 player.crt
python3 -I - "$1" "$2" "$3" <<'PY'
import sys,json,hashlib,ipaddress,os,secrets,subprocess
from pathlib import Path
sys.path.insert(0,"/usr/lib/fluxo-r1")
import certificate as c
host,local,peer=sys.argv[1:]
_,expected,digest=c.site()
if host!=expected.split(".")[0] or local==peer:
    raise ValueError("Check site")
for ip in (local,peer):
    address=ipaddress.IPv4Address(ip)
    if not address.is_private or address.is_loopback or address.is_unspecified:
        raise ValueError("Check LAN")
route=json.loads(subprocess.check_output(["ip","-j","route","get",peer]))[0]
if route.get("prefsrc")!=local or "gateway" in route:
    raise ValueError("Connect the PLAYER to the SERVER LAN first")
der=subprocess.check_output(["runuser","-u","signage","--","python3","-I","-c",
    'import sys;sys.path.insert(0,"/usr/lib/fluxo-r1");import certificate as c;sys.stdout.buffer.write(c.nss(c.kiosk_db(),"-L","-n","Fluxo "+sys.argv[1],"-r").stdout)',digest])
if hashlib.sha256(der).hexdigest()!=digest:
    raise ValueError("Check imported CA")
c.verify(der,expected,digest)
keyfile=Path(digest+".id")
if not keyfile.exists():
    keyfile.write_text("fx-"+secrets.token_hex(14))
for name,data in (("ca.der",der),("enabled",json.dumps(dict(local=local,peer=peer,key=keyfile.read_text())).encode())):
    tmp=Path(name+".tmp")
    tmp.write_bytes(data)
    subprocess.run(["chgrp","signage",tmp],check=True)
    tmp.chmod(0o640)
    tmp.replace(name)
PY
systemctl restart fluxo-r1
for i in {1..20}; do
    if ss -Hltn "sport = :8765" | grep -Fq "$2:8765"; then exit 0; fi
    sleep 1
done
echo 'CMS-Verbindung nicht bereit. Standort und Zertifikat prüfen.' >&2
exit 1
