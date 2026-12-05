#!/usr/bin/env bash
# Entfernt „Lumen Offline Voice" (die mit ChatGPT eingerichtete lokale Stimme) von diesem Rechner:
# das Paket, seine Daten, das heruntergeladene Qwen3-TTS-Modell und die Reste der Anbindung in OSone.
#
#   bash lumen-entfernen.sh            zeigt, was gefunden wurde, fragt nach und löscht dann
#   bash lumen-entfernen.sh --zeigen   zeigt nur, was gefunden wurde, und löscht nichts
#
# Als normaler Benutzer starten, nicht mit sudo. Nur für das Paket selbst wird nach dem Passwort gefragt.
# OSone selbst und seine Stimme Ramona bleiben unberührt.
set -u

[[ "$(id -u)" != "0" ]] || { echo "Bitte als normaler Benutzer starten, nicht mit sudo."; exit 1; }
[[ -n "${HOME:-}" && -d "$HOME" && "$HOME" != "/" ]] || { echo "Das Heimverzeichnis ist nicht bekannt; es wird nichts gelöscht."; exit 1; }

nur_zeigen=0
[[ "${1:-}" == "--zeigen" ]] && nur_zeigen=1

groesse() { du -sh "$1" 2>/dev/null | cut -f1; }
hf="${HF_HOME:-$HOME/.cache/huggingface}"
daten="$HOME/.local/share/lumen-offline-voice"

# ---- 1. Was ist da?
paket=""
if command -v dpkg-query >/dev/null 2>&1 && dpkg-query -W -f='${Status}' lumen-offline-voice 2>/dev/null | grep -q "install ok installed"; then
  paket="lumen-offline-voice $(dpkg-query -W -f='${Version}' lumen-offline-voice 2>/dev/null)"
fi

prozesse="$(pgrep -u "$(id -u)" -af 'lumen-voice|lumen_voice|lumen-offline-voice' 2>/dev/null | grep -v 'lumen-entfernen' || true)"

dienste=()
for ordner in "$HOME/.config/systemd/user"; do
  [[ -d "$ordner" ]] || continue
  while IFS= read -r -d '' datei; do dienste+=("$datei"); done < <(find "$ordner" -maxdepth 1 -type f -name 'lumen*' -print0 2>/dev/null)
done

# Feste Orte unter dem Heimverzeichnis. Nichts außerhalb davon wird angefasst.
orte=()
for kandidat in \
  "$daten" \
  "$HOME/.config/lumen-offline-voice" \
  "$HOME/.cache/lumen-offline-voice" \
  "$HOME/.local/state/lumen-offline-voice" \
  "$HOME/.osone/local_voice" \
  "$HOME/.osone/local_voice.json" \
  "$HOME/.osone/openai.json"; do
  [[ -e "$kandidat" ]] && orte+=("$kandidat")
done
# Das heruntergeladene Modell (Qwen3-TTS) im Modellordner von Hugging Face.
if [[ -d "$hf/hub" ]]; then
  while IFS= read -r -d '' ordner; do orte+=("$ordner"); done < <(find "$hf/hub" -maxdepth 1 -type d -iname 'models--Qwen--Qwen3-TTS*' -print0 2>/dev/null)
fi
# Projektordner aus der Einrichtung, falls vorhanden (nur die oberen drei Ebenen des Heimverzeichnisses).
projekte=()
while IFS= read -r -d '' ordner; do projekte+=("$ordner"); done < <(find "$HOME" -maxdepth 3 -type d \( -name 'offline_voice_cloning' -o -name 'lumen-offline-voice*' \) \
  -not -path "$HOME/.local/share/*" -not -path "$HOME/.config/*" -not -path "$HOME/.cache/*" -print0 2>/dev/null)
# Heruntergeladene Paketdateien.
pakete=()
while IFS= read -r -d '' datei; do pakete+=("$datei"); done < <(find "$HOME" -maxdepth 2 -type f -name 'lumen-offline-voice_*.deb' -print0 2>/dev/null)

