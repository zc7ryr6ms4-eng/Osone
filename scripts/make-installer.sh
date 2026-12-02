#!/usr/bin/env bash
# Build the self-extracting terminal installer: it installs the .deb and runs the same setup
# the app's guided first start runs. Usage: scripts/make-installer.sh [osone_<version>_amd64.deb] [output.run]
set -euo pipefail
cd "$(dirname "$0")/.."
deb="${1:-$(ls apps/desktop/dist/osone_*_amd64.deb 2>/dev/null | head -n1)}"
out="${2:-apps/desktop/dist/osone-installer.run}"
[[ -n "$deb" && -f "$deb" ]] || { echo "missing $deb (run scripts/build-linux.sh deb first)" >&2; exit 1; }

cat > "$out" <<'HEADER'
#!/usr/bin/env bash
# OSone installer for Ubuntu. Run with:  bash osone-installer.run
set -euo pipefail
[[ "$(id -u)" -ne 0 ]] || { echo "Bitte als normaler Benutzer starten, nicht mit sudo." >&2; exit 1; }
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
chmod 755 "$tmp"   # lets apt read the package
start="$(awk '/^__OSONE_PAYLOAD__$/ { print NR + 1; exit }' "$0")"
tail -n +"$start" "$0" > "$tmp/osone_amd64.deb"
echo "==> OSone-Paket installieren (fragt nach dem Passwort)"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "$tmp/osone_amd64.deb"
setup="$(dpkg -L osone | grep -m1 '/resources/setup/install.sh$')"
bash "$setup"
exit $?
__OSONE_PAYLOAD__
HEADER
cat "$deb" >> "$out"
chmod +x "$out"
echo "Wrote $out ($(du -h "$out" | cut -f1))"
