#!/bin/bash
set -eu
cd "$(dirname "$0")"
# The local test kit passes its own folder containing the verified image and DEB.
r1=${1:-"$PWD/player/r1"}
printf '\nfluxo einrichten · Gerät auswählen\n\n  1   PLAYER · Ubuntu 26.04\n  2   PLAYER · signierte Android-App auf bestehendem Android\n  3   SERVER · Debian 13\n  4   PLAYER · Android ohne SERVER, externe HTTPS-Seite\n  5   Werkstatt · PLAYER für einen SERVER freigeben\n  6   SERVER · HTTPS-Zertifikat am SERVER auf USB exportieren\n  7   PLAYER · Ubuntu/Debian über SERVER warten und aktualisieren\n  0   Beenden\n\n'
read -r -p "Auswahl [0]  " choice
case "$choice" in
    7) exec /bin/bash "$r1/R1 einrichten.command" --maintenance ;;
    1) exec /bin/bash "$r1/R1 einrichten.command" ;;
    2) read -r -p "PLAYER mit passender Standort-APK für CERT-Import? [j/N]  " cert
       case "$cert" in
           j|J|ja|Ja) exec /bin/sh player/setup-player.sh --r1-cert-button ;;
           *) exec /bin/sh player/setup-player.sh ;;
       esac ;;
    6) printf '\nEinen USB-Stick mit einer FAT32-Partition am laufenden SERVER anstecken.\nCERT (USER/CRT) kurz drücken. Drei kurze LED-Impulse bestätigen den Export.\nBei zwei langen Impulsen den Stick und die USB-Freigabe prüfen.\nNur ab SERVER 0.1.67. Ältere Versionen können den Stick formatieren.\n'
       read -r -p "Enter zum Beenden  " done_cert ;;
    5) exec /usr/bin/python3 -B server/assign-screen.py ;;
    4) exec /bin/sh player/setup-player.sh --standalone ;;
    3) printf '\nSERVER · nur diesen SERVER anschließen\n\n  2   Debian über USB neu installieren · ersetzt das bisherige System\n  3   Frisches Debian per WAN am Mac einrichten · Werkzugang pi erforderlich\n  0   Beenden\n\n'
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
