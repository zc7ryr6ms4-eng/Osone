"""Makes One's own voice from a recording on this computer. Run by OSone's settings:

    make_voice.py <recording> <name>

Prints one JSON line: {"ok": true, "name": ..., "seconds": ...} or {"ok": false, "message": ...}.
The recording is only read; the voice made from it is stored in the user's state folder.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

import server as S


def make(recording: Path, name: str) -> dict:
    if not recording.is_file():
        return {"ok": False, "message": "Die Aufnahme wurde nicht gefunden."}
    S.STATE_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        prompt = Path(tmp) / "prompt.wav"
        try:
            seconds = S.prompt_wav(recording, prompt)
        except Exception as exc:  # noqa: BLE001 - an unreadable file is the user's to fix
            return {"ok": False, "message": f"Die Aufnahme konnte nicht gelesen werden ({str(exc)[:160]})."}
        from pocket_tts import TTSModel, export_model_state

        model = TTSModel.load_model(language=S.LANGUAGE)
        try:
            voice = model.get_state_for_audio_prompt(str(prompt))
        except ValueError as exc:
            return {"ok": False, "terms": True, "message": S.TERMS_HINT, "detail": str(exc)[:300]}
        part = S.VOICE_FILE.with_suffix(".part")
        export_model_state(voice, str(part))
        part.replace(S.VOICE_FILE)
    S.META_FILE.write_text(json.dumps({"name": name, "made": int(time.time()), "seconds": round(seconds, 1)}), encoding="utf-8")
    S.VOICE_FILE.chmod(0o600)
    S.META_FILE.chmod(0o600)
    return {"ok": True, "name": name, "seconds": round(seconds, 1)}


if __name__ == "__main__":
    try:
        result = make(Path(sys.argv[1]).expanduser(), sys.argv[2] if len(sys.argv) > 2 else "Eigene Stimme")
    except Exception as exc:  # noqa: BLE001 - always answer with one line the settings can show
        result = {"ok": False, "message": f"Die Stimme konnte nicht erzeugt werden ({type(exc).__name__}: {str(exc)[:200]})."}
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0 if result.get("ok") else 1)
