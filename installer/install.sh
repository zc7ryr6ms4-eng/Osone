#!/usr/bin/env bash
# OSone setup for one user account. It ships inside the .deb (/opt/OSone/resources/setup) and is
# run by the app's guided first start, or directly:  bash /opt/OSone/resources/setup/install.sh
# Sets up the services with their Python environments, a generated client token, and the local
# AI: Ollama with a language model, the Speaches speech server with German recognition and
# One's voice, and a LiveKit server for the audio connection. Everything is installed into the
# user's home, needs no password, runs on this computer, and runs only while the app is open.
# Safe to run again: existing settings in .env are kept.
set -euo pipefail

SRC="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"
PREFIX="${OSONE_HOME:-$HOME/.local/share/osone}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/osone"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
LOG_DIR="$PREFIX/logs"

# Local AI choices (override by setting the variable before running the setup).
LOCAL_AI="${OSONE_LOCAL_AI:-1}"
LLM_MODEL="${OSONE_LOCAL_LLM_MODEL:-qwen3.5:4b}"
LLM_FALLBACK="qwen3.5:4b"   # used when the chosen model cannot be loaded
STT_MODEL="${OSONE_LOCAL_STT_MODEL:-Systran/faster-whisper-small}"
TTS_MODEL="${OSONE_LOCAL_TTS_MODEL:-speaches-ai/piper-de_DE-ramona-low}"

say()  { printf '\n\033[1;38;5;209m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mHinweis:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31mFehler:\033[0m %s\n' "$*" >&2; exit 1; }

[[ "$(id -u)" -ne 0 ]] || die "Bitte als normaler Benutzer starten, nicht mit sudo."
[[ "$(uname -s)" == "Linux" ]] || die "Diese Einrichtung läuft nur unter Linux."
[[ "$(uname -m)" == "x86_64" ]] || die "Es wird ein 64-Bit-PC (x86_64) benötigt."
if [[ -r /etc/os-release ]]; then
  . /etc/os-release
  [[ "${ID:-}" == "ubuntu" ]] || warn "Getestet ist nur Ubuntu; gefunden: ${PRETTY_NAME:-unbekannt}. Es geht trotzdem weiter."
fi
[[ -d "$SRC/app/services" ]] || die "Der Inhalt der Einrichtung fehlt ($SRC/app)."
for tool in curl git ffmpeg python3 tar; do
  command -v "$tool" >/dev/null 2>&1 || die "Das Programm '$tool' fehlt. Es kommt mit dem OSone-Paket; sonst: sudo apt install curl git ffmpeg python3 zstd"
done

say "Dienste nach $PREFIX kopieren"
mkdir -p "$PREFIX"
cp -a "$SRC/app/." "$PREFIX/"

# Note what this setup adds to the computer, so the uninstaller removes exactly that and nothing
# that was here before. Written once; later runs only add downloaded models.
MANIFEST="$PREFIX/.installed"
note() { grep -q -x -F "$1" "$MANIFEST" 2>/dev/null || echo "$1" >> "$MANIFEST"; }
first_setup=0
[[ -f "$MANIFEST" ]] || first_setup=1

say "Python-Werkzeug uv bereitstellen"
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  [[ "$first_setup" == 1 ]] && note "UV_BY_OSONE=1"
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

get_env() { sed -n "s/^$1=//p" "$ENV_FILE" | head -n1 | sed 's/[[:space:]]*#.*$//' | tr -d "\"' "; }
set_env() {
  if grep -q "^$1=" "$ENV_FILE"; then
    sed -i "s|^$1=.*|$1=$2|" "$ENV_FILE"
  else
    printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"
  fi
}

