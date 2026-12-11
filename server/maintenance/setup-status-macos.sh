#!/bin/sh
set -eu

if [ "$#" -ne 4 ]; then
    echo "Usage: sudo sh setup-status-macos.sh HOSTNAME HUB_IPV4 ROOT_CERT SHA256_FINGERPRINT" >&2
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
python3 - "$host_name" "$hub_ip" <<'PY'
import ipaddress
import re
import sys
if re.fullmatch(r"fluxo-[0-9]{4}\.local", sys.argv[1]) is None:
    sys.exit("Use a Fluxo hostname such as fluxo-1001.local.")
ipaddress.IPv4Address(sys.argv[2])
PY
settings_host=settings-$host_name
lan_settings_host=settings-lan-$host_name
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

for name in "$host_name" "$settings_host"; do
    if ! awk -v name="$name" -v ip="$hub_ip" '
        { sub(/#.*/, ""); for (n=2; n<=NF; n++) if (tolower($n)==name && $1!=ip) problem=1 }
        END { exit problem }
    ' /etc/hosts; then
        echo "$name already points to a different address in /etc/hosts. Review that entry first." >&2
        exit 1
    fi
done

/usr/bin/security add-trusted-cert -d -r trustRoot -p ssl \
    -s "$host_name" -s "$settings_host" -s "$lan_settings_host" -s "$lan_status_host" \
    -k /Library/Keychains/System.keychain "$scratch/root.crt"

for name in "$host_name" "$settings_host"; do
    if ! awk -v name="$name" -v ip="$hub_ip" '
        { sub(/#.*/, ""); for (n=2; n<=NF; n++) if (tolower($n)==name && $1==ip) found=1 }
        END { exit !found }
    ' /etc/hosts; then
        printf '\n%s %s # Fluxo maintenance VPN\n' "$hub_ip" "$name" >> /etc/hosts
    fi
done
printf 'Open in Safari with WireGuard active: https://%s/status.html\n' "$host_name"
printf 'Open in Safari on the isolated Player LAN: https://%s/status.html\n' "$lan_status_host"
