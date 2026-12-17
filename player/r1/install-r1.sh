#!/bin/bash
# Called over a pinned SSH connection. No disk writer, firmware or eMMC installer.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
fail() { printf 'Stopp – %s\n' "$*" >&2; exit 1; }
mode=$1
unit=fluxo-r1
version='0.1.27'
old=fluxo-insel02-test
[ "$(id -u)" = 0 ] || fail 'Administratorrechte fehlen.'
grep -qx 'BOARD=youyeetoo-r1-v3' /etc/armbian-release &&
    { grep -qx 'VERSION_CODENAME=trixie' /etc/os-release ||
      { grep -qx 'ID=ubuntu' /etc/os-release && grep -qx 'VERSION_CODENAME=resolute' /etc/os-release; }; } &&
    [ "$(dpkg --print-architecture)" = arm64 ] &&
    tr '\0' '\n' < /proc/device-tree/compatible | grep -Fxq 'youyeetoo,r1' ||
    fail 'Hier läuft kein unterstützter PLAYER mit Armbian Ubuntu 26.04 oder Debian 13.'
exec 9>/run/fluxo-r1-install.lock
flock -n 9 || fail 'Eine Einrichtung läuft bereits.'
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
pkg="$work/player.deb"
trust=/etc/fluxo-r1-release.pub
printf %s '@R1_PUBLIC@' | base64 -d > "$work/pub"
printf %s '@R1_SIGNATURE@' | base64 -d > "$work/sig"
if [ -e "$trust" ]; then
    cmp -s "$trust" "$work/pub" || fail 'Abweichender PLAYER-Signierschlüssel.'
fi
if [ "$3" = staged ]; then
    [[ "$2" =~ ^[0-9a-f]{64}$ ]] || fail 'Prüfsumme fehlt.'
    runuser -u "${SUDO_USER:-root}" -- /bin/sh -c 'head -c 2097152 "$HOME/.fluxo-$1.deb"' sh "$2" > "$pkg"
else
    printf '%s' "$3" | base64 -d > "$pkg"
fi
verify_release() {
    openssl pkeyutl -verify -rawin -pubin -inkey "$work/pub" -in "$1" -sigfile "$2"
}
verify_release "$pkg" "$work/sig" || fail 'Ungültige PLAYER-Signatur.'
printf '%s  %s\n' "$2" "$pkg" | sha256sum --status -c - &&
    [ "$(dpkg-deb -f "$pkg" Package)" = "$unit" ] &&
    [ "$(dpkg-deb -f "$pkg" Version)" = "$version" ] &&
    [ "$(dpkg-deb -f "$pkg" Architecture)" = arm64 ] || fail 'Paketprüfung auf dem PLAYER fehlgeschlagen.'
installed=$(dpkg-query -W -f='${Version}' "$unit" 2>/dev/null || true)
legacy=fluxo-r1-preview
migrate=no
active=$unit
if [ "$mode" = update ] && [ ! -f "/etc/systemd/system/$unit.service.d/emmc.conf" ] &&
    [ -f "/etc/systemd/system/$legacy.service.d/emmc.conf" ]; then
    installed=$(dpkg-query -W -f='${Version}' "$legacy")
    [[ "$installed" == 0.1.0~preview[1-8] ]] || fail 'Unbekannter Vorgänger.'
    migrate=yes
    active=$legacy
fi
if [ -n "$installed" ] && [[ "$installed" != 0.1.0~preview[1-7] ]] && [ ! -f "$trust" ]; then
    fail 'Signierschlüssel fehlt.'
