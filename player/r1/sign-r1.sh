#!/bin/bash
set -euo pipefail
umask 077
export PATH="/opt/homebrew/opt/openssl@3/bin:/usr/local/opt/openssl@3/bin:/usr/bin:/bin"
keys=${1:?Schlüsselordner fehlt}
deb=${2:?DEB fehlt}
priv="$keys/fluxo-r1-release.key.pem"
pub="$keys/fluxo-r1-release.pub"
pin="$(dirname "$0")/fluxo-r1-release.pub"
test -f "$deb" && test -d "$keys" || exit 1
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
if [ "${3:-}" = --init ]; then
    for target in "$priv" "$pub" "$pin"; do
        if [ -e "$target" ]; then echo "Schlüssel existiert bereits. Abbruch."; exit 1; fi
    done
    echo "Neues PLAYER-Signierpasswort in Passbolt sichern. Zweimal eingeben, dann zum Signieren erneut eingeben."
    openssl genpkey -algorithm ED25519 -aes-256-cbc -out "$tmp/key" -outpubkey "$tmp/pub"
    grep -qx -- '-----BEGIN ENCRYPTED PRIVATE KEY-----' "$tmp/key"
    cp -n "$tmp/key" "$priv"
    cp -n "$tmp/pub" "$pub"
    cp -n "$tmp/pub" "$pin"
fi
cmp "$pin" "$pub"
if [ "$(uname -s)" = Darwin ] && [ -z "${FLUXO_MANUAL:-}" ] && [ -t 0 ] &&
   [ -x "$HOME/Library/Application Support/Fluxo/TouchID/touch" ]; then
    for helper in "$(dirname "$0")/fluxo_touch.py" "$(dirname "$0")/../../macos/fluxo_touch.py"; do
        if [ -f "$helper" ]; then
            exec /usr/bin/python3 -B "$helper" r1 "$keys" "$deb" "$deb.sig" "$pin"
        fi
    done
fi
openssl pkeyutl -sign -rawin -inkey "$priv" -in "$deb" -out "$tmp/sig"
openssl pkeyutl -verify -rawin -pubin -inkey "$pin" -in "$deb" -sigfile "$tmp/sig"
cp "$tmp/sig" "$deb.sig"
echo 'PLAYER-Paket signiert und geprüft.'
