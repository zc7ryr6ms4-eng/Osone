"""Local speech for One: recognition and voice from a Speaches server on this computer.

Speaches speaks the OpenAI audio API, so LiveKit's OpenAI plugin is pointed at it. Two details
were found by testing against a real server:
- ask for raw samples (``pcm``): its streamed ``wav`` has no usable header;
- raw samples arrive at the voice's own rate, so that rate has to be configured per voice
  (Piper "low" voices are 16000 Hz, "medium" and "high" voices 22050 Hz).
"""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from livekit.plugins import openai as lk_openai

from .config import _env


HIRES_URL = os.environ.get("OSONE_HIRES_URL", "http://127.0.0.1:8001").rstrip("/")
HIRES_VOICES = ("eva_k", "hokuspokus", "karlsson", "friedrich", "bernd_ungerer")
DEFAULT_HIRES_VOICE = "eva_k"


PACES = {"very_slow": 0.75, "slow": 0.85, "normal": 1.0}


def _voice_choice() -> dict[str, Any]:
    path = Path(os.environ.get("OSONE_STATE_DIR", Path.home() / ".osone")) / "voice.json"
    try:
        chosen = json.loads(path.read_text(encoding="utf-8"))
        return chosen if isinstance(chosen, dict) else {}
    except (OSError, ValueError):
        return {}


def listen_pause() -> float:
    """Rule 3: how long a silence has to be before One takes the person's turn as finished (seconds).
    People pause to think in the middle of a sentence, so this is long; OSONE_LISTEN_PAUSE changes it."""
    try:
        pause = float(os.environ.get("OSONE_LISTEN_PAUSE", "1.4") or 1.4)
    except ValueError:
        pause = 1.4
    return max(0.4, min(pause, 4.0))


def reading_speed() -> float:
    """How fast One reads aloud. Slow unless the user chose otherwise: every word has to arrive."""
    return PACES.get(str(_voice_choice().get("pace")), PACES["slow"])


def hires_choice() -> str | None:
    """The 48 kHz voice chosen in the settings, when that voice server is up; otherwise None."""
    chosen = _voice_choice()
    if "engine" not in chosen:
        # Nothing chosen yet: the voice the recogniser understands best in the build's speech test.
        chosen = {"engine": "hires", "voice": DEFAULT_HIRES_VOICE}
    if chosen.get("engine") != "hires" or chosen.get("voice") not in HIRES_VOICES:
        return None
    try:
        with urllib.request.urlopen(f"{HIRES_URL}/health", timeout=1.5) as r:  # noqa: S310 - fixed local address
            if not json.loads(r.read()).get("ok"):
                return None
    except (OSError, ValueError):
        return None  # the standard voice still works
    return str(chosen["voice"])


def eleven_choice() -> bool:
    """True when the ElevenLabs voice is chosen and a key and a voice are stored for it."""
    if _voice_choice().get("engine") != "eleven":
        return False
    path = Path(os.environ.get("OSONE_STATE_DIR", Path.home() / ".osone")) / "eleven.json"
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(stored, dict) and bool(stored.get("key") and stored.get("voice_id"))


@dataclass(frozen=True)
class LocalSpeech:
    enabled: bool
    url: str
    stt_model: str
    language: str
    tts_model: str
    tts_voice: str
    tts_rate: int
    operator_model: str
    operator_voice: str
    operator_rate: int
    vad_turns: bool

    @classmethod
    def from_env(cls) -> LocalSpeech:
        tts_model = _env("OSONE_LOCAL_TTS_MODEL", "speaches-ai/piper-de_DE-ramona-low")
        tts_voice = _env("OSONE_LOCAL_TTS_VOICE", "ramona")
        tts_rate = int(_env("OSONE_LOCAL_TTS_RATE", "16000"))
        return cls(
            enabled=_env("OSONE_SPEECH", "fish").lower() == "local",
            url=_env("OSONE_SPEECH_URL", "http://127.0.0.1:8000").rstrip("/") + "/v1",
            stt_model=_env("OSONE_LOCAL_STT_MODEL", "Systran/faster-whisper-small"),
            language=_env("OSONE_SPEECH_LANGUAGE", "de"),
            tts_model=tts_model,
            tts_voice=tts_voice,
            tts_rate=tts_rate,
            # The installer voice of the first-run interview; defaults to One's voice.
            operator_model=_env("OSONE_LOCAL_OPERATOR_TTS_MODEL", tts_model),
            operator_voice=_env("OSONE_LOCAL_OPERATOR_TTS_VOICE", tts_voice),
            operator_rate=int(_env("OSONE_LOCAL_OPERATOR_TTS_RATE", str(tts_rate))),
            # "vad": a pause ends the turn. Anything else keeps LiveKit's turn detector model.
            vad_turns=_env("OSONE_TURN_DETECTION", "vad").lower() == "vad",
        )

    def tts_options(self, *, operator: bool = False, speed: float = 1.0) -> dict[str, Any]:
        voice = None if operator else hires_choice()
        if not operator:
            speed = reading_speed()  # rule 2: read slowly enough that every word arrives
        if not operator and eleven_choice():
            # Through the orchestrator on this computer: it holds the key, sends the text to ElevenLabs
            # and lets a local voice speak when ElevenLabs cannot.
            return {
                "model": "elevenlabs",
                "voice": "eleven",
                "sample_rate": 24000,
                "speed": 1.0,
                "base_url": os.environ.get("ORCHESTRATOR_URL", "http://127.0.0.1:8787").rstrip("/") + "/osone/eleven/v1",
                "api_key": os.environ.get("OSONE_CLIENT_TOKEN", "") or "local",
                "response_format": "pcm",
            }
        if voice:
            return {
                "model": "silero-v3-de",
                "voice": voice,
                "sample_rate": 48000,
                "speed": speed,
                "base_url": f"{HIRES_URL}/v1",
                "api_key": "local",
                "response_format": "pcm",
            }
        return {
            "model": self.operator_model if operator else self.tts_model,
            "voice": self.operator_voice if operator else self.tts_voice,
            "sample_rate": self.operator_rate if operator else self.tts_rate,
            "speed": speed,
            "base_url": self.url,
            "api_key": "local",
            "response_format": "pcm",
        }

    def stt_options(self) -> dict[str, Any]:
        return {
            "model": self.stt_model,
            "language": self.language,
            "base_url": self.url,
            "api_key": "local",
            "use_realtime": False,
        }

    def tts(self, *, operator: bool = False, speed: float = 1.0) -> lk_openai.TTS:
        return lk_openai.TTS(**self.tts_options(operator=operator, speed=speed))

    def stt(self) -> lk_openai.STT:
        return lk_openai.STT(**self.stt_options())

    def placeholder_llm(self, brain_settings: Any) -> lk_openai.LLM:
        """The session needs an LLM object; One's words come from Brain, so this is never asked."""
        return lk_openai.LLM.with_ollama(
            model=brain_settings.local_model, base_url=f"{brain_settings.local_url}/v1"
        )
