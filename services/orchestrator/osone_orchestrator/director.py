"""UI director: which surface, mood and memory hints fit what was just said.

Rules on the words only; no model is asked. One call per transcript turn:
- Hysteresis choreographer (anti-flicker):
  * Show a surface when `needs_surface > 0.72` and `surface_prob > 0.70`
  * Dismiss the active surface after `needs_surface < 0.35` across 2 consecutive ticks
- Mood scores (`warmth`, `pace`, `overwhelm`) with `compactMode` when overwhelmed
- Memory gating (`worth_remembering >= 0.70` + `memory_kind`)
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

SURFACES = (
    "home",
    "inbox_cascade",
    "your_computer",
    "her_computer",
    "swarm",
    "made_just_now",
    "connectors",
    "voice_picker",
    "memory",
)

MEMORY_KINDS = (
    "people",
    "places",
    "things_you_love",
    "things_that_hurt",
    "promises",
)

SHOW_NOUL_THRESHOLD = 0.72
SHOW_CHOICE_THRESHOLD = 0.70
DISMISS_NOUL_THRESHOLD = 0.35
DISMISS_CONSECUTIVE_TICKS = 2
MEMORY_THRESHOLD = 0.70


@dataclass
class DirectorDecision:
    surface: str | None = None
    dismiss_surface: bool = False
    needs_surface: float = 0.0
    surface_prob: float = 0.0
    warmth: float = 0.45
    pace: float = 0.45
    overwhelm: float = 0.15
    compact_mode: bool = False
    requests_irreversible: float = 0.0
    worth_remembering: float = 0.0
    memory_kind: str | None = None
    latency_ms: float = 0.0
    source: str = "rules"


@dataclass
class HysteresisState:
    active_surface: str = "conversation"
    low_need_streak: int = 0
    opened_at: float = field(default_factory=time.monotonic)

    def dwell_band(self) -> str:
        age = time.monotonic() - self.opened_at
        if age < 3:
            return "just_opened"
        if age < 15:
            return "short"
        if age < 60:
            return "medium"
        return "lingering"

    def set_surface(self, surface: str) -> None:
        if surface != self.active_surface:
            self.active_surface = surface
            self.opened_at = time.monotonic()
            self.low_need_streak = 0


class Director:
    def __init__(self) -> None:
        self.hysteresis = HysteresisState()

    async def evaluate_tick(
        self,
        *,
        latest: str,
        rolling_transcript: list[str],
        active_surface: str,
        recent_actions: list[str],
        memories: list[str],
        has_pending_canvas: bool = False,
    ) -> DirectorDecision:
        self.hysteresis.active_surface = active_surface
        started = time.perf_counter()

        raw = self._heuristic_tick(latest, has_pending_canvas=has_pending_canvas)
        raw.latency_ms = round((time.perf_counter() - started) * 1000, 1)
        return self._apply_hysteresis(raw, active_surface)

    def _apply_hysteresis(self, dec: DirectorDecision, active_surface: str) -> DirectorDecision:
        dec.compact_mode = dec.overwhelm >= 0.68
        if dec.needs_surface > SHOW_NOUL_THRESHOLD and dec.surface and dec.surface_prob > SHOW_CHOICE_THRESHOLD:
            self.hysteresis.set_surface(dec.surface)
            dec.dismiss_surface = False
            return dec

        if active_surface not in ("conversation", "home") and dec.needs_surface < DISMISS_NOUL_THRESHOLD:
            self.hysteresis.low_need_streak += 1
            if self.hysteresis.low_need_streak >= DISMISS_CONSECUTIVE_TICKS:
                dec.dismiss_surface = True
                self.hysteresis.set_surface("conversation")
        else:
            self.hysteresis.low_need_streak = 0

        dec.surface = None
        return dec

    @staticmethod
    def _heuristic_tick(latest: str, *, has_pending_canvas: bool = False) -> DirectorDecision:
        low = latest.lower()
        surface: str | None = None
        needs = 0.2
        prob = 0.0

        patterns: list[tuple[str, str]] = [
            (r"\b(inbox|email|mail|newsletters|messages)\b", "inbox_cascade"),
            (r"\b(her computer|your computer|your screen|while i was away|vnc)\b", "her_computer"),
            (r"\b(my ubuntu|my pc|my computer|my screen|let me drive|on my machine)\b", "your_computer"),
            (r"\b(swarm|running in the background|everything running|all tasks)\b", "swarm"),
            (r"\b(connector|permissions|connected apps|stripe|spotify|calendar access)\b", "connectors"),
            (r"\b(voice|warmer|brighter|slower|faster|sound like)\b", "voice_picker"),
            (r"\b(remember|memories|forget|memory ledger)\b", "memory"),
            (r"\b(compare|comparison|draft|timeline|sketch|show me)\b", "made_just_now"),
        ]
        for pat, target in patterns:
            if re.search(pat, low):
                surface = target
                needs = 0.84
                prob = 0.82
                break

        if surface is None and has_pending_canvas and re.search(r"\b(show|look|see|pull up)\b", low):
            surface, needs, prob = "made_just_now", 0.85, 0.85

        irreversible = 0.88 if re.search(r"\b(send|delete|trash|buy|pay|book|forget|purge)\b", low) else 0.1
        overwhelm = 0.8 if re.search(r"\b(overwhelmed|stressed|too much|crazy day|exhausted)\b", low) else 0.15
        warmth = 0.78 if re.search(r"\b(love|miss|feel|heart|family|mom|friend|grateful)\b", low) else 0.45

        worth = 0.0
        mk: str | None = None
        if re.search(r"\b(my (mom|dad|sister|brother|partner|wife|husband|friend)\b|loves?|hates?|favorite|allergic|promise)\b", low):
            worth = 0.78
            if re.search(r"\b(mom|dad|sister|brother|partner|wife|husband|friend)\b", low):
                mk = "people"
            elif re.search(r"\b(promise|remind me to)\b", low):
                mk = "promises"
            elif re.search(r"\b(hate|hurt|lost|miss)\b", low):
                mk = "things_that_hurt"
            else:
                mk = "things_you_love"

        return DirectorDecision(
            surface=surface,
            needs_surface=needs,
            surface_prob=prob,
            warmth=warmth,
            pace=0.5,
            overwhelm=overwhelm,
            requests_irreversible=irreversible,
            worth_remembering=worth,
            memory_kind=mk,
            source="rules",
        )

    async def triage_trigger(self, event: dict[str, Any], *, user_busy: bool = False) -> dict[str, Any]:
        """Classify an incoming Composio webhook into low / medium / high attention urgency."""
        text = f"{event.get('title', '')} {event.get('sender', '')} {event.get('summary', '')}".lower()
        if any(k in text for k in ("urgent", "asap", "10 min", "starting soon", "flight", "mom", "dad", "fraud", "charge")):
            return {"urgency": "high", "source": "rules"}
        if any(k in text for k in ("reschedule", "moved", "calendar", "invite", "reply", "question")):
            return {"urgency": "medium", "source": "rules"}
        return {"urgency": "low", "source": "rules"}

    async def score_inbox_items(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Score inbox items (0..1 keeper score) by rules on sender, subject and snippet."""
        if not items:
            return []
        scored = []
        for it in items:
            blob = f"{it.get('sender', '')} {it.get('subject', '')} {it.get('snippet', '')}".lower()
            if any(w in blob for w in ("unsubscribe", "newsletter", "digest", "sale", "% off", "promo", "noreply")):
                score, cat = 0.14, "newsletter"
            elif any(w in blob for w in ("receipt", "invoice", "order confirmed", "shipped")):
                score, cat = 0.42, "receipt"
            elif any(w in blob for w in ("dinner", "weekend", "flight", "mom", "love", "check-in", "interview", "offer")):
                score, cat = 0.92, "personal"
            else:
                score, cat = 0.65, "work"
            scored.append({**it, "keeper_score": score, "is_vip": score >= 0.85, "category": it.get("category") or cat})
        return scored
