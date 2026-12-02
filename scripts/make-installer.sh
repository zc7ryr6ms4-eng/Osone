#!/usr/bin/env bash
# Build the self-extracting Ubuntu installer.
# Usage: scripts/make-installer.sh [path/to/osone_amd64.deb] [output.run]
set -euo pipefail
cd "$(dirname "$0")/.."
deb="${1:-apps/desktop/dist/osone_amd64.deb}"
out="${2:-apps/desktop/dist/osone-installer.run}"
[[ -f "$deb" ]] || { echo "missing $deb (run scripts/build-linux.sh deb first)" >&2; exit 1; }

stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/app"
cp "$deb" "$stage/osone_amd64.deb"
cp installer/install.sh "$stage/install.sh"
# Only what the services need at runtime; never .env or local state.
git archive HEAD services hermes docs/ubuntu.md .env.example LICENSE | tar -x -C "$stage/app"

cat > "$out" <<'HEADER'
#!/usr/bin/env bash
# OSone installer for Ubuntu. Run with:  bash osone-installer.run
set -euo pipefail
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
start="$(awk '/^__OSONE_PAYLOAD__$/ { print NR + 1; exit }' "$0")"
tail -n +"$start" "$0" | tar -xz -C "$tmp"
bash "$tmp/install.sh" "$tmp"
exit $?
__OSONE_PAYLOAD__
HEADER
tar -czf - -C "$stage" . >> "$out"
chmod +x "$out"
echo "Wrote $out ($(du -h "$out" | cut -f1))"
