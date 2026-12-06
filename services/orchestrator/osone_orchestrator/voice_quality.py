"""The voices One speaks with on this computer: Ramona (Piper, 16 kHz) and, since 1.2.0, Jürgen (Pocket TTS,
24 kHz), and how fast Ramona reads."""

from __future__ import annotations

import io
import json
import os
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

SPEECH_URL = os.environ.get("OSONE_SPEECH_URL", "http://127.0.0.1:8003").rstrip("/")
# How fast Ramona reads; "slow" is the rule since 0.9.2. Measured on 5 December 2026 over eleven sentences,
# twice each: normal 165 to 177 words a minute, 0.75 about 148 (a good tenth longer), 0.6 about 125. Her length
# of speech also varies by several percent from one reading to the next. She is understood best between 0.85
# and 0.75 (93 to 96 % of the letters) and worse below 0.65.
PACES = {"very_slow": 0.6, "slow": 0.75, "normal": 1.0}
DEFAULT_PACE = "slow"
POCKET_URL = os.environ.get("OSONE_POCKET_URL", "http://127.0.0.1:8004").rstrip("/")
# "standard" is Ramona. "pocket" is Jürgen (1.2.0): the German voice that comes with Pocket TTS, spoken by its
# own small service on this computer. He has one pace; the paces above are Ramona's.
ENGINES = ("standard", "pocket")
POCKET_VOICES = {"juergen": "Jürgen"}
POCKET_RATE = 24000
SAMPLE_TEXT = "Hallo, ich bin One. Schön, dass du da bist. Heute wird es regnerisch bei 7 Grad."


class OutputStore:
    """Whether One speaks her answers aloud. On unless switched off in the settings (0.9.7 and 0.9.8 had it
    off by default); off means she listens to the microphone and answers as text in the window."""

    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "output.json"

    def speak(self) -> bool:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return True
        return not (isinstance(data, dict) and data.get("speak") is False)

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
        engine = data.get("engine") if data.get("engine") in ENGINES else "standard"
        voice = ""
        if engine == "pocket":
            voice = data.get("voice") if data.get("voice") in POCKET_VOICES else "juergen"
        return {"engine": str(engine), "voice": str(voice), "pace": str(pace)}

    def set(self, engine: str, voice: str = "", pace: str = "") -> dict[str, str]:
        pace = pace if pace in PACES else self.get()["pace"]
        if engine not in ENGINES:
            raise ValueError("unknown voice")
        if engine == "pocket":
            voice = voice or "juergen"
            if voice not in POCKET_VOICES:
                raise ValueError("unknown voice")
        else:
            voice = ""
        choice = {"engine": engine, "voice": voice, "pace": pace}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(choice), encoding="utf-8")
        return choice


def overview(store: VoiceStore) -> dict[str, Any]:
    ready = pocket_health() is not None
    standard = os.environ.get("OSONE_LOCAL_TTS_VOICE", "ramona").replace("_", " ").title()
    rate = int(os.environ.get("OSONE_LOCAL_TTS_RATE", "16000") or 16000)
    return {
        "ok": True,
        "available": False,  # kept for older windows: there are no 48 kHz voices any more
        "chosen": store.get(),
        "paces": [{"id": "very_slow", "label": "sehr langsam"}, {"id": "slow", "label": "langsam"}, {"id": "normal", "label": "normal"}],
        "standard": {"label": standard, "rate": rate},
        "voices": [
            {"engine": "pocket", "id": key, "label": label, "rate": POCKET_RATE, "ready": ready}
            for key, label in POCKET_VOICES.items()
        ],
    }


def pocket_health(timeout: float = 1.5) -> dict[str, Any] | None:
    """What Jürgen's service says about itself; None when it is not set up or not running."""
    try:
        with urllib.request.urlopen(f"{POCKET_URL}/health", timeout=timeout) as r:  # noqa: S310 - fixed local address
            data = json.loads(r.read())
    except (OSError, ValueError, urllib.error.URLError):
        return None
    return data if isinstance(data, dict) and data.get("ok") else None


def pocket_call(what: str, timeout: float = 60) -> bool:
    """Ask Jürgen's service to load its model ("warm") or to let it go ("rest")."""
    try:
        _post(f"{POCKET_URL}/{what}", {}, timeout)
    except (OSError, ValueError, urllib.error.URLError):
        return False
    return True


def pocket_pcm(text: str, voice: str = "juergen", timeout: float = 120) -> tuple[bytes, int]:
    """The text spoken by Jürgen: raw 16-bit mono samples and their rate."""
    body = {"input": text, "model": "pocket-tts", "voice": voice, "response_format": "pcm"}
    return _post(f"{POCKET_URL}/v1/audio/speech", body, timeout), POCKET_RATE


def wav_bytes(pcm: bytes, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def standard_pcm(text: str, speed: float = PACES[DEFAULT_PACE], timeout: float = 120) -> tuple[bytes, int]:
    """The text spoken by the standard voice on this computer: raw 16-bit mono samples and their rate."""
    rate = int(os.environ.get("OSONE_LOCAL_TTS_RATE", "16000") or 16000)
    body = {
        "input": text,
        "model": os.environ.get("OSONE_LOCAL_TTS_MODEL", "speaches-ai/piper-de_DE-ramona-low"),
        "voice": os.environ.get("OSONE_LOCAL_TTS_VOICE", "ramona"),
        "response_format": "pcm",
        "speed": speed,
    }
    return _post(f"{SPEECH_URL}/v1/audio/speech", body, timeout), rate


def _post(url: str, body: dict[str, Any], timeout: float) -> bytes:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})  # noqa: S310
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed local addresses
        return r.read()


def sample(voice: str, speed: float = PACES[DEFAULT_PACE]) -> bytes | None:
    """A short spoken sample of a voice as a WAV file; None when it cannot speak right now."""
    if voice == "pocket":
        try:
            pcm, rate = pocket_pcm(SAMPLE_TEXT, timeout=90)
        except (OSError, ValueError, urllib.error.URLError):
            return None
        return wav_bytes(pcm, rate) if pcm else None
    if voice != "standard":
        return None
    try:
        # The standard server's streamed WAV has no usable header: take raw samples and write the header here.
        pcm, rate = standard_pcm(SAMPLE_TEXT, speed, 60)
        return wav_bytes(pcm, rate)
    except (OSError, ValueError, urllib.error.URLError):
        return None
