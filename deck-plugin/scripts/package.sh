#!/bin/bash
# Build an installable Decky plugin zip: out/Deckwire.zip (folder inside: deckwire)
set -euo pipefail

NAME="deckwire"
# Decky updates cleanly only when the file name is plugin.json's name.
ZIP="Deckwire.zip"
cd "$(dirname "$0")/.."
pnpm build >/dev/null

STAGE="$(mktemp -d)"
mkdir -p "$STAGE/$NAME/dist"
cp dist/index.js "$STAGE/$NAME/dist/"
cp main.py plugin.json package.json README.md LICENSE "$STAGE/$NAME/"
rsync -a --exclude __pycache__ py_modules bin "$STAGE/$NAME/"

mkdir -p out
rm -f "out/$ZIP"
(cd "$STAGE" && zip -qr - "$NAME") > "out/$ZIP"
rm -rf "$STAGE"
echo "out/$ZIP"
