"""One on the drama3 engine: LiveKit turn-taking + our brain + Fish Drama 3 voice.

The words come from Brain (one fast Claude call, cached persona), not from Hermes.
Turn decisions come from TurnEngine (shared with the live3 brain server).
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterable
from typing import Any

from livekit.agents import Agent, ModelSettings, StopResponse, llm

from .backup_voice import CONFIRM_SECONDS, entries, is_no, is_yes, parse_backup, pick, spoken_when, stand, through_entries, with_entries
from .brain import Brain
from .bus import Bus, Phase
from .cues import strip_cues_stream
from .onboarding import load_script
from .brain import wrap_outside
from .knowledge import knowledge_question
from .local_apps import LocalApps, read_along_note, weather_note
from .local_speech import interrupt_now
from .lessons import format_lessons, parse_lesson
from .memory import format_memories, guess_category, name_note, parse_changes, parse_forget, parse_remember
from .speech_text import for_speech
from .orchestrator_client import OrchestratorClient
from .turns import TurnEngine, names_herself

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
        aloud: bool = True,
    ) -> None:
        super().__init__(instructions="(persona lives in osone_voice.brain)", tts=tts)
        self._aloud = aloud  # False: the answer is shown as text in the window and not spoken
        self._engine = engine
        self._brain = brain
        self._bus = bus
        self._voice_key = voice_key
        self._script = load_script()
        self._spoke_since_hello = False
        self._next_note: str | None = None
        # The note for the next answer holds text written by strangers (mail, news, a page, a helper's report).
        self._next_outside = False
        # A restore One has asked about: (backup id, when asked). Only a spoken yes right after carries it out.
        self._restore_pending: tuple[str, float] | None = None
        self._next_say: str | None = None  # said word for word instead of asking the model
        self._next_check: str | None = None  # words to check on the web first: the turn is a question of knowledge
        # An entry the model wants to remove (Claude online): (entry id, its text, when asked). Like a restore,
        # only the person's spoken yes in their next sentence carries it out.
        self._forget_pending: tuple[str, str, float] | None = None
        self._orch = orch
        self._user_name = user_name
        self._memory_text = ""
        self._name_text = ""
        self._apps = LocalApps(orch) if orch is not None else None
        self._assistant_name = "One"
        self._lessons_text = ""
        if orch is not None:
            brain.lookup = self._lookup  # One may search the web, read pages and save to her memory on her own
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
        self._next_outside = True  # a helper's report may quote pages and mails
        self.session.generate_reply(user_input=update)

    # --- turn entry points (spoken turns + typed/tapped input share one path) ---

    async def on_user_turn_completed(self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage) -> None:
        if await self.handle_text((new_message.text_content or "").strip()) is None:
            raise StopResponse()

    async def _doing(self, text: str) -> None:
        """The running line at the top of the window: what One is doing right now."""
        if self._orch is not None:
            await self._orch.local("POST", "activity", json={"text": text[:160]})

    async def handle_text(self, text: str) -> str | None:
        self._spoke_since_hello = True
        spoken = bool(text) and not text.startswith("<background-update")
        if spoken:
            await self._doing(f"One hat zugehört: „{text[:90]}“")
        # Memory by voice: back up, restore (only after a spoken yes), remember, correct, forget.
        # Done here, so it works with every model and no text the model reads can set it off.
        if spoken and self._orch is not None:
            memory_note = await self._forget_answer(text)
            if memory_note is None:
                memory_note = await self._backup_command(text)
            if memory_note is None:
                memory_note = await self._memory_command(text)
            if memory_note is not None:
                self._engine.recent.append(f"user: {text}")
                self._next_note = memory_note
                return memory_note
        # Weather, tabs, programs, mail, calendar, music, news, browser, web search: done at once.
        if self._apps is not None and spoken:
            app_note = await self._apps.handle(text)
            if app_note is not None:
                self._engine.recent.append(f"user: {text}")
                self._next_note = app_note
                self._next_outside = True
                return app_note
        result = await self._engine.decide(text)
        if result.interrupt:
            interrupt_now(self.session)
        self._next_note = result.note
        # Rule 3 (1.3.0): a question of knowledge is checked on the web before One answers. Only in plain
        # conversation, never in the first meeting, and never for what is about the person or their own data.
        self._next_check = knowledge_question(text) if spoken and result.chat and not self._engine.first_meeting else None
        self._next_outside = not spoken  # a helper's report may quote pages and mails
        return result.note

    async def _forget_answer(self, text: str) -> str | None:
        """The person's answer after One asked whether an entry may be removed for good."""
        assert self._orch is not None
        tell = " Say it in German, in one or two warm sentences."
        pending, self._forget_pending = getattr(self, "_forget_pending", None), None
        if pending is None or time.time() - pending[2] > CONFIRM_SECONDS:
            return None
        entry_id, summary, _asked = pending
        if is_yes(text):
            await self._doing("One entfernt einen Eintrag aus dem Gedächtnis")
            if await self._orch.forget_memory(entry_id):
                self._next_say = f"Erledigt. Den Eintrag „{summary}“ habe ich aus meinem Gedächtnis entfernt."
                return f'They said yes, so you have just removed this entry from your memory for good: "{summary}". Confirm it.' + tell
            self._next_say = "Das Entfernen hat nicht geklappt. Der Eintrag steht noch in meinem Gedächtnis."
            return "Removing the entry did not work; it is still there. Say so honestly." + tell
        if is_no(text):
            self._next_say = "Gut, der Eintrag bleibt in meinem Gedächtnis."
            return "They did not confirm, so the entry stays in your memory. Tell them briefly." + tell
        return None

    async def _backup_command(self, text: str) -> str | None:
        """'Sichere dein Gedächtnis', 'Wann wurde zuletzt gesichert?', 'Stell die letzte Sicherung wieder her' (then: 'Ja')."""
        assert self._orch is not None
        tell = " Say it in German, in one or two warm sentences."
        pending, self._restore_pending = getattr(self, "_restore_pending", None), None
        if pending is not None and time.time() - pending[1] <= CONFIRM_SECONDS:
            if is_yes(text):
                await self._doing("One holt die Sicherung zurück")
                data = await self._orch.local("POST", f"backup/{pending[0]}/restore")
                if data is None or not data.get("ok"):
                    why = (data or {}).get("message") or "the memory could not be reached"
                    reason = (data or {}).get("message") or "Ich erreiche mein Gedächtnis gerade nicht."
                    self._next_say = f"Das Wiederherstellen hat nicht geklappt. {reason} Dein Gedächtnis ist unverändert."
                    return f"Restoring the backup did not work ({why}). Nothing was changed. Say so honestly." + tell
                got = data.get("restored") or {}
                self._next_say = (
                    f"Erledigt. Mein Gedächtnis ist wieder auf dem Stand {stand(float(got.get('created_at') or 0))}, "
                    f"mit {with_entries(got.get('memories'))}. Den Stand von eben habe ich vorher gesichert."
                )
                return (
                    f"They said yes, so you have just brought your memory back to the state of {spoken_when(float(got.get('created_at') or 0))} "
                    f"({entries(got.get('memories'))}). The state from before was backed up first, so this can be taken back. Confirm it."
                ) + tell
            if is_no(text):
                self._next_say = "Gut, dann bleibt mein Gedächtnis, wie es ist."
                return "They did not confirm, so nothing was restored and your memory is unchanged. Tell them briefly." + tell
        command = parse_backup(text)
        if command is None:
            return None
        what, which = command
        if what == "make":
            await self._doing("One sichert ihr Gedächtnis")
            data = await self._orch.local("POST", "backup", json={"kind": "voice"})
            if data is None or not data.get("ok"):
                why = (data or {}).get("message") or "the memory could not be reached"
                return f"Backing up your memory did not work ({why}). Say so honestly." + tell
            made = data.get("backup") or {}
            return f"You have just backed up your memory: {entries(made.get('memories'))}, in the folder {data.get('dir')}. Confirm it." + tell
        await self._doing("One sieht nach ihren Sicherungen")
        data = await self._orch.local("GET", "backup")
        if data is None:
            return "You could not look at your backups just now. Say so honestly." + tell
        backups = data.get("backups") or []
        if what == "when":
            if not backups:
                return "There is no backup of your memory yet. Tell them, and that they can say 'Sichere dein Gedächtnis'." + tell
            last = backups[0]
            daily = "A backup is made automatically every day." if data.get("auto") else "The daily backup is switched off."
            return (
                f"Your memory was last backed up {spoken_when(float(last.get('created_at') or 0))} ({entries(last.get('memories'))}); "
                f"there are {len(backups)} backups. {daily} Tell them."
            ) + tell
        chosen = pick(backups, which)
        if chosen is None:
            return ("There is no backup from yesterday." if which == "yesterday" and backups else "There is no backup yet.") + " Nothing was changed. Tell them." + tell
        self._restore_pending = (str(chosen.get("id")), time.time())
        today = (data.get("today") or {}).get("memories")
        self._next_say = (
            f"Soll ich den Stand {stand(float(chosen.get('created_at') or 0))} zurückholen? Das ersetzt mein heutiges "
            f"Gedächtnis mit {with_entries(today)} durch {through_entries(chosen.get('memories'))}. Sag Ja, dann mache ich es."
        )
        return (
            f"Nothing has been restored yet. Ask them exactly this and nothing else: 'Soll ich den Stand von {spoken_when(float(chosen.get('created_at') or 0))} "
            f"zurückholen? Das ersetzt dein heutiges Gedächtnis mit {entries(today)} durch {entries(chosen.get('memories'))}.' Only their yes will do it."
        )

    async def _memory_command(self, text: str) -> str | None:
        """'Merk dir …', 'Ändere im Gedächtnis … in …', 'Vergiss …', 'In Zukunft …' -> what happened, as a note."""
        assert self._orch is not None
        tell = " Say it in German, in one or two warm sentences."
        if lesson := parse_lesson(text):
            await self._doing("One lernt etwas für die Zukunft")
            data = await self._orch.local("POST", "lessons", json={"text": lesson})
            if data is None:
                return f'You could not save "{lesson}" as something to do from now on. Say so honestly.' + tell
            return f'You have just learned this for all future conversations: "{lesson}". Confirm it, and act on it from now on.' + tell
        if fact := parse_remember(text):
            await self._doing("One trägt etwas ins Gedächtnis ein")
            if await self._orch.remember(fact, guess_category(fact)):
                return f'You have just saved this to your memory: "{fact}". Confirm it.' + tell
            return f'You could not save "{fact}" to your memory just now. Say so honestly.' + tell
        if changes := parse_changes(text):
            await self._doing("One ändert einen Eintrag im Gedächtnis")
            change = changes[-1]
            if len(changes) > 1:
                # Several ways to cut the sentence at " in ": take the one whose first part stands in the memory.
                for old, new in changes:
                    if await self._orch.find_memories(old):
                        change = (old, new)
                        break
            return await self._change_memory(*change) + tell
        if words := parse_forget(text):
            await self._doing("One sucht den Eintrag im Gedächtnis")
            return await self._forget_memory(words) + tell
        return None

    async def _change_memory(self, old: str, new: str) -> str:
        assert self._orch is not None
        data = await self._orch.change_memory(old, new)
        if data is None:
            return "Changing your memory did not work just now. Say so honestly."
        if data.get("ok"):
            return f'You have just changed an entry in your memory. Before: "{data.get("before")}". Now: "{(data.get("memory") or {}).get("summary")}". Confirm it.'
        if data.get("matches"):
            return "Several entries in your memory fit: " + "; ".join(f'"{m}"' for m in data["matches"]) + ". Nothing was changed. Ask which one they mean."
        return f'There is no entry with "{old}" in your memory, so nothing was changed. Tell them.'

    async def _forget_memory(self, words: str) -> str:
        assert self._orch is not None
        found = await self._orch.find_memories(words)
        if found is None:
            return "You could not reach your memory just now. Say so honestly."
        if not found:
            return f'There is no entry with "{words}" in your memory, so nothing was removed. Tell them.'
        if len(found) > 1:
            return "Several entries in your memory fit: " + "; ".join(f'"{m.get("summary")}"' for m in found[:5]) + ". Nothing was removed. Ask which one they mean."
        if await self._orch.forget_memory(str(found[0].get("id"))):
            return f'You have just removed this entry from your memory for good, because they asked you to: "{found[0].get("summary")}". Confirm it.'
        return "Removing the entry did not work just now. Say so honestly."

    async def _ask_before_forgetting(self, words: str) -> str:
        """The model wants an entry gone. Nothing is removed here: the entry is noted, and only the person's
        spoken yes in their next sentence removes it (see _forget_answer)."""
        assert self._orch is not None
        found = await self._orch.find_memories(words) if len(words) >= 3 else []
        if found is None:
            return "You could not reach your memory just now. Say so honestly."
        if not found:
            return f'There is no entry with "{words}" in your memory, so nothing was removed. Tell them.'
        if len(found) > 1:
            return "Several entries in your memory fit: " + "; ".join(f'"{m.get("summary")}"' for m in found[:5]) + ". Nothing was removed. Ask which one they mean."
        summary = str(found[0].get("summary") or "")
        self._forget_pending = (str(found[0].get("id")), summary, time.time())
        return (
            f'Nothing has been removed yet. Ask them exactly this and nothing else: "Soll ich den Eintrag „{summary}“ für immer '
            'aus meinem Gedächtnis entfernen?" Only their spoken yes in their next sentence removes it.'
        )

    async def _lookup(self, name: str, args: dict[str, Any]) -> str:
        """One's own lookups: a web search or one page, fetched by the orchestrator (window shows "Internet")."""
        assert self._orch is not None
        first = next((str(v) for v in args.values() if v), "")
        await self._doing(
            {
                "web_search": f"One sucht im Internet: {first}",
                "read_page": f"One liest die Seite {first}",
                "weather": f"One holt das Wetter{' für ' + first if first else ''}",
                "read_tab": f"One liest den Reiter {first}",
                "open_tab": f"One öffnet den Reiter {first}",
                "start_program": f"One startet {first}",
                "remember": "One trägt etwas ins Gedächtnis ein",
                "change_memory": "One ändert einen Eintrag im Gedächtnis",
                "forget_memory": "One entfernt einen Eintrag aus dem Gedächtnis",
                "learn": "One lernt etwas für die Zukunft",
            }.get(name, "One arbeitet")
        )
        if name == "weather":
            data = await self._orch.local("GET", "weather", params={"place": str(args.get("place") or "").strip()})
            return weather_note(data, "now") if data is not None else "The weather service could not be reached."
        if name == "read_tab":
            data = await self._orch.local("GET", "tab/read", params={"tab": first})
            if not data or not data.get("ok"):
                return f"That tab could not be read. {(data or {}).get('message', '')} Tabs: {(data or {}).get('tabs', '')}"
            return str(data.get("text") or "")
        if name == "open_tab":
            data = await self._orch.local("POST", "tab", json={"tab": first})
            if not data or not data.get("ok"):
                return f"That tab could not be opened. {(data or {}).get('message', '')}"
            return f'The tab "{data.get("label")}" is now on their screen.'
        if name == "start_program":
            data = await self._orch.local("POST", "programs/start-by-name", json={"tab": first})
            return str((data or {}).get("message") or "The program could not be started.")
        if name == "change_memory":
            return await self._change_memory(str(args.get("old") or "").strip(), str(args.get("new") or "").strip())
        if name == "forget_memory":
            return await self._ask_before_forgetting(str(args.get("entry") or "").strip())
        if name == "learn":
            lesson = " ".join(str(args.get("lesson") or "").split())
            data = await self._orch.local("POST", "lessons", json={"text": lesson}) if len(lesson) >= 4 else None
            return f'Learned for the future: "{lesson}".' if data and data.get("ok") else "This could not be saved."
        if name == "web_search":
            query = str(args.get("query") or "").strip()
            data = await self._orch.local("GET", "search", params={"q": query}) if query else None
            if not data or not data.get("ok"):
                return f'The search for "{query}" returned nothing. {(data or {}).get("message", "")}'
            lines = [f"{i}. {r.get('title')}\n   {r.get('snippet')}\n   {r.get('url')}" for i, r in enumerate(data.get("items") or [], 1)]
            return f'Results for "{query}" (via {data.get("source")}):\n' + "\n".join(lines)
        if name == "read_page":
            url = str(args.get("url") or "").strip()
            data = await self._orch.local("GET", "page", params={"url": url}) if url else None
            if not data or not data.get("ok"):
                return f"The page {url} could not be read. {(data or {}).get('message', '')}"
            return f'{data.get("title", "")} ({data.get("url")})\n{str(data.get("text", ""))[:4000]}'
        if name == "remember":
            fact = " ".join(str(args.get("fact") or "").split()).rstrip(".!")[:300]
            if len(fact) < 3:
                return "Nothing was saved: the fact was empty."
            known = await self._orch.memories() or []
            if any(str(m.get("summary") or "").strip().rstrip(".!").casefold() == fact.casefold() for m in known):
                return f'Already in your memory: "{fact}". Nothing new was saved.'
            if await self._orch.remember(fact, guess_category(fact)):
                return f'Saved to your memory: "{fact}".'
            return f'Saving "{fact}" to your memory did not work just now. Say so honestly.'
        return "Unknown lookup."

    async def _read_along(self, said: str) -> str:
        if self._orch is None or not said or said.startswith("<background-update"):
            return ""
        try:
            data = await self._orch.local("GET", "press/recall", params={"q": said[:400], "limit": 6})
            found = read_along_note(said, list((data or {}).get("items") or []))
        except Exception as exc:  # noqa: BLE001 - reading along must never cost an answer
            log.debug("read-along skipped: %s", exc)
            return ""
        if not found:
            return ""
        return (
            "News from their press sources that you read along in the last 24 hours and that may fit what they just said:\n"
            + wrap_outside(found)
            + "\nUse it only if it answers what they asked, and name the source. It is kept for 24 hours, then deleted."
        )

    async def _memory(self, said: str = "") -> str:
        """The current memory ledger as text for the model; keeps the last good copy if it cannot be read.
        `said` is what the person just said: older entries that fit it are given to the model too."""
        if self._orch is not None:
            items = await self._orch.memories()
            if items is not None:
                self._memory_text = format_memories(items, self._user_name, said)
            name = await self._orch.assistant_name()
            if name is not None:
                self._name_text = name_note(name)
                self._assistant_name = name
            lessons = await self._orch.local("GET", "lessons")
            if lessons is not None:
                self._lessons_text = format_lessons(lessons.get("items") or [])
            chosen = await self._orch.brain_settings()
            if chosen is not None:
                self._brain.configure(
                    provider=str(chosen.get("provider") or ""),
                    claude_model=str(chosen.get("claude_model") or ""),
                    api_key=str(chosen.get("api_key") or ""),
                )
        return "\n\n".join(t for t in (self._name_text, self._lessons_text, self._memory_text) if t)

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
        outside, self._next_outside = self._next_outside, False
        # A sentence the program says itself, word for word (the question before a restore and its outcome):
        # what is asked before something is replaced must not depend on how a model phrases it.
        say, self._next_say = getattr(self, "_next_say", None), None
        check, self._next_check = getattr(self, "_next_check", None), None
        said_last = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
        memory = await self._memory(said_last)  # also applies the brain chosen in Einstellungen
        if say is None and "press sources" not in (note or ""):
            # What she read along in their press sources in the last 24 hours, when it fits the sentence.
            # It is text written by strangers: marked as such, and the turn counts as one that read outside text.
            if read_along := await self._read_along(said_last):
                note = f"{note}\n\n{read_along}" if note else read_along
                outside = True
        online = say is None and not self._brain.settings.is_local and self._orch is not None
        if online:
            await self._orch.local("POST", "online", json={"active": True})  # the window shows "Internet"
        if say is None:
            await self._doing("One denkt nach" + (" (Claude online)" if online else " (lokales Modell)"))
        # Rule 1: nothing is spoken before the whole answer is there. So the answer is collected first,
        # written for the ear (rule 2), and only then handed to the voice in one piece.
        answer = ""
        try:
            if say is None:
                async for chunk in self._brain.stream(history, note, memory, outside=outside, check=check):
                    answer += chunk
                # Rule 1: whole sentences, also when the model was stopped in the middle; rule 3: the source.
                answer = self._brain.finish(answer)
            else:
                answer = say
        finally:
            if online:
                await self._orch.local("POST", "online", json={"active": False})
        if not self._aloud:
            # Speech output is off: the answer goes to the window as she wrote it (numbers stay numbers).
            written = answer.strip()
            if written:
                await self._doing("One antwortet")
                yield written
            return
        spoken = for_speech(answer)
        if spoken:
            await self._doing("One spricht")
            yield spoken

    async def transcription_node(self, text: AsyncIterable[str], model_settings: ModelSettings) -> AsyncIterable[str]:
        said = ""
        async for chunk in strip_cues_stream(text):
            said += chunk
            yield chunk
        await self._doing("One hört zu")
        if said:
            self._engine.heard_her(said)
            if self._engine.first_meeting and names_herself(said) and self._bus.phase is Phase.ONE_FIRST_MEETING:
                # She just named herself (Paper 05).
                await self._bus.set_chips(self._script["chips"]["naming"])
                await self._bus.set_phase(Phase.ACTIVE)
