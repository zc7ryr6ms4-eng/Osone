"""„Lokale Stimme": a text-to-speech service the user runs on this computer themselves
(their „Lumen Offline Voice", voice Lumen2).

Its interface, as the user described it (the server's own code was not available to check it against):
    GET  http://127.0.0.1:8000/health
    POST http://127.0.0.1:8000/speak   {"text": "..."}   ->   WAV audio (audio/wav)

Nothing leaves this computer: the address is always 127.0.0.1 and only the port can be set. Neither the
text nor the sound is stored by OSone. Making the sound can take long (a large model without a graphics
card), so in a conversation OSone speaks sentence by sentence and waits for each one.
"""

from __future__ import annotations

import array
import io
import json
import logging
import os
import re
import socket
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

log = logging.getLogger("osone.local_voice")
HOST = "127.0.0.1"  # fixed: this voice is never asked for anywhere else
# The one place the service's address is set: this default, OSONE_LOCALVOICE_PORT, or the port in the settings.
DEFAULT_PORT = int(os.environ.get("OSONE_LOCALVOICE_PORT", "8000") or 8000)
DEFAULT_NAME = "Lumen2"
# Ports OSone's own services listen on. OSone's speech server moved from 8000 to 8003 in 0.9.10 to leave
# port 8000 to this service.
TAKEN = {8003: "OSones Sprachdienst", 8787: "OSones Kern", 7880: "OSones Audioverbindung", 7881: "OSones Audioverbindung", 11434: "Ollama", 11435: "OSones Sprachmodell"}
TIMEOUT = float(os.environ.get("OSONE_LOCALVOICE_TIMEOUT", "600") or 600)  # seconds one sentence may take
MAX_TEXT = 4000


class LocalVoiceError(Exception):
    """Carries a sentence the user can read."""


