#!/bin/bash
set -eu
cd "$(dirname "$0")"
for tool in python3 ssh ssh-keygen openssl; do
    command -v "$tool" >/dev/null || { echo "Bitte $tool installieren."; exit 1; }
done
exec python3 -B setup-r1.py "$@"