fi
if [ "$mode" = verify ] || [ "$mode" = handover ]; then
    [ "$installed" = "$version" ] || fail 'Die installierte Version passt nicht zur Vorlage.'
    dpkg-deb -x "$pkg" "$work/reference"
    for target in "/usr/lib/$unit" "/usr/lib/systemd/system/$unit.service"; do
        [ ! -L "$target" ] && diff --no-dereference -qr "$work/reference$target" "$target" ||
            fail 'Dateien weichen von der geprüften DEB ab.'
    done
    echo 'PLAYER-Software und Dienst stimmen mit der geprüften DEB überein.'
    if [ "$mode" = handover ]; then
        /bin/bash -c "$4" fluxo "$5" check || fail 'Wartungszugang oder Root-Sperre prüfen.'
        [ "$(findmnt -rno SOURCE -T /)" = /dev/mmcblk0p1 ] &&
            [ "$(cat /sys/block/mmcblk0/device/type)" = MMC ] || fail 'Start von der eMMC nicht bestätigt.'
        helper=/usr/local/lib/fluxo-r1-certificate.py
        printf '%s  %s\n' "$6" "$helper" | sha256sum --strict --status -c - ||
            fail 'PLAYER Config weicht vom Testpaket ab. Mit W aktualisieren.'
        [ -f /etc/fluxo-r1-pin ] || fail 'Über Menü 6 die PLAYER-PIN setzen und erneut prüfen.'
        /usr/bin/python3 -BI "$helper" check
        systemctl is-enabled --quiet lightdm && systemctl is-enabled --quiet "$unit.timer" ||
            fail 'Autostart prüfen.'
        # Allow LightDM and the delayed preview timer to start after a reboot.
        for attempt in {1..30}; do
            if systemctl is-active --quiet lightdm && systemctl is-active --quiet "$unit"; then break; fi
            sleep 2
        done
        sleep 5
        systemctl is-active --quiet lightdm && systemctl is-active --quiet "$unit" &&
            [ "$(systemctl show -p NRestarts --value "$unit")" = 0 ] ||
            fail 'PLAYER-Software läuft nicht stabil. Journal von lightdm und fluxo-r1 prüfen.'
        fingerprint=$(ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub | awk '{print $2}')
        label=$(hostnamectl --pretty)
        printf '\nGeräteübergabe · zum Kopieren\nGerät  fluxo PLAYER · PLAYER-Software\n'
        printf 'ID  %s\nName  %s\nHostname und SSH-Konto  %s\n' "${5#fluxo-}" "${label:-–}" "$5"
        printf 'IP beim Test  %s\nSSH-Geräteschlüssel  %s\nVersion  %s\nPassbolt-Verweis  %s\n' "$7" "$fingerprint" "$installed" "$5"
        echo 'Wartungszugang geprüft · Root gesperrt · PLAYER Config über Menü 6'
        echo 'PLAYER aktiv · Menü C verbindet den PLAYER mit dem CMS'
        echo 'Am Bildschirm Startseite, Wischen, Kapitel und Film prüfen. SERVER über Menü 5 bestätigen.'
    fi
    exit 0
fi
if [ -n "$installed" ]; then
    dpkg --compare-versions "$installed" le "$version" || fail 'Downgrade gesperrt.'
fi
[ ! -e /etc/systemd/system/fluxo-player.service ] && ! systemctl is-active --quiet fluxo-player ||
    fail 'Auf diesem Board ist bereits ein PLAYER eingerichtet.'