# Since 2.0.0 One thinks only with the language model on this computer. What an earlier version kept for
# other models goes: their keys and switches in the .env, the stored API key and the switch of the Muse tab.
other_models='ANTHROPIC_API_KEY|GOOGLE_API_KEY|HERMES_[A-Z_]*|FISH_[A-Z0-9_]*|TYPESAFE_API_KEY|JEV_[A-Z_]*|OSONE_FAST_[A-Z_]*'
other_models+='|OSONE_BRAIN_PROVIDER|OSONE_BRAIN_TOKEN|BRAIN_PUBLIC_URL|OSONE_VOICE_ENGINE|OSONE_SPEECH|OSONE_SESSION_KEY|ORGO_[A-Z_]*'
if grep -Eq "^[[:space:]]*#?[[:space:]]*($other_models)=" "$ENV_FILE"; then
  sed -i -E "/^[[:space:]]*#?[[:space:]]*($other_models)=/d" "$ENV_FILE"
  echo "    Einstellungen und Schlüssel anderer KI-Modelle aus früheren Versionen wurden entfernt."
fi
rm -f "$HOME/.osone/brain.json" "$HOME/.osone/muse.json"
if dpkg -s osone-muse >/dev/null 2>&1; then
  warn "Das Paket osone-muse aus Version 1.5.0 ist noch installiert. Entfernen: sudo apt purge osone-muse"
fi

token="$(get_env OSONE_CLIENT_TOKEN)"
if [[ -z "$token" ]]; then
  token="$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  set_env OSONE_CLIENT_TOKEN "$token"
fi
mkdir -p "$CONFIG_DIR" "$UNIT_DIR" "$LOG_DIR"
( umask 077; printf 'OSONE_ORCHESTRATOR_URL=http://127.0.0.1:8787\nOSONE_CLIENT_TOKEN=%s\n' "$token" > "$CONFIG_DIR/desktop.env" )

HAVE_SYSTEMD=0
systemctl --user show-environment >/dev/null 2>&1 && HAVE_SYSTEMD=1

# service <name> <description> <working dir> <command...>: a systemd user service that the app
# starts and stops; without a user session (containers) the command is started directly instead.
SERVICE_ENV=()   # KEY=value entries for the next service() call
service() {
  local name="$1" desc="$2" dir="$3"; shift 3
  local env_lines="" kv
  for kv in "${SERVICE_ENV[@]}"; do env_lines+="Environment=$kv"$'\n'; done
  cat > "$UNIT_DIR/$name.service" <<UNIT
[Unit]
Description=$desc

[Service]
WorkingDirectory=$dir
${env_lines}ExecStart=$*
Restart=on-failure
RestartSec=4

[Install]
WantedBy=default.target
UNIT
  if [[ "$HAVE_SYSTEMD" == 1 ]]; then
    systemctl --user daemon-reload
    # Not started at login: the app starts the services when it opens and stops them when it quits.
    systemctl --user disable "$name.service" >/dev/null 2>&1 || true
    systemctl --user restart "$name.service"
  else
    pkill -f -- "$1 $2" >/dev/null 2>&1 || true
    ( cd "$dir" && nohup env "${SERVICE_ENV[@]}" "$@" > "$LOG_DIR/$name.log" 2>&1 & )
  fi
  SERVICE_ENV=()
}

wait_for() {  # wait_for <url> <seconds>
  for _ in $(seq 1 "$2"); do curl -fsS "$1" >/dev/null 2>&1 && return 0; sleep 1; done
  return 1
}

