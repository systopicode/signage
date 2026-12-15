#!/bin/bash
# Called over a pinned SSH connection. No disk writer, firmware or eMMC installer.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
fail() { printf 'Stopp – %s\n' "$*" >&2; exit 1; }
mode=$1
unit=fluxo-r1-preview
version='0.1.0~preview1'
old=fluxo-insel02-test
[ "$(id -u)" = 0 ] || fail 'Administratorrechte fehlen.'
grep -qx 'BOARD=youyeetoo-r1-v3' /etc/armbian-release &&
    grep -qx 'VERSION_CODENAME=trixie' /etc/os-release &&
    [ "$(dpkg --print-architecture)" = arm64 ] &&
    tr '\0' '\n' < /proc/device-tree/compatible | grep -Fxq 'youyeetoo,r1' ||
    fail 'Hier läuft kein unterstützter R1 V3 mit Armbian Debian 13.'
exec 9>/run/fluxo-r1-install.lock
flock -n 9 || fail 'Eine Einrichtung läuft bereits.'
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
pkg="$work/preview.deb"
printf '%s' "$3" | base64 -d > "$pkg"
printf '%s  %s\n' "$2" "$pkg" | sha256sum --status -c - &&
    [ "$(dpkg-deb -f "$pkg" Package)" = "$unit" ] &&
    [ "$(dpkg-deb -f "$pkg" Version)" = "$version" ] &&
    [ "$(dpkg-deb -f "$pkg" Architecture)" = arm64 ] || fail 'Paketprüfung auf dem R1 fehlgeschlagen.'
installed=$(dpkg-query -W -f='${Version}' "$unit" 2>/dev/null || true)
[ -z "$installed" ] || [ "$installed" = "$version" ] || fail 'Andere Vorschauversion installiert.'
[ ! -e /etc/systemd/system/fluxo-player.service ] && ! systemctl is-active --quiet fluxo-player ||
    fail 'Auf diesem Board ist bereits ein Player eingerichtet.'
screen() {
    runuser -u signage -- env DISPLAY=:0 XAUTHORITY=/home/signage/.Xauthority xrandr --current |
        grep -E ' connected (primary )?[0-9]+x[0-9]+\+'
}
echo '3/4  R1 erkannt. Prüfe Startmedium und Bildschirm.'
case "$mode" in
    reference)
        id signage >/dev/null 2>&1 && [ -f /home/signage/.Xauthority ] && screen ||
            fail 'Monitor einschalten und die Grafiksitzung von signage starten.'
        if [ -e /run/fluxo-insel02-test ] && ! systemctl is-active --quiet "$old"; then
            fail 'Der frühere Grafiktest wurde nicht sauber beendet. Bitte prüfen.'
        fi
        if systemctl is-active --quiet "$old"; then
            [ "$(systemctl show -p User --value "$old")" = signage ] &&
                [ "$(systemctl show -p Transient --value "$old")" = yes ] ||
                fail 'Unbekannter Testdienst. Nichts gestoppt.'
        fi
        curl -q --fail --silent --show-error --max-time 15 --output /dev/null \
            'https://staging.systopic.net/projects.signage/dekarium.screens/public/insel_02/' ||
            fail 'Insel 02 ist nicht erreichbar. Uhrzeit und Internet prüfen.'
        dpkg --dry-run --install "$pkg" || fail 'Die vorhandene Installation braucht weitere Pakete.'
        ;;
    sd)
        # Both / and /boot must be on the same physical SD. Never modify eMMC boot files.
        root=$(findmnt -rn -o MAJ:MIN -T /)
        [ "$root" = "$(findmnt -rn -o MAJ:MIN -T /boot/armbianEnv.txt)" ] || fail 'Getrenntes Bootmedium.'
        disk=$(lsblk -ndo PKNAME "/dev/block/$root")
        [[ "$disk" =~ ^mmcblk[0-9]+$ ]] && [ "$(cat "/sys/block/$disk/device/type")" = SD ] ||
            fail 'Das System läuft nicht auf einer microSD. Die eMMC bleibt unverändert.'
        [ -f /boot/armbianEnv.txt ] && [ ! -L /boot/armbianEnv.txt ] &&
            [ -f /boot/dtb/rockchip/overlay/rockchip-rk3588-panthor-gpu.dtbo ] ||
            fail 'GPU-Overlay fehlt auf der Karte. Bitte Bootdateien prüfen.'
        [ -f /var/lib/fluxo-r1-sd/setup ] || {
            ! id signage >/dev/null 2>&1 && [ ! -e /home/signage ] && [ ! -e /etc/X11/default-display-manager ] &&
                [ ! -e /etc/systemd/system/display-manager.service ] && [ -z "$installed" ] ||
                fail 'Bitte eine frische Armbian-Minimal-Karte verwenden.'
            install -d -m 700 /var/lib/fluxo-r1-sd
            touch /var/lib/fluxo-r1-sd/setup
        }
        echo 'Grafikpakete werden geladen. Das kann einige Minuten dauern.'
        export DEBIAN_FRONTEND=noninteractive
        apt-get update
        apt-get install -y --no-install-recommends --no-remove xserver-xorg-core xserver-xorg-input-libinput \
            libgl1-mesa-dri x11-xserver-utils xauth dbus-x11 lightdm lightdm-gtk-greeter openbox \
            chromium chromium-sandbox ca-certificates fonts-dejavu-core python3 libx11-6 libxfixes3
        id signage >/dev/null 2>&1 || useradd --create-home --shell /bin/bash signage
        [ "$(id -u signage)" -gt 0 ] && [ "$(id -Gn signage)" = signage ] &&
            [ "$(passwd -S signage | awk '{print $2}')" = L ] || fail 'Unerwartete Rechte für signage.'
        install -d /etc/lightdm/lightdm.conf.d
        cat > /etc/lightdm/lightdm.conf.d/90-fluxo.conf <<'LIGHTDM'
