"""OSone's high-resolution voices: German speech at 48 kHz from a Silero model on this computer.

Speaks the same audio API as the standard speech server, so One's voice worker can be pointed at
either. Listens on 127.0.0.1 only. The model file is fetched once by the setup.
"""

from __future__ import annotations

import io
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

RATE = 48000
MODEL_PATH = Path(os.environ.get("OSONE_HIRES_MODEL", Path.home() / ".osone" / "hires" / "v3_de.pt"))
VOICES = ("eva_k", "hokuspokus", "karlsson", "friedrich", "bernd_ungerer")

_ONES = ["null", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf",
         "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn"]
_TENS = ["", "", "zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig"]


def number_words(n: int) -> str:
    """A whole number below a million in German words (the model reads letters only)."""
    if n < 0:
        return "minus " + number_words(-n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        return (_ONES[ones] + "und" if ones else "") + _TENS[tens]
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        return _ONES[hundreds] + "hundert" + (number_words(rest) if rest else "")
    if n < 1_000_000:
        thousands, rest = divmod(n, 1000)
        return number_words(thousands) + "tausend" + (number_words(rest) if rest else "")
    return " ".join(_ONES[int(d)] for d in str(n))


def _spoken_number(n: int) -> str:
    word = number_words(n)
    return word + "s" if word.endswith("ein") and abs(n) % 100 == 1 else word


def readable(text: str) -> str:
    """Numbers, times and common signs as words, so nothing is skipped when speaking."""
    text = text.replace("°C", " Grad").replace("°", " Grad").replace("%", " Prozent").replace("€", " Euro").replace("&", " und ")
    text = re.sub(r"\b(\d{1,2}):(\d{2})\b", lambda m: f"{_spoken_number(int(m.group(1)))} Uhr" + (f" {_spoken_number(int(m.group(2)))}" if int(m.group(2)) else ""), text)
    text = re.sub(r"(\d+),(\d+)", lambda m: f"{_spoken_number(int(m.group(1)))} Komma {' '.join(_spoken_number(int(d)) for d in m.group(2))}", text)
    text = re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", text)
    text = re.sub(r"-(?=\d)", "minus ", text)
    text = re.sub(r"\d+", lambda m: f" {_spoken_number(int(m.group(0)))} " if len(m.group(0)) < 7 else " " + " ".join(_spoken_number(int(d)) for d in m.group(0)) + " ", text)
    return re.sub(r"\s+", " ", text).strip()


def sentences(text: str, limit: int = 600) -> list[str]:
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


class Speaker:
    """Loads the model on first use and speaks one sentence at a time."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def ready(self) -> bool:
        return self.path.exists()

    def _load(self) -> Any:
        if self._model is None:
            import torch  # heavy; only when speech is first needed

            torch.set_num_threads(max(1, min(6, (os.cpu_count() or 4) - 2)))
            self._model = torch.package.PackageImporter(str(self.path)).load_pickle("tts_models", "model")
            self._model.to(torch.device("cpu"))
        return self._model

    def speak(self, sentence: str, voice: str, speed: float = 1.0) -> bytes:
        """16-bit mono samples at 48 kHz; empty when there is nothing to say."""
        import numpy as np

        rate = "x-slow" if speed <= 0.78 else "slow" if speed < 0.95 else ""
        with self._lock:
            model = self._load()
            try:
                if rate:
                    safe = sentence.replace("&", " und ").replace("<", " ").replace(">", " ")
                    try:
                        audio = model.apply_tts(ssml_text=f'<speak><prosody rate="{rate}">{safe}</prosody></speak>', speaker=voice, sample_rate=RATE)
                    except Exception:  # noqa: BLE001 - a model without this markup still speaks, at its own pace
                        audio = model.apply_tts(text=sentence, speaker=voice, sample_rate=RATE)
                else:
                    audio = model.apply_tts(text=sentence, speaker=voice, sample_rate=RATE)
            except ValueError:  # nothing the model can pronounce (only signs)
                return b""
        samples = audio.numpy()
        peak = float(np.abs(samples).max()) if samples.size else 0.0
        if peak > 0.01:
            samples = samples * (0.89 / peak)  # every sentence equally loud, just below full scale, never clipped
        return (samples.clip(-1, 1) * 32767).astype(np.int16).tobytes()


speaker = Speaker(MODEL_PATH)
app = FastAPI(title="OSone high-resolution voices")


class SpeechRequest(BaseModel):
    input: str
    voice: str = "eva_k"
    model: str = "silero-v3-de"
    response_format: str = "pcm"
    speed: float = 1.0


def pcm_chunks(text: str, voice: str, speed: float = 1.0) -> Iterator[bytes]:
    # A clear breath between sentences; a longer one when reading slowly.
    pause = b"\x00\x00" * int(RATE * (0.38 if speed < 0.95 else 0.22))
    for s in sentences(readable(text)):
        data = speaker.speak(s, voice, speed)
        if data:
            yield data + pause


def as_wav(pcm: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return buf.getvalue()


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": speaker.ready, "rate": RATE}


@app.get("/v1/audio/voices")
def voices() -> dict[str, Any]:
    return {"voices": [{"id": v} for v in VOICES]}


@app.post("/v1/audio/speech")
def speech(req: SpeechRequest) -> Response:
    if not speaker.ready:
        raise HTTPException(503, "The voice model is not installed.")
    if req.voice not in VOICES:
        raise HTTPException(400, "Unknown voice.")
    if len(req.input) > 8000:
        raise HTTPException(400, "Text too long.")
    if req.response_format == "wav":
        return Response(as_wav(b"".join(pcm_chunks(req.input, req.voice, req.speed))), media_type="audio/wav")
    return StreamingResponse(pcm_chunks(req.input, req.voice, req.speed), media_type="audio/pcm")
