"""One: LiveKit turn-taking, our brain, and a voice on this computer.

The words come from Brain (the language model in Ollama on this computer).
Turn decisions come from TurnEngine.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterable
from datetime import datetime
from typing import Any

from livekit.agents import Agent, ModelSettings, StopResponse, llm

from . import briefing, diary, find, notes, reminders
from .backup_voice import CONFIRM_SECONDS, entries, is_no, is_yes, parse_backup, pick, spoken_when, stand, through_entries, with_entries
from .brain import BROKEN_OFF, Brain, wrap_outside
from .bus import Bus, Phase
from .cues import strip_cues_stream
from .onboarding import load_script
from .knowledge import knowledge_question
from .local_apps import LocalApps, read_along_note, weather_note
from .local_speech import interrupt_now
from .lessons import format_lessons, parse_lesson
from .memory import format_memories, guess_category, name_note, parse_changes, parse_forget, parse_remember
from .speech_text import for_speech
from .tasks import in_background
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
        # The note for the next answer holds text written by strangers (mail, news, a page).
        self._next_outside = False
        # A restore One has asked about: (backup id, when asked). Only a spoken yes right after carries it out.
        self._restore_pending: tuple[str, float] | None = None
        self._next_say: str | None = None  # said word for word instead of asking the model
        # One has just asked "Soll ich dir noch die Schlagzeilen vorlesen?": when. A yes right after reads them.
        self._press_offered: float | None = None
        # Dein Tagebuch (2.7.0). While they tell about their day: (what was told so far, when it began); One is quiet.
        self._diary_told: tuple[list[str], float] | None = None
        # What was told, for the answer in which the model writes the entry; then when One asked whether to save it.
        self._diary_capture: str | None = None
        self._diary_asked: float | None = None
        # Erinnerungen (5.0.0): the one whose time One has just asked for; what she has just said by herself; still here?
        self._reminder_asked: tuple[reminders.Wish, float] | None = None
        self._rung: tuple[list[dict[str, Any]], float] | None = None
        self._watching = False
        self._next_check: str | None = None  # words to check on the web first: the turn is a question of knowledge
        self._orch = orch
        self._user_name = user_name
        self._memory_text = ""
        self._name_text = ""
        self._apps = LocalApps(orch) if orch is not None else None
        self._assistant_name = "One"
        self._lessons_text = ""
        if orch is not None:
            brain.lookup = self._lookup  # One may search the web, read pages and save to her memory on her own

    async def on_enter(self) -> None:
        await self._bus.set_voice(self._voice_key)
        if self._engine.first_meeting:
            await self._bus.set_phase(Phase.ONE_FIRST_MEETING)
            await self._bus.set_chips([])
            self.session.say(self._script["one"]["first_words"])
            in_background(self._nudge_if_silent())
        else:
            await self._bus.set_phase(Phase.ACTIVE)
            await self._bus.set_chips(self._engine.chips())
        if self._orch is not None:
            self._assistant_name = await self._orch.assistant_name() or "One"
            if not self._watching:
                self._watching = True
                in_background(self._watch_reminders())

    async def on_exit(self) -> None:
        self._watching = False

    def _free_to_speak(self) -> bool:
        """Never into a sentence, hers or theirs, nor while they tell about their day."""
        if self._engine.first_meeting or self._diary_told is not None or self._diary_capture is not None:
            return False
        return getattr(self.session, "user_state", "") != "speaking" and getattr(self.session, "agent_state", "") not in ("speaking", "thinking", "initializing")

    async def _watch_reminders(self) -> None:
        """5.0.0: when the time of a reminder or timer has come, One says it by herself."""
        assert self._orch is not None
        wait = 1.0
        while self._watching:
            await asyncio.sleep(wait)
            if not self._watching or not self._free_to_speak():
                wait = 1.0
                continue
            got = await self._orch.local("POST", "reminders/claim", json={})
            next_in = (got or {}).get("next_in")
            wait = min(5.0, max(0.3, float(next_in))) if next_in is not None else 5.0
            due = list((got or {}).get("items") or [])
            if not due:
                continue
            words = " ".join(str(i.get("say") or "") for i in due)
            try:
                self.session.say(for_speech(words) if self._aloud else words)
            except RuntimeError as exc:  # the conversation has just ended: it is said in the next one
                log.info("reminder not said: %s", exc)
                for item in due:
                    await self._orch.local("POST", "reminders/unclaim", params={"id": str(item["id"])})
                return
            self._rung = (due, time.time())
            self._engine.recent.append(f"one: {words}")

    async def _nudge_if_silent(self) -> None:
        await asyncio.sleep(float(self._script["one"].get("nudge_after_s", 3.5)) + 1.5)
        if not self._spoke_since_hello:
            self.session.say(self._script["one"]["nudge_after_silence"])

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
        spoken = bool(text)
        if spoken:
            await self._doing(f"One hat zugehört: „{text[:90]}“")
        # Dein Tagebuch: "One, Tagebuch", then One listens quietly until "Fertig" and writes the entry.
        # First of all: while they tell about their day, no sentence is a command.
        if spoken and self._orch is not None:
            diary_note = await self._diary_command(text)
            if diary_note == "":
                return None  # still telling: One says nothing
            if diary_note is not None:
                self._engine.recent.append("user: (Tagebuch)")
                self._next_note = diary_note
                self._next_outside = False
                return diary_note
        # Erinnerungen und Timer: "Erinnere mich morgen um neun an den Zahnarzt", "Timer auf zehn Minuten".
        if spoken and self._orch is not None:
            reminder_note = await self._reminder_command(text)
            if reminder_note is not None:
                self._engine.recent.append(f"user: {text}")
                self._next_note = reminder_note
                self._next_outside = False
                return reminder_note
        # Deine Notizen: "Notiere: Milch kaufen", "Nimm den Zettel Milch ab", "Lies meine Notizen vor".
        if spoken and self._orch is not None:
            notes_note = await self._notes_command(text)
            if notes_note is not None:
                self._engine.recent.append(f"user: {text}")
                self._next_note = notes_note
                self._next_outside = False
                return notes_note
        # Die Suche über alles: "Was habe ich über Anna geschrieben?" The finished sentence is said word for word.
        if spoken and self._orch is not None:
            find_note = await self._find_command(text)
            if find_note is not None:
                self._engine.recent.append(f"user: {text}")
                self._next_note = find_note
                self._next_outside = False
                return find_note
        # Memory by voice: back up, restore (only after a spoken yes), remember, correct, forget.
        # Done here, so it works with every model and no text the model reads can set it off.
        if spoken and self._orch is not None:
            memory_note = await self._backup_command(text)
            if memory_note is None:
                memory_note = await self._memory_command(text)
            if memory_note is not None:
                self._engine.recent.append(f"user: {text}")
                self._next_note = memory_note
                return memory_note
        # Der Tagesüberblick ("Was liegt an?"): the orchestrator's finished sentences, said word for word.
        if spoken and self._orch is not None:
            overview_note = await self._briefing_command(text)
            if overview_note is not None:
                self._engine.recent.append(f"user: {text}")
                self._next_note = overview_note
                self._next_outside = "press sources" in overview_note
                return overview_note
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
        self._next_outside = False
        return result.note

    async def _diary_command(self, text: str) -> str | None:
        """Dein Tagebuch by voice. Returns a note when One answers, "" while she only listens, None when the
        sentence has nothing to do with the diary."""
        assert self._orch is not None
        tell = " Say it in German, in one short sentence."
        telling, self._diary_told = getattr(self, "_diary_told", None), None
        if telling is not None and time.time() - telling[1] <= diary.LISTEN_SECONDS:
            parts, began = telling
            if diary.is_cancel(text):
                self._next_say = diary.CANCEL_SAY
                return "They cancelled the diary entry; nothing was written down." + tell
            more, done = diary.split_done(text)
            if more:
                parts.append(more)
            if not done:
                self._diary_told = (parts, began)
                await self._doing("One hört deinem Tag zu. Sag „Fertig“, wenn du fertig bist.")
                return ""
            told = " ".join(parts).strip()
            if len(told.split()) < diary.MIN_WORDS:
                self._next_say = diary.NOTHING_SAY
                return "They ended the diary entry without telling anything; nothing was written down." + tell
            await self._doing("One schreibt deinen Eintrag")
            self._diary_capture = told
            return diary.write_note(told)
        asked_at, self._diary_asked = getattr(self, "_diary_asked", None), None
        if asked_at is not None and time.time() - asked_at <= diary.CONFIRM_SECONDS:
            if is_yes(text):
                kept = await self._orch.local("POST", "diary/draft/keep", json={})
                ok = bool(kept and kept.get("ok"))
                self._next_say = diary.KEPT_SAY if ok else diary.NOT_KEPT_SAY
                return ("They said yes; the diary entry is saved." if ok else "Saving the diary entry did not work; the draft is still there.") + tell
            if is_no(text):
                self._next_say = diary.DROPPED_SAY
                return "They did not want the entry saved as it is; the draft waits in the diary tab." + tell
        if not diary.asked(text):
            return None
        await self._orch.local("POST", "tab", json={"tab": "tagebuch"})
        self._diary_told = ([], time.time())
        self._next_say = diary.START_SAY
        await self._doing("One hört deinem Tag zu. Sag „Fertig“, wenn du fertig bist.")
        return "They want to tell you about their day for the diary. Ask them to begin." + tell

    async def _notes_command(self, text: str) -> str | None:
        """Deine Notizen by voice (2.8.0). The note is what they said, word for word; what One says about it is
        put together by the program and said as it is."""
        assert self._orch is not None
        tell = " Say it in German, in one short sentence."
        if (words := notes.to_add(text)) is not None:
            put = await self._orch.local("POST", "notes", json={"text": words})
            if put is None:
                self._next_say = notes.UNREACHABLE_SAY
            elif not put.get("ok"):
                self._next_say = str(put.get("message") or "Die Notiz konnte ich nicht anheften.")
            else:
                self._next_say = notes.added_say(str((put.get("note") or {}).get("text") or words))
            return "They asked you to pin a note; you have just told them whether it worked." + tell
        if (words := notes.to_take(text)) is not None:
            took = await self._orch.local("POST", "notes/take", json={"words": words})
            if took is None:
                self._next_say = notes.UNREACHABLE_SAY
            elif took.get("ok"):
                self._next_say = notes.taken_say(str((took.get("note") or {}).get("text") or words))
            else:
                self._next_say = notes.choose_say(list(took.get("found") or []))
            return "They asked you to take a note off; you have just told them what happened." + tell
        if notes.to_read(text):
            got = await self._orch.local("GET", "notes")
            self._next_say = notes.read_say(list(got.get("notes") or [])) if got is not None and got.get("ok") else notes.UNREACHABLE_SAY
            return "You have just read their notes to them, word for word." + tell
        return None

    async def _reminder_command(self, text: str) -> str | None:
        """Erinnerungen und Timer by voice (5.0.0). What One says about it is put together by the program."""
        assert self._orch is not None
        note = "They asked you about their reminders or timers; you have just told them. Say it in German, in one short sentence."
        now = datetime.now()
        rung, self._rung = getattr(self, "_rung", None), None
        if rung is not None and time.time() - rung[1] <= reminders.DONE_SECONDS:
            again = reminders.later(text)
            if again or reminders.done(text):
                for item in rung[0]:
                    if again:
                        put = await self._orch.local("POST", "reminders", json={"text": item["text"], "kind": item["kind"], "seconds": again})
                        if not put or not put.get("ok"):
                            self._next_say = reminders.UNREACHABLE_SAY
                            return note
                    await self._orch.local("DELETE", "reminders", params={"id": str(item["id"])})
                self._next_say = f"Gut, in {reminders.length(again)} noch einmal." if again else "Alles klar."
                return note
        asked, self._reminder_asked = getattr(self, "_reminder_asked", None), None
        wish = reminders.parse(text, now)
        if wish is None and asked is not None and time.time() - asked[1] <= reminders.ASK_SECONDS:
            if is_no(text):
                self._next_say = "Gut, dann nicht."
                return note
            wish = reminders.answered(asked[0], text, now)
        if wish is None:
            return None
        if wish.kind == "again":
            self._next_say = reminders.AGAIN_SAY
            return note
        if wish.kind == "ask" or (wish.kind == "add" and not wish.timer and len(wish.text) < 2):
            self._reminder_asked = (wish, time.time())
            self._next_say = reminders.ask_say(wish)
            return note
        if wish.kind == "add":
            when = {"seconds": wish.seconds} if wish.seconds else {"at": wish.due.isoformat() if wish.due else ""}
            put = await self._orch.local("POST", "reminders", json={"text": wish.text, "kind": "timer" if wish.timer else "erinnerung", **when})
            if put is None:
                self._next_say = reminders.UNREACHABLE_SAY
            else:
                self._next_say = reminders.added_say(wish, now) if put.get("ok") else str(put.get("message") or reminders.UNREACHABLE_SAY)
            return note
        got = await self._orch.local("GET", "reminders")
        if got is None or not got.get("ok"):
            self._next_say = reminders.UNREACHABLE_SAY
            return note
        items = list(got.get("items") or [])
        if wish.kind in ("list", "left"):
            self._next_say = reminders.list_say(items, now, timers_only=wish.kind == "left")
            return note
        found = reminders.pick(items, wish)
        if len(found) != 1:
            self._next_say = reminders.which_say(found, wish)
            return note
        gone = await self._orch.local("DELETE", "reminders", params={"id": str(found[0]["id"])})
        self._next_say = reminders.dropped_say(found[0]) if gone and gone.get("ok") else reminders.UNREACHABLE_SAY
        return note

    async def _find_command(self, text: str) -> str | None:
        """Die Suche über alles (4.1.0): the orchestrator looks and opens the page; One says its sentence."""
        assert self._orch is not None
        words = find.asked(text)
        if words is None:
            return None
        await self._doing(f"One sucht nach „{words}“")
        got = await self._orch.local("POST", "find", json={"query": words})
        self._next_say = str(got.get("say") or got.get("message") or find.UNREACHABLE_SAY) if got is not None else find.UNREACHABLE_SAY
        return "You have just searched their own things for them; what was found stands on the page. Say so in German, in one short sentence."

    async def _briefing_command(self, text: str) -> str | None:
        """'Was liegt an?' (2.6.0): today's appointments, the unread mail and the weather, exactly as the "Dein Tag"
        board shows them; then, after a yes to her question, the headlines."""
        assert self._orch is not None
        offered, self._press_offered = getattr(self, "_press_offered", None), None
        if offered is not None and time.time() - offered <= briefing.CONFIRM_SECONDS:
            if is_yes(text) and self._apps is not None:
                await self._doing("One liest die Schlagzeilen")
                return await self._apps.handle("Lies mir die Presse vor")
            if is_no(text):
                self._next_say = "Gut, dann lasse ich die Schlagzeilen."
                return "They do not want the headlines. Say so in a few words, in German."
        if not briefing.asked(text):
            return None
        await self._doing("One stellt deinen Überblick zusammen")
        await self._orch.local("POST", "tab", json={"tab": "tag"})  # the board shows what she says
        data = await self._orch.local("GET", "briefing")
        if data is None or not data.get("ok") or not data.get("spoken"):
            self._next_say = briefing.UNREACHABLE_SAY
            return "The overview of the day could not be put together. Say so honestly, in German."
        self._next_say = str(data["spoken"])
        if data.get("ask_press"):
            self._press_offered = time.time()
        return "You have just told them the overview of their day (appointments, mail, weather), word for word as the program put it together."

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
                "remember": "One trägt etwas ins Gedächtnis ein",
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
        if self._orch is None or not said:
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
            # Asked together: the answer does not wait for three requests one after the other.
            items, name, lessons = await asyncio.gather(
                self._orch.memories(), self._orch.assistant_name(), self._orch.local("GET", "lessons")
            )
            if items is not None:
                self._memory_text = format_memories(items, self._user_name, said)
            if name is not None:
                self._name_text = name_note(name)
                self._assistant_name = name
            if lessons is not None:
                self._lessons_text = format_lessons(lessons.get("items") or [])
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
        memory = await self._memory(said_last)
        if say is None and "press sources" not in (note or ""):
            # What she read along in their press sources in the last 24 hours, when it fits the sentence.
            # It is text written by strangers: marked as such, and the turn counts as one that read outside text.
            if read_along := await self._read_along(said_last):
                note = f"{note}\n\n{read_along}" if note else read_along
                outside = True
        if say is None:
            await self._doing("One denkt nach")
        # Rule 1: nothing is spoken before the whole answer is there. So the answer is collected first,
        # written for the ear (rule 2), and only then handed to the voice in one piece.
        answer = ""
        # Dein Tagebuch: this answer is the entry the model writes from what was told. It gets no tools for it.
        told, self._diary_capture = getattr(self, "_diary_capture", None), None
        if say is None:
            no_tools = {"tools": False} if told is not None else {}
            async for chunk in self._brain.stream(history, note, memory, outside=outside, check=check, **no_tools):
                answer += chunk
            # Rule 1: whole sentences, also when the model was stopped in the middle; rule 3: the source.
            answer = self._brain.finish(answer)
            if told is not None:
                answer = await self._diary_draft(answer, told)
        else:
            answer = say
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

    async def _diary_draft(self, entry: str, told: str) -> str:
        """The entry the model wrote becomes the draft in the diary tab; One reads it out and asks. Nothing is
        saved before the yes."""
        entry = entry.strip()
        if not entry or entry == BROKEN_OFF or self._orch is None:
            return diary.FAILED_SAY
        put = await self._orch.local("POST", "diary/draft", json={"text": entry, "told": told})
        if not put or not put.get("ok"):
            return diary.FAILED_SAY
        self._diary_asked = time.time()
        return diary.spoken(entry)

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