screen() {
    runuser -u signage -- env DISPLAY=:0 XAUTHORITY=/home/signage/.Xauthority xrandr --current |
        grep -E ' connected (primary )?[0-9]+x[0-9]+\+'
}
echo '3/4  PLAYER erkannt. Prüfe Startmedium und Bildschirm.'
url_file=/etc/fluxo-r1-start-url
url=${4:-}
if [ -n "$url" ]; then
    [[ "$url" == https://?* && "$url" != *[[:space:]]* ]] || fail 'Ungültige Start-URL.'
elif [ -f "$url_file" ]; then
    url=$(cat "$url_file")
fi
case "$mode" in
    reference|update)
        if [ "$mode" = update ]; then
            [ -n "$installed" ] && [ -f /etc/fluxo-r1-pin ] &&
                [ -f "/etc/systemd/system/$active.service.d/emmc.conf" ] &&
                systemctl is-active --quiet "$active" || fail 'Nur eingerichtete, laufende PLAYER aktualisieren.'
        fi
        id signage >/dev/null 2>&1 && [ -f /home/signage/.Xauthority ] && screen ||
            fail 'Monitor einschalten und die Grafiksitzung von signage starten.'
        if [ -e /run/fluxo-insel02-test ] && ! systemctl is-active --quiet "$old"; then
            fail 'Der frühere PLAYER wurde nicht sauber beendet. Bitte prüfen.'
        fi
        if systemctl is-active --quiet "$old"; then
            [ "$(systemctl show -p User --value "$old")" = signage ] &&
                [ "$(systemctl show -p Transient --value "$old")" = yes ] ||
                fail 'Unbekannter Testdienst. Nichts gestoppt.'
        fi
        if [ "$mode" = update ] && ! command -v xinput >/dev/null; then
            DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends --no-remove xinput
        fi
        # Resolve dependencies before stopping the active player.
        if ! command -v picom >/dev/null; then
            DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends --no-remove picom ||
                fail 'Für die Bildsynchronisation wird picom benötigt. Paketquelle prüfen.'
        fi
        dpkg --dry-run --install "$pkg" || fail 'Die vorhandene Installation braucht weitere Pakete.'
        ;;
    emmc)
        # Both / and /boot must be on the same internal eMMC.
        root=$(findmnt -rn -o MAJ:MIN -T /)
        [ "$root" = "$(findmnt -rn -o MAJ:MIN -T /boot/armbianEnv.txt)" ] || fail 'Getrenntes Bootmedium.'
        disk=$(lsblk -ndo PKNAME "/dev/block/$root")
        [[ "$disk" =~ ^mmcblk[0-9]+$ ]] && [ "$(cat "/sys/block/$disk/device/type")" = MMC ] ||
            fail 'Das System läuft nicht auf der internen eMMC.'
        [ -f /boot/armbianEnv.txt ] && [ ! -L /boot/armbianEnv.txt ] &&
            [ -f /boot/dtb/rockchip/overlay/rockchip-rk3588-panthor-gpu.dtbo ] ||
            fail 'GPU-Overlay fehlt auf dem PLAYER. Bitte Bootdateien prüfen.'
        [ -f /var/lib/fluxo-r1-emmc/setup ] || {
            ! id signage >/dev/null 2>&1 && [ ! -e /home/signage ] && [ ! -e /etc/X11/default-display-manager ] &&
                [ ! -e /etc/systemd/system/display-manager.service ] && [ -z "$installed" ] ||
                fail 'Bitte eine frische Armbian-Minimal-Installation verwenden.'
            install -d -m 700 /var/lib/fluxo-r1-emmc
            touch /var/lib/fluxo-r1-emmc/setup
        }
        echo 'Grafikpakete werden geladen. Das kann einige Minuten dauern.'
        export DEBIAN_FRONTEND=noninteractive
        apt-get update
        # Ubuntu's chromium-browser is a Snap transition package. The Armbian
        # desktop component provides the native chromium and sandbox packages.
        for package in chromium chromium-sandbox; do
            apt-cache show --no-all-versions "$package" | grep -Fx "Package: $package" >/dev/null ||
                fail 'Natives Chromium fehlt. Armbian-Paketquelle prüfen.'
        done
        apt-get install -y --no-install-recommends --no-remove xserver-xorg-core xserver-xorg-input-libinput \
            libgl1-mesa-dri x11-xserver-utils xinput xwallpaper picom weston xauth dbus-x11 lightdm lightdm-gtk-greeter openbox \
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
        # The packaged service requires a logged-in X session. Wait for it after a fresh install.
        install -d "/etc/systemd/system/$unit.service.d"
        cat > "/etc/systemd/system/$unit.service.d/emmc.conf" <<'UNIT'
[Unit]
ConditionPathExists=
ConditionPathExists=!/run/fluxo-insel02-test
[Service]
ExecStartPre=/bin/sh -c 'for i in $(seq 1 60); do xrandr --current 2>/dev/null | grep -Eq " connected (primary )?[0-9]+x[0-9]+[+]" && exit 0; sleep 1; done; exit 1'
UNIT
        ;;
    *) fail 'Unbekannter Installationsmodus.' ;;
