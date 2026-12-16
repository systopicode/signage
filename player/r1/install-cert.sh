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
cat > "$work/fluxo-r1-cert.service" <<'UNIT'
[Unit]
Description=Fluxo R1 certificate button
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
    echo 'Stick am laufenden R1 einstecken und CERT kurz drücken. Alternativ Menüpunkt 6 wählen.'
else
    echo 'CERT nicht verfügbar. Bitte über Menüpunkt 6 hochladen.'
fi
