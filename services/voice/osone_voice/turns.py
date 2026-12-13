"""Turn logic: say-chips, on-screen actions, and the note that tells the model how to answer.

    text ─▶ TurnEngine.decide() ─▶ note for the brain (or None = stay quiet)
                                    ├ action → an on-screen action matched by the orchestrator
                                    ├ chip   → deterministic say-chip action
                                    └ chat   → just talk
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Protocol

from .onboarding import first_meeting_overlay, load_script
from .orchestrator_client import OrchestratorClient
from .router import route as route_turn
from .tasks import in_background

log = logging.getLogger("osone.turns")

ACTIVE_CHIPS = ["Zeig mal", "Warte kurz", "Gute Nacht, One"]

ASSISTANT_NAME = "One"
# "One" is also an ordinary word ("One second."), so only count it when she is plainly naming herself.
_NAMES_HERSELF = re.compile(
    r"(?:\b(?i:I'm|I am|call me|name is|name's|name could be|go with|how about|about)\s+One\b(?!\s+(?:of|more|thing|second|sec|moment)\b))"
    r"|(?:\b(?i:ich bin|nenn mich|nennst mich|ich heiße|name ist|name wäre|wie wäre es mit|wie wär's mit|nehme ich)\s+One\b)"
    r"|(?:(?:^|[.!?…]\s+)One[.!?…])",
)


def names_herself(said: str) -> bool:
    """True when a spoken reply contains her choosing or stating her name (first meeting, Paper 05)."""
    return bool(_NAMES_HERSELF.search(said))


CHAT_NOTE = (
    "Answer from what you know and what you remember about them. If this needs a fact you are not sure of, "
    "look it up; if you cannot do what they ask, say so honestly."
)


class UiPort(Protocol):
    """What the turn engine can do to the screen. Implemented by Bus."""

    @property
    def phase(self) -> Any: ...
    @property
    def chips(self) -> list[str]: ...
    async def set_phase(self, phase: Any) -> None: ...
    async def set_chips(self, chips: list[str]) -> None: ...


@dataclass
class TurnResult:
    note: str | None  # None = stay quiet
    interrupt: bool = False
    chat: bool = False  # plain conversation, no chip


class TurnEngine:
    def __init__(
        self,
        *,
        ui: UiPort,
        orch: OrchestratorClient | None = None,
        user_name: str = "",
        first_meeting: bool = False,
        asleep_phase: Any = None,
        active_phase: Any = None,
    ) -> None:
        self._ui = ui
        self._orch = orch
        self._script = load_script()
        self.recent: list[str] = []
        self.first_meeting = first_meeting
        self._overlay = first_meeting_overlay(user_name) if first_meeting else ""
        self._asleep, self._active = asleep_phase, active_phase

    def chips(self) -> list[str]:
        return list(ACTIVE_CHIPS)

    def heard_her(self, said: str) -> None:
        self.recent.append(f"one: {said}")

    async def decide(self, text: str) -> TurnResult:
        if not text:
            return TurnResult(None)
        if self._asleep is not None and self._ui.phase == self._asleep:
            await self._ui.set_phase(self._active)

        # Tier 0: deterministic zero-LLM pill/safety/undo/surface match on the orchestrator.
        if self._orch is not None:
            hit = await self._orch.try_action(text)
            if hit is not None:
                self.recent.append(f"user: {text}")
                reply = str(hit.get("reply") or "")
                if reply:
                    return TurnResult(
                        self._with_overlay(
                            f'An on-screen action just happened: "{reply}". Acknowledge it naturally in one short sentence.'
                        )
                    )
                if hit.get("target") == "canvas":
                    return TurnResult(
                        self._with_overlay(f'They chose "{hit.get("phrase")}" from the card on screen. React naturally.')
                    )

        route = route_turn(text, self._ui.chips)
        log.info("route %s %r", route.kind, text[:80])
        self.recent.append(f"user: {text}")

        # The orchestrator's director lets surfaces and mood follow the conversation; never waited for.
        if self._orch is not None:
            in_background(self._orch.director_tick(text, self.recent))

        if route.kind == "chip":
            result = await self._chip(route.chip or "")
            if result.note is None:
                return result
            return TurnResult(self._with_overlay(result.note))
        return TurnResult(self._with_overlay(CHAT_NOTE), chat=True)

    def _with_overlay(self, note: str) -> str:
        return f"{self._overlay}\n\n{note}".strip() if self._overlay else note

    async def _chip(self, chip: str) -> TurnResult:
        match chip:
            case "Warte kurz":
                return TurnResult(None, interrupt=True)
            case "Gute Nacht, One":
                if self._asleep is not None:
                    await self._ui.set_phase(self._asleep)
                return TurnResult("Say a warm, brief goodnight.")
            case "Gefällt mir":
                self.first_meeting, self._overlay = False, ""
                await self._ui.set_chips(self.chips())
                return TurnResult("They love the name. React with real delight, briefly.")
            case "Lieber ein anderer":
                return TurnResult("They'd like a different name. Play along and offer one or two you'd like.")
            case "Zeig mal":
                if self._orch is not None:
                    await self._orch.show_surface("her_computer")
                return TurnResult("You just pulled up your computer screen for them to watch. Mention it warmly in a few words.")
        return TurnResult(CHAT_NOTE)