esac
# Create the reference from the pinned package, never from a running installation.
dpkg-deb -x "$pkg" "$work/reference"
(
    cd "$work/reference"
    find usr -type f -print0 | while IFS= read -r -d '' file; do
        sha256sum "$file"
    done | sed 's|  usr/|  /usr/|'
) > "$work/player.sha256"
[ -s "$work/player.sha256" ] || fail 'Prüfliste fehlt.'
# Use the board's normal initramfs hook. Do not write a bootloader or change the root device.
setup_logo() (
    # Variables in this subshell must remain available to its EXIT trap.
    native=no
    splash=no
    kernel=$(uname -r)
    initrd="/boot/initrd.img-$kernel"
    uboot="/boot/uInitrd-$kernel"
    boot=/boot/armbianEnv.txt
    theme=/usr/share/plymouth/themes/fluxo
    # Same square artwork and centered cover crop as xwallpaper --zoom.
    cat > "$work/fluxo.script" <<'SCRIPT'
Window.SetBackgroundTopColor(0.118, 0.224, 0.267);
Window.SetBackgroundBottomColor(0.118, 0.224, 0.267);
size = Window.GetWidth();
if (Window.GetHeight() > size) size = Window.GetHeight();
image = Image("fluxo.png");
logo = Sprite(image.Scale(size, size));
logo.SetX((Window.GetWidth() - size) / 2);
logo.SetY((Window.GetHeight() - size) / 2);
SCRIPT
    if [ -f /boot/boot.cmd ] && grep -q 'plymouth.ignore-serial-consoles' /boot/boot.cmd; then
        native=yes
    fi
    if [ "$mode" = update ]; then
        # Older installations may boot from removable media. Leave those untouched.
        [ "$native" = yes ] && [ -f "$boot" ] && [ ! -L "$boot" ] || return 0
        root=$(findmnt -rn -o MAJ:MIN -T /)
        [ "$root" = "$(findmnt -rn -o MAJ:MIN -T "$boot")" ] || return 0
        disk=$(lsblk -ndo PKNAME "/dev/block/$root")
        [[ "$disk" =~ ^mmcblk[0-9]+$ ]] && [ "$(cat "/sys/block/$disk/device/type")" = MMC ] || return 0
        if grep -qx 'bootlogo=true' "$boot" &&
           cmp -s "$work/fluxo.script" "$theme/fluxo.script" &&
           cmp -s "$work/reference/usr/lib/$unit/fluxo.png" /usr/share/plymouth/themes/fluxo/fluxo.png &&
           [ /usr/share/plymouth/themes/default.plymouth -ef /usr/share/plymouth/themes/fluxo/fluxo.plymouth ]; then
            splash=yes
            configure_boot_options
            return 0
        fi
    fi
    if [ "$native" = yes ]; then
        [ -s "$initrd" ] && [ -s "$uboot" ] && [ -L /boot/uInitrd ] && [ /boot/uInitrd -ef "$uboot" ] &&
            [ -x /etc/initramfs/post-update.d/99-uboot ] || fail 'Startabbild gehört nicht zum laufenden Kernel. Startlogo nicht geändert.'
        backup=$(mktemp -d /boot/fluxo-start.XXXXXXXX)
        cp -p "$boot" "$initrd" "$uboot" "$backup/"
        if [ -f "$theme/fluxo.script" ]; then cp -p "$theme/fluxo.script" "$backup/"; fi
        echo "Sicherung der Startdateien: $backup"
        restore_start() {
            if [ "$?" -ne 0 ]; then
                echo "Startdateien aus $backup wiederherstellen." >&2
                cp -p "$backup/${initrd##*/}" "$initrd"
                cp -p "$backup/${uboot##*/}" "$uboot"
                ln -sfn "${uboot##*/}" /boot/uInitrd
                cp -p "$backup/armbianEnv.txt" "$boot"
                # A failed theme migration must rebuild again on the next attempt.
                if [ -f "$backup/fluxo.script" ]; then cp -p "$backup/fluxo.script" "$theme/"; fi
            fi
        }
        trap restore_start EXIT
        if ! compgen -G '/usr/lib/*/plymouth/script.so' >/dev/null || ! command -v plymouth >/dev/null; then
            DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends --no-remove --no-upgrade plymouth plymouth-themes
        fi
    fi
    if [ -f "$initrd" ] && compgen -G '/usr/lib/*/plymouth/script.so' >/dev/null; then
        install -d -m 755 "$theme"
        install -m 644 "$work/reference/usr/lib/$unit/fluxo.png" "$theme/fluxo.png"
        cat > "$theme/fluxo.plymouth" <<'PLYMOUTH'
[Plymouth Theme]
Name=fluxo PLAYER
Description=fluxo PLAYER startup
ModuleName=script

[script]
ImageDir=/usr/share/plymouth/themes/fluxo
ScriptFile=/usr/share/plymouth/themes/fluxo/fluxo.script
PLYMOUTH
        install -m 644 "$work/fluxo.script" "$theme/fluxo.script"
        if command -v plymouth-set-default-theme >/dev/null; then
            plymouth-set-default-theme -R fluxo
        else
            # Ubuntu selects the theme through alternatives, including in the initramfs hook.
            update-alternatives --install /usr/share/plymouth/themes/default.plymouth default.plymouth "$theme/fluxo.plymouth" 100
            update-alternatives --set default.plymouth "$theme/fluxo.plymouth"
            update-initramfs -u -k "$kernel"
        fi
        if [ "$native" = yes ]; then
            lsinitramfs "$initrd" > "$work/initrd-files"
            for file in fluxo.plymouth fluxo.script fluxo.png; do
                grep -Fxq "usr/share/plymouth/themes/fluxo/$file" "$work/initrd-files" || fail "Startlogo fehlt im Startabbild: $file"
            done
            grep -q '/plymouth/script.so$' "$work/initrd-files" &&
                [ -L /boot/uInitrd ] && [ /boot/uInitrd -ef "$uboot" ] &&
                tail -c +65 "$uboot" | cmp -s - "$initrd" || fail 'Armbian-Startabbild nicht bestätigt.'
        fi
        splash=yes
    elif [ "$native" = yes ]; then
        fail 'Plymouth-Grafikmodul fehlt.'
    else
        echo 'Ohne Plymouth erscheint das fluxo-Logo beim Grafikstart.'
    fi
    configure_boot_options
)

