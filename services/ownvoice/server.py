"""OSone's own voice: German speech in a voice taken from a recording, made on this computer.

The engine is Pocket TTS (Kyutai). The recording and the voice made from it stay in the user's
state folder on this computer; neither is part of the package. Speaks the same audio API as the
other speech servers, so One's voice worker can be pointed at it. Listens on 127.0.0.1 only.
"""

from __future__ import annotations

import io
import json
import os
import re
import threading
import wave
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

STATE_DIR = Path(os.environ.get("OSONE_OWNVOICE_DIR", Path.home() / ".osone" / "ownvoice"))
VOICE_FILE = STATE_DIR / "voice.safetensors"
META_FILE = STATE_DIR / "meta.json"
LANGUAGE = os.environ.get("OSONE_OWNVOICE_LANGUAGE", "german")
PROMPT_SECONDS = float(os.environ.get("OSONE_OWNVOICE_SECONDS", "30") or 30)
# Explains the one step only the user can take; shown in the settings when the engine refuses.
TERMS_HINT = (
    "Die Stimme konnte nicht erzeugt werden: Der Hersteller gibt das Nachbilden einer Stimme erst frei, wenn du "
    "auf huggingface.co/kyutai/pocket-tts die Bedingungen bestätigt und dich auf diesem Rechner angemeldet hast "
    "(im Terminal: uvx hf auth login)."
)


def sentences(text: str, limit: int = 400) -> list[str]:
    """Split into sentences, so the first one can be heard while the next is being made."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?…:;])\s+", text) if p.strip()]
    out: list[str] = []
    for p in parts:
        while len(p) > limit:
            cut = p.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            out.append(p[:cut])
            p = p[cut:].strip()
        if p:
            out.append(p)
    return out


def prompt_wav(recording: Path, target: Path, seconds: float = PROMPT_SECONDS) -> float:
    """Write the first `seconds` of speech of `recording` as a mono WAV file; returns its length in seconds.
    A voice needs only a short stretch of clean speech; a long recording would only cost time and memory."""
    import numpy as np
    import soundfile as sf

    with sf.SoundFile(str(recording)) as f:
        rate = f.samplerate
        data = f.read(int(rate * (seconds + 60)), dtype="float32", always_2d=True)
    mono = data.mean(axis=1)
    loud = np.flatnonzero(np.abs(mono) > 0.02)  # skip the silence before the first word
    start = max(int(loud[0]) - rate // 10, 0) if loud.size else 0
    cut = mono[start : start + int(rate * seconds)]
    if cut.size < rate * 3:
        raise ValueError("Die Aufnahme enthält weniger als drei Sekunden Sprache.")
    peak = float(np.abs(cut).max())
    if peak > 0.01:
        cut = cut * (0.89 / peak)
    sf.write(str(target), cut, rate, subtype="PCM_16")
    return cut.size / rate


def read_meta() -> dict[str, Any]:
    try:
        meta = json.loads(META_FILE.read_text(encoding="utf-8"))
        return meta if isinstance(meta, dict) else {}
    except (OSError, ValueError):
        return {}


class Speaker:
    """Loads the engine and the stored voice once and speaks one sentence at a time."""

    def __init__(self) -> None:
        self._model: Any = None
        self._voice: Any = None
        self._lock = threading.Lock()
        self.error = ""

    @property
    def source(self) -> str:
        """The stored voice, or (for the build's test only) a voice from the engine's own catalogue."""
        if VOICE_FILE.exists():
            return str(VOICE_FILE)
        return os.environ.get("OSONE_OWNVOICE_CATALOGUE", "")

    @property
    def ready(self) -> bool:
        return bool(self.source) and not self.error

    @property
    def rate(self) -> int:
        return int(getattr(self._model, "sample_rate", 24000) or 24000)

    def load(self) -> None:
        with self._lock:
            if self._voice is not None or not self.source:
                return
            try:
                import torch
                from pocket_tts import TTSModel

                torch.set_num_threads(max(1, min(6, (os.cpu_count() or 4) - 2)))
                self._model = TTSModel.load_model(language=LANGUAGE)
                self._voice = self._model.get_state_for_audio_prompt(self.source)
            except Exception as exc:  # noqa: BLE001 - reported through /health instead of crashing the service
                self.error = f"{type(exc).__name__}: {exc}"[:300]

    def speak(self, sentence: str) -> bytes:
        """16-bit mono samples at the engine's rate; empty when there is nothing to say."""
        import numpy as np

        self.load()
        if self._voice is None:
            return b""
        if not re.search(r"\w", sentence):
            return b""
        with self._lock:
            samples = self._model.generate_audio(self._voice, sentence).detach().cpu().numpy().astype("float32").reshape(-1)
        peak = float(np.abs(samples).max()) if samples.size else 0.0
        if peak > 0.01:
            samples = samples * (0.89 / peak)  # every sentence equally loud, never clipped
        return (samples.clip(-1, 1) * 32767).astype(np.int16).tobytes()


speaker = Speaker()
app = FastAPI(title="OSone own voice")


@app.on_event("startup")
def _warm_up() -> None:
    threading.Thread(target=speaker.load, daemon=True).start()  # the first sentence should not wait for the model


class SpeechRequest(BaseModel):
    input: str
    voice: str = "own"
    model: str = "pocket-tts"
    response_format: str = "pcm"
    speed: float = 1.0


def pcm_chunks(text: str) -> Iterator[bytes]:
    pause = b"\x00\x00" * int(speaker.rate * 0.3)
    for s in sentences(text):
        data = speaker.speak(s)
        if data:
            yield data + pause


def as_wav(pcm: bytes, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": speaker.ready, "loaded": speaker._voice is not None, "rate": speaker.rate, "name": read_meta().get("name", ""), "error": speaker.error}


@app.post("/v1/audio/speech")
def speech(req: SpeechRequest) -> Response:
    if not speaker.ready:
        raise HTTPException(503, "The own voice is not set up.")
    if len(req.input) > 8000:
        raise HTTPException(400, "Text too long.")
    if req.response_format == "wav":
        return Response(as_wav(b"".join(pcm_chunks(req.input)), speaker.rate), media_type="audio/wav")
    return StreamingResponse(pcm_chunks(req.input), media_type="audio/pcm")
