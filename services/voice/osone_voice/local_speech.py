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


PACES = {"very_slow": 0.6, "slow": 0.75, "normal": 1.0}  # the same values as in the orchestrator's voice_quality


def _voice_choice() -> dict[str, Any]:
    path = Path(os.environ.get("OSONE_STATE_DIR", Path.home() / ".osone")) / "voice.json"
    try:
        chosen = json.loads(path.read_text(encoding="utf-8"))
        return chosen if isinstance(chosen, dict) else {}
    except (OSError, ValueError):
        return {}


def speak_aloud() -> bool:
    """Whether One speaks her answers aloud (settings). On unless switched off: off means she answers as text only."""
    path = Path(os.environ.get("OSONE_STATE_DIR", Path.home() / ".osone")) / "output.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return not (isinstance(data, dict) and data.get("speak") is False)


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


STOP_WORD = "/stopp"  # sent by the window's "Stopp" button: One stops speaking, nothing else happens


def turn_options(vad_turns: bool, detector: Any = None) -> dict[str, Any]:
    """How turns are taken. Rule 2 of 1.3.0: One speaks her whole answer, sentence after sentence. A sound in
    the room, or her own voice coming back through the microphone, no longer stops or pauses her in the
    middle; what the microphone hears while she speaks is not kept. The person stops her with the "Stopp"
    button or by writing to her. OSONE_INTERRUPT=voice brings back stopping by voice."""
    by_voice = _env("OSONE_INTERRUPT", "button").lower() == "voice"
    return {
        "turn_detection": "vad" if vad_turns else detector,
        "interruption": {"enabled": by_voice, "discard_audio_if_uninterruptible": True},
    }


def interrupt_now(sess: Any) -> Any:
    """Stop One's speech on the program's or the person's own order (typed text, the "Stopp" button), also
    while sounds from the microphone cannot stop her."""
    try:
        return sess.interrupt(force=True)
    except TypeError:  # a LiveKit version without `force`
        return sess.interrupt()


POCKET_VOICES = ("juergen",)  # the same names as in the orchestrator's voice_quality
POCKET_RATE = 24000


def pocket_url() -> str:
    return os.environ.get("OSONE_POCKET_URL", "http://127.0.0.1:8004").rstrip("/")


def pocket_ready(timeout: float = 1.0) -> bool:
    """Whether Jürgen's service (Pocket TTS on this computer) answers right now."""
    try:
        with urllib.request.urlopen(f"{pocket_url()}/health", timeout=timeout) as r:  # noqa: S310 - fixed local address
            data = json.loads(r.read())
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("ok") is True


def pocket_choice() -> str:
    """The Pocket TTS voice chosen in the settings ("juergen"), or "" when One speaks as Ramona."""
    chosen = _voice_choice()
    if chosen.get("engine") != "pocket":
        return ""
    voice = str(chosen.get("voice") or "juergen")
    return voice if voice in POCKET_VOICES else "juergen"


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
            url=_env("OSONE_SPEECH_URL", "http://127.0.0.1:8003").rstrip("/") + "/v1",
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
        if not operator:
            speed = reading_speed()  # rule 2: read slowly enough that every word arrives
            voice = pocket_choice()
            # Jürgen (1.2.0) speaks from his own service on this computer. If it does not answer, One speaks as
            # Ramona rather than staying silent. He has one pace; the pace of the settings is Ramona's.
            if voice and pocket_ready():
                return {
                    "model": "pocket-tts",
                    "voice": voice,
                    "sample_rate": POCKET_RATE,
                    "speed": 1.0,
                    "base_url": pocket_url() + "/v1",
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
