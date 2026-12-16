# Run only after an independent login with the personal key and sudo has succeeded.
set -euo pipefail
user=$1
[[ "$user" =~ ^fluxo-[0-9]{4}$ ]] && test "$(hostname)" = "$user" && test "$(id -u)" = 0 || exit 1
config=/etc/ssh/sshd_config.d/00-fluxo-player.conf
test ! -L "$config"
test "${SUDO_USER:-}" = "$user"
test "$(passwd -S "$user" | awk '{print $2}')" = P
id -nG "$user" | tr ' ' '\n' | grep -Fxq sudo
# Leave the local tunnel to the certificate page available.
if [ "${2:-}" = check ]; then
    test -f "$config"
    test "$(passwd -S root | awk '{print $2}')" = L
elif [ ! -e "$config" ]; then
    rollback() { unlink "$config"; systemctl reload ssh.service; }
    trap rollback EXIT
    set -C
    cat > "$config" <<EOF
PermitRootLogin no
PasswordAuthentication no
PermitEmptyPasswords no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthenticationMethods publickey
AllowUsers $user
AllowAgentForwarding no
AllowTcpForwarding local
PermitOpen 127.0.0.1:18765
AllowStreamLocalForwarding no
X11Forwarding no
PermitTunnel no
EOF
fi
/usr/sbin/sshd -t
settings=$(/usr/sbin/sshd -T)
for setting in "allowusers $user" 'authenticationmethods publickey' 'permitrootlogin no' \
        'pubkeyauthentication yes' 'passwordauthentication no' 'kbdinteractiveauthentication no' \
        'permitemptypasswords no' 'allowagentforwarding no' 'allowstreamlocalforwarding no' \
        'x11forwarding no' 'permittunnel no' 'disableforwarding no' \
        'allowtcpforwarding local' 'permitopen 127.0.0.1:18765'; do
    # Repeated AllowUsers or PermitOpen entries must not widen access.
    if [ "$(grep "^${setting%% *} " <<< "$settings")" != "$setting" ]; then
        echo "SSH-Regel prüfen: ${setting%% *}" >&2
        exit 1
    fi
done
if [ "${2:-}" = check ]; then exit 0; fi
systemctl reload ssh.service
trap - EXIT
cat /proc/sys/kernel/random/boot_id
