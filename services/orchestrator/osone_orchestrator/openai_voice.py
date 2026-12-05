"""An online voice for One from the user's own OpenAI account.

Two ways to speak, chosen in the settings:
- "speech": the Speech API (POST /v1/audio/speech). Simple, but OpenAI shuts its models down on 6 January 2027.
- "realtime": the Realtime API over a WebSocket, which OpenAI names as the way to go from then on. The
  model there is a conversational one that is told to read the given text aloud word for word.

The API key is entered in the settings and kept in the user's state folder, readable only by them; the
window never gets it back. Every sentence One speaks with this voice is sent to OpenAI as text and is
billed to the user's account there.
"""

from __future__ import annotations

import array
import base64
import itertools
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

API = os.environ.get("OSONE_OPENAI_URL", "https://api.openai.com").rstrip("/")
RATE = 24000  # both ways deliver raw 16-bit mono samples at 24 kHz, the format the voice worker plays
VOICES = ("marin", "cedar", "alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer", "verse")
METHODS = ("speech", "realtime")
DEFAULTS = {"voice": "marin", "method": "speech", "speech_model": "gpt-4o-mini-tts", "realtime_model": "gpt-realtime-2.1-mini"}
MAX_TEXT = 4000  # the Speech API takes 4096 characters
READ_ALOUD = (
    "Du bist eine Vorlesestimme. Lies den Text der Nutzernachricht wortwörtlich und vollständig auf Deutsch vor, "
    "ruhig und deutlich. Antworte nicht auf den Text, füge nichts hinzu, lass nichts weg und kommentiere nichts."
)
_VOICE = re.compile(r"[A-Za-z0-9_-]{2,80}")
_MODEL = re.compile(r"[A-Za-z0-9._-]{2,80}")


class OpenAIVoiceError(Exception):
    """Carries a sentence the user can read."""