configure_boot_options() {
    local next serial=no
    # Keep recovery on the serial console only on boards with the known HDMI + UART layout.
    if [ "$native" = yes ] && [ "$splash" = yes ] &&
       ! grep -Eq 'systemd[.]show_status=(true|yes|1|on|auto)( |$)' "$boot" &&
       grep -Fq 'setenv consoleargs "console=tty1"' /boot/boot.cmd &&
       grep -F 'test "${console}" = "serial"' /boot/boot.cmd | grep -Fq 'console=${serialcon},' &&
       grep -Eq '^setenv serialcon "ttyS[0-9]+"' /boot/boot.cmd; then
        serial=yes
    fi
    # Keep console recovery and existing board options. Apply the same status
    # policy on upgrades where the image already contains the Fluxo theme.
    [ -e "$boot.before-fluxo" ] || cp -p "$boot" "$boot.before-fluxo"
    next=$(mktemp "$boot.XXXXXXXX")
    awk -v splash="$splash" -v native="$native" -v serial="$serial" '
        function options(args) {
            # Pad the list so a match can only replace an entire kernel option.
            args = args == "" ? " " : " " args " "
            sub(/ systemd[.]show_status=error /, " systemd.show_status=false ", args)
            if (args !~ / quiet /) args = args "quiet "
            if (splash=="yes" && native!="yes" && args !~ / splash /) args = args "splash "
            if (args !~ / systemd[.]show_status=/) args = args "systemd.show_status=false "
            if (args !~ / vt[.]global_cursor_default=/) args = args "vt.global_cursor_default=0 "
            return "extraargs=" substr(args, 2, length(args)-2)
        }
        /^console=/ {
            if (++consoles > 1) exit 1
            if (serial=="yes" && $0=="console=both") $0="console=serial"
        }
        /^bootlogo=/ {
            if (++logos > 1) exit 1
            if (native=="yes" && splash=="yes") $0="bootlogo=true"
        }
        /^overlays=/ {
            if (++overlays > 1) exit 1
            if ($0 !~ /[= ]panthor-gpu( |$)/) $0 = $0 " panthor-gpu"
        }
        /^extraargs=/ {
            if (++args > 1) exit 1
            sub(/^extraargs=/, "")
            $0 = options($0)
        }
        { print }
        END {
            if (!logos && native=="yes" && splash=="yes") print "bootlogo=true"
            if (!overlays) print "overlays=panthor-gpu"
            if (!args) print options("quiet")
        }
    ' "$boot" > "$next" || { unlink "$next"; fail 'Doppelte oder ungültige Startparameter.'; }
    if cmp -s "$boot" "$next"; then unlink "$next"; return 0; fi
    chmod 644 "$next"
    mv "$next" "$boot"
    if [ "$splash" = yes ]; then echo 'fluxo-Startlogo eingerichtet. Ab dem nächsten Start sichtbar.'; fi
}

