"""An online voice for One from the user's own ElevenLabs account.

The API key is entered in the settings and kept in the user's state folder, readable only by
them; the window never gets it back. Every sentence One speaks with this voice is sent to
ElevenLabs as text and counts against the user's quota there.
"""

from __future__ import annotations

import array
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

API = os.environ.get("OSONE_ELEVEN_URL", "https://api.elevenlabs.io").rstrip("/")
RATE = 24000  # asked for as raw samples ("pcm_24000"), the format the voice worker plays
DEFAULT_MODEL = "eleven_multilingual_v2"
MAX_TEXT = 5000
_ID = re.compile(r"[A-Za-z0-9_-]{6,64}")


class ElevenError(Exception):
    """Carries a sentence the user can read."""


class ElevenStore:
    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "eleven.json"

    def read(self) -> dict[str, str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        return {
            "key": str(data.get("key") or "").strip(),
            "voice_id": str(data.get("voice_id") or ""),
            "voice_name": str(data.get("voice_name") or ""),
            "model": str(data.get("model") or DEFAULT_MODEL),
        }

    def write(self, *, key: str | None = None, voice_id: str | None = None, voice_name: str | None = None, model: str | None = None) -> dict[str, str]:
        current = self.read()
        if key is not None:
            current["key"] = key.strip()
        if voice_id is not None:
            if voice_id and not _ID.fullmatch(voice_id):
                raise ValueError("voice id")
            current["voice_id"] = voice_id
            current["voice_name"] = " ".join((voice_name or "").split())[:60]
        if model is not None and model.strip():
            if not _ID.fullmatch(model.strip()):
                raise ValueError("model")
            current["model"] = model.strip()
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
            "voice_id": s["voice_id"],
            "voice_name": s["voice_name"],
            "model": s["model"],
            "ready": bool(s["key"] and s["voice_id"]),
            "rate": RATE,
        }


def _problem(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        detail = ""
        try:
            body = json.loads(exc.read() or b"{}")
            inner = body.get("detail") if isinstance(body, dict) else None
            detail = str(inner.get("message") if isinstance(inner, dict) else inner or "")[:200]
        except (OSError, ValueError):
            pass
        if exc.code == 401:
            return "ElevenLabs nimmt den Schlüssel nicht an." + (f" ({detail})" if detail else "")
        if exc.code in (402, 429):
            return "ElevenLabs lehnt ab: Kontingent aufgebraucht oder zu viele Anfragen." + (f" ({detail})" if detail else "")
        if exc.code == 404:
            return "ElevenLabs kennt diese Stimme nicht (mehr)."
        return f"ElevenLabs antwortet mit Fehler {exc.code}." + (f" ({detail})" if detail else "")
    return "ElevenLabs ist gerade nicht erreichbar."


def _open(method: str, path: str, key: str, *, query: dict[str, str] | None = None, body: dict[str, Any] | None = None, timeout: float = 30):
    url = f"{API}{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
    headers = {"xi-api-key": key, "Accept": "*/*"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)  # noqa: S310 - fixed https host
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310


def _json(method: str, path: str, key: str, **kw: Any) -> Any:
    if not key:
        raise ElevenError("Es ist kein ElevenLabs-Schlüssel eingetragen.")
    try:
        with _open(method, path, key, **kw) as r:
            return json.loads(r.read())
    except (OSError, ValueError) as exc:
        raise ElevenError(_problem(exc)) from exc


def voices(key: str) -> list[dict[str, str]]:
    """The voices of the account, the user's own first."""
    found: list[dict[str, str]] = []
    token = ""
    for _ in range(5):
        query = {"page_size": "100", "include_total_count": "false"}
        if token:
            query["next_page_token"] = token
        page = _json("GET", "/v2/voices", key, query=query)
        for v in page.get("voices") or []:
            if isinstance(v, dict) and _ID.fullmatch(str(v.get("voice_id") or "")):
                found.append({"id": str(v["voice_id"]), "name": str(v.get("name") or v["voice_id"])[:60], "category": str(v.get("category") or "")})
        token = str(page.get("next_page_token") or "")
        if not page.get("has_more") or not token:
            break
    own = ("cloned", "professional", "generated")
    return sorted(found, key=lambda v: (v["category"] not in own, v["name"].casefold()))


def models(key: str) -> list[dict[str, str]]:
    data = _json("GET", "/v1/models", key)
    out = []
    for m in data if isinstance(data, list) else []:
        if isinstance(m, dict) and m.get("can_do_text_to_speech") and _ID.fullmatch(str(m.get("model_id") or "")):
            out.append({"id": str(m["model_id"]), "name": str(m.get("name") or m["model_id"])[:60]})
    return out


def speak(settings: dict[str, str], text: str) -> Iterator[bytes]:
    """Raw 16-bit mono samples at 24 kHz, as they arrive. Raises ElevenError before the first sample when it fails."""
    if not (settings.get("key") and _ID.fullmatch(settings.get("voice_id") or "")):
        raise ElevenError("Schlüssel oder Stimme für ElevenLabs fehlen.")
    try:
        response = _open(
            "POST",
            f"/v1/text-to-speech/{settings['voice_id']}/stream",
            settings["key"],
            query={"output_format": f"pcm_{RATE}"},
            body={"text": text[:MAX_TEXT], "model_id": settings.get("model") or DEFAULT_MODEL},
            timeout=45,
        )
    except OSError as exc:
        raise ElevenError(_problem(exc)) from exc

    def chunks() -> Iterator[bytes]:
        rest = b""
        with response:
            while True:
                try:
                    piece = response.read(4800)
                except OSError:
                    break  # what was said so far stays said
                if not piece:
                    break
                piece = rest + piece
                cut = len(piece) - (len(piece) % 2)  # whole samples only
                rest = piece[cut:]
                if cut:
                    yield piece[:cut]

    return chunks()


def resample(pcm: bytes, src: int, dst: int = RATE) -> bytes:
    """16-bit mono samples from one rate to another (straight lines between samples); for the local fallback."""
    if src == dst or not pcm:
        return pcm
    a = array.array("h")
    a.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    if src == 2 * dst:
        return a[::2].tobytes()
    n = int(len(a) * dst / src)
    out = array.array("h", bytes(2 * n))
    step = src / dst
    last = len(a) - 1
    for i in range(n):
        pos = i * step
        j = int(pos)
        frac = pos - j
        out[i] = int(a[j] + (a[min(j + 1, last)] - a[j]) * frac)
    return out.tobytes()
