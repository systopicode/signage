#!/usr/bin/env bash
# Fluxo Signage server (systopic/signage, plan §5): the agent, the web server
# for the players (Caddy) and Centrifugo for reload and commands.
# Debian 12 (NanoPi R6S and others, arm64 or amd64), as root. A second run
# updates: new agent, new Centrifugo if --centrifugo differs, configs keep
# their secrets.
#
#   bash install.sh --hub <hub url> --key <server key> [--insecure | --verify-tls]
#                   [--bind IPv4] [--centrifugo 6.10.5] [--prefix DIR]
#
#   --hub        from the CMS: Signage → Devices → the server → Setup
#   --insecure   the hub has a certificate of its own (DEV)
#   --verify-tls restore certificate verification on a previously configured DEV host
#   --bind       listen on loopback by default; use a private address for an isolated test LAN
#   --prefix     test: everything below DIR, no apt, no users, no systemd
#
# Not here yet: the network (WAN port to the customer, LAN port with DHCP
# for the players) and WireGuard to a hub of type `server` — plan §5/§7.

set -euo pipefail

HUB=""
KEY=""
INSECURE=""
BIND=""
CF_VERSION=6.10.5
PREFIX=""

die() { echo "error: $*" >&2; exit 1; }
say() { echo "== $*"; }

while [ $# -gt 0 ]; do
	case "$1" in
		--hub) HUB="${2:-}"; shift 2 ;;
		--hub=*) HUB="${1#*=}"; shift ;;
		--key) KEY="${2:-}"; shift 2 ;;
		--key=*) KEY="${1#*=}"; shift ;;
		--insecure) INSECURE=true; shift ;;
		--verify-tls) INSECURE=false; shift ;;
		--bind) BIND="${2:-}"; shift 2 ;;
		--bind=*) BIND="${1#*=}"; shift ;;
		--centrifugo) CF_VERSION="${2:-}"; shift 2 ;;
		--centrifugo=*) CF_VERSION="${1#*=}"; shift ;;
		--prefix) PREFIX="${2:-}"; shift 2 ;;
		--prefix=*) PREFIX="${1#*=}"; shift ;;
		-h|--help) sed -n '2,17p' "$0"; exit 0 ;;
		*) die "unknown option $1" ;;
	esac
done

HERE="$(cd "$(dirname "$0")" && pwd)"
ETC="$PREFIX/etc/signage"
DATA="$PREFIX/var/lib/signage"
LIB="$PREFIX/usr/local/lib/signage"
BIN="$PREFIX/usr/local/bin"
UNITS="$PREFIX/etc/systemd/system"
CADDYFILE="$PREFIX/etc/caddy/Caddyfile"
SYSTEM=true
[ -n "$PREFIX" ] && SYSTEM=false

if $SYSTEM; then
	[ "$(id -u)" -eq 0 ] || die "run as root"
	[ ! -f /etc/fluxo-server/site.json ] || die "use a separate DEV host for the CMS delivery agent"
fi
if [ ! -f "$ETC/agent.json" ]; then
	[ -n "$HUB" ] || die "--hub is needed on the first run"
	[ -n "$KEY" ] || die "--key is needed on the first run"
fi

if $SYSTEM; then
	say "packages"
	apt-get update -qq
	DEBIAN_FRONTEND=noninteractive apt-get install -y -qq caddy python3 curl ca-certificates wireguard-tools sudo >/dev/null
	say "user signage"
	id signage >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin signage
fi

if [ -z "$BIND" ] && [ -f "$CADDYFILE" ]; then
	BIND="$(awk '$1 == "bind" { print $2; exit }' "$CADDYFILE")"
fi
BIND="${BIND:-127.0.0.1}"
SIGNAGE_BIND="$BIND" python3 - <<'PYTHON'
import ipaddress
import os

try:
    address = ipaddress.IPv4Address(os.environ['SIGNAGE_BIND'])
except ValueError:
    raise SystemExit('error: --bind must be a private IPv4 address or 127.0.0.1') from None
