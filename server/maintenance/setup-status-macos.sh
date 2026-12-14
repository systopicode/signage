#!/bin/sh
set -eu

if [ "$#" -lt 4 ] || [ "$#" -gt 5 ]; then
    echo "Usage: sudo sh setup-status-macos.sh HOSTNAME HUB_IPV4 ROOT_CERT SHA256_FINGERPRINT [ALIAS.local]" >&2
    exit 2
fi
if [ "$(uname -s)" != Darwin ] || [ "$(id -u)" -ne 0 ]; then
    echo "Run this command with sudo on the maintenance Mac." >&2
    exit 1
fi

host_name=$1
hub_ip=$2
certificate=$3
expected=$4
alias_name=${5:-}
python3 - "$host_name" "$hub_ip" "$alias_name" <<'PYTHON'
import ipaddress
import re
import sys
if re.fullmatch(r"fluxo-[0-9]{4}\.local", sys.argv[1]) is None:
    sys.exit("Use a Fluxo hostname such as fluxo-1001.local.")
ipaddress.IPv4Address(sys.argv[2])
if sys.argv[3] and re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.local", sys.argv[3]) is None:
    sys.exit("Enter the approved alias with .local, for example dekarium.local.")
PYTHON
lan_status_host=${host_name%.local}

# Import only the canonical public certificate, after checking the handover fingerprint.
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
/usr/bin/openssl x509 -in "$certificate" -out "$scratch/root.crt"
actual=$(/usr/bin/openssl x509 -in "$scratch/root.crt" -noout -sha256 -fingerprint | cut -d= -f2)
normalize() { printf '%s' "$1" | tr -d ':' | tr '[:lower:]' '[:upper:]'; }
if [ "$(normalize "$actual")" != "$(normalize "$expected")" ]; then
    echo "The root certificate fingerprint does not match the device handover." >&2
    exit 1
fi

if ! awk -v name="$host_name" -v ip="$hub_ip" '
    { sub(/#.*/, ""); for (n=2; n<=NF; n++) if (tolower($n)==name && $1!=ip) problem=1 }
    END { exit problem }
' /etc/hosts; then
    echo "$host_name already points to a different address in /etc/hosts. Review that entry first." >&2
    exit 1
fi

set -- -s "$host_name" -s "$lan_status_host"
if [ -n "$alias_name" ] && [ "$alias_name" != "$host_name" ]; then
    set -- "$@" -s "$alias_name" -s "${alias_name%.local}"
fi
/usr/bin/security add-trusted-cert -d -r trustRoot -p ssl "$@" \
    -k /Library/Keychains/System.keychain "$scratch/root.crt"

python3 - "$host_name" "$hub_ip" <<'PYTHON'
import os
from pathlib import Path
import shutil
import sys
import tempfile

name, hub = sys.argv[1:]
hosts = Path("/etc/hosts").resolve()
original = hosts.read_text()
obsolete = {
    (hub + " settings-" + name, "Fluxo maintenance VPN"),
    (hub + " settings-lan-" + name, "Fluxo maintenance VPN"),
}
kept = []
mapped = False
for line in original.splitlines(keepends=True):
    addresses, _, comment = line.partition("#")
    fields = addresses.split()
    if (" ".join(fields), comment.strip()) in obsolete:
        continue
    mapped = mapped or (len(fields) > 1 and fields[0] == hub and name in (item.lower() for item in fields[1:]))
    kept.append(line)
result = "".join(kept)
if not mapped:
    result += f"\n{hub} {name} # Fluxo maintenance VPN\n"
if result != original:
    with tempfile.TemporaryDirectory(dir=hosts.parent) as work:
        candidate = Path(work) / hosts.name
        candidate.write_text(result)
        shutil.copystat(hosts, candidate)
        metadata = hosts.stat()
        os.chown(candidate, metadata.st_uid, metadata.st_gid)
        candidate.replace(hosts)
PYTHON
printf 'Open Server Config in Safari with WireGuard active: https://%s/config/\n' "$host_name"
printf 'Open Server Config in Safari on the isolated Player LAN: https://%s/config/\n' "${alias_name:-$lan_status_host}"
