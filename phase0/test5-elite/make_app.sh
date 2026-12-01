#!/bin/sh
# Build elite_probe.swift into build/EliteProbe.app, signed with a development identity and a
# provisioning profile that carries com.apple.developer.hid.virtual.device.
# Usage: ./make_app.sh "<signing identity>" <profile.provisionprofile>
# The bundle id and team id come from the profile. Nothing personal is written into git.
set -eu
[ $# -eq 2 ] || { echo "usage: $0 \"<signing identity>\" <profile.provisionprofile>"; exit 2; }
identity=$1
profile=$2
here=$(cd "$(dirname "$0")" && pwd)
out="$here/build"
app="$out/EliteProbe.app"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS"

swiftc -O -target arm64-apple-macos14 "$here/elite_probe.swift" -o "$app/Contents/MacOS/elite-probe"

security cms -D -i "$profile" > "$out/profile.plist"
appid=$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:com.apple.application-identifier' "$out/profile.plist")
team=$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:com.apple.developer.team-identifier' "$out/profile.plist")
hid=$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:com.apple.developer.hid.virtual.device' "$out/profile.plist" 2>/dev/null || echo missing)
[ "$hid" = true ] || { echo "profile lacks com.apple.developer.hid.virtual.device ($hid)"; exit 1; }
bundle=${appid#"$team".}
case $bundle in *'*'*) bundle=$(echo "$bundle" | sed 's/\*/elite-probe/');; esac

cat > "$app/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>$bundle</string>
<key>CFBundleExecutable</key><string>elite-probe</string>
<key>CFBundleName</key><string>EliteProbe</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSUIElement</key><true/>
</dict></plist>
EOF

cat > "$out/probe.entitlements" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>com.apple.application-identifier</key><string>$team.$bundle</string>
<key>com.apple.developer.team-identifier</key><string>$team</string>
<key>com.apple.developer.hid.virtual.device</key><true/>
</dict></plist>
EOF

cp "$profile" "$app/Contents/embedded.provisionprofile"
codesign --force --options runtime --entitlements "$out/probe.entitlements" --sign "$identity" "$app"
codesign --verify --strict "$app"
rm -f "$out/profile.plist"
echo "built $app"
echo "run:   \"$app/Contents/MacOS/elite-probe\" | tee elite-probe.txt"
