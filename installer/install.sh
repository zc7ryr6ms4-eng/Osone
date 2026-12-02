#!/usr/bin/env bash
# OSone installer for Ubuntu. Run through the self-extracting osone-installer.run:
#   bash osone-installer.run
# Installs the desktop app (.deb), the local services, their Python environments,
# a generated client token and a systemd user service for the orchestrator.
# Safe to run again: existing settings in .env are kept.
set -euo pipefail

SRC="${1:?usage: install.sh <extracted-payload-dir>}"
PREFIX="${OSONE_HOME:-$HOME/.local/share/osone}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/osone"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

say()  { printf '\n\033[1;38;5;209m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mHinweis:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31mFehler:\033[0m %s\n' "$*" >&2; exit 1; }

[[ "$(id -u)" -ne 0 ]] || die "Bitte als normaler Benutzer starten, nicht mit sudo. Das Passwort wird bei Bedarf abgefragt."
[[ "$(uname -s)" == "Linux" ]] || die "Dieser Installer läuft nur unter Linux."
[[ "$(dpkg --print-architecture 2>/dev/null)" == "amd64" ]] || die "Es wird ein 64-Bit-PC (amd64) benötigt."
if [[ -r /etc/os-release ]]; then
  . /etc/os-release
  [[ "${ID:-}" == "ubuntu" ]] || warn "Getestet ist nur Ubuntu; gefunden: ${PRETTY_NAME:-unbekannt}. Es geht trotzdem weiter."
fi
[[ -f "$SRC/osone_amd64.deb" && -d "$SRC/app/services" ]] || die "Installer-Inhalt unvollständig."

say "Desktop-App installieren (fragt ggf. nach dem Passwort)"
chmod 755 "$SRC"   # lets apt read the package without a sandbox warning
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y curl ca-certificates "$SRC/osone_amd64.deb"

say "Dienste nach $PREFIX kopieren"
mkdir -p "$PREFIX"
cp -a "$SRC/app/." "$PREFIX/"

say "Python-Werkzeug uv bereitstellen"
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
command -v uv >/dev/null 2>&1 || die "uv konnte nicht installiert werden."

say "Python-Umgebungen einrichten (kann einige Minuten dauern)"
(cd "$PREFIX/services/orchestrator" && uv sync --frozen --no-dev)
if [[ "${OSONE_SKIP_VOICE:-0}" != "1" ]]; then
  (cd "$PREFIX/services/voice" && uv sync --frozen --no-dev)
fi

say "Einstellungen und Zugangstoken anlegen"
ENV_FILE="$PREFIX/.env"
[[ -f "$ENV_FILE" ]] || cp "$PREFIX/.env.example" "$ENV_FILE"
chmod 600 "$ENV_FILE"
token="$(sed -n 's/^OSONE_CLIENT_TOKEN=//p' "$ENV_FILE" | head -n1 | sed 's/[[:space:]]*#.*$//' | tr -d "\"' ")"
if [[ -z "$token" ]]; then
  token="$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  if grep -q '^OSONE_CLIENT_TOKEN=' "$ENV_FILE"; then
    sed -i "s|^OSONE_CLIENT_TOKEN=.*|OSONE_CLIENT_TOKEN=$token|" "$ENV_FILE"
  else
    printf '\nOSONE_CLIENT_TOKEN=%s\n' "$token" >> "$ENV_FILE"
  fi
fi
mkdir -p "$CONFIG_DIR"
( umask 077; printf 'OSONE_ORCHESTRATOR_URL=http://127.0.0.1:8787\nOSONE_CLIENT_TOKEN=%s\n' "$token" > "$CONFIG_DIR/desktop.env" )

say "Hintergrunddienste einrichten"
mkdir -p "$UNIT_DIR"
cat > "$UNIT_DIR/osone-orchestrator.service" <<UNIT
[Unit]
Description=OSone orchestrator (state bus on 127.0.0.1:8787)

[Service]
WorkingDirectory=$PREFIX/services/orchestrator
ExecStart=$PREFIX/services/orchestrator/.venv/bin/uvicorn osone_orchestrator.app:app --host 127.0.0.1 --port 8787
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
UNIT
cat > "$UNIT_DIR/osone-voice.service" <<UNIT
[Unit]
Description=OSone voice worker
After=osone-orchestrator.service

[Service]
WorkingDirectory=$PREFIX/services/voice
ExecStart=$PREFIX/services/voice/.venv/bin/python -m osone_voice.worker start
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
UNIT

started=0
if systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user daemon-reload
  systemctl --user enable osone-orchestrator.service >/dev/null
  systemctl --user restart osone-orchestrator.service
  for _ in $(seq 1 20); do
    if curl -fsS http://127.0.0.1:8787/health >/dev/null 2>&1; then started=1; break; fi
    sleep 1
  done
  [[ "$started" == 1 ]] || warn "Der Orchestrator antwortet noch nicht. Prüfen mit: journalctl --user -u osone-orchestrator -e"
else
  warn "Keine systemd-Benutzersitzung gefunden; der Orchestrator wurde nicht automatisch gestartet."
fi

cat <<DONE

OSone ist installiert.

  App starten:        Anwendungsmenü → "OSone"   (oder im Terminal: osone)
  Nur Oberfläche:     OSONE_PREVIEW=home osone
  Einstellungen:      $ENV_FILE
  Orchestrator:       $([[ "$started" == 1 ]] && echo "läuft (startet bei jeder Anmeldung)" || echo "nicht gestartet")

Sprache und Hintergrundarbeit brauchen noch Zugangsschlüssel in der .env
(siehe docs/ubuntu.md). Danach den Sprachdienst einschalten mit:
  systemctl --user enable --now osone-voice
DONE
