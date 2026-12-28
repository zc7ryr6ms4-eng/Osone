"""Realtime OSone State Hub: WebSocket /osone/events broadcast, PendingAction bus, Cua tunnel."""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

from .store import OsoneStore
from .vault import VaultLocked

log = logging.getLogger("osone.bus")

BOUNDED_CUA_MANIFEST: dict[str, Any] = {
    "version": "3",
    "mode": "bounded",
    "desktop": {"display": False},
    "allowedApps": ["Files", "Text Editor", "Calendar", "Firefox", "Google Chrome", "Document Viewer", "Rhythmbox"],
    "allowedPaths": ["~/Desktop", "~/Documents", "~/Downloads"],
    "blockedApps": ["Terminal", "Console", "Passwords and Keys", "Settings", "1Password", "Bitwarden"],
    "telemetryEnabled": False,
}


@dataclass
class PendingAction:
    id: str
    source: str  # "cua" | "memory"
    title: str
    summaryLines: list[str]
    stakes: str  # "forget" | "computer"
    options: list[dict[str, str]]  # [{"phrase": "...", "choice": "..."}]
    meta: dict[str, Any] = field(default_factory=dict)
    createdAt: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "title": self.title,
            "summaryLines": self.summaryLines,
            "stakes": self.stakes,
            "options": self.options,
            "createdAt": self.createdAt,
        }


