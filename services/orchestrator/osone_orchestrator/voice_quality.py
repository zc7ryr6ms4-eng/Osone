"""Which voice One speaks with: the standard voice (Piper) or a 48 kHz voice (Silero), both on this computer."""

from __future__ import annotations

import io
import json
import os
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

HIRES_URL = os.environ.get("OSONE_HIRES_URL", "http://127.0.0.1:8001").rstrip("/")
SPEECH_URL = os.environ.get("OSONE_SPEECH_URL", "http://127.0.0.1:8000").rstrip("/")
HIRES_VOICES = {
    "eva_k": "Eva",
    "hokuspokus": "Hokuspokus",
    "karlsson": "Karlsson",
    "friedrich": "Friedrich",
    "bernd_ungerer": "Bernd",
}
PACES = {"very_slow": 0.75, "slow": 0.85, "normal": 1.0}  # how fast One reads; "slow" is the rule since 0.9.2
DEFAULT_PACE = "slow"
DEFAULT_VOICE = "eva_k"
SAMPLE_TEXT = "Hallo, ich bin One. Schön, dass du da bist. Heute wird es regnerisch bei 7 Grad."


class OutputStore:
    """Whether One speaks her answers aloud. Off since 0.9.7: she listens to the microphone and answers as
    text in the window. Kept in its own small file so the voice choice stays as it is."""

    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "output.json"

    def speak(self) -> bool:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return bool(isinstance(data, dict) and data.get("speak") is True)

    def set(self, speak: bool) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"speak": bool(speak)}), encoding="utf-8")
        return bool(speak)


class VoiceStore:
    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "voice.json"

    def get(self) -> dict[str, str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        pace = data.get("pace") if data.get("pace") in PACES else DEFAULT_PACE
        if "engine" not in data:
            # Nothing chosen yet: Eva, the voice the recogniser understands best in the build's speech test
            # (about 98 % of the words; the standard voice Ramona about 76 %). One falls back to Ramona by
            # herself while the 48 kHz voice server is not running.
            return {"engine": "hires", "voice": DEFAULT_VOICE, "pace": pace}
        if data.get("engine") == "hires" and data.get("voice") in HIRES_VOICES:
            return {"engine": "hires", "voice": str(data["voice"]), "pace": pace}
        return {"engine": "standard", "voice": "", "pace": pace}

    def set(self, engine: str, voice: str, pace: str = "") -> dict[str, str]:
        pace = pace if pace in PACES else self.get()["pace"]
        if engine == "hires" and voice in HIRES_VOICES:
            choice = {"engine": "hires", "voice": voice, "pace": pace}
        elif engine == "standard":
            choice = {"engine": "standard", "voice": "", "pace": pace}
        else:
            raise ValueError("unknown voice")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(choice), encoding="utf-8")
        return choice


def hires_available() -> bool:
    try:
        with urllib.request.urlopen(f"{HIRES_URL}/health", timeout=1.5) as r:  # noqa: S310 - fixed local address
            return bool(json.loads(r.read()).get("ok"))
    except (OSError, ValueError):
        return False


def overview(store: VoiceStore) -> dict[str, Any]:
    standard = os.environ.get("OSONE_LOCAL_TTS_VOICE", "ramona").replace("_", " ").title()
    rate = int(os.environ.get("OSONE_LOCAL_TTS_RATE", "16000") or 16000)
    available = hires_available()
    chosen = store.get()
    if chosen["engine"] == "hires" and not available:
        chosen = {"engine": "standard", "voice": "", "pace": chosen["pace"]}  # what One really speaks with right now
    return {
        "ok": True,
        "available": available,
        "chosen": chosen,
        "paces": [{"id": "very_slow", "label": "sehr langsam"}, {"id": "slow", "label": "langsam"}, {"id": "normal", "label": "normal"}],
        "standard": {"label": standard, "rate": rate},
        "voices": [{"id": k, "label": v, "rate": 48000} for k, v in HIRES_VOICES.items()],
    }


def _post(url: str, body: dict[str, Any], timeout: float) -> bytes:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})  # noqa: S310
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed local addresses
        return r.read()


def sample(voice: str, speed: float = PACES[DEFAULT_PACE]) -> bytes | None:
    """A short spoken sample as a WAV file; None when that voice cannot speak right now."""
    try:
        if voice in HIRES_VOICES:
            return _post(f"{HIRES_URL}/v1/audio/speech", {"input": SAMPLE_TEXT, "voice": voice, "response_format": "wav", "speed": speed}, 60)
        if voice != "standard":
            return None
        # The standard server's streamed WAV has no usable header: take raw samples and write the header here.
        rate = int(os.environ.get("OSONE_LOCAL_TTS_RATE", "16000") or 16000)
        pcm = _post(
            f"{SPEECH_URL}/v1/audio/speech",
            {
                "input": SAMPLE_TEXT,
                "model": os.environ.get("OSONE_LOCAL_TTS_MODEL", "speaches-ai/piper-de_DE-ramona-low"),
                "voice": os.environ.get("OSONE_LOCAL_TTS_VOICE", "ramona"),
                "response_format": "pcm",
                "speed": speed,
            },
            60,
        )
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm)
        return buf.getvalue()
    except (OSError, ValueError, urllib.error.URLError):
        return None
