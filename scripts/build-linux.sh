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

# The guided first start needs the services and the setup script inside the package.
payload=apps/desktop/setup-payload
rm -rf "$payload"
mkdir -p "$payload/app"
# Only what the services need at runtime; never .env or local state.
git archive HEAD services hermes docs/ubuntu.md OSone.md .env.example LICENSE | tar -x -C "$payload/app"
cp installer/install.sh "$payload/install.sh"
cp installer/uninstall.sh "$payload/uninstall.sh"
# One version number for everything: the VERSION file at the top of the repository.
version="$(tr -d '[:space:]' < VERSION)"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "VERSION must look like 1.2.3 (got '$version')" >&2; exit 1; }
# The setup runs again whenever this line changes, i.e. after every new build.
echo "$version $(git rev-parse --short HEAD) $(git log -1 --format=%cI)" > "$payload/VERSION"

targets=("$@")
(( ${#targets[@]} )) || targets=(deb AppImage)

cd apps/desktop
# Electron is hoisted to the workspace root, so tell electron-builder the exact version.
electron_version="$(node -p "require('electron/package.json').version")"
npx --yes electron-builder@26 --linux "${targets[@]}" --publish never \
  --config electron-builder.yml \
  -c.electronVersion="$electron_version" \
  -c.extraMetadata.version="$version"

echo
echo "Done. Packages are in apps/desktop/dist/"
