#!/bin/bash
# Called over the authenticated R1 connection after provisioning the kiosk account.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
grep -qx 'BOARD=youyeetoo-r1-v3' /etc/armbian-release
tr '\0' '\n' < /proc/device-tree/compatible | grep -Fxq 'youyeetoo,r1'
id signage >/dev/null
command -v certutil >/dev/null || {
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends --no-remove libnss3-tools
}
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
sha256sum --strict --quiet -c /etc/fluxo-r1.sha256
cp /usr/lib/fluxo-r1/certificate.py "$work/certificate.py"
printf '%s' "$2" | base64 -d > "$work/site.json"
# Only the authenticated workshop installer can pin a project, never the USB button.
project=/etc/fluxo-approval.pub
[[ "${3:-}" =~ ^[0-9a-f]{64}$ && "$3" =~ [1-9a-f] ]] || {
    echo 'Gültiger CMS-Projektschlüssel des SERVER erforderlich.' >&2
    exit 1
}
if [[ ! -e "$project" && ! -L "$project" ]]; then
    pending=$(mktemp /etc/fluxo-approval.XXXXXXXX)
    trap 'rm -f -- "$pending"; rm -rf -- "$work"' EXIT
    printf %s "$3" > "$pending"
    chmod 644 "$pending"
    ln "$pending" "$project"
fi
if [[ -L "$project" || ! -f "$project" || ! -O "$project" ||
      -z "$(find "$project" -perm 0644 -print)" ]] ||
   ! { printf %s "$3" | cmp -s - "$project" || printf '%s\n' "$3" | cmp -s - "$project"; }; then
    echo 'Anderes oder ungültiges CMS-Projekt auf dem PLAYER. Standortprofil unverändert.' >&2
    exit 1
fi
echo 'CMS-Projektschlüssel geprüft.'
cat > "$work/fluxo-r1-cert.service" <<'UNIT'
[Unit]
Description=fluxo PLAYER certificate button
After=local-fs.target
[Service]
ExecStart=/usr/bin/python3 -BI /usr/local/lib/fluxo-r1-certificate.py watch
PrivateMounts=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=/run /home/signage
NoNewPrivileges=yes
[Install]
WantedBy=multi-user.target
UNIT
install -m 644 "$work/certificate.py" /usr/local/lib/fluxo-r1-certificate.py
install -m 644 "$work/site.json" /etc/fluxo-r1-site.json
install -m 644 "$work/fluxo-r1-cert.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable fluxo-r1-cert
systemctl restart fluxo-r1-cert
sleep 1
if systemctl is-active --quiet fluxo-r1-cert; then
    echo 'Standortprofil eingerichtet.'
else
    echo 'CERT nicht verfügbar. Bitte über Menüpunkt 6 hochladen.'
fi
# Show only the public leaf digest on the authenticated workshop console.
runuser -u signage -- python3 -BI - <<'PY'
import socket, sys
sys.path.insert(0,"/usr/lib/fluxo-r1")
import site_link, certificate, json
profile = json.loads(certificate.SITE.read_text())
if "workshopCA" in profile:
    certificate.install(profile["workshopCA"].encode("ascii"), workshop=True)
print("PLAYER SHA-256", site_link.identity(site_link.profile(), socket.gethostname()))
PY
systemctl restart fluxo-r1
