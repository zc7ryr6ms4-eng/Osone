"""Which brain One uses: the local model on this computer, or Claude online.

Chosen in the Einstellungen panel and stored next to the profile, readable only by the user
(the file holds the API key). Nothing here is sent anywhere; only the "test" call, which the
user starts, talks to Anthropic.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx

PROVIDERS = ("local", "claude")
DEFAULT_CLAUDE_MODEL = "claude-sonnet-5-5"


class BrainSettingsStore:
    def __init__(self, state_dir: Path) -> None:
        self.path = Path(state_dir) / "brain.json"

    def read(self) -> dict[str, Any]:
        """Stored choice, or the installer's default from the environment when nothing was chosen yet."""
        data: dict[str, Any] = {}
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text())
            except (OSError, ValueError):
                data = {}
        provider = data.get("provider") or os.environ.get("OSONE_BRAIN_PROVIDER", "claude").strip().lower()
        return {
            "provider": provider if provider in PROVIDERS else "local",
            "claude_model": str(data.get("claude_model") or os.environ.get("OSONE_FAST_MODEL", "") or DEFAULT_CLAUDE_MODEL),
            "api_key": str(data.get("api_key") or os.environ.get("ANTHROPIC_API_KEY", "")).strip(),
        }

    def write(self, *, provider: str | None = None, claude_model: str | None = None, api_key: str | None = None) -> dict[str, Any]:
        current = self.read()
        if provider is not None:
            if provider not in PROVIDERS:
                raise ValueError(f"provider must be one of {PROVIDERS}")
            current["provider"] = provider
        if claude_model is not None and claude_model.strip():
            current["claude_model"] = claude_model.strip()
        if api_key is not None:
            current["api_key"] = api_key.strip()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Create the file private from the start: it holds the API key.
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(current, f, indent=2)
        os.chmod(self.path, 0o600)
        return current


def public_view(settings: dict[str, Any]) -> dict[str, Any]:
    """What the interface may see: never the key itself."""
    key = settings.get("api_key") or ""
    return {
        "provider": settings["provider"],
        "claude_model": settings["claude_model"],
        "has_key": bool(key),
        "key_hint": f"…{key[-4:]}" if len(key) >= 8 else "",
    }


async def check_claude(settings: dict[str, Any], client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    """One minimal request to Anthropic with the stored key, started by the user from Einstellungen."""
    key = settings.get("api_key") or ""
    if not key:
        return {"ok": False, "message": "Es ist kein API-Schlüssel gespeichert."}
    own = client is None
    client = client or httpx.AsyncClient(timeout=20.0)
    try:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": settings["claude_model"], "max_tokens": 8, "messages": [{"role": "user", "content": "Hallo"}]},
        )
    except httpx.HTTPError as exc:
        return {"ok": False, "message": f"Keine Verbindung zu Anthropic: {exc}"}
    finally:
        if own:
            await client.aclose()
    if resp.status_code == 200:
        return {"ok": True, "message": f"Verbindung steht. {settings['claude_model']} antwortet."}
    try:
        detail = (resp.json().get("error") or {}).get("message") or ""
    except ValueError:
        detail = ""
    reason = {401: "Der API-Schlüssel wird nicht akzeptiert.", 404: "Dieses Modell gibt es nicht.", 429: "Limit erreicht oder kein Guthaben."}.get(
        resp.status_code, f"Anthropic meldet einen Fehler ({resp.status_code})."
    )
    return {"ok": False, "message": f"{reason} {detail}".strip()}