if [ "$mode" = emmc ] || [ "$mode" = update ]; then setup_logo; fi
cache=/var/cache/fluxo-r1
install -d -m 700 "$cache"
if [ ! -e "$trust" ]; then install -m 644 "$work/pub" "$trust"; fi
# Cache is root-only. Keep the last working package until the replacement passes startup.
cache_release() {
    next=$(mktemp -d "$cache/release.XXXXXXXX")
    install -m 600 "$pkg" "$next/package.deb"
    install -m 600 "$work/sig" "$next/signature"
    install -m 600 "$work/player.sha256" "$next/reference"
    ln -s "$next" "$next.link"
    python3 -c 'import os,sys; os.replace(*sys.argv[1:])' "$next.link" "$cache/current"
    trap 'rm -rf -- "$work"' EXIT
    find "$cache" -mindepth 1 -maxdepth 1 -type d -name 'release.*' ! -path "$next" -exec rm -rf -- {} +
}
usb_running=no
if [ "$mode" = update ] && [ -f /etc/systemd/system/fluxo-usb-input.service ] &&
    systemctl is-active --quiet fluxo-usb-input.service; then
    usb_running=yes
fi
restart_usb_input() {
    [ "$usb_running" = no ] || systemctl restart fluxo-usb-input.service
}
rollback() {
    status=$?
    trap - EXIT
    set +e
    if [ "$migrate" = yes ]; then
        systemctl disable --now "$unit.timer"
        systemctl stop "$unit"
        rm -f "/etc/systemd/system/$unit.service.d/emmc.conf"
        systemctl daemon-reload
        systemctl enable --now "$legacy.timer"
        systemctl restart "$legacy"
    elif [ "$status" -ne 0 ] && [ -f "$cache/current/package.deb" ] &&
        verify_release "$cache/current/package.deb" "$cache/current/signature" &&
        [ "$(dpkg-deb -f "$cache/current/package.deb" Version)" = "$installed" ]; then
        dpkg -i "$cache/current/package.deb" &&
        install -m 644 "$cache/current/reference" "/etc/$unit.sha256" &&
        systemctl daemon-reload && systemctl restart "$unit" && restart_usb_input &&
        echo 'Vorheriges signiertes Paket wieder gestartet.' >&2
    fi
    rm -rf -- "$work"
    exit "$status"
}
if [ "$mode" = update ]; then trap rollback EXIT; fi
dpkg -i "$pkg"
if [ "$migrate" = yes ]; then
    install -d "/etc/systemd/system/$unit.service.d"
    install -m 644 "/etc/systemd/system/$legacy.service.d/emmc.conf" "/etc/systemd/system/$unit.service.d/emmc.conf"
    sed 's/Start the R1 preview/Start the R1 player/' "/etc/systemd/system/$legacy.timer" > "/etc/systemd/system/$unit.timer"
    systemctl daemon-reload
    systemctl disable --now "$legacy.timer"
    systemctl stop "$legacy"
    systemctl enable "$unit.timer"
fi
if [ -n "${4:-}" ] || { [ "$mode" = emmc ] && [ ! -f "$url_file" ]; }; then
    next=$(mktemp "$url_file.XXXXXXXX")
    printf '%s\n' "$url" > "$next"
    chmod 644 "$next"
    mv -f "$next" "$url_file"