private = [ipaddress.ip_network(net) for net in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')]
if str(address) != '127.0.0.1' and not any(address in net for net in private):
    raise SystemExit('error: --bind must be a private IPv4 address or 127.0.0.1')
PYTHON

say "Centrifugo $CF_VERSION"
mkdir -p "$BIN"
if [ -x "$BIN/centrifugo" ] && "$BIN/centrifugo" version 2>/dev/null | grep -q "v$CF_VERSION "; then
	echo "kept: $BIN/centrifugo"
else
	case "$(uname -m)" in
		x86_64) ARCH=linux_amd64 ;;
		aarch64|arm64) ARCH=linux_arm64 ;;
		*) die "unsupported architecture $(uname -m)" ;;
	esac
	TMP="$(mktemp -d)"
	trap 'rm -rf "$TMP"' EXIT
	FILE="centrifugo_${CF_VERSION}_${ARCH}.tar.gz"
	URL="https://github.com/centrifugal/centrifugo/releases/download/v$CF_VERSION"
	curl -fsSL -o "$TMP/$FILE" "$URL/$FILE"
	if [ "$CF_VERSION" = 6.10.5 ]; then
		case "$ARCH" in
			linux_amd64) CHECKSUM=5b6faa33973807f6f1703295c59d80f5bce728fb4586dcad686103eb10e778b2 ;;
			linux_arm64) CHECKSUM=9a0efd2e1dc152c696faf0d57635a42730891bf71e6934b817b3e0d09a5b6817 ;;
		esac
		(cd "$TMP" && printf '%s  %s\n' "$CHECKSUM" "$FILE" | sha256sum -c - >/dev/null) || die "checksum mismatch for $FILE"
	else
		curl -fsSL -o "$TMP/checksums.txt" "$URL/centrifugo_${CF_VERSION}_checksums.txt"
		(cd "$TMP" && grep " $FILE\$" checksums.txt | sha256sum -c - >/dev/null) || die "checksum mismatch for $FILE"
	fi
	tar -xzf "$TMP/$FILE" -C "$TMP" centrifugo
	install -m 755 "$TMP/centrifugo" "$BIN/centrifugo"
	echo "installed: $BIN/centrifugo"
fi

say "agent"
# site/: what Caddy serves; the agent fills it
mkdir -p "$LIB" "$ETC" "$DATA/site"
install -m 755 "$HERE/agent/signage-agent.py" "$LIB/signage-agent.py"

say "configuration"
# JSON written by python: values pass through the environment, not the shell
SIGNAGE_ETC="$ETC" SIGNAGE_DATA="$PREFIX/var/lib/signage" SIGNAGE_HUB="$HUB" SIGNAGE_KEY="$KEY" SIGNAGE_INSECURE="$INSECURE" SIGNAGE_BIND="$BIND" python3 - <<'PY'
import json, os, secrets
etc = os.environ['SIGNAGE_ETC']
agent_file = os.path.join(etc, 'agent.json')
centrifugo_file = os.path.join(etc, 'centrifugo.json')

# the players sit in the closed LAN of the server and carry no token. They
# subscribe (reload, commands), publish their status (signage:status.<key>,
# history of the last ones for the agent) and say hello (signage:hello);
# presence tells the agent who is connected, join and leave tell it at once
# when a player comes or is gone (pushed to the agent, which listens there).
SIGNAGE_NAMESPACE = {
    'name': 'signage',
    'allow_subscribe_for_anonymous': True, 'allow_subscribe_for_client': True,
    'allow_publish_for_anonymous': True, 'allow_publish_for_client': True,
    'presence': True, 'history_size': 20, 'history_ttl': '600s',
    'join_leave': True, 'force_push_join_leave': True,
}
centrifugo = json.load(open(centrifugo_file)) if os.path.isfile(centrifugo_file) else None
if centrifugo is None:
    centrifugo = {
        'http_server': {'address': '127.0.0.1', 'port': 8000, 'internal_address': '127.0.0.1', 'internal_port': '8001'},
        'log': {'level': 'info'},
        'health': {'enabled': True},
        'client': {'allow_anonymous_connect_without_token': True},
        'http_api': {'key': secrets.token_hex(24)},
        'channel': {'namespaces': [SIGNAGE_NAMESPACE]},
    }
    print('written:', centrifugo_file, '(new API key)')
