"""„Lokale Stimme": a text-to-speech service the user runs on this computer themselves.

Its interface, as the user described it:
    GET  http://127.0.0.1:<port>/health
    POST http://127.0.0.1:<port>/speak   {"text": "..."}   ->   WAV audio (audio/wav)

Nothing leaves this computer: the address is always 127.0.0.1 and only the port can be set. Making
the sound can take long (a large model without a graphics card), so OSone speaks sentence by sentence
and waits for each one. The last WAV file that arrived is kept in the user's state folder.
"""

from __future__ import annotations

import array
import io
import json
import os
import re
import socket
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

HOST = "127.0.0.1"  # fixed: this voice is never asked for anywhere else
DEFAULT_PORT = 8010
# Ports OSone's own services listen on. Port 8000 is OSone's speech server (recognition and Ramona).
TAKEN = {8000: "OSones Sprachdienst", 8787: "OSones Kern", 7880: "OSones Audioverbindung", 7881: "OSones Audioverbindung", 11434: "Ollama", 11435: "OSones Sprachmodell"}
TIMEOUT = float(os.environ.get("OSONE_LOCALVOICE_TIMEOUT", "600") or 600)  # seconds one sentence may take
MAX_TEXT = 4000


class LocalVoiceError(Exception):
    """Carries a sentence the user can read."""


class LocalVoiceStore:
    def __init__(self, state_dir: Path) -> None:
        self.dir = state_dir / "local_voice"
        self.path = state_dir / "local_voice.json"

    def port(self) -> int:
        try:
            port = int(json.loads(self.path.read_text(encoding="utf-8")).get("port"))
        except (OSError, ValueError, TypeError, AttributeError):
            return DEFAULT_PORT
        return port if 1024 <= port <= 65535 and port not in TAKEN else DEFAULT_PORT

    def set_port(self, port: int) -> int:
        if not 1024 <= port <= 65535:
            raise ValueError("Der Port muss zwischen 1024 und 65535 liegen.")
        if port in TAKEN:
            raise ValueError(f"Port {port} gehört zu {TAKEN[port]}. Bitte starte deinen Stimmdienst auf einem anderen Port, zum Beispiel {DEFAULT_PORT}.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"port": port}), encoding="utf-8")
        return port

    def url(self) -> str:
        return f"http://{HOST}:{self.port()}"

    def keep(self, wav: bytes) -> Path:
        """Store the WAV file that just arrived (the last one only)."""
        self.dir.mkdir(parents=True, exist_ok=True)
        target = self.dir / "last.wav"
        part = self.dir / "last.part"
        part.write_bytes(wav)
        part.replace(target)
        return target


def _problem(exc: Exception, url: str, waited: float = TIMEOUT) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        detail = ""
        try:
            detail = exc.read(300).decode("utf-8", "replace").strip()
        except OSError:
            pass
        return f"Die lokale Stimme antwortet mit Fehler {exc.code}." + (f" ({detail[:200]})" if detail else "")
    if isinstance(exc, (TimeoutError, socket.timeout)) or "timed out" in str(exc).lower():
        if waited < 30:
            return f"Die lokale Stimme unter {url} antwortet nicht."
        return f"Die lokale Stimme hat nach {int(waited)} Sekunden noch keinen Ton geliefert."
    return f"Die lokale Stimme ist unter {url} nicht erreichbar. Läuft der Dienst?"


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
    url = store.url()
    try:
        with _open("POST", f"{url}/speak", {"text": text[:MAX_TEXT]}, TIMEOUT) as r:
            wav = r.read()
    except LocalVoiceError:
        raise
    except OSError as exc:
        raise LocalVoiceError(_problem(exc, url)) from exc
    if not wav.startswith(b"RIFF") or wav[8:12] != b"WAVE":
        raise LocalVoiceError("Die lokale Stimme hat keine WAV-Datei geliefert.")
    store.keep(wav)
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
