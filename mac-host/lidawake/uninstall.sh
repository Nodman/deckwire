#!/bin/bash
# Developer tool: builds the helper, then runs the built copy as root with --uninstall.
# Run as yourself, not with sudo: ./uninstall.sh. It also removes a helper installed by older scripts.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)

[ "$(id -u)" -ne 0 ] || { echo "Run as yourself, without sudo."; exit 1; }
xcode-select -p >/dev/null 2>&1 || { echo "Install the Command Line Tools first: xcode-select --install"; exit 1; }

tmp=$(mktemp -d "${TMPDIR:-/tmp}/deckwire-lidawake.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
swiftc -swift-version 5 -O -parse-as-library -module-cache-path "$tmp/mc" "$here/lidawake.swift" -o "$tmp/deckwire-lidawake"
if grep -q LIDAWAKE_TEST "$tmp/deckwire-lidawake"; then echo "The build contains test hooks."; exit 1; fi

sudo /bin/sh -c 'set -eu; PATH=/usr/bin:/bin:/usr/sbin:/sbin; umask 077
mkdir -p -m 755 /Library/PrivilegedHelperTools
d=$(mktemp -d /Library/PrivilegedHelperTools/.deckwire.XXXXXX)
trap "rm -rf \"$d\"" EXIT
cp "$1" "$d/deckwire-lidawake"
"$d/deckwire-lidawake" --uninstall' sh "$tmp/deckwire-lidawake"
pmset -g | grep SleepDisabled
