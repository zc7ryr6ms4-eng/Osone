#!/usr/bin/env bash
# Removes OSone completely: the services, the local AI (language model, speech server, voices,
# audio server), all settings and data, and the app package itself. Things that were already on
# the computer before OSone (an own Ollama, uv, other models) are left alone.
#   bash /opt/OSone/resources/setup/uninstall.sh          asks before removing
#   bash /opt/OSone/resources/setup/uninstall.sh --yes    no question
#   ... --keep-app                                         leaves the app package installed
set -uo pipefail

main() {
  local yes=0 keep_app=0 arg
  for arg in "$@"; do
    case "$arg" in
      --yes|-y) yes=1 ;;
      --keep-app) keep_app=1 ;;
      *) echo "Unbekannte Option: $arg" >&2; return 2 ;;
    esac
  done
  [[ "$(id -u)" -ne 0 ]] || { echo "Bitte als normaler Benutzer starten, nicht mit sudo." >&2; return 1; }

  local prefix="${OSONE_HOME:-$HOME/.local/share/osone}"
  local config="${XDG_CONFIG_HOME:-$HOME/.config}"
  local units="$config/systemd/user"
  local manifest="$prefix/.installed"
  local hf="${HF_HOME:-$HOME/.cache/huggingface}/hub"

  echo "OSone wird vollständig entfernt:"
  echo "  - Dienste, Sprachmodell, Sprachdienst, Stimmen und Audio-Server in $prefix"
  echo "  - Einstellungen und gespeicherte Daten (auch Ones Gedächtnis)"
  [[ "$keep_app" == 1 ]] || echo "  - das Programm OSone (Paket 'osone', fragt nach dem Passwort)"
  if [[ "$yes" != 1 ]]; then
    read -r -p "Wirklich alles entfernen? [j/N] " answer
    [[ "$answer" =~ ^[jJyY] ]] || { echo "Abgebrochen. Es wurde nichts entfernt."; return 0; }
  fi

  # 5.0.0: diary and notes in Dokumente/OSone stay, but they are encrypted and their key goes with OSone. So they are
  # turned back into readable text first. If that does not work for all of them, their key stays in the keyring.
  local texts_kept=1 orch="$prefix/services/orchestrator"
  if [[ -f "$HOME/.osone/texttresor.json" ]]; then
    echo "==> Tagebuch und Notizen wieder lesbar machen"
    systemctl --user stop osone-orchestrator.service >/dev/null 2>&1 || true
    if [[ -x "$orch/.venv/bin/python" ]] && (cd "$orch" && timeout 300 ./.venv/bin/python -m osone_orchestrator.safe lesbar); then
      echo "    Sie liegen als Text in deinem Ordner OSone unter Dokumente."
    else
      texts_kept=0
      echo "    Achtung: Das ging nicht für alle. Verschlüsselte Texte und ihr Schlüssel bleiben erhalten."
      if [[ "$yes" != 1 ]]; then
        read -r -p "Trotzdem weiter entfernen? [j/N] " answer
        [[ "$answer" =~ ^[jJyY] ]] || { echo "Abgebrochen. Es wurde nichts entfernt."; return 0; }
      fi
    fi
  fi

  # What the setup noted down about its own additions.
  local uv_by_osone=0 ollama_by_osone=0 ollama_home_by_osone=0 models=""
  if [[ -f "$manifest" ]]; then
    uv_by_osone="$(sed -n 's/^UV_BY_OSONE=//p' "$manifest" | tail -n1)"
    ollama_by_osone="$(sed -n 's/^OLLAMA_BY_OSONE=//p' "$manifest" | tail -n1)"
    ollama_home_by_osone="$(sed -n 's/^OLLAMA_HOME_BY_OSONE=//p' "$manifest" | tail -n1)"
    models="$(sed -n 's/^HF_MODEL=//p' "$manifest" | sort -u)"
  fi

  echo "==> Dienste stoppen und entfernen"
  local unit
  for unit in osone-voice osone-orchestrator osone-livekit osone-pocket osone-ownvoice osone-hires osone-speech osone-ollama; do
    systemctl --user stop "$unit.service" >/dev/null 2>&1 || true
    systemctl --user disable "$unit.service" >/dev/null 2>&1 || true
    rm -f "$units/$unit.service"
  done
  systemctl --user daemon-reload >/dev/null 2>&1 || true
  pkill -f "$prefix/" >/dev/null 2>&1 || true

  echo "==> Lokale KI entfernen"
  local model
  while IFS= read -r model; do
    [[ -n "$model" ]] && rm -rf "$hf/models--${model//\//--}"
  done <<< "$models"
  rm -rf "$hf"/models--kyutai--pocket-tts* 2>/dev/null || true   # left by the own voice of 0.9.4
  # OSone's own Ollama keeps its models in $prefix/ollama/models (removed below with $prefix); in ~/.ollama it
  # only left a key. If models lie there now, someone's own Ollama put them there after OSone: they stay.
  if [[ "$ollama_by_osone" == "1" && "$ollama_home_by_osone" == "1" ]] && [[ -n "$(ls -A "$HOME/.ollama/models" 2>/dev/null)" ]]; then
    echo "    Hinweis: In ~/.ollama liegen Sprachmodelle, die nicht von OSone stammen; der Ordner bleibt erhalten."
  elif [[ "$ollama_by_osone" == "1" && "$ollama_home_by_osone" == "1" ]]; then
    rm -rf "$HOME/.ollama"            # only what OSone's own Ollama left there
  elif [[ "$ollama_by_osone" == "1" ]]; then
    echo "    Hinweis: ~/.ollama gab es schon vor OSone und bleibt deshalb erhalten."
  fi
  if [[ "$uv_by_osone" == "1" ]]; then
    rm -f "$HOME/.local/bin/uv" "$HOME/.local/bin/uvx"
    rm -rf "$HOME/.cache/uv" "$HOME/.local/share/uv"
  fi

  echo "==> Einstellungen und Daten entfernen"
  # Euro-Office: the container and its image (about 3 GB). Your documents in Dokumente/OSone stay.
  if command -v podman >/dev/null 2>&1; then
    podman rm -f osone-office >/dev/null 2>&1 || true
    podman rmi ghcr.io/euro-office/documentserver:latest >/dev/null 2>&1 || true
  fi
  # 4.1.0: the key to the vault ("Meine Angaben") lies in the desktop's keyring; it goes with the vault.
  if [[ -f "$HOME/.osone/tresor.bin" ]] && command -v secret-tool >/dev/null 2>&1; then
    vault_key="$(sed -n 's/.*"key": *"\([0-9a-f]\{8\}\)".*/\1/p' "$HOME/.osone/tresor.bin" | head -n1)"
    [[ -n "$vault_key" ]] && timeout 30 secret-tool clear service osone account "tresor-$vault_key" >/dev/null 2>&1 || true
  fi
  # 6.2.1: the weekly backup on a stick or disk can only be opened with this key: then it stays.
  local weekly_there=0
  grep -q '"drive": *"/' "$HOME/.osone/weekly.json" 2>/dev/null && weekly_there=1
  if [[ "$weekly_there" == 1 ]]; then
    echo "==> Der Schlüssel deiner Wochensicherung bleibt erhalten"
  fi
  if [[ "$texts_kept" == 1 && "$weekly_there" == 0 && -f "$HOME/.osone/texttresor.json" ]] && command -v secret-tool >/dev/null 2>&1; then
    vault_key="$(sed -n 's/.*"key": *"\([0-9a-f]\{8\}\)".*/\1/p' "$HOME/.osone/texttresor.json" | head -n1)"
    [[ -n "$vault_key" ]] && timeout 30 secret-tool clear service osone account "tresor-$vault_key" >/dev/null 2>&1 || true
  fi
  # Where there is no keyring the key is a file: it is put aside, next to the texts that still need it.
  if [[ "$texts_kept" != 1 || ( "$weekly_there" == 1 && -f "$HOME/.osone/texttresor.key" ) ]]; then
    mkdir -p "$HOME/OSone-Sicherung" && cp -p "$HOME"/.osone/texttresor.* "$HOME/OSone-Sicherung/" 2>/dev/null || true
    echo "    Aufgehoben in $HOME/OSone-Sicherung"
  fi
  rm -rf "$prefix" "$config/osone" "$config/OSone" "$HOME/.osone" "${XDG_CACHE_HOME:-$HOME/.cache}/osone"

  # Only 1.5.0 had a second package, osone-muse (Meta's Muse Gadget SDK). Muse is gone since 2.0.0; a package that
  # is still installed goes with its service, pairing and account.
  if [[ "$keep_app" != 1 ]] && dpkg -s osone-muse >/dev/null 2>&1; then
    echo "==> Entferne das Paket osone-muse (Muse von Meta)"
    sudo apt-get purge -y osone-muse || echo "    Das Paket konnte nicht entfernt werden: sudo apt purge osone-muse"
  fi
  if [[ "$keep_app" != 1 ]] && dpkg -s osone >/dev/null 2>&1; then
    echo "==> Programm entfernen (fragt nach dem Passwort)"
    sudo apt-get remove -y osone || echo "    Das Paket konnte nicht entfernt werden: sudo apt remove osone"
  fi

  echo
  echo "OSone ist entfernt."
  # Backups of the memory are the person's own files and stay; they are only pointed out.
  if compgen -G "$HOME/OSone-Sicherung/gedaechtnis-*.json" >/dev/null; then
    echo "Die Sicherungen des Gedächtnisses bleiben erhalten: $HOME/OSone-Sicherung"
  fi
}

# The whole script is read before it runs, because removing the package deletes this file.
main "$@"
exit $?
