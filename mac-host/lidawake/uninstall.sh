#!/bin/bash
# Removes the lid-awake root helper. Run: sudo ./uninstall.sh
set -uo pipefail
LABEL=io.github.deckwire.lidawake
BIN=/Library/PrivilegedHelperTools/deckwire-lidawake
PLIST=/Library/LaunchDaemons/$LABEL.plist
SOCKDIR=/var/run/deckwire

if [ "$(id -u)" -ne 0 ]; then echo "Run with sudo: sudo $0"; exit 1; fi

pmset -a disablesleep 0 || echo "WARNING: pmset -a disablesleep 0 failed. Run it by hand."
launchctl bootout "system/$LABEL" 2>/dev/null || true
rm -f "$BIN" "$BIN.new" "$PLIST" "$PLIST.new"
rm -f "$SOCKDIR/lidawake.sock"
rmdir "$SOCKDIR" 2>/dev/null || true
# Again, in case a holder turned it on between the first call and bootout.
pmset -a disablesleep 0 || echo "WARNING: pmset -a disablesleep 0 failed. Run it by hand."
echo "Removed."
pmset -g | grep SleepDisabled
