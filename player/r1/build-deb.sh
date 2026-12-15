#!/bin/sh
# Cross-build the R1 test package with dpkg-deb. No device or root required.
set -eu
umask 022
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
out=${1:?Usage: sh build-deb.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
base=usr/lib/fluxo-r1-preview
mkdir -p "$root/DEBIAN" "$root/usr/lib/systemd/system" "$root/$base"
chmod 755 "$root"
cp "$src/debian/control" "$root/DEBIAN/"
cp "$src/debian/fluxo-r1-preview.service" "$root/usr/lib/systemd/system/"
for file in preview.sh hide-cursor.py kiosk/manifest.json kiosk/motion.css kiosk/preload.js \
    policies/managed/fluxo.json probe/manifest.json probe/monitor.py probe/raf.js; do
    mkdir -p "$root/$base/$(dirname "$file")"
    cp "$src/$file" "$root/$base/$file"
done
cp "$src/../../server/fluxo/device_metrics.py" "$root/$base/"
find "$root" -type f -exec chmod 644 {} +
export COPYFILE_DISABLE=1
dpkg-deb --root-owner-group -Zgzip --build "$root" "$out/"
