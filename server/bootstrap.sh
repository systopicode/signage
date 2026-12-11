#!/bin/sh
# Installiert nur das lokale Kommando. Debian-Dienste folgen im Assistenten.
set -eu

if [ "$(id -u)" -ne 0 ]; then
    printf '%s\n' 'Run on the NanoPi: sudo sh bootstrap.sh' >&2
    exit 1
fi

if [ "$(uname -s)" != Linux ] || [ "$(uname -m)" != aarch64 ] ||
    ! grep -q '^ID=debian$' /etc/os-release ||
    ! grep -Eq '^VERSION_ID=("13"|13)$' /etc/os-release ||
    ! grep -aq 'nanopi-r3s' /proc/device-tree/compatible; then
    printf '%s\n' 'This package requires a NanoPi R3S-LTS running Debian 13 ARM64.' >&2
    exit 1
fi

source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
install_dir=/usr/local/lib/fluxo-server
if [ ! -x /usr/bin/python3 ]; then
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3
fi
install -d -m 755 "$install_dir/fluxo" "$install_dir/systemd" "$install_dir/agent" /usr/local/bin
for source in "$source_dir"/fluxo/*.py; do
    install -m 644 "$source" "$install_dir/fluxo/"
done
for source in "$source_dir"/systemd/fluxo-*.service "$source_dir"/systemd/fluxo-*.timer; do
    install -m 644 "$source" "$install_dir/systemd/"
done
install -m 644 "$source_dir/agent/signage-agent.py" "$install_dir/agent/signage-agent.py"
install -m 644 "$source_dir/status.html" "$install_dir/status.html"
if ! getent hosts "$(hostname)" >/dev/null; then
    (
        cd "$install_dir"
        /usr/bin/python3 -Es -c 'from socket import gethostname; from fluxo.host import ensure_local_hostname; ensure_local_hostname(gethostname())'
    )
fi
stage=$(mktemp /usr/local/bin/.fluxo-server.XXXXXX)
trap 'rm -f -- "$stage"' EXIT HUP INT TERM
cat > "$stage" <<'EOF'
#!/bin/sh
cd /usr/local/lib/fluxo-server
exec /usr/bin/python3 -Es -m fluxo.cli "$@"
EOF
chmod 755 "$stage"
mv -f -- "$stage" /usr/local/bin/fluxo-server
printf '%s\n' 'Setup is ready: sudo fluxo-server install'
