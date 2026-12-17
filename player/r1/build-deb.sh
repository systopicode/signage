#!/bin/sh
# Cross-build the PLAYER package with dpkg-deb. No device or root required.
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
for file in welcome.html pairing.html offline.html config.html config.css config.js keyboard.js controller.py site_link.py pair-cms.sh browser.py portrait.py service.js display.py certificate.py fluxo.png start-url picom.conf player.sh hide-cursor.py kiosk/manifest.json kiosk/motion.css kiosk/preload.js \
    policies/managed/fluxo.json probe/manifest.json probe/monitor.py probe/raf.js; do
    mkdir -p "$root/$base/$(dirname "$file")"
    cp "$src/$file" "$root/$base/$file"
done
cp "$src/../../server/fluxo/approval.py" "$root/$base/"
cp "$src/../../server/fluxo/usb_policy.py" "$src/../../server/fluxo/usb_controls.py" "$root/$base/"
cp "$src/../../server/fluxo/device_metrics.py" "$root/$base/"
assets="$src/../app/src/main/assets"
cp "$assets/inter.woff2" "$assets/Inter-OFL.txt" "$assets/player-ui.css" "$assets/fluxo-logo.svg" "$assets/demo.mp4" "$root/$base/"
# Local file pages cannot reliably fetch adjacent web fonts in Chromium.
python3 - "$root/$base" "$src/../../public/player/index.html" "$assets/screen.js" <<'PYFONT'
import base64, json, sys
from pathlib import Path
root = Path(sys.argv[1])
font = 'data:font/woff2;base64,' + base64.b64encode((root/'inter.woff2').read_bytes()).decode()
notice = Path(sys.argv[2]).read_text().split('<style>',1)[1].split('</style>',1)[0]
css = (root/'player-ui.css').read_text().split(':root',1)[0].replace('./inter.woff2', font) + notice
(root/'local-ui.css').write_text(css)
# Carry the same offline artwork into older published Fluxo loaders.
service = root/'service.js'
theme = Path(sys.argv[3]).read_text().replace('__SCREEN_CSS__', json.dumps(css.replace('Fluxo Inter', 'Fluxo Screen')))
touch = (Path(sys.argv[3]).parent / 'kiosk-touch.js').read_text()
# Keep the local PIN and configuration forms editable.
service.write_text("if (location.protocol !== 'http:' || location.hostname !== '127.0.0.1') {\n"
                   + touch + "\n}\n" + theme + service.read_text())
for name in ('offline.html', 'welcome.html'):
    path = root/name
    path.write_text(path.read_text().replace('player-ui.css', 'local-ui.css'))
pair = root/'pairing.html'
pair.write_text(pair.read_text().replace('/* fluxoscreen */', notice).replace('font-family:Inter;', 'font-family:"Fluxo Inter";').replace('font-src file:', 'font-src data:').replace('file:///usr/lib/fluxo-r1/inter.woff2', font))
PYFONT
sed -e 's|data:video/mp4;base64,__FLUXO_DEMO_MP4__|demo.mp4|' \
    -e 's|    resize();$|    resize(); window.setOutputResolution(screen.width, screen.height);|' \
    "$assets/demo.html" > "$root/$base/demo.html"
awk '/^Version:/{print $2}' "$src/debian/control" > "$root/$base/version"
find "$root" -type f -exec chmod 644 {} +
export COPYFILE_DISABLE=1
dpkg-deb --root-owner-group -Zgzip --build "$root" "$out/"
