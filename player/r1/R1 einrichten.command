#!/bin/bash
cd "$(dirname "$0")" || exit 1
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin"
python3 -B setup-r1.py "$@"
result=$?
if [ -t 0 ] && { [ "$#" = 0 ] || [ "$1" = --maintenance ]; }; then
    read -r -p "Zum Schließen die Eingabetaste drücken. "
fi
exit "$result"
