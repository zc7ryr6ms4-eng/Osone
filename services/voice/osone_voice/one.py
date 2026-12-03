"""One on the drama3 engine: LiveKit turn-taking + our brain + Fish Drama 3 voice.

The words come from Brain (one fast Claude call, cached persona), not from Hermes.
Turn decisions come from TurnEngine (shared with the live3 brain server).
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import AsyncIterable
from typing import Any

from livekit.agents import Agent, ModelSettings, StopResponse, llm

from .brain import Brain
from .bus import Bus, Phase
from .cues import strip_cues_stream
from .onboarding import load_script
from .local_apps import LocalApps
from .memory import format_memories, guess_category, name_note, parse_remember
from .orchestrator_client import OrchestratorClient
from .turns import TurnEngine, names_herself
from .wake import WakeGate

log = logging.getLogger("osone.one")


class OneAgent(Agent):
    def __init__(
        self,
        *,
        engine: TurnEngine,
        brain: Brain,
        bus: Bus,
        tts: Any,
        voice_key: str,
        orch: OrchestratorClient | None = None,
        user_name: str = "",
    ) -> None:
        super().__init__(instructions="(persona lives in osone_voice.brain)", tts=tts)
        self._engine = engine
        self._brain = brain
        self._bus = bus
        self._voice_key = voice_key
        self._script = load_script()
        self._spoke_since_hello = False
        self._next_note: str | None = None
        self._orch = orch
        self._user_name = user_name
        self._memory_text = ""
        self._name_text = ""
        self._apps = LocalApps(orch) if orch is not None else None
        # Spoken turns: only with her name; "Mute" silences her until "Computer" (see wake.py).
        self._gate = WakeGate()
        self._assistant_name = "One"
        self._last_hint = 0.0
        engine.work.narrate = self._narrate

    async def on_enter(self) -> None:
        await self._bus.set_voice(self._voice_key)
        if self._engine.first_meeting:
            await self._bus.set_phase(Phase.ONE_FIRST_MEETING)
            await self._bus.set_chips([])
            self.session.say(self._script["one"]["first_words"])
            asyncio.ensure_future(self._nudge_if_silent())
        else:
            await self._bus.set_phase(Phase.ACTIVE)
            await self._bus.set_chips(self._engine.chips())
        if self._orch is not None:
            self._assistant_name = await self._orch.assistant_name() or "One"

    async def _nudge_if_silent(self) -> None:
        await asyncio.sleep(float(self._script["one"].get("nudge_after_s", 3.5)) + 1.5)
        if not self._spoke_since_hello:
            self.session.say(self._script["one"]["nudge_after_silence"])

    async def _narrate(self, update: str, how: str) -> None:
        self._next_note = how
        self.session.generate_reply(user_input=update)

    # --- turn entry points (spoken turns + typed/tapped input share one path) ---

    async def _say_why_ignored(self, text: str) -> None:
        """Silence looks like a fault. So the window says, now and then, why nothing happened."""
        now = time.monotonic()
        if self._orch is None or now - self._last_hint < 20 or len(text.split()) < 2:
            return
        self._last_hint = now
        hint = (
            f"Stumm – sag „Computer“, damit {self._assistant_name} wieder zuhört."
            if self._gate.muted
            else f"Gehört, aber ohne „{self._assistant_name}“ – sag den Namen dazu, zum Beispiel: „{self._assistant_name}, wie spät ist es?“"
        )
        await self._orch.local("POST", "notice", json={"text": hint})

    def _awaiting_answer(self) -> bool:
        """She asked something and waits for a yes or no (going online, a helper's permission)."""
        return (self._apps is not None and self._apps.pending is not None) or self._engine.work.pending() is not None

    async def on_user_turn_completed(self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage) -> None:
        text = (new_message.text_content or "").strip()
        if not self._engine.first_meeting:  # at the first meeting she has no name yet
            heard = self._gate.hear(text, self._assistant_name, awaiting_answer=self._awaiting_answer())
            if heard.kind == "ignore":
                await self._say_why_ignored(text)
                raise StopResponse()
            if heard.kind == "mute":
                await self._bus.set_chips(["Computer"])
                self.session.say("Mute.")
                raise StopResponse()
            if heard.kind == "unmute":
                await self._bus.set_chips(self._engine.chips())
                self.session.say("Ich höre.")
                raise StopResponse()
            text = heard.text
            if re.fullmatch(r"\W*gute nacht\W*", text, re.IGNORECASE):
                text = "Gute Nacht, One"  # the goodnight chip: she says good night and goes quiet
        if await self.handle_text(text) is None:
            raise StopResponse()

    async def handle_text(self, text: str) -> str | None:
        self._spoke_since_hello = True
        if self._gate.muted:
            # Typed or tapped while muted: "Computer" wakes her; anything else typed is answered as usual.
            if re.fullmatch(r"\W*computer\W*", text, re.IGNORECASE):
                self._gate.muted = False
                await self._bus.set_chips(self._engine.chips())
                self.session.say("Ich höre.")
                return None
        # Mail, calendar, music, news, Spotify, browser: done on this computer, online only after a spoken yes.
        if self._apps is not None and text and not text.startswith("<background-update"):
            app_note = await self._apps.handle(text)
            if app_note is not None:
                self._engine.recent.append(f"user: {text}")
                self._next_note = app_note
                return app_note
        result = await self._engine.decide(text)
        if result.interrupt:
            self.session.interrupt()
        note = result.note
        # "Merk dir, dass …": store it in the memory ledger right away.
        fact = parse_remember(text)
        if fact and note is not None and self._orch is not None:
            saved = await self._orch.remember(fact, guess_category(fact))
            note = (
                f"{note}\nYou have just saved this to your memory: \"{fact}\". Confirm it in a few warm words."
                if saved
                else f"{note}\nYou could not save \"{fact}\" to your memory just now. Say so honestly and briefly."
            )
        self._next_note = note
        return note

    async def _memory(self) -> str:
        """The current memory ledger as text for the model; keeps the last good copy if it cannot be read."""
        if self._orch is not None:
            items = await self._orch.memories()
            if items is not None:
                self._memory_text = format_memories(items, self._user_name)
            name = await self._orch.assistant_name()
            if name is not None:
                self._name_text = name_note(name)
                self._assistant_name = name
            chosen = await self._orch.brain_settings()
            if chosen is not None:
                self._brain.configure(
                    provider=str(chosen.get("provider") or ""),
                    claude_model=str(chosen.get("claude_model") or ""),
                    api_key=str(chosen.get("api_key") or ""),
                )
        return "\n\n".join(t for t in (self._name_text, self._memory_text) if t)

    # --- the words: our brain instead of an LLM plugin ---

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list[llm.FunctionTool], model_settings: ModelSettings
    ) -> AsyncIterable[str]:
        history = [
            {"role": m.role, "content": m.text_content or ""}
            for m in chat_ctx.items
            if isinstance(m, llm.ChatMessage) and m.role in ("user", "assistant")
        ]
        note, self._next_note = self._next_note, None
        memory = await self._memory()  # also applies the brain chosen in Einstellungen
        online = not self._brain.settings.is_local and self._orch is not None
        if online:
            await self._orch.local("POST", "online", json={"active": True})  # the window shows "Internet"
        try:
            async for chunk in self._brain.stream(history, note, memory):
                yield chunk
        finally:
            if online:
                await self._orch.local("POST", "online", json={"active": False})

    async def transcription_node(self, text: AsyncIterable[str], model_settings: ModelSettings) -> AsyncIterable[str]:
        said = ""
        async for chunk in strip_cues_stream(text):
            said += chunk
            yield chunk
        if said:
            self._engine.heard_her(said)
            if self._engine.first_meeting and names_herself(said) and self._bus.phase is Phase.ONE_FIRST_MEETING:
                # She just named herself (Paper 05).
                await self._bus.set_chips(self._script["chips"]["naming"])
                await self._bus.set_phase(Phase.ACTIVE)