speech_ok=0; llm_ok=0; livekit_ok=0; pocket_ok=0; ollama_kind=""; LLM_ERROR=""
if [[ "$LOCAL_AI" == "1" ]]; then
  say "Lokales Sprachmodell: $LLM_MODEL über Ollama"
  # Which Ollama? An Ollama that is already installed is reused when it is running, already has
  # the model and really answers (so OSone acts as a pure update and downloads nothing). Otherwise
  # OSone brings its own: in the user's home, on its own port, with its own model folder.
  # OSONE_OLLAMA=system forces the installed one (loads the model if missing), =own forces the own one.
  OLLAMA_MODE="${OSONE_OLLAMA:-auto}"
  SYSTEM_URL="http://127.0.0.1:11434"
  OLLAMA_URL=""
  ollama_kind=""

  llm_answers() {  # llm_answers <url> <model>: one real request; a broken install shows up here
    local answer
    answer="$(curl -sS --max-time 300 "$1/api/generate" \
      -d "{\"model\": \"$2\", \"prompt\": \"Sag Hallo.\", \"stream\": false, \"think\": false, \"options\": {\"num_predict\": 8}}" 2>&1 || true)"
    if python3 -c 'import json, sys; d = json.loads(sys.argv[1]); sys.exit(0 if "response" in d and not d.get("error") else 1)' "$answer" 2>/dev/null; then
      return 0
    fi
    LLM_ERROR="${answer:0:300}"
    return 1
  }
  has_model() {  # has_model <url> <model>
    curl -fsS "$1/api/tags" 2>/dev/null | python3 -c 'import json, sys; sys.exit(0 if any(m.get("name") == sys.argv[1] for m in json.load(sys.stdin).get("models", [])) else 1)' "$2" 2>/dev/null
  }

  if [[ "$OLLAMA_MODE" != "own" ]] && command -v ollama >/dev/null 2>&1 && wait_for "$SYSTEM_URL/api/version" 3; then
    if [[ "$OLLAMA_MODE" == "system" ]] && ! has_model "$SYSTEM_URL" "$LLM_MODEL"; then
      OLLAMA_HOST=127.0.0.1:11434 ollama pull "$LLM_MODEL" || true
    fi
    if has_model "$SYSTEM_URL" "$LLM_MODEL"; then
      echo "Vorhandenes Ollama mit $LLM_MODEL gefunden; teste es mit einer Anfrage …"
      if llm_answers "$SYSTEM_URL" "$LLM_MODEL"; then
        OLLAMA_URL="$SYSTEM_URL"; ollama_kind="vorhandenes Ollama"; llm_ok=1
      else
        warn "Das vorhandene Ollama antwortet nicht ($LLM_ERROR)."
      fi
    fi
  fi
  if [[ "$llm_ok" == 1 ]]; then
    # The own server is not needed (any more).
    systemctl --user stop osone-ollama.service >/dev/null 2>&1 || true
    rm -f "$UNIT_DIR/osone-ollama.service"
  elif [[ "$OLLAMA_MODE" == "system" ]]; then
    warn "OSONE_OLLAMA=system: es wird kein eigenes Ollama eingerichtet."
  else
    OLLAMA_DIR="$PREFIX/ollama"
    OLLAMA_BIN="$OLLAMA_DIR/bin/ollama"
    OLLAMA_URL="http://127.0.0.1:11435"; ollama_kind="eigenes Ollama"
    export OLLAMA_HOST=127.0.0.1:11435
    if [[ ! -x "$OLLAMA_BIN" || ! -e "$OLLAMA_DIR/lib/ollama" ]]; then
      note "OLLAMA_BY_OSONE=1"
      [[ -d "$HOME/.ollama" ]] || note "OLLAMA_HOME_BY_OSONE=1"
      mkdir -p "$OLLAMA_DIR"
      echo "Lade Ollama …"
      if curl -fsSL https://ollama.com/download/ollama-linux-amd64.tar.zst -o "$OLLAMA_DIR/ollama.tar.zst"; then
        tar --zstd -xf "$OLLAMA_DIR/ollama.tar.zst" -C "$OLLAMA_DIR" || true
      elif curl -fsSL https://ollama.com/download/ollama-linux-amd64.tgz -o "$OLLAMA_DIR/ollama.tgz"; then
        tar -xzf "$OLLAMA_DIR/ollama.tgz" -C "$OLLAMA_DIR" || true
      fi
      rm -f "$OLLAMA_DIR"/ollama.tar.zst "$OLLAMA_DIR"/ollama.tgz
    fi
    if [[ -x "$OLLAMA_BIN" ]]; then
      SERVICE_ENV=("OLLAMA_HOST=127.0.0.1:11435" "OLLAMA_MODELS=$OLLAMA_DIR/models")
      service osone-ollama "OSone language model server (Ollama on 127.0.0.1:11435)" "$PREFIX" "$OLLAMA_BIN" serve
    fi
    if [[ -x "$OLLAMA_BIN" ]] && wait_for "$OLLAMA_URL/api/version" 40; then
      pulled=0
      if has_model "$OLLAMA_URL" "$LLM_MODEL" || "$OLLAMA_BIN" pull "$LLM_MODEL"; then
        pulled=1
      elif [[ "$LLM_MODEL" != "$LLM_FALLBACK" ]] && "$OLLAMA_BIN" pull "$LLM_FALLBACK"; then
        warn "$LLM_MODEL ließ sich nicht laden; stattdessen wird $LLM_FALLBACK verwendet."
        LLM_MODEL="$LLM_FALLBACK"
        pulled=1
      fi
      if [[ "$pulled" == 1 ]]; then
        echo "Teste das Sprachmodell mit einer Anfrage …"
        if llm_answers "$OLLAMA_URL" "$LLM_MODEL"; then
          llm_ok=1
        else
          warn "Das Sprachmodell antwortet nicht: $LLM_ERROR"
        fi
      fi
    fi
    unset OLLAMA_HOST
  fi
  [[ "$llm_ok" == 1 ]] || warn "Das Sprachmodell $LLM_MODEL konnte nicht geladen werden."

  # 0.9.6 took the own voice of 0.9.4 out again: remove its service, its programs (about 1 GB), the voice
  # that was made and the engine's downloaded files. The recording it was made from is not touched.
  if [[ -e "$UNIT_DIR/osone-ownvoice.service" || -d "$PREFIX/ownvoice" || -d "$HOME/.osone/ownvoice" ]]; then
    say "Eigene Stimme aus 0.9.4 entfernen"
    systemctl --user stop osone-ownvoice.service >/dev/null 2>&1 || true
    systemctl --user disable osone-ownvoice.service >/dev/null 2>&1 || true
    rm -f "$UNIT_DIR/osone-ownvoice.service"
    systemctl --user daemon-reload >/dev/null 2>&1 || true
    rm -rf "$PREFIX/ownvoice" "$PREFIX/services/ownvoice" "$HOME/.osone/ownvoice"
  fi
  # The engine's downloaded files go in any case: with them in the model folder the speech server answers
  # its list of voices with an error, and the setup stopped there (seen on the user's computer, 0.9.7).
  rm -rf "${HF_HOME:-$HOME/.cache/huggingface}"/hub/models--kyutai--pocket-tts* "${HF_HOME:-$HOME/.cache/huggingface}"/hub/models--kyutai--tts-voices 2>/dev/null || true
  # A voice choice the program no longer knows goes back to "nothing chosen".
  if grep -q '"engine": *"own"' "$HOME/.osone/voice.json" 2>/dev/null; then rm -f "$HOME/.osone/voice.json"; fi

  say "Lokale Sprache: Speaches (Erkennung und Stimme)"
  SPEACHES_DIR="$PREFIX/speaches"
  if [[ ! -d "$SPEACHES_DIR/.git" ]]; then
    git clone --depth 1 https://github.com/speaches-ai/speaches.git "$SPEACHES_DIR"
  fi
  (
    cd "$SPEACHES_DIR"
    uv python install
    [[ -d .venv ]] || uv venv
    uv sync
    # The pinned ctranslate2 asks for an executable stack, which current Ubuntu kernels refuse.
    uv pip install -U ctranslate2
  )
  # Port 8003 since 0.9.10 (it was 8000): port 8000 is left to the user's own voice service („Lokale Stimme").
  service osone-speech "OSone speech server (Speaches on 127.0.0.1:8003)" "$SPEACHES_DIR" \
    "$SPEACHES_DIR/.venv/bin/uvicorn" --factory --host 127.0.0.1 --port 8003 speaches.main:create_app
  tts_voice=""; tts_rate=""
  if wait_for http://127.0.0.1:8003/health 120; then
    export SPEACHES_BASE_URL=http://127.0.0.1:8003
    note "HF_MODEL=$STT_MODEL"
    note "HF_MODEL=$TTS_MODEL"
    uvx speaches-cli model download "$STT_MODEL" >/dev/null
    before="$(curl -fsS http://127.0.0.1:8003/v1/audio/voices || echo '{}')"
    uvx speaches-cli model download "$TTS_MODEL" >/dev/null
    # Voice name: the one this model added (or the name inside the model id); sample rate: from a test sentence.
    tts_voice="$( (curl -fsS http://127.0.0.1:8003/v1/audio/voices || echo '{}') | BEFORE="$before" MODEL="$TTS_MODEL" python3 -c '
