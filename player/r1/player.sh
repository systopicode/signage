#!/bin/sh
# Short-lived R1 reference session on the existing X display. No boot changes.
set -eu
[ "$(id -u)" -ne 0 ] || exit 1
: "${RUNTIME_DIRECTORY:?Use a private systemd RuntimeDirectory}"
umask 077
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
test -r "$here/kiosk/manifest.json"
test -r "$here/kiosk/motion.css"
test -r "$here/kiosk/preload.js"
url_file=/etc/fluxo-r1-start-url
[ -f "$url_file" ] || url_file="$here/start-url"
start_url=$(cat "$url_file")
case "$start_url" in "") start_url="file://$here/welcome.html" ;; https://?*) ;; *) echo "Invalid HTTPS start URL" >&2; exit 1 ;; esac
test -r "$here/hide-cursor.py"
cmp -s "$here/policies/managed/fluxo.json" "${FLUXO_POLICY_FILE:-/etc/chromium/policies/managed/fluxo.json}" || {
  echo "Missing kiosk translation policy. Check the systemd bind mount." >&2
  exit 1
}
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"
if [ -r "$here/device_metrics.py" ]; then
  (cd "$here" && python3 -B -E -s -c 'import device_metrics as m; print("PLAYER CPU (°C)", m.temperature_c(), "disk (bytes)", m.storage("/"))') || :
fi
profile=$(mktemp -d "$RUNTIME_DIRECTORY/chromium.XXXXXXXX")
mkdir "$profile/Default"
cat > "$profile/Default/Preferences" <<'JSON'
{
  "translate": {"enabled": false},
  "translate_blocked_languages": ["de", "en"],
  "intl": {"accept_languages": "de-DE,de,en", "selected_languages": "de-DE,de,en"},
  "credentials_enable_service": false,
  "profile": {
    "password_manager_enabled": false,
    "default_content_setting_values": {
      "notifications": 2, "geolocation": 2, "media_stream_mic": 2, "media_stream_camera": 2
    }
  },
  "autofill": {"profile_enabled": false, "credit_card_enabled": false}
}
JSON
size=$(xrandr --current | awk '/^Screen / {print $8 "," $10; exit}' | sed 's/,$//')
test -n "$size"
# Refresh the desktop at the current orientation on every player start.
if command -v xwallpaper >/dev/null; then
  xwallpaper --zoom "$here/fluxo.png" || echo "fluxo background unavailable" >&2
fi
xset s off
xset -dpms
# Keep the compositor in the service cgroup so a restart never leaves a
# second compositor behind. A failed compositor must not blank the kiosk.
if [ "${FLUXO_VSYNC:-1}" = 1 ] && [ "${FLUXO_PORTRAIT:-}" != weston ]; then
  if picom --config "$here/picom.conf" -b; then
    echo "fluxo display: XRender VSync enabled"
  else
    echo "fluxo display: could not start picom, continuing with existing X11 presentation" >&2
  fi
fi
python3 -B "$here/hide-cursor.py" &
extensions="$here/kiosk"
set --
if [ "${FLUXO_FRAME_PROBE:-0}" = 1 ]; then
  extensions="$extensions,$here/probe"
  mkfifo "$profile/frame-log"
  python3 -B "$here/probe/monitor.py" < "$profile/frame-log" &
  exec 2>"$profile/frame-log"
  set -- --enable-logging=stderr --log-level=0
fi
if [ -r "${CREDENTIALS_DIRECTORY:-/nonexistent}/player-pin" ]; then
  set -- python3 -B -E -s "$here/controller.py" chromium "$@"
  start_url=about:blank
else
  set -- chromium "$@"
fi
exec "$@" --hide-scrollbars --blink-settings=hideScrollbars=true --disable-pinch --disable-pull-to-refresh-effect \
  --load-extension="$extensions" --disable-extensions-except="$extensions" \
  --user-data-dir="$profile" --no-first-run --no-default-browser-check \
  --kiosk --start-fullscreen "$start_url" --window-position=0,0 --window-size="$size" \
  --use-gl=angle --use-angle=gles --disable-features=Translate,OverscrollHistoryNavigation \
  --hide-crash-restore-bubble --noerrdialogs --disable-infobars \
  --disable-search-engine-choice-screen --disable-notifications --disable-sync \
  --disable-prompt-on-repost --disk-cache-size=67108864
