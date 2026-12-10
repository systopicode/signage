#!/bin/zsh
cd -- "${0:A:h}" || exit 1
./setup-player.sh "$@"
result=$?
if [ "$result" -ne 0 ]; then
    print "\nEingabetaste zum Schließen drücken."
    read -r
fi
exit "$result"
