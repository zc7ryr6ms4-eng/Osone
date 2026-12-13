"""Async client from the voice worker to the OSone orchestrator."""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

log = logging.getLogger("osone.orch_client")


class OrchestratorClient:
    def __init__(self, base_url: str | None = None, token: str | None = None) -> None:
        self.base_url = (base_url or os.environ.get("ORCHESTRATOR_URL", "http://127.0.0.1:8787")).rstrip("/")
        self.token = token if token is not None else os.environ.get("OSONE_CLIENT_TOKEN", "")
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        self._http = httpx.AsyncClient(base_url=self.base_url, headers=headers, timeout=2.5)

    async def try_action(self, phrase: str) -> dict[str, Any] | None:
        """Zero-LLM deterministic pill/navigation/undo/safety match on the orchestrator."""
        try:
            r = await self._http.post("/osone/actions", json={"phrase": phrase, "source": "voice"})
            if r.is_success:
                data = r.json()
                return data if data.get("matched") else None
        except Exception as exc:  # noqa: BLE001
            log.debug("try_action skipped: %s", exc)
        return None

    async def show_surface(self, surface: str) -> None:
        try:
            await self._http.post("/osone/actions", json={"target": "surface", "action": surface})
        except Exception as exc:  # noqa: BLE001
            log.debug("show_surface skipped: %s", exc)

    async def director_tick(self, latest: str, recent: list[str]) -> dict[str, Any] | None:
        try:
            r = await self._http.post(
                "/osone/director/tick",
                json={"latest": latest, "rolling_transcript": recent[-10:]},
            )
            if r.is_success:
                return r.json()
        except Exception as exc:  # noqa: BLE001
            log.debug("director_tick skipped: %s", exc)
        return None

    async def memories(self) -> list[dict[str, Any]] | None:
        """The memory ledger (what the Gedächtnis screen shows). None when it cannot be read."""
        try:
            r = await self._http.get("/osone/memories", params={"limit": 2000})  # all of them, not only the newest
            if r.is_success:
                return list(r.json().get("items") or [])
        except Exception as exc:  # noqa: BLE001
            log.debug("memories skipped: %s", exc)
        return None

    async def assistant_name(self) -> str | None:
        """The name the user gave the assistant in Einstellungen. None when it cannot be read."""
        try:
            r = await self._http.get("/osone/profile")
            if r.is_success:
                return str(r.json().get("assistant_name") or "").strip() or None
        except Exception as exc:  # noqa: BLE001
            log.debug("assistant_name skipped: %s", exc)
        return None

    async def remember(self, summary: str, category: str) -> bool:
        try:
            r = await self._http.post(
                "/osone/memories", json={"category": category, "summary": summary, "detail": "", "source": "voice"}
            )
            return r.is_success
        except Exception as exc:  # noqa: BLE001
            log.debug("remember skipped: %s", exc)
            return False

    async def find_memories(self, query: str) -> list[dict[str, Any]] | None:
        try:
            r = await self._http.get("/osone/memories", params={"query": query})
            if r.is_success:
                return list(r.json().get("items") or [])
        except Exception as exc:  # noqa: BLE001
            log.debug("find_memories skipped: %s", exc)
        return None

    async def change_memory(self, old: str, new: str) -> dict[str, Any] | None:
        try:
            r = await self._http.post("/osone/memories/rewrite", json={"old": old, "new": new})
            if r.is_success:
                return dict(r.json())
        except Exception as exc:  # noqa: BLE001
            log.debug("change_memory skipped: %s", exc)
        return None

    async def forget_memory(self, memory_id: str) -> bool:
        """Remove one entry for good. Only called when the user asked for exactly this entry to be forgotten."""
        try:
            r = await self._http.post("/osone/memories/forget", json={"memory_id": memory_id, "confirmed": True})
            return r.is_success and bool(r.json().get("deleted"))
        except Exception as exc:  # noqa: BLE001
            log.debug("forget_memory skipped: %s", exc)
            return False

    async def local(
        self, method: str, path: str, *, json: dict[str, Any] | None = None, params: dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        """Apps on this computer (mail, calendar, music, news, Spotify, browser). None when it cannot be reached."""
        try:
            r = await self._http.request(method, f"/osone/local/{path}", json=json, params=params, timeout=30.0)
            if r.is_success:
                return dict(r.json())
            log.warning("local/%s: HTTP %s", path, r.status_code)
        except Exception as exc:  # noqa: BLE001
            log.warning("local/%s failed: %s", path, exc)
        return None

    async def aclose(self) -> None:
        await self._http.aclose()