import json, os, re, sys
try:
    now = [v["id"] for v in json.load(sys.stdin).get("voices", [])]
except ValueError:
    now = []  # the server could not list its voices; the name inside the model id still serves
try:
    old = {v["id"] for v in json.loads(os.environ["BEFORE"]).get("voices", [])}
except ValueError:
    old = set()
new = [v for v in now if v not in old]
m = re.search(r"piper-[a-z]{2}_[A-Z]{2}-(.+)-(?:x_low|low|medium|high)$", os.environ["MODEL"])
guess = m.group(1) if m else ""
print(new[0] if new else guess if (guess in now or not now) else now[0])
')"
    if [[ -n "$tts_voice" ]]; then
      curl -fsS http://127.0.0.1:8003/v1/audio/speech -H "Content-Type: application/json" -o "$LOG_DIR/voice-test.wav" \
        --data "{\"input\": \"Hallo, ich bin One.\", \"model\": \"$TTS_MODEL\", \"voice\": \"$tts_voice\", \"response_format\": \"wav\"}" || true
      tts_rate="$(python3 -c 'import sys, wave; print(wave.open(sys.argv[1]).getframerate())' "$LOG_DIR/voice-test.wav" 2>/dev/null || true)"
    fi
    [[ -n "$tts_voice" && -n "$tts_rate" ]] && speech_ok=1
  fi
  [[ "$speech_ok" == 1 ]] || warn "Der Sprachdienst ist nicht bereit. Protokoll: $LOG_DIR/osone-speech.log bzw. journalctl --user -u osone-speech"

  # 0.9.9: Ramona is the only voice on this computer. The 48 kHz voices (0.9.0 to 0.9.8) are taken off:
  # their service, their programs (about 1 GB) and their model file.
  if [[ -e "$UNIT_DIR/osone-hires.service" || -d "$PREFIX/hires" || -d "$HOME/.osone/hires" ]]; then
    say "High-Res-Stimmen entfernen"
    systemctl --user stop osone-hires.service >/dev/null 2>&1 || true
    systemctl --user disable osone-hires.service >/dev/null 2>&1 || true
    rm -f "$UNIT_DIR/osone-hires.service"
    systemctl --user daemon-reload >/dev/null 2>&1 || true
    rm -rf "$PREFIX/hires" "$PREFIX/services/hires" "$HOME/.osone/hires"
  fi
  # 0.9.11: the OpenAI voice and the connection to a local voice service are taken out again. Their settings go,
  # the stored OpenAI key with them.
  rm -rf "$HOME/.osone/openai.json" "$HOME/.osone/local_voice.json" "$HOME/.osone/local_voice"
  # A choice of a voice that no longer exists goes back to "nothing chosen", which is Ramona. The pace is kept.
  if grep -q -E '"engine": *"(hires|openai|local|eleven|own)"' "$HOME/.osone/voice.json" 2>/dev/null; then
    python3 - "$HOME/.osone/voice.json" <<'PY' || rm -f "$HOME/.osone/voice.json"
