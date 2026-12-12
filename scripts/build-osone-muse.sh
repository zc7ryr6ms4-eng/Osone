#!/usr/bin/env bash
# Build osone-muse_<version>_all.deb: Meta's Muse Gadget SDK (Linux part) at one fixed commit, with the helper
# OSone uses to set it up for the account "osone-muse". Nothing of Meta is in the osone package itself.
# Usage: scripts/build-osone-muse.sh        Output: apps/desktop/dist/
set -euo pipefail
cd "$(dirname "$0")/.."

# The version of the SDK this package holds. Read and tried at this commit; a newer one comes with a new OSone.
SDK_REPO="https://github.com/facebookincubator/muse-gadget-sdk"
SDK_COMMIT="6a1630e38ee1444b648beea70b02a2ef10bc9ac1"

version="$(tr -d '[:space:]' < VERSION)"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "VERSION must look like 1.2.3 (got '$version')" >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git init -q "$work/sdk"
git -C "$work/sdk" fetch -q --depth 1 "$SDK_REPO" "$SDK_COMMIT"
git -C "$work/sdk" checkout -q FETCH_HEAD
[[ "$(git -C "$work/sdk" rev-parse HEAD)" == "$SDK_COMMIT" ]] || { echo "the SDK is not at the pinned commit" >&2; exit 1; }
for needed in linux/install.sh linux/pyproject.toml linux/README.md linux/src/musegadget/cli.py LICENSE; do
  [[ -f "$work/sdk/$needed" ]] || { echo "the SDK lacks $needed" >&2; exit 1; }
done

src=packaging/osone-muse
root="$work/root"
install -d "$root/DEBIAN" "$root/usr/lib/osone-muse" "$root/usr/share/osone-muse/sdk" "$root/usr/share/polkit-1/actions" \
  "$root/usr/share/polkit-1/rules.d" "$root/etc/musegadget/commands.d" "$root/usr/share/doc/osone-muse"
cp -r "$work/sdk/linux/src" "$root/usr/share/osone-muse/sdk/src"
install -m 0644 "$work/sdk/linux/pyproject.toml" "$work/sdk/linux/README.md" "$work/sdk/LICENSE" "$root/usr/share/osone-muse/sdk/"
install -m 0755 "$work/sdk/linux/install.sh" "$root/usr/share/osone-muse/sdk/install.sh"
echo "$SDK_REPO $SDK_COMMIT" > "$root/usr/share/osone-muse/sdk/SOURCE"
install -m 0755 "$src/helper" "$root/usr/lib/osone-muse/osone-muse-helper"
install -m 0755 "$src/status" "$root/usr/lib/osone-muse/osone-muse-status"
install -m 0755 "$src/command" "$root/usr/lib/osone-muse/osone-muse-command"
install -m 0644 "$src/eu.getosone.muse.policy" "$root/usr/share/polkit-1/actions/"
install -m 0644 "$src/50-osone-muse.rules" "$root/usr/share/polkit-1/rules.d/"
install -m 0644 "$src"/commands.d/*.json "$root/etc/musegadget/commands.d/"
install -m 0644 "$work/sdk/LICENSE" "$root/usr/share/doc/osone-muse/LICENSE.muse-gadget-sdk"
cat > "$root/usr/share/doc/osone-muse/copyright" <<EOF
osone-muse $version

The helper scripts of this package: MIT, as OSone (see the osone package).
/usr/share/osone-muse/sdk: Meta's Muse Gadget SDK, Linux part, unchanged, from
$SDK_REPO at commit $SDK_COMMIT.
Copyright (c) Meta Platforms, Inc. and affiliates. Apache License 2.0, see LICENSE.muse-gadget-sdk.
No avatar, picture or other artwork of Meta is in this package.
EOF
install -m 0755 "$src/DEBIAN/postinst" "$src/DEBIAN/prerm" "$src/DEBIAN/postrm" "$root/DEBIAN/"
sed -e "s/@VERSION@/$version/" -e "s/@SDK_COMMIT@/${SDK_COMMIT:0:12}/" "$src/DEBIAN/control" > "$root/DEBIAN/control"
printf '%s\n' /etc/musegadget/commands.d/osone.tab.open.json /etc/musegadget/commands.d/osone.notice.json > "$root/DEBIAN/conffiles"
find "$root" -name '__pycache__' -prune -exec rm -rf {} +

mkdir -p apps/desktop/dist
out="apps/desktop/dist/osone-muse_${version}_all.deb"
dpkg-deb --root-owner-group --build "$root" "$out" >/dev/null
dpkg-deb --info "$out" | sed -n '1,20p'
echo "Done: $out"
