#!/bin/bash
# Installs or updates the lid-awake root helper. Run: sudo ./install.sh
set -euo pipefail
LABEL=io.github.deckwire.lidawake
BIN=/Library/PrivilegedHelperTools/deckwire-lidawake
PLIST=/Library/LaunchDaemons/$LABEL.plist
SOCK=/var/run/deckwire/lidawake.sock
SRC="$(cd "$(dirname "$0")" && pwd)/lidawake.swift"

if [ "$(id -u)" -ne 0 ]; then echo "Run with sudo: sudo $0"; exit 1; fi
if ! [[ "${SUDO_UID:-}" =~ ^[0-9]+$ ]] || [ "$SUDO_UID" = 0 ]; then
  echo "Run with sudo from your own account, not as root. The socket is made for that account."; exit 1
fi
[ -f "$SRC" ] || { echo "Missing $SRC"; exit 1; }
xcode-select -p >/dev/null 2>&1 || { echo "Install the Command Line Tools first: xcode-select --install"; exit 1; }

cat <<'TXT'

  deckwire lid-awake helper

  With this helper the Mac stays awake with the lid closed while a Deck stream runs.
  - Keep the vents free. Use a hard surface.
  - Never put the Mac in a bag or sleeve while streaming.
  - It stops when the Mac's battery reaches 5% or the Mac gets too hot, and the Mac then sleeps.
  Use it at your own risk.

TXT
read -r -p "Type yes to install: " answer
[ "$answer" = yes ] || { echo "Not installed."; exit 1; }

tmp=$(mktemp -d /tmp/deckwire-lidawake.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
# Compile a root-owned copy, so the source cannot change between the hash and the build.
cp "$SRC" "$tmp/lidawake.swift"
echo "Source sha256: $(shasum -a 256 "$tmp/lidawake.swift" | cut -d' ' -f1)"
echo "Compiling..."
# HOME and TMPDIR point into $tmp so no root-owned cache lands in the user's home.
HOME="$tmp" TMPDIR="$tmp/" swiftc -swift-version 5 -O -parse-as-library -module-cache-path "$tmp/mc" \
  "$tmp/lidawake.swift" -o "$tmp/deckwire-lidawake"
if grep -q LIDAWAKE_TEST "$tmp/deckwire-lidawake"; then
  echo "The built binary contains test hooks. Not installing."; exit 1
fi

cat > "$tmp/plist" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$BIN</string>
    <string>--uid</string>
    <string>$SUDO_UID</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
</dict>
</plist>
XML
plutil -lint "$tmp/plist" >/dev/null

# Stop the old daemon first; it sets disablesleep 0 on SIGTERM.
if launchctl print "system/$LABEL" >/dev/null 2>&1; then
  echo "Stopping the running helper..."
  launchctl bootout "system/$LABEL" 2>/dev/null || true
  for _ in $(seq 20); do launchctl print "system/$LABEL" >/dev/null 2>&1 || break; sleep 0.5; done
fi

mkdir -p /Library/PrivilegedHelperTools
install -o root -g wheel -m 755 "$tmp/deckwire-lidawake" "$BIN.new"
mv -f "$BIN.new" "$BIN"
install -o root -g wheel -m 644 "$tmp/plist" "$PLIST.new"
mv -f "$PLIST.new" "$PLIST"

launchctl enable "system/$LABEL" 2>/dev/null || true
ok=0
for _ in 1 2 3 4 5; do
  if launchctl bootstrap system "$PLIST" 2>/dev/null; then ok=1; break; fi
  sleep 1
done
[ "$ok" = 1 ] || { echo "launchctl bootstrap failed. Try: sudo launchctl bootstrap system $PLIST"; exit 1; }

for _ in $(seq 20); do [ -S "$SOCK" ] && break; sleep 0.5; done
if [ -S "$SOCK" ]; then echo "Installed. Helper is running."; else echo "Installed, but $SOCK did not appear. Check the log (below)."; fi
pmset -g | grep SleepDisabled || true

cat <<TXT

Check:
  pmset -g | grep SleepDisabled            # 0 when no stream holds it
  sudo launchctl print system/$LABEL | grep -E 'state|pid'
  /usr/bin/log show --last 10m --predicate 'subsystem == "$LABEL"'
  ls -l $SOCK                               # owned by you, mode srw-------

Uninstall:
  sudo $(cd "$(dirname "$0")" && pwd)/uninstall.sh
TXT