import json, sys
path = sys.argv[1]
data = json.load(open(path))
json.dump({"engine": "standard", "voice": "", "pace": data.get("pace", "slow")}, open(path, "w"))
PY
  fi

  # 1.2.0: Jürgen, a second voice to choose in the settings. Pocket TTS (Kyutai) speaks him on this computer,
  # from its own small service on port 8004. No recording of a person is involved: the voice comes with the
  # model. About 1 GB of programs and 220 MB of model. The model goes into this service's own folder, not
  # into the shared one: there its files made the speech server fail to list its voices (0.9.7, see above).
  # If anything here fails, OSone is still set up: One speaks as Ramona and the settings say so.
  say "Zweite Stimme: Jürgen (Pocket TTS, rund 1,2 GB)"
  POCKET_DIR="$PREFIX/pocket"
  mkdir -p "$POCKET_DIR"
  if (
    cd "$POCKET_DIR" &&
    { [[ -x .venv/bin/python ]] || uv venv --python 3.12 .venv; } &&
    uv pip install --python .venv/bin/python "pocket-tts>=4,<5" "uvicorn>=0.30" "fastapi>=0.110" \
      --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match
  ) > "$LOG_DIR/pocket-install.log" 2>&1; then
    SERVICE_ENV=("HF_HOME=$POCKET_DIR/hf" "OSONE_POCKET_LANGUAGE=german")
    service osone-pocket "OSone second voice (Pocket TTS on 127.0.0.1:8004)" "$PREFIX/services/pocket" \
      "$POCKET_DIR/.venv/bin/uvicorn" osone_pocket:app --host 127.0.0.1 --port 8004
    # Loading the voice once fetches the model; a sentence shows that he really speaks.
    if wait_for http://127.0.0.1:8004/health 90 && curl -fsS -m 900 -X POST http://127.0.0.1:8004/warm >/dev/null \
      && curl -fsS -m 300 http://127.0.0.1:8004/v1/audio/speech -H "Content-Type: application/json" -o "$LOG_DIR/voice-test-juergen.pcm" \
        --data '{"input": "Hallo, ich bin One.", "voice": "juergen", "response_format": "pcm"}' \
      && [[ "$(stat -c %s "$LOG_DIR/voice-test-juergen.pcm" 2>/dev/null || echo 0)" -gt 20000 ]]; then
      pocket_ok=1
      # His model stays in memory (about 1.15 GB) only while he is the chosen voice.
      grep -q '"engine": *"pocket"' "$HOME/.osone/voice.json" 2>/dev/null || curl -fsS -m 30 -X POST http://127.0.0.1:8004/rest >/dev/null || true
    fi
  fi
  if [[ "$pocket_ok" != 1 ]]; then
    warn "Die zweite Stimme (Jürgen) ist nicht eingerichtet; One spricht als Ramona. Protokoll: $LOG_DIR/pocket-install.log bzw. $LOG_DIR/osone-pocket.log"
    systemctl --user stop osone-pocket.service >/dev/null 2>&1 || true
    rm -f "$UNIT_DIR/osone-pocket.service"
    systemctl --user daemon-reload >/dev/null 2>&1 || true
  fi

  say "Audioverbindung: LiveKit-Server"
  LIVEKIT_BIN="$(command -v livekit-server || true)"
  if [[ -z "$LIVEKIT_BIN" ]]; then
    LIVEKIT_BIN="$PREFIX/livekit/livekit-server"
    if [[ ! -x "$LIVEKIT_BIN" ]]; then
      mkdir -p "$PREFIX/livekit"
      tag="$(curl -fsSL https://api.github.com/repos/livekit/livekit/releases/latest 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin)["tag_name"])' 2>/dev/null || true)"
      if [[ -z "$tag" ]]; then
        # GitHub's API turns anonymous callers away at times (error 403). The releases page itself says where
        # "latest" points to, without that limit.
        tag="$(curl -fsSLI -o /dev/null -w '%{url_effective}' https://github.com/livekit/livekit/releases/latest 2>/dev/null | sed -n 's#.*/releases/tag/##p' || true)"
      fi
      if [[ -n "$tag" ]]; then
        echo "Lade LiveKit-Server $tag …"
        curl -fsSL "https://github.com/livekit/livekit/releases/download/$tag/livekit_${tag#v}_linux_amd64.tar.gz" \
          | tar -xz -C "$PREFIX/livekit" livekit-server || true
      fi
    fi
  fi
  if [[ -x "$LIVEKIT_BIN" ]]; then
    service osone-livekit "OSone audio connection (LiveKit on 127.0.0.1:7880)" "$PREFIX" \
      "$LIVEKIT_BIN" --dev --bind 127.0.0.1
    wait_for http://127.0.0.1:7880 30 && livekit_ok=1
  fi
  [[ "$livekit_ok" == 1 ]] || warn "Der LiveKit-Server läuft nicht."

  # Point One at the services on this computer.
  if [[ "$llm_ok" == 1 ]]; then
    set_env OSONE_LOCAL_LLM_URL "$OLLAMA_URL"
    set_env OSONE_LOCAL_LLM_MODEL "$LLM_MODEL"
  fi
  if [[ "$speech_ok" == 1 ]]; then
    set_env OSONE_SPEECH_URL http://127.0.0.1:8003
    set_env OSONE_SPEECH_LANGUAGE de
    set_env OSONE_LOCAL_STT_MODEL "$STT_MODEL"
    set_env OSONE_LOCAL_TTS_MODEL "$TTS_MODEL"
    set_env OSONE_LOCAL_TTS_VOICE "$tts_voice"
    set_env OSONE_LOCAL_TTS_RATE "$tts_rate"
    set_env OSONE_TURN_DETECTION vad
  fi
  if [[ "$livekit_ok" == 1 ]]; then
    set_env LIVEKIT_URL ws://127.0.0.1:7880
    set_env LIVEKIT_API_KEY devkey
    set_env LIVEKIT_API_SECRET secret
  fi
