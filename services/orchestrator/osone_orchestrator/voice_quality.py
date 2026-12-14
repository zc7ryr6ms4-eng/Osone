"""The voice One speaks with on this computer: Jürgen (Pocket TTS, 24 kHz, one pace). Since 2.0.1 he is the
only one; the earlier standard voice (16 kHz) and its reading paces are gone."""

from __future__ import annotations

import io
import json
import os
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

POCKET_URL = os.environ.get("OSONE_POCKET_URL", "http://127.0.0.1:8004").rstrip("/")
# "pocket" is Jürgen: the German voice that comes with Pocket TTS, spoken by its own small service on this
# computer. No recording of a person is involved.
ENGINES = ("pocket",)
POCKET_VOICES = {"juergen": "Jürgen"}
POCKET_RATE = 24000
CHOSEN = {"engine": "pocket", "voice": "juergen"}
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
    """The voice in use. There is one, so nothing is read from `voice.json` any more; whatever an older
    version stored there (the earlier standard voice, a pace, a voice that no longer exists) counts as Jürgen."""

    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "voice.json"

    def get(self) -> dict[str, str]:
        return dict(CHOSEN)

    def set(self, engine: str, voice: str = "") -> dict[str, str]:
        if engine not in ENGINES or (voice or "juergen") not in POCKET_VOICES:
            raise ValueError("unknown voice")
        return dict(CHOSEN)


def overview(store: VoiceStore) -> dict[str, Any]:
    ready = pocket_health() is not None
    return {
        "ok": True,
        "chosen": store.get(),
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


def _post(url: str, body: dict[str, Any], timeout: float) -> bytes:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})  # noqa: S310
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed local addresses
        return r.read()


def sample(voice: str = "pocket") -> bytes | None:
    """A short spoken sample of Jürgen as a WAV file; None when he cannot speak right now."""
    if voice != "pocket":
        return None
    try:
        pcm, rate = pocket_pcm(SAMPLE_TEXT, timeout=90)
    except (OSError, ValueError, urllib.error.URLError):
        return None
    return wav_bytes(pcm, rate) if pcm else None
