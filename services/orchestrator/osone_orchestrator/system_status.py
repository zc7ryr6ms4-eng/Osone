"""What the Einstellungen panel shows: are Ollama, the language model, speech and audio there?

Only local services on this computer are asked; nothing here goes to the internet.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

import httpx


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


async def _get(client: httpx.AsyncClient, url: str) -> httpx.Response | None:
    try:
        return await client.get(url)
    except httpx.HTTPError:
        return None


async def collect_status(client: httpx.AsyncClient | None = None, *, model: str = "", ollama_url: str = "") -> dict[str, Any]:
    """`model` and `ollama_url`: the local model chosen in Einstellungen; without them the installer's."""
    ollama_url = (ollama_url or _env("OSONE_LOCAL_LLM_URL", "http://127.0.0.1:11434")).rstrip("/")
    model = model or _env("OSONE_LOCAL_LLM_MODEL", "qwen3.5:4b")
    speech_url = _env("OSONE_SPEECH_URL", "http://127.0.0.1:8003").rstrip("/")
    livekit_ws = _env("LIVEKIT_URL")
    livekit_http = livekit_ws.replace("wss://", "https://").replace("ws://", "http://")

    own = client is None
    client = client or httpx.AsyncClient(timeout=httpx.Timeout(2.0, connect=1.0))
    try:
        version, tags, loaded, speech, livekit = await asyncio.gather(
            _get(client, f"{ollama_url}/api/version"),
            _get(client, f"{ollama_url}/api/tags"),
            _get(client, f"{ollama_url}/api/ps"),
            _get(client, f"{speech_url}/health"),
            _get(client, livekit_http) if livekit_http else asyncio.sleep(0, result=None),
        )
    finally:
        if own:
            await client.aclose()

    def names(resp: httpx.Response | None) -> list[str]:
        try:
            return [str(m.get("name")) for m in (resp.json().get("models") or [])] if resp is not None and resp.is_success else []
        except ValueError:
            return []

    ollama_ok = version is not None and version.is_success
    try:
        ollama_version = version.json().get("version") if ollama_ok else None
    except ValueError:
        ollama_version = None
    return {
        "brain_provider": _env("OSONE_BRAIN_PROVIDER", "claude"),
        "ollama": {
            "url": ollama_url,
            "reachable": ollama_ok,
            "version": ollama_version,
            "kind": "eigenes" if ollama_url.endswith(":11435") else "vorhandenes",
        },
        "model": {"name": model, "installed": model in names(tags), "loaded": model in names(loaded)},
        "speech": {
            "url": speech_url,
            "enabled": _env("OSONE_SPEECH", "fish") == "local",
            "reachable": speech is not None and speech.is_success,
            "voice": _env("OSONE_LOCAL_TTS_VOICE"),
            "stt_model": _env("OSONE_LOCAL_STT_MODEL"),
        },
        "livekit": {"url": livekit_ws, "reachable": livekit is not None and livekit.is_success},
    }
