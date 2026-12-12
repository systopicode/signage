#!/bin/bash
set -euo pipefail

if [[ $# != 0 && ${1:-} != --reload-allowlist ]] || [[ $# -gt 1 ]]; then
    echo "Usage: $0 [--reload-allowlist]" >&2
    exit 2
fi

container=fluxo-wireguard-wireguard-1
state=$(/usr/bin/docker inspect -f '{{.Id}} {{.State.Pid}}' "$container")
read -r id pid <<< "$state"
test "$pid" -gt 1
ns=(/usr/bin/nsenter -t "$pid" -n)
for key in net.ipv4.ip_forward net.ipv6.conf.all.forwarding; do
    test "$("${ns[@]}" /usr/sbin/sysctl -n "$key")" = 0
done

peer_file=/etc/fluxo-wartung/peers
test -r "$peer_file"
peers=()
while IFS= read -r peer || [[ -n "$peer" ]]; do
    [[ "$peer" =~ ^[[:space:]]*(#|$) ]] && continue
    [[ "$peer" =~ ^10\.213\.67\.([1-9][0-9]{0,2})$ ]] || exit 1
    octet="${BASH_REMATCH[1]}"
    ((octet >= 3 && octet <= 254)) || exit 1
    peers+=("$peer")
done < "$peer_file"
elements=$(IFS=,; echo "${peers[*]-}")
element_statement=
if [[ -n "$elements" ]]; then
    element_statement="elements = { $elements }"
fi
if [[ ${1:-} == --reload-allowlist ]]; then
    {
        echo 'flush set inet fluxo_wartung technicians'
        if [[ -n "$elements" ]]; then
            echo "add element inet fluxo_wartung technicians { $elements }"
        fi
    } | "${ns[@]}" /usr/sbin/nft -f -
    exit
fi
"${ns[@]}" /usr/sbin/nft -f - <<RULES
add table inet fluxo_wartung
delete table inet fluxo_wartung
table inet fluxo_wartung {
    set technicians {
        type ipv4_addr
        $element_statement
    }
    chain input {
        type filter hook input priority -10; policy accept;
        iifname "wg0" ip saddr @technicians ip daddr 10.213.67.1 tcp dport { 443, 8443, 21001 } counter accept
        iifname "wg0" ip saddr @technicians counter drop
        ip daddr 10.213.67.1 tcp dport { 443, 8443, 21001 } counter drop
    }
}
RULES

listen() {
    exec "${ns[@]}" /usr/bin/setpriv --reuid=65534 --regid=65534 --clear-groups --no-new-privs \
        /usr/bin/socat "TCP4-LISTEN:$1,bind=10.213.67.1,reuseaddr,fork" \
        "TCP4:10.213.67.2:$2,bind=10.213.67.1,connect-timeout=5"
}
listen 21001 22 &
ssh_pid=$!
listen 443 443 &
https_pid=$!
listen 8443 8443 &
settings_pid=$!
/usr/bin/docker wait "$id" >/dev/null &
watch_pid=$!
trap 'kill "$ssh_pid" "$https_pid" "$settings_pid" "$watch_pid" 2>/dev/null || true' EXIT
test "$(/usr/bin/docker inspect -f '{{.Id}} {{.State.Pid}}' "$container")" = "$state"
wait -n "$ssh_pid" "$https_pid" "$settings_pid" "$watch_pid"
