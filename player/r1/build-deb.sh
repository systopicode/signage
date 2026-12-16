#!/bin/sh
# Cross-build the R1 test package with dpkg-deb. No device or root required.
set -eu
umask 022
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
out=${1:?Usage: sh build-deb.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
base=usr/lib/fluxo-r1
mkdir -p "$root/DEBIAN" "$root/usr/lib/systemd/system" "$root/$base"
chmod 755 "$root"
cp "$src/debian/control" "$root/DEBIAN/"
cp "$src/debian/fluxo-r1.service" "$root/usr/lib/systemd/system/"
for file in welcome.html offline.html config.html config.css roboto.woff2 Roboto-LICENSE.txt config.js controller.py site_link.py pair-cms.sh browser.py portrait.py service.js display.py certificate.py fluxo.png start-url picom.conf player.sh hide-cursor.py kiosk/manifest.json kiosk/motion.css kiosk/preload.js \
    policies/managed/fluxo.json probe/manifest.json probe/monitor.py probe/raf.js; do
    mkdir -p "$root/$base/$(dirname "$file")"
    cp "$src/$file" "$root/$base/$file"
done
cp "$src/../../server/fluxo/device_metrics.py" "$root/$base/"
assets="$src/../app/src/main/assets"
cp "$assets/player-ui.css" "$assets/fluxo-logo.svg" "$assets/demo.mp4" "$root/$base/"
sed -e 's|data:video/mp4;base64,__FLUXO_DEMO_MP4__|demo.mp4|' \
    -e 's|    resize();$|    resize(); window.setOutputResolution(screen.width, screen.height);|' \
    "$assets/demo.html" > "$root/$base/demo.html"
awk '/^Version:/{print $2}' "$src/debian/control" > "$root/$base/version"
find "$root" -type f -exec chmod 644 {} +
export COPYFILE_DISABLE=1
dpkg-deb --root-owner-group -Zgzip --build "$root" "$out/"
