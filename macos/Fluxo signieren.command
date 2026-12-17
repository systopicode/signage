#!/bin/bash
set -eu
cd "$(dirname "$0")"
keys="${FLUXO_KEYS:-$HOME/Library/CloudStorage/Nextcloud-nc.systopic.cloud-LarsSabietzki/PROJECTS/fluxo/signage/Signierung}"
if [ ! -x "$HOME/Library/Application Support/Fluxo/TouchID/touch" ]; then
    /bin/bash install.sh
fi
package=${1:-}
if [ -z "$package" ]; then
    package=$(/usr/bin/osascript -e 'POSIX path of (choose file with prompt "fluxo-Paket zum Signieren auswählen")')
fi
case "$package" in
    *.deb) exec /bin/bash ../player/r1/sign-r1.sh "$keys" "$package" ;;
    *.tar.gz) exec /usr/bin/python3 -B fluxo_touch.py server "$keys" "$package" ;;
    *.apk)
        export ANDROID_HOME="${ANDROID_HOME:-/opt/homebrew/share/android-commandlinetools}"
        export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@21}"
        out="${package%.apk}-signed.apk"
        if [ -e "$out" ]; then echo "Zieldatei existiert bereits."; exit 1; fi
        exec /usr/bin/python3 -B fluxo_touch.py player "$keys" "$package" "$out" ;;
    *) echo "Bitte eine .deb, .tar.gz oder unsignierte .apk auswählen."; exit 1 ;;
esac
