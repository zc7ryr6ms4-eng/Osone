"""Jürgen: a second voice for One, spoken by Pocket TTS (Kyutai) on this computer.

A small server on 127.0.0.1 that answers the OpenAI speech call (``POST /v1/audio/speech``) with raw
16-bit mono samples, the way the voice worker and the settings already ask Ramona's server. Nothing leaves
the computer: the model (about 220 MB) is fetched once at set-up into this service's own folder.

Measured on 6 December 2026 with pocket-tts 4.0.1 on the four processor cores of the test machine: model
loaded in 4 s, the first sound after 0.2 s, speech made twice as fast as it is spoken, 99.5 % of ten test
sentences understood by the recogniser; about 1.15 GB of memory while the model is loaded.
That is why the model is only loaded when Jürgen is the chosen voice or is asked to speak, and is let go
again when Ramona is chosen (``POST /rest``).
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

LANGUAGE = os.environ.get("OSONE_POCKET_LANGUAGE", "german")
VOICES = {"juergen": "Jürgen"}  # the German voice that comes with the model; no recording of a person is used
RATE = 24000
MAX_CHARS = 4000
# He speaks quietly: over the ten test sentences the loudest sample lay between 0.19 and 0.48 of full scale.
# Raised by this factor (0.27 to 0.67) and never beyond full scale.
GAIN = float(os.environ.get("OSONE_POCKET_GAIN", "1.4") or 1.4)

app = FastAPI(title="OSone Pocket TTS")
_load = threading.Lock()   # one load at a time
_speak = threading.Lock()  # one sentence at a time: the model is not made for two at once
_engine: dict[str, Any] = {"model": None, "states": {}, "error": ""}
_current: list[threading.Event] = []  # the stop switch of the sentence being spoken


class Speech(BaseModel):
    input: str
    voice: str = "juergen"
    model: str = ""
    response_format: str = "pcm"
    speed: float = 1.0  # taken and ignored: this voice has one pace


def _model() -> Any:
    with _load:
        if _engine["model"] is None:
            from pocket_tts import TTSModel  # heavy (torch): only when the voice is really used

            try:
                _engine["model"] = TTSModel.load_model(language=LANGUAGE)
                _engine["error"] = ""
            except Exception as err:  # noqa: BLE001 - whatever stops the load is shown in /health
                _engine["error"] = f"{type(err).__name__}: {err}"[:300]
                raise
        return _engine["model"]


def _state(voice: str) -> Any:
    model = _model()
    with _load:
        if voice not in _engine["states"]:
            _engine["states"][voice] = model.get_state_for_audio_prompt(voice)
        return _engine["states"][voice]


def pcm16(chunk: Any) -> bytes:
    """Samples between -1 and 1 as 16-bit little-endian bytes."""
    import numpy as np

    data = chunk.detach().cpu().numpy() if hasattr(chunk, "detach") else np.asarray(chunk)
    return (np.clip(data.reshape(-1) * GAIN, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


async def _stream(text: str, voice: str, stop: threading.Event) -> AsyncIterator[bytes]:
    """The sentence as it is being spoken. The speaking happens in a thread of its own that holds the lock;
    this side only hands the samples on. So a listener who goes away in the middle (One is interrupted) can
    never keep the lock: seen in the first trial, where the sentence after a cut-off one waited for ever."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[bytes | None] = asyncio.Queue()

    def produce() -> None:
        try:
            with _speak:
                if stop.is_set():
                    return
                model, state = _model(), _state(voice)
                for chunk in model.generate_audio_stream(state, text, stop=stop):
                    if stop.is_set():
                        break
                    loop.call_soon_threadsafe(queue.put_nowait, pcm16(chunk))
        except Exception as err:  # noqa: BLE001 - kept for /health; the listener gets what was spoken so far
            _engine["error"] = f"{type(err).__name__}: {err}"[:300]
        finally:
            stop.set()
            if stop in _current:
                _current.remove(stop)
            loop.call_soon_threadsafe(queue.put_nowait, None)

    threading.Thread(target=produce, daemon=True).start()
    try:
        while (data := await queue.get()) is not None:
            yield data
    finally:
        stop.set()  # the listener went away or the sentence is over: the speaking stops with the next piece


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "loaded": _engine["model"] is not None,
        "error": _engine["error"],
        "rate": RATE,
        "language": LANGUAGE,
        "voices": [{"id": key, "label": label} for key, label in VOICES.items()],
    }


@app.post("/v1/audio/speech")
def speech(req: Speech) -> StreamingResponse:
    text = " ".join(req.input.split())[:MAX_CHARS]
    if not text:
        raise HTTPException(400, "Kein Text.")
    if req.voice not in VOICES:
        raise HTTPException(404, "Diese Stimme gibt es nicht.")
    if req.response_format != "pcm":
        raise HTTPException(400, "Nur rohe Samples (pcm).")
    try:
        _state(req.voice)  # a load that fails is answered as an error, not as silence
    except Exception:  # noqa: BLE001
        raise HTTPException(503, "Die Stimme konnte nicht geladen werden: " + _engine["error"]) from None
    for old in list(_current):
        old.set()  # One was interrupted: the sentence before this one stops
    stop = threading.Event()
    _current.append(stop)
    return StreamingResponse(_stream(text, req.voice, stop), media_type="audio/pcm", headers={"X-Sample-Rate": str(RATE)})


@app.post("/warm")
def warm() -> dict[str, Any]:
    """Load the model and the voice now, so that the first sentence does not wait for it."""
    try:
        _state("juergen")
    except Exception:  # noqa: BLE001
        raise HTTPException(503, _engine["error"]) from None
    return {"ok": True, "loaded": True}


@app.post("/rest")
def rest() -> dict[str, Any]:
    """Let the model go (about 1.15 GB of memory) while another voice is chosen."""
    for old in list(_current):
        old.set()
    with _speak, _load:
        _engine["model"] = None
        _engine["states"] = {}
    import gc

    gc.collect()
    return {"ok": True, "loaded": False}


def chosen() -> bool:
    path = Path(os.environ.get("OSONE_STATE_DIR", Path.home() / ".osone")) / "voice.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("engine") == "pocket"


@app.on_event("startup")
def _start() -> None:
    if chosen():  # Jürgen is One's voice: be ready before the first sentence
        threading.Thread(target=lambda: _try(warm), daemon=True).start()


def _try(call: Any) -> None:
    try:
        call()
    except Exception:  # noqa: BLE001 - the reason is kept for /health
        pass
