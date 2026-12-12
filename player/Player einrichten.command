#!/bin/zsh
cd -- "${0:A:h}" || exit 1
./setup-player.sh "$@"
result=$?
if [ "$result" -ne 0 ]; then
    print "\nPress Enter to close."
    read -r
fi
exit "$result"