class StateHub:
    """Canonical live UI state shared across all connected desktop clients and services."""

    def __init__(self, store: OsoneStore) -> None:
        self.store = store
        self.clients: set[WebSocket] = set()
        self.active_surface: str = "conversation"
        self.pending_actions: dict[str, PendingAction] = {}
        self.action_waiters: dict[str, asyncio.Future[str]] = {}
        self.remembered_shimmer: dict[str, Any] | None = None

        # Cua Driver outbound tunnel state (user's Ubuntu computer)
        self.cua_ws: WebSocket | None = None
        self.cua_status: str = "disconnected"
        self.cua_manifest: dict[str, Any] = dict(BOUNDED_CUA_MANIFEST)
        self.cua_pending_calls: dict[str, asyncio.Future[dict[str, Any]]] = {}

    def current_pending_action(self) -> PendingAction | None:
        if not self.pending_actions:
            return None
        # Highest stakes first, else oldest pending.
        return min(self.pending_actions.values(), key=lambda p: (p.stakes != "forget", p.createdAt))

    def visible_pills(self) -> list[dict[str, Any]]:
        pills: list[dict[str, Any]] = []
        pending = self.current_pending_action()
        if pending:
            for opt in pending.options:
                pills.append(
                    {
                        "phrase": opt["phrase"],
                        "target": "approval",
                        "action": opt["choice"],
                        "payload": {"action_id": pending.id, "choice": opt["choice"]},
                    }
                )
        if self.active_surface in ("her_computer", "inbox_cascade"):
            pills.append({"phrase": "Zurück zum Gespräch", "aliases": ["zurück"], "target": "surface", "action": "conversation"})
        if self.active_surface == "your_computer":
            pills.append({"phrase": "Ich übernehme", "target": "cua", "action": "revoke"})
        return pills

    def _memories(self) -> dict[str, Any]:
        """While the keyring is locked the entries are left out, so the window keeps what it has."""
        try:
            return {"memories": self.store.list_memories(limit=60), "memoryLocked": ""}
        except VaultLocked as exc:
            return {"memoryLocked": str(exc)}

    def snapshot(self) -> dict[str, Any]:
        pending = self.current_pending_action()
        shimmer = self.remembered_shimmer
        if shimmer and time.time() - shimmer.get("at", 0) > 6.0:
            self.remembered_shimmer = None
            shimmer = None
        return {
            "type": "snapshot",
            "activeSurface": self.active_surface,
            "pendingAction": pending.to_dict() if pending else None,
            "rememberedShimmer": shimmer,
            **self._memories(),
            "inbox": self.store.list_inbox(),
            "cua": {
                "connected": self.cua_ws is not None,
                "status": self.cua_status,
                "manifest": self.cua_manifest,
                "recentActivity": self.store.list_activity(source="your_computer", limit=15),
            },
        }

    async def broadcast(self, event: dict[str, Any] | None = None) -> None:
        if not self.clients:
            return  # no window is open: nothing to put together
        payload = json.dumps(event or self.snapshot())
        dead: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_text(payload)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    async def set_surface(self, surface: str) -> None:
        self.active_surface = surface
        await self.broadcast()

    async def create_pending_action(
        self,
        *,
        source: str,
        title: str,
        summary_lines: list[str],
        stakes: str,
        options: list[dict[str, str]],
        meta: dict[str, Any] | None = None,
    ) -> PendingAction:
        action = PendingAction(
            id=f"pa_{uuid.uuid4().hex[:10]}",
            source=source,
            title=title,
            summaryLines=summary_lines,
            stakes=stakes,
            options=options,
            meta=meta or {},
        )
        self.pending_actions[action.id] = action
        await self.broadcast()
        return action

    async def resolve_pending_action(self, action_id: str, choice: str) -> PendingAction | None:
        action = self.pending_actions.pop(action_id, None)
        if action is None:
            return None
        waiter = self.action_waiters.pop(action_id, None)
        if waiter and not waiter.done():
            waiter.set_result(choice)
        await self.broadcast()
        return action

    async def notify_remembered(self, memory: dict[str, Any]) -> None:
        self.remembered_shimmer = {
            "id": memory["id"],
            "category": memory["category"],
            "summary": memory["summary"],
            "at": time.time(),
        }
        await self.broadcast()

    # ------------------------------------------------------ Cua tunnel helpers

    async def call_cua(self, tool: str, arguments: dict[str, Any], *, timeout_s: float = 30.0) -> dict[str, Any]:
        if self.cua_ws is None:
            return {"ok": False, "error": "User computer Cua Driver tunnel is not connected."}
        call_id = f"cua_{uuid.uuid4().hex[:10]}"
        fut: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self.cua_pending_calls[call_id] = fut
        try:
            self.cua_status = f"running: {tool}"
            self.store.add_activity(source="your_computer", title=f"{tool}", detail=json.dumps(arguments)[:160], status="running")
            await self.broadcast()
            await self.cua_ws.send_text(json.dumps({"type": "call", "id": call_id, "tool": tool, "arguments": arguments}))
            result = await asyncio.wait_for(fut, timeout=timeout_s)
            self.cua_status = "ready"
            self.store.add_activity(source="your_computer", title=f"{tool}", detail="completed", status="done")
            await self.broadcast()
            return result
        except Exception as exc:  # noqa: BLE001
            self.cua_status = "ready" if self.cua_ws else "disconnected"
            await self.broadcast()
            return {"ok": False, "error": str(exc)}
        finally:
            self.cua_pending_calls.pop(call_id, None)

    async def revoke_cua(self) -> dict[str, Any]:
        """Immediate 'Let me drive' kill switch: cancel pending computer approvals & revoke on client."""
        for pid in [p.id for p in self.pending_actions.values() if p.stakes == "computer" or p.source == "cua"]:
            await self.resolve_pending_action(pid, "deny")
        for fut in list(self.cua_pending_calls.values()):
            if not fut.done():
                fut.set_result({"ok": False, "error": "Revoked by user ('Let me drive')"})
        self.cua_pending_calls.clear()
        self.cua_status = "revoked"
        self.store.add_activity(source="your_computer", title="Let me drive", detail="All computer permissions revoked", status="revoked")
        sent = False
        if self.cua_ws is not None:
            try:
                await self.cua_ws.send_text(json.dumps({"type": "revoke", "reason": "user_kill_switch"}))
                sent = True
            except Exception:  # noqa: BLE001
                self.cua_ws = None
        await self.broadcast()
        return {"ok": True, "revoked": True, "tunnel_notified": sent}
