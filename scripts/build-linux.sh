#!/usr/bin/env bash
# Build Linux packages (.deb + AppImage) of the OSone desktop app.
# Usage: scripts/build-linux.sh [deb] [AppImage]     (default: both)
# Output: apps/desktop/dist/
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -s)" == "Linux" ]] || { echo "build-linux.sh must run on Linux" >&2; exit 1; }

[[ -d node_modules ]] || npm install
# This Electron release downloads its binary on first use; make sure it's there.
node -e "require('electron')" >/dev/null 2>&1 || node node_modules/electron/install.js

npm run build

targets=("$@")
(( ${#targets[@]} )) || targets=(deb AppImage)

cd apps/desktop
# Electron is hoisted to the workspace root, so tell electron-builder the exact version.
electron_version="$(node -p "require('electron/package.json').version")"
npx --yes electron-builder@26 --linux "${targets[@]}" --publish never \
  --config electron-builder.yml \
  -c.electronVersion="$electron_version"

echo
echo "Done. Packages are in apps/desktop/dist/"