fi

say "OSone-Dienste starten"
service osone-orchestrator "OSone orchestrator (state bus on 127.0.0.1:8787)" "$PREFIX/services/orchestrator" \
  "$PREFIX/services/orchestrator/.venv/bin/uvicorn" osone_orchestrator.app:app --host 127.0.0.1 --port 8787
started=0
wait_for http://127.0.0.1:8787/health 30 && started=1
[[ "$started" == 1 ]] || warn "Der Orchestrator antwortet nicht. Protokoll: $LOG_DIR/osone-orchestrator.log bzw. journalctl --user -u osone-orchestrator"

voice_on=0
if [[ "${OSONE_SKIP_VOICE:-0}" != "1" && "$llm_ok$speech_ok$livekit_ok" == "111" ]]; then
  (cd "$PREFIX/services/voice" && .venv/bin/python -m osone_voice.worker download-files) || warn "Zusatzdateien für den Voice-Dienst konnten nicht geladen werden."
  service osone-voice "OSone voice worker (One listens and speaks)" "$PREFIX/services/voice" \
    "$PREFIX/services/voice/.venv/bin/python" -m osone_voice.worker start
  voice_on=1
fi

state() { [[ "$1" == 1 ]] && echo "bereit" || echo "NICHT bereit"; }
cat <<DONE

