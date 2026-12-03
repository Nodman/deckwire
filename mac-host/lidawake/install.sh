#!/bin/bash
# Developer tool: builds the helper, then runs the built copy as root with --install.
# Run as yourself, not with sudo: ./install.sh [--battery-floor <pct>]. sudo asks for your password.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
LABEL=io.github.deckwire.lidawake

[ "$(id -u)" -ne 0 ] || { echo "Run as yourself, without sudo. The helper is set up for your account."; exit 1; }
xcode-select -p >/dev/null 2>&1 || { echo "Install the Command Line Tools first: xcode-select --install"; exit 1; }

cat <<'TXT'

  deckwire lid-awake helper

  With this helper the Mac stays awake with the lid closed while a Deck stream runs.
  - Keep the vents free. Use a hard surface.
  - Never put the Mac in a bag or sleeve while streaming.
  - It stops when the Mac's battery reaches 5% or the Mac gets too hot, and the Mac then sleeps.
  Use it at your own risk.

TXT
read -r -p "Type yes to install: " answer || answer=
[ "$answer" = yes ] || { echo "Not installed."; exit 1; }

tmp=$(mktemp -d "${TMPDIR:-/tmp}/deckwire-lidawake.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
echo "Compiling..."
swiftc -swift-version 5 -O -parse-as-library -module-cache-path "$tmp/mc" "$here/lidawake.swift" -o "$tmp/deckwire-lidawake"
if grep -q LIDAWAKE_TEST "$tmp/deckwire-lidawake"; then echo "The build contains test hooks. Not installing."; exit 1; fi
echo "Built $("$tmp/deckwire-lidawake" --version), sha256 $(shasum -a 256 "$tmp/deckwire-lidawake" | cut -d' ' -f1)"

# Same steps as the host: copy into a root-owned folder first, then run that copy as root.
sudo /bin/sh -c 'set -eu; PATH=/usr/bin:/bin:/usr/sbin:/sbin; umask 077
mkdir -p -m 755 /Library/PrivilegedHelperTools
d=$(mktemp -d /Library/PrivilegedHelperTools/.deckwire.XXXXXX)
trap "rm -rf \"$d\"" EXIT
cp "$1" "$d/deckwire-lidawake"; shift
"$d/deckwire-lidawake" "$@"' sh "$tmp/deckwire-lidawake" --install --uid "$(id -u)" "$@"

cat <<TXT

Check:
  pmset -g | grep SleepDisabled                 # 0 unless a stream holds it
  ls -l /var/run/deckwire/lidawake.sock          # owned by you, srw-------
  sudo launchctl print system/$LABEL | grep -E 'state|pid'   # "not running" when idle
  /usr/bin/log show --last 10m --predicate 'subsystem == "$LABEL"'

Uninstall:
  $here/uninstall.sh
TXT
