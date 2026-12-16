#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [ "${1:-}" = --preflight ]; then
    exec python3 -B setup-r1.py "$@"
fi
for tool in python3 ssh ssh-keygen openssl; do
    command -v "$tool" >/dev/null || { echo "Bitte $tool installieren."; exit 1; }
done
exec python3 -B setup-r1.py "$@"