fi
install -m 644 "$work/player.sha256" "/etc/$unit.sha256"
install -d "/etc/systemd/system/$unit.service.d"
if [ -f /etc/fluxo-r1-pin ]; then
    printf '%s\n' '[Service]' 'LoadCredential=player-pin:/etc/fluxo-r1-pin' > "/etc/systemd/system/$unit.service.d/20-config.conf"
fi
if [ -f /etc/fluxo-r1-web ]; then
    printf '%s\n' '[Service]' 'LoadCredential=player-web:/etc/fluxo-r1-web' > "/etc/systemd/system/$unit.service.d/21-web.conf"
fi
cat > "/etc/systemd/system/$unit.service.d/10-integrity.conf" <<'CHECK'
[Service]
ExecStartPre=-/usr/bin/sha256sum --strict -c /etc/fluxo-r1.sha256
CHECK
mkdir -p /etc/chromium/policies/managed
systemctl daemon-reload
if [ "$mode" = emmc ]; then
    # Xsession reads this as the unprivileged kiosk user before Openbox.
    install -d /etc/X11/Xsession.d
    cat > /etc/X11/Xsession.d/45fluxo-background <<'WALLPAPER'
if [ "$(id -un)" = signage ] && [ -r /usr/lib/fluxo-r1/fluxo.png ]; then
    xwallpaper --zoom /usr/lib/fluxo-r1/fluxo.png || :
fi
WALLPAPER
    systemctl enable lightdm
    # The preview runs after graphical.target. Pulling it in from that target would create a cycle.
    cat > "/etc/systemd/system/$unit.timer" <<'TIMER'
[Unit]
Description=Start the PLAYER after boot
[Timer]
OnBootSec=15s
AccuracySec=1s
[Install]
WantedBy=timers.target
TIMER
    systemctl daemon-reload
    systemctl enable "$unit.timer"
    systemctl set-default graphical.target
    cache_release
    # Flush installation and boot files before it is safe to unplug the PLAYER.
    sync
    echo 'Grafik und Autostart vorbereitet. Die Prüfung nach dem Neustart steht noch aus.'
    exit 0
fi
if systemctl is-active --quiet "$old"; then
    systemctl stop "$old"
fi
systemctl restart "$unit"
restart_usb_input
sleep 5
systemctl is-active --quiet "$unit" && [ "$(systemctl show -p NRestarts --value "$unit")" = 0 ] ||
    fail 'PLAYER-Software nicht stabil gestartet. Bitte das Journal von fluxo-r1 prüfen.'
if [ "$mode" = update ]; then
    if [ "$usb_running" = yes ]; then
        systemctl is-active --quiet fluxo-usb-input.service && [ -S /run/fluxo-usb/config.sock ] ||
            fail 'USB-Eingabesteuerung nicht gestartet. Journal prüfen.'
    fi
    [ -S "/run/$unit/config.sock" ] || fail 'PLAYER Config nicht gestartet. Journal prüfen.'
    [ -S "/run/$unit/cursor.sock" ] || fail 'Mauszeigersteuerung nicht gestartet. Journal prüfen.'
fi
if [ "$mode" = update ]; then
    for target in "/usr/lib/$unit" "/usr/lib/systemd/system/$unit.service"; do
        [ ! -L "$target" ] && diff --no-dereference -qr "$work/reference$target" "$target" ||
            fail 'Dateiprüfung nach Update fehlgeschlagen.'
    done
    python3 - "/run/$unit/cursor.sock" "/run/$unit/config.sock" <<'HEALTH'
import socket, sys, re
for path in sys.argv[1:]:
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(4)
        client.connect(path)
        if path.endswith("cursor.sock"):
            client.sendall(b"?")
            if client.recv(1) not in (b"0", b"1"):
                raise SystemExit("Cursor service unavailable")
        elif not re.fullmatch(rb"http://127[.]0[.]0[.]1:18765/#[a-zA-Z0-9_-]{43}\n", client.makefile("rb").readline(160)):
            raise SystemExit("PLAYER Config unavailable")
HEALTH
    cache_release
    # Flush installation and boot files before it is safe to unplug the PLAYER.
    sync
fi
echo '4/4  PLAYER-Software läuft. Bitte Startseite am Bildschirm prüfen und mit dem Finger wischen.'