class LocalVoiceStore:
    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "local_voice.json"

    def _read(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def port(self) -> int:
        try:
            port = int(self._read().get("port"))
        except (ValueError, TypeError):
            return DEFAULT_PORT
        return port if 1024 <= port <= 65535 and port not in TAKEN else DEFAULT_PORT

    def name(self) -> str:
        """What the voice is called in the window. The service itself has one voice and takes no name."""
        return " ".join(str(self._read().get("name") or DEFAULT_NAME).split())[:40] or DEFAULT_NAME

    def set_port(self, port: int) -> int:
        if not 1024 <= port <= 65535:
            raise ValueError("Der Port muss zwischen 1024 und 65535 liegen.")
        if port in TAKEN:
            raise ValueError(f"Port {port} gehört zu {TAKEN[port]}. Bitte starte deinen Stimmdienst auf einem anderen Port, zum Beispiel {DEFAULT_PORT}.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({**self._read(), "port": port}), encoding="utf-8")
        return port

    def url(self) -> str:
        return f"http://{HOST}:{self.port()}"


def _problem(exc: Exception, url: str, waited: float = TIMEOUT) -> str:
    """A sentence for the window. What the service itself said goes to the log, not to the window."""
    if isinstance(exc, urllib.error.HTTPError):
        try:
            detail = exc.read(500).decode("utf-8", "replace").strip()
        except OSError:
            detail = ""
        log.warning("the local voice at %s answered %s: %s", url, exc.code, detail)
        if exc.code in (400, 422):
            return f"Die lokale Stimme hat den Text nicht angenommen (Fehler {exc.code})."
        return f"Die lokale Stimme meldet einen Fehler bei der Erzeugung (Fehler {exc.code}). Einzelheiten stehen im Protokoll deines Stimmdienstes."
    if isinstance(exc, (TimeoutError, socket.timeout)) or "timed out" in str(exc).lower():
        if waited < 30:
            return f"Die lokale Stimme unter {url} antwortet nicht."
        return f"Die lokale Stimme hat nach {int(waited)} Sekunden noch keinen Ton geliefert."
    return f"Die lokale Stimme ist unter {url} nicht erreichbar. Läuft der Dienst (lumen-voice)?"


def _open(method: str, url: str, body: dict[str, Any] | None, timeout: float):
    if not url.startswith(f"http://{HOST}:"):
        raise LocalVoiceError("Die lokale Stimme wird nur auf diesem Rechner angesprochen.")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"} if data else {})  # noqa: S310
    # No proxy, no redirect to somewhere else: the request stays on this computer.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    return opener.open(req, timeout=timeout)  # noqa: S310 - fixed local address


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a: Any, **k: Any) -> None:
        return None


def health(store: LocalVoiceStore, timeout: float = 2.0) -> dict[str, Any]:
    """Is the service there? What it says about itself is passed on when it is short JSON."""
    url = store.url()
    try:
        with _open("GET", f"{url}/health", None, timeout) as r:
            raw = r.read(2000)
    except LocalVoiceError as exc:
        return {"up": False, "message": str(exc)}
    except OSError as exc:
        return {"up": False, "message": _problem(exc, url, timeout)}
    try:
        said = json.loads(raw)
    except ValueError:
        said = {}
    detail = ""
    if isinstance(said, dict):
        detail = ", ".join(f"{k}: {v}" for k, v in list(said.items())[:4] if isinstance(v, (str, int, float, bool)))[:160]
    return {"up": True, "message": "Die lokale Stimme ist bereit." + (f" ({detail})" if detail else "")}


def synthesize(store: LocalVoiceStore, text: str) -> bytes:
    """The WAV file for this text from the user's service. Raises LocalVoiceError with a plain sentence."""
    if not text.strip():
        raise LocalVoiceError("Bitte gib einen Text ein.")
    url = store.url()
    try:
        with _open("POST", f"{url}/speak", {"text": text[:MAX_TEXT]}, TIMEOUT) as r:
            wav = r.read()
    except LocalVoiceError:
        raise
    except OSError as exc:
        raise LocalVoiceError(_problem(exc, url)) from exc
    if not wav.startswith(b"RIFF") or wav[8:12] != b"WAVE":
        log.warning("the local voice at %s answered with something that is no WAV file: %r", url, wav[:120])
        raise LocalVoiceError("Die lokale Stimme hat keine WAV-Datei geliefert.")
    return wav


def pcm16_mono(wav: bytes) -> tuple[bytes, int]:
    """The WAV file as 16-bit mono samples and their rate, whatever width and channels it came with."""
    try:
        with wave.open(io.BytesIO(wav)) as w:
            channels, width, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.readframes(w.getnframes())
    except (wave.Error, EOFError) as exc:
        raise LocalVoiceError("Die WAV-Datei der lokalen Stimme lässt sich nicht lesen (nur unkomprimiertes PCM wird verstanden).") from exc
    if width == 2:
        samples = array.array("h")
        samples.frombytes(frames[: len(frames) - (len(frames) % 2)])
    elif width == 1:  # unsigned 8 bit
        samples = array.array("h", ((b - 128) << 8 for b in frames))
    elif width in (3, 4):  # keep the two highest bytes of each little-endian sample
        samples = array.array("h")
        samples.frombytes(b"".join(frames[i + width - 2 : i + width] for i in range(0, len(frames) - width + 1, width)))
    else:
        raise LocalVoiceError("Die WAV-Datei der lokalen Stimme hat ein unbekanntes Format.")
    if channels > 1:
        samples = array.array("h", (sum(samples[i : i + channels]) // channels for i in range(0, len(samples) - channels + 1, channels)))
    return samples.tobytes(), rate


def sentences(text: str, limit: int = 300) -> list[str]:
    """Sentence by sentence, so the first one is heard while the next is being made."""
    out: list[str] = []
    for part in (p.strip() for p in re.split(r"(?<=[.!?…])\s+", text) if p.strip()):
        while len(part) > limit:
            cut = part.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            out.append(part[:cut])
            part = part[cut:].strip()
        if part:
            out.append(part)
    return out
