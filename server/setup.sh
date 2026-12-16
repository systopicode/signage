#!/bin/sh
set -eu

setup_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

case "$(uname -s)" in
    Darwin)
        if ! /usr/bin/xcode-select --print-path >/dev/null 2>&1; then
            printf '%s\n' 'Install the Command Line Tools in the Apple dialog.'
            /usr/bin/xcode-select --install
            until /usr/bin/xcrun --find clang++ >/dev/null 2>&1; do
                printf '%s' 'Press Enter once installation finishes. '
                read -r answer
            done
        fi
        python=/usr/bin/python3
        ;;
    Linux)
        if ! command -v python3 >/dev/null || ! command -v ssh >/dev/null || ! command -v scp >/dev/null; then
            printf '%s\n' 'Installing Python and the OpenSSH client from Ubuntu.'
            sudo apt-get update
            sudo apt-get install -y python3 openssh-client
        fi
        python=python3
        ;;
    *)
        printf '%s\n' 'On Windows, run setup.cmd.' >&2
        exit 1
        ;;
esac

if [ "${1:-}" = install ]; then
    exec "$python" -B "$setup_dir/setup-host.py" "$@"
fi
exec "$python" -B "$setup_dir/setup-host.py" setup "$@"
