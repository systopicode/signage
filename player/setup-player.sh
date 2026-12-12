#!/bin/sh
set -eu

setup_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
case "$(uname -s)" in
    Darwin)
        if ! command -v python3 >/dev/null || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
            printf '%s\n' 'Install Python 3.9 or later from python.org and run setup again.' >&2
            exit 1
        fi
        ;;
    Linux)
        if ! command -v python3 >/dev/null || ! command -v adb >/dev/null ||
           ! command -v ssh >/dev/null || ! command -v openssl >/dev/null; then
            printf '%s\n' 'Installing the required Ubuntu packages.'
            sudo apt-get update
            sudo apt-get install -y python3 adb android-sdk-platform-tools-common openssh-client openssl ca-certificates
        fi
        ;;
    *)
        printf '%s\n' 'On Windows, run setup-player.cmd.' >&2
        exit 1
        ;;
esac
exec python3 "$setup_dir/setup-player.py" "$@"