else:
    # an older install: the namespace gets what the agent and player need now
    namespaces = centrifugo.setdefault('channel', {}).setdefault('namespaces', [])
    existing = next((n for n in namespaces if n.get('name') == 'signage'), None)
    if existing is None:
        namespaces.append(dict(SIGNAGE_NAMESPACE))
    else:
        existing.update(SIGNAGE_NAMESPACE)
    print('kept:', centrifugo_file, '(namespace signage brought up to date)')
# the agent listens for the poke of the hub (signage:agent) over SSE, with
# a token it signs with this secret
centrifugo.setdefault('uni_sse', {})['enabled'] = True
bind = os.environ['SIGNAGE_BIND']
centrifugo.setdefault('client', {})['allowed_origins'] = (
    ['http://127.0.0.1', 'http://localhost'] if bind == '127.0.0.1' else [f'http://{bind}']
)
centrifugo.setdefault('client', {}).setdefault('token', {}).setdefault('hmac_secret_key', secrets.token_hex(32))
with open(centrifugo_file, 'w') as out:
    json.dump(centrifugo, out, indent=2)

agent = json.load(open(agent_file)) if os.path.isfile(agent_file) else {}
if os.environ['SIGNAGE_HUB']:
    agent['hub'] = os.environ['SIGNAGE_HUB']
if os.environ['SIGNAGE_KEY']:
    agent['key'] = os.environ['SIGNAGE_KEY']
agent['data'] = os.environ['SIGNAGE_DATA']
tls_option = os.environ['SIGNAGE_INSECURE']
agent['insecure'] = tls_option == 'true' if tls_option else bool(agent.get('insecure'))
internal = centrifugo['http_server']
agent['centrifugo'] = {
    'api': 'http://{}:{}/api'.format(internal.get('internal_address', '127.0.0.1'), internal.get('internal_port', '8001')),
    'key': centrifugo['http_api']['key'],
    'client': 'http://{}:{}'.format(internal.get('address', '127.0.0.1'), internal.get('port', 8000)),
    'secret': centrifugo['client']['token']['hmac_secret_key'],
}
with open(agent_file, 'w') as out:
    json.dump(agent, out, indent=2)
print('written:', agent_file, '→ hub', agent['hub'])
PY
chmod 640 "$ETC/agent.json" "$ETC/centrifugo.json"

say "web server, services"
mkdir -p "$(dirname "$CADDYFILE")" "$UNITS"
sed "s/bind 127\.0\.0\.1/bind $BIND/" "$HERE/caddy/Caddyfile" > "$CADDYFILE"
chmod 644 "$CADDYFILE"
install -m 644 "$HERE/systemd/signage-agent.service" "$UNITS/signage-agent.service"
install -m 644 "$HERE/systemd/signage-centrifugo.service" "$UNITS/signage-centrifugo.service"

if $SYSTEM; then
	# the agent may reboot the device and restart the services, nothing else
	SUDOERS=/etc/sudoers.d/signage-agent
	printf '%s\n' \
		'# Fluxo Signage agent: commands "reboot" and "restart" from the CMS (install.sh)' \
		'signage ALL=(root) NOPASSWD: /usr/bin/systemctl reboot, /usr/bin/systemctl restart caddy signage-centrifugo' \
		> "$SUDOERS.new"
	chmod 440 "$SUDOERS.new"
	visudo -cf "$SUDOERS.new" >/dev/null || die "sudoers rule invalid"
	mv "$SUDOERS.new" "$SUDOERS"

	chown -R signage:signage "$DATA"
	chown root:signage "$ETC/agent.json" "$ETC/centrifugo.json"
	chmod 755 "$DATA"
	mkdir -p /var/log/caddy
	systemctl daemon-reload
	systemctl enable --now signage-centrifugo signage-agent >/dev/null
	systemctl restart signage-centrifugo signage-agent
	systemctl enable caddy >/dev/null
	systemctl restart caddy

	say "check"
	sleep 2
	echo "centrifugo: $(curl -s http://127.0.0.1:8001/health || echo 'no answer')"
	echo "web:        $(curl -s -o /dev/null -w '%{http_code}' http://$BIND/player/) (200 once a version is active, 404 before)"
	echo "socket:     $(curl -s -o /dev/null -w '%{http_code}' http://$BIND/connection/websocket) (400 is right: no upgrade)"
	echo "agent:      journalctl -u signage-agent -n 20"
fi

say "done"
echo "players: http://$BIND/player/?key=<player key>"
