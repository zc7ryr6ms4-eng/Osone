"""Local speech for One: recognition from a Speaches server and her voice from Pocket TTS, both on this computer.

Both speak the OpenAI audio API, so LiveKit's OpenAI plugin is pointed at them. One has a single voice
since 2.0.1: Jürgen, spoken by his own small service (Pocket TTS, 24000 Hz, one pace). Two details were found
by testing against real servers:
- ask for raw samples (``pcm``): a streamed ``wav`` has no usable header;
- raw samples arrive at the voice's own rate, so that rate has to be configured.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from livekit.plugins import openai as lk_openai

from .config import _env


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


POCKET_VOICE = "juergen"  # the same name as in the orchestrator's voice_quality
POCKET_RATE = 24000
POCKET_UNIT = "osone-pocket.service"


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


def start_pocket() -> None:
    """Ask systemd to start Jürgen's service. Whatever goes wrong here is found by the next `pocket_ready`."""
    try:
        subprocess.run(["systemctl", "--user", "restart", "--no-block", POCKET_UNIT], capture_output=True, timeout=5, check=False)  # noqa: S603, S607
    except (OSError, subprocess.SubprocessError):
        pass


def voice_ready(wait: float = 12.0) -> bool:
    """Whether One can speak. There is no second voice to fall back on (2.0.1): if Jürgen's service does not
    answer, it is started again and given `wait` seconds. False means: this conversation is answered as text."""
    if pocket_ready():
        return True
    start_pocket()
    until = time.monotonic() + max(0.0, wait)
    while time.monotonic() < until:
        time.sleep(1.0)
        if pocket_ready():
            return True
    return False


def warm_pocket(timeout: float = 60.0) -> bool:
    """Load Jürgen's model now, so that One's first sentence does not wait for it."""
    req = urllib.request.Request(f"{pocket_url()}/warm", data=b"{}", headers={"Content-Type": "application/json"})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed local address
            return r.status == 200
    except (OSError, ValueError):
        return False


@dataclass(frozen=True)
class LocalSpeech:
    url: str
    stt_model: str
    language: str
    vad_turns: bool

    @classmethod
    def from_env(cls) -> LocalSpeech:
        return cls(
            url=_env("OSONE_SPEECH_URL", "http://127.0.0.1:8003").rstrip("/") + "/v1",
            stt_model=_env("OSONE_LOCAL_STT_MODEL", "Systran/faster-whisper-small"),
            language=_env("OSONE_SPEECH_LANGUAGE", "de"),
            # "vad": a pause ends the turn. Anything else keeps LiveKit's turn detector model.
            vad_turns=_env("OSONE_TURN_DETECTION", "vad").lower() == "vad",
        )

    def tts_options(self, *, operator: bool = False, speed: float = 1.0) -> dict[str, Any]:
        """Jürgen, for One and for the operator of the first-run interview alike. He has one pace, so `speed`
        is taken and not used; `operator` is kept for the callers."""
        del operator, speed
        return {
            "model": "pocket-tts",
            "voice": POCKET_VOICE,
            "sample_rate": POCKET_RATE,
            "speed": 1.0,
            "base_url": pocket_url() + "/v1",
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
