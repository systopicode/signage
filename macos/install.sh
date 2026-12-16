#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")"
dir="$HOME/Library/Application Support/Fluxo/TouchID"
/bin/mkdir -p "$dir"
tmp=$(/usr/bin/mktemp -d "$dir/build.XXXXXXXX")
trap '/bin/rm -f "$tmp/touch"; /bin/rmdir "$tmp"' EXIT
/usr/bin/xcrun swiftc -O Touch.swift -o "$tmp/touch"
"$tmp/touch" available || { echo "Touch ID ist nicht verfügbar. Bitte Touch ID in den Systemeinstellungen prüfen."; exit 1; }
/bin/mv "$tmp/touch" "$dir/touch"
echo 'Fluxo · Touch ID bereit'