OSone ist installiert. (Version $(cut -d' ' -f1 "$SRC/VERSION" 2>/dev/null || echo unbekannt))

  App starten:        Anwendungsmenü → "OSone"   (oder im Terminal: osone)
  Nur Oberfläche:     OSONE_PREVIEW=home osone
  Einstellungen:      $ENV_FILE

  Orchestrator:       $(state "$started")
  Sprachmodell:       $(state "$llm_ok")  ($LLM_MODEL, ${ollama_kind:-kein Ollama})
  Sprache:            $(state "$speech_ok")  (Stimme: ${tts_voice:-?})
  Zweite Stimme:      $([[ "$pocket_ok" == 1 ]] && echo "bereit  (Jürgen, in den Einstellungen wählbar)" || echo "nicht eingerichtet  (One spricht als Ramona)")
  Audioverbindung:    $(state "$livekit_ok")
  One hört zu:        $([[ "$voice_on" == 1 ]] && echo "ja, der Voice-Dienst läuft" || echo "nein")

Alles läuft auf diesem Rechner, und nur solange OSone geöffnet ist: Beim Beenden der App
werden Sprachmodell, Sprachdienst und die übrigen Dienste gestoppt.
Hintergrundarbeit (Hermes-Agent) ist noch nicht eingerichtet.

Alles wieder entfernen:  bash $SRC/uninstall.sh
DONE

if [[ "$started" != 1 ]] || [[ "$LOCAL_AI" == "1" && "$llm_ok$speech_ok$livekit_ok" != "111" ]]; then
  exit 1
fi
# Remember which app version this account is set up for; the app asks again after an update.
[[ -f "$SRC/VERSION" ]] && cp "$SRC/VERSION" "$PREFIX/.setup-version"
exit 0