[Seat:*]
autologin-user=signage
autologin-user-timeout=0
autologin-session=openbox
LIGHTDM
        # The packaged service requires a logged-in X session. Wait for it on the SD only.
        install -d "/etc/systemd/system/$unit.service.d"
        cat > "/etc/systemd/system/$unit.service.d/sd.conf" <<'UNIT'
[Unit]
ConditionPathExists=
ConditionPathExists=!/run/fluxo-insel02-test
[Service]
ExecStartPre=/bin/sh -c 'for i in $(seq 1 60); do xrandr --current 2>/dev/null | grep -Eq " connected (primary )?[0-9]+x[0-9]+[+]" && exit 0; sleep 1; done; exit 1'
UNIT
        ;;
    *) fail 'Unbekannter Installationsmodus.' ;;
esac
dpkg -i "$pkg"
mkdir -p /etc/chromium/policies/managed
systemctl daemon-reload
if [ "$mode" = sd ]; then
    if ! grep -Eq '^overlays= *([^ ]+ +)*panthor-gpu( |$)' /boot/armbianEnv.txt; then
        if grep -q '^overlays=' /boot/armbianEnv.txt; then
            sed -i '/^overlays=/s/$/ panthor-gpu/' /boot/armbianEnv.txt
        else
            printf '\noverlays=panthor-gpu\n' >> /boot/armbianEnv.txt
        fi
    fi
    systemctl enable lightdm
    # The preview runs after graphical.target. Pulling it in from that target would create a cycle.
    cat > "/etc/systemd/system/$unit.timer" <<'TIMER'
[Unit]
Description=Start the R1 preview after boot
[Timer]
OnBootSec=15s
AccuracySec=1s
[Install]
WantedBy=timers.target
TIMER
    systemctl daemon-reload
    systemctl enable "$unit.timer"
    systemctl set-default graphical.target
    echo '4/4  Karte eingerichtet. R1 kontrolliert neu starten. Danach Insel 02 am Monitor prüfen.'
    exit 0
fi
if systemctl is-active --quiet "$old"; then
    systemctl stop "$old"
fi
systemctl restart "$unit"
sleep 5
systemctl is-active --quiet "$unit" && [ "$(systemctl show -p NRestarts --value "$unit")" = 0 ] ||
    fail 'Vorschau nicht stabil gestartet. Bitte das Journal von fluxo-r1-preview prüfen.'
echo '4/4  Vorschau läuft. Bitte Insel 02 am Bildschirm prüfen und mit dem Finger wischen.'