class OpenAIStore:
    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "openai.json"

    def read(self) -> dict[str, str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        out = {"key": str(data.get("key") or "").strip()}
        for name, default in DEFAULTS.items():
            out[name] = str(data.get(name) or default)
        if out["method"] not in METHODS:
            out["method"] = DEFAULTS["method"]
        return out

    def write(self, *, key: str | None = None, voice: str | None = None, method: str | None = None, speech_model: str | None = None, realtime_model: str | None = None) -> dict[str, str]:
        current = self.read()
        if key is not None:
            current["key"] = key.strip()
        if voice is not None and voice.strip():
            if not _VOICE.fullmatch(voice.strip()):
                raise ValueError("voice")
            current["voice"] = voice.strip()
        if method is not None:
            if method not in METHODS:
                raise ValueError("method")
            current["method"] = method
        for name, value in (("speech_model", speech_model), ("realtime_model", realtime_model)):
            if value is not None and value.strip():
                if not _MODEL.fullmatch(value.strip()):
                    raise ValueError(name)
                current[name] = value.strip()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Private from the start: the file holds the API key.
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(current, f, indent=2)
        os.chmod(self.path, 0o600)
        return current

    def remove(self) -> None:
        self.path.unlink(missing_ok=True)

    def public(self) -> dict[str, Any]:
        """What the window may see: never the key itself."""
        s = self.read()
        return {
            "configured": bool(s["key"]),
            "key_hint": f"…{s['key'][-4:]}" if len(s["key"]) >= 12 else "",
            "voice": s["voice"],
            "method": s["method"],
            "speech_model": s["speech_model"],
            "realtime_model": s["realtime_model"],
            "voices": list(VOICES),
            "ready": bool(s["key"]),
            "rate": RATE,
        }


def _problem(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        detail = ""
        try:
            body = json.loads(exc.read() or b"{}")
            inner = body.get("error") if isinstance(body, dict) else None
            detail = str(inner.get("message") if isinstance(inner, dict) else inner or "")[:200]
        except (OSError, ValueError):
            pass
        tail = f" ({detail})" if detail else ""
        if exc.code == 401:
            return "OpenAI nimmt den Schlüssel nicht an." + tail
        if exc.code == 429:
            return "OpenAI lehnt ab: Guthaben aufgebraucht oder zu viele Anfragen." + tail
        if exc.code in (400, 404):
            return "OpenAI kennt diese Stimme oder dieses Modell nicht (mehr)." + tail
        return f"OpenAI antwortet mit Fehler {exc.code}." + tail
    return "OpenAI ist gerade nicht erreichbar."


def _open(method: str, path: str, key: str, *, body: dict[str, Any] | None = None, timeout: float = 30):
    headers = {"Authorization": f"Bearer {key}", "Accept": "*/*"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{API}{path}", data=data, method=method, headers=headers)  # noqa: S310 - fixed https host
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310


def check(key: str) -> None:
    """Does OpenAI take this key? Raises OpenAIVoiceError with the reason when it does not."""
    if not key:
        raise OpenAIVoiceError("Es ist kein OpenAI-Schlüssel eingetragen.")
    try:
        with _open("GET", "/v1/models", key, timeout=20) as r:
            r.read(256)
    except OSError as exc:
        raise OpenAIVoiceError(_problem(exc)) from exc


def _whole_samples(pieces: Iterator[bytes]) -> Iterator[bytes]:
    rest = b""
    for piece in pieces:
        piece = rest + piece
        cut = len(piece) - (len(piece) % 2)
        rest = piece[cut:]
        if cut:
            yield piece[:cut]


def _speech_chunks(settings: dict[str, str], text: str) -> Iterator[bytes]:
    body = {"model": settings["speech_model"], "voice": settings["voice"], "input": text, "response_format": "pcm"}
    try:
        response = _open("POST", "/v1/audio/speech", settings["key"], body=body, timeout=60)
    except OSError as exc:
        raise OpenAIVoiceError(_problem(exc)) from exc

    def read() -> Iterator[bytes]:
        with response:
            while True:
                try:
                    piece = response.read(4800)
                except OSError:
                    return  # what was said so far stays said
                if not piece:
                    return
                yield piece

    return _whole_samples(read())


def _connect(url: str, key: str):
    """A WebSocket to OpenAI's Realtime API. Its own function so tests can put a stand-in here."""
    from websockets.sync.client import connect

    return connect(url, additional_headers={"Authorization": f"Bearer {key}"}, open_timeout=20, max_size=8 * 1024 * 1024)


def _realtime_chunks(settings: dict[str, str], text: str) -> Iterator[bytes]:
    base = API.replace("https://", "wss://", 1).replace("http://", "ws://", 1)
    url = f"{base}/v1/realtime?{urllib.parse.urlencode({'model': settings['realtime_model']})}"
    try:
        ws = _connect(url, settings["key"])
    except Exception as exc:  # noqa: BLE001 - the library has its own error types; all of them mean "no connection"
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status == 401:
            raise OpenAIVoiceError("OpenAI nimmt den Schlüssel nicht an.") from exc
        if status in (400, 404):
            raise OpenAIVoiceError("OpenAI kennt dieses Realtime-Modell nicht (mehr).") from exc
        raise OpenAIVoiceError("Die Realtime-Verbindung zu OpenAI kam nicht zustande.") from exc
    try:
        session = {
            "type": "realtime",
            "output_modalities": ["audio"],
            "instructions": READ_ALOUD,
            "audio": {"output": {"format": {"type": "audio/pcm", "rate": RATE}, "voice": settings["voice"]}},
        }
        ws.send(json.dumps({"type": "session.update", "session": session}))
        item = {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}
        ws.send(json.dumps({"type": "conversation.item.create", "item": item}))
        ws.send(json.dumps({"type": "response.create"}))
        while True:
            try:
                event = json.loads(ws.recv(timeout=45))
            except Exception as exc:  # noqa: BLE001 - timeout or a closed connection
                raise OpenAIVoiceError("OpenAI hat die Realtime-Verbindung beendet, bevor die Antwort fertig war.") from exc
            kind = str(event.get("type") or "")
            if kind in ("response.output_audio.delta", "response.audio.delta"):
                yield base64.b64decode(event.get("delta") or "")
            elif kind == "error":
                message = str((event.get("error") or {}).get("message") or "")[:200]
                raise OpenAIVoiceError("OpenAI meldet einen Fehler in der Realtime-Verbindung." + (f" ({message})" if message else ""))
            elif kind == "response.done":
                response = event.get("response") or {}
                if response.get("status") in ("failed", "incomplete", "cancelled"):
                    detail = str(((response.get("status_details") or {}).get("error") or {}).get("message") or response.get("status"))[:200]
                    raise OpenAIVoiceError(f"OpenAI hat die Antwort nicht fertig gesprochen ({detail}).")
                return
    finally:
        try:
            ws.close()
        except Exception:  # noqa: BLE001, S110 - closing is best effort
            pass


def speak(settings: dict[str, str], text: str) -> Iterator[bytes]:
    """Raw 16-bit mono samples at 24 kHz, as they arrive. Raises OpenAIVoiceError before the first sample when
    OpenAI cannot speak; a failure after that ends the sound where it is."""
    if not settings.get("key"):
        raise OpenAIVoiceError("Es ist kein OpenAI-Schlüssel eingetragen.")
    text = text[:MAX_TEXT]
    if settings.get("method") != "realtime":
        return _speech_chunks(settings, text)
    chunks = _whole_samples(_realtime_chunks(settings, text))
    try:
        first = next(chunks)
    except StopIteration:
        raise OpenAIVoiceError("OpenAI hat über die Realtime-Verbindung keinen Ton geliefert.") from None

    def rest() -> Iterator[bytes]:
        try:
            yield from chunks
        except OpenAIVoiceError:
            return  # what was said so far stays said

    return itertools.chain([first], rest())


def resample(pcm: bytes, src: int, dst: int = RATE) -> bytes:
    """16-bit mono samples from one rate to another (straight lines between samples); for the local fallback."""
    if src == dst or not pcm:
        return pcm
    a = array.array("h")
    a.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    n = int(len(a) * dst / src)
    out = array.array("h", bytes(2 * n))
    step = src / dst
    last = len(a) - 1
    for i in range(n):
        pos = i * step
        j = int(pos)
        out[i] = int(a[j] + (a[min(j + 1, last)] - a[j]) * (pos - j))
    return out.tobytes()