echo "Gefunden auf diesem Rechner:"
echo
gefunden=0
if [[ -n "$paket" ]]; then echo "  Paket:        $paket"; gefunden=1; fi
if [[ -n "$prozesse" ]]; then echo "  Läuft gerade: $(echo "$prozesse" | wc -l) Prozess(e) von Lumen"; gefunden=1; fi
for d in "${dienste[@]:-}"; do [[ -n "$d" ]] && { echo "  Dienst:       $d"; gefunden=1; }; done
for o in "${orte[@]:-}"; do [[ -n "$o" ]] && { echo "  Daten:        $o  ($(groesse "$o"))"; gefunden=1; }; done
for p in "${projekte[@]:-}"; do [[ -n "$p" ]] && { echo "  Projektordner: $p  ($(groesse "$p"))"; gefunden=1; }; done
for p in "${pakete[@]:-}"; do [[ -n "$p" ]] && { echo "  Paketdatei:   $p  ($(groesse "$p"))"; gefunden=1; }; done
if [[ -d "$daten/voices" ]]; then
  echo
  echo "  Achtung: In $daten/voices liegen deine Stimmaufnahmen (zum Beispiel Lumen2.mp3,"
  echo "  reference.wav, reference.txt). Sie werden mitgelöscht. Wenn du sie behalten willst,"
  echo "  kopiere sie vorher an einen anderen Ort."
fi
if [[ "$gefunden" == 0 ]]; then
  echo "  nichts. Von Lumen Offline Voice ist hier nichts (mehr) vorhanden."
  exit 0
fi
echo
if [[ "$nur_zeigen" == 1 ]]; then
  echo "Es wurde nichts gelöscht (Aufruf mit --zeigen)."
  exit 0
fi

read -r -p "Alles oben Genannte endgültig löschen? Zum Bestätigen ja eingeben: " antwort
[[ "$antwort" == "ja" ]] || { echo "Abgebrochen. Es wurde nichts gelöscht."; exit 0; }
echo

# ---- 2. Löschen
weg() {  # weg <Pfad>: löscht nur, was unter dem Heimverzeichnis liegt
  local pfad="$1"
  case "$pfad" in
    "$HOME"/?*) ;;
    *) echo "  übersprungen (liegt nicht im Heimverzeichnis): $pfad"; return ;;
  esac
  if rm -rf -- "$pfad" 2>/dev/null; then echo "  gelöscht: $pfad"; else echo "  NICHT gelöscht (keine Berechtigung?): $pfad"; fi
}

if [[ -n "$prozesse" ]]; then
  echo "Laufende Lumen-Prozesse beenden …"
  pkill -u "$(id -u)" -f 'lumen-voice|lumen_voice' 2>/dev/null || true
  sleep 1
fi
for d in "${dienste[@]:-}"; do
  [[ -n "$d" ]] || continue
  name="$(basename "$d")"
  systemctl --user stop "$name" >/dev/null 2>&1 || true
  systemctl --user disable "$name" >/dev/null 2>&1 || true
  weg "$d"
done
[[ "${#dienste[@]}" -gt 0 ]] && systemctl --user daemon-reload >/dev/null 2>&1 || true

if [[ -n "$paket" ]]; then
  echo "Paket entfernen (dafür wird dein Passwort gebraucht) …"
  if sudo apt-get remove --purge -y lumen-offline-voice; then echo "  Paket entfernt."; else echo "  Das Paket konnte NICHT entfernt werden. Von Hand: sudo apt remove --purge lumen-offline-voice"; fi
fi

for o in "${orte[@]:-}"; do [[ -n "$o" ]] && weg "$o"; done
for p in "${projekte[@]:-}"; do [[ -n "$p" ]] && weg "$p"; done
for p in "${pakete[@]:-}"; do [[ -n "$p" ]] && weg "$p"; done

# Eine in OSone gewählte lokale oder OpenAI-Stimme zurück auf Ramona.
if grep -q -E '"engine": *"(local|openai)"' "$HOME/.osone/voice.json" 2>/dev/null; then weg "$HOME/.osone/voice.json"; fi

echo
echo "Fertig. OSone und Ramona sind unverändert."
if [[ -f "$hf/token" ]]; then
  echo
  echo "Hinweis: Auf diesem Rechner liegt noch eine Anmeldung bei Hugging Face ($hf/token)."
  echo "Sie gehört nicht zu Lumen und wurde nicht gelöscht. Entfernen: rm \"$hf/token\""
fi
