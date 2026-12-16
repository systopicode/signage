#!/bin/bash
set -eu
cd "$(dirname "$0")"
# The local test kit passes its own folder containing the verified image and DEB.
r1=${1:-"$PWD/player/r1"}
printf '\nFluxo einrichten · Gerät auswählen\n\n  1   R1 · Ubuntu 26.04 · signierter Player\n  2   Android · signierte Player-App auf bestehendem Android\n  3   NanoPi · Debian 13 · Server\n  0   Beenden\n\n'
read -r -p "Auswahl [0]  " choice
case "$choice" in
    1) exec /bin/bash "$r1/R1 einrichten.command" ;;
    2) read -r -p "R1 V3 mit passender Standort-APK für CERT-Import? [j/N]  " cert
       case "$cert" in
           j|J|ja|Ja) exec /bin/sh player/setup-player.sh --r1-cert-button ;;
           *) exec /bin/sh player/setup-player.sh ;;
       esac ;;
    3) printf '\nNanoPi · nur diesen Server anschließen\n\n  2   Debian über USB neu installieren · ersetzt das bisherige System\n  3   Frisches Debian per WAN am Mac einrichten · Werkzugang pi erforderlich\n  0   Beenden\n\n'
       read -r -p "Auswahl [0]  " mode
       case "$mode" in
           2) exec /bin/sh server/setup.sh ;;
           3) exec /bin/sh server/setup.sh install ;;
           0|"") exit 0 ;;
           *) echo 'Unbekannte Auswahl. Kein Gerät geändert.' >&2; exit 1 ;;
       esac ;;
    0|"") exit 0 ;;
    *) echo 'Unbekannte Auswahl. Kein Gerät geändert.' >&2; exit 1 ;;
esac
