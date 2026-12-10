#!/bin/sh
set -eu

setup_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

case "$(uname -s)" in
    Darwin)
        if ! /usr/bin/xcode-select --print-path >/dev/null 2>&1; then
            printf '%s\n' 'Installiere im Apple-Dialog die Command Line Tools.'
            /usr/bin/xcode-select --install
            until /usr/bin/xcrun --find clang++ >/dev/null 2>&1; do
                printf '%s' 'Wenn die Apple-Installation abgeschlossen ist, Enter druecken. '
                read -r answer
            done
        fi
        python=/usr/bin/python3
        ;;
    Linux)
        if ! command -v python3 >/dev/null || ! command -v ssh >/dev/null || ! command -v scp >/dev/null; then
            printf '%s\n' 'Installiere Python und den OpenSSH-Client aus Ubuntu.'
            sudo apt-get update
            sudo apt-get install -y python3 openssh-client
        fi
        python=python3
        ;;
    *)
        printf '%s\n' 'Unter Windows setup.cmd starten.' >&2
        exit 1
        ;;
esac

exec "$python" "$setup_dir/setup-host.py" setup "$@"
