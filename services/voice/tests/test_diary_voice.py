"""2.7.0: Dein Tagebuch by voice — One listens quietly until "Fertig", the model writes the entry from what
was told, and it is saved only after a yes."""

from __future__ import annotations

import asyncio

import pytest

from osone_voice import diary
from osone_voice.local_apps import LocalApps, detect
from osone_voice.one import OneAgent
from osone_voice.turns import TurnResult


def run(coro):
    return asyncio.run(coro)


class Orch:
    def __init__(self, keep_ok: bool = True) -> None:
        self.calls: list[tuple[str, str, dict | None]] = []
        self.keep_ok = keep_ok

    async def local(self, method, path, *, json=None, params=None):
        self.calls.append((method, path, json))
        if path == "diary/draft/keep":
            return {"ok": self.keep_ok}
        return {"ok": True, "label": "Dein Tagebuch"}

    async def memories(self):
        return []

    async def assistant_name(self):
        return "One"


class Engine:
    def __init__(self) -> None:
        self.recent: list[str] = []
        self.decided: list[str] = []

    async def decide(self, text):
        self.decided.append(text)
        return TurnResult(None)


class Brain:
    """Stands in for the model: records how it was asked and answers with a fixed entry."""

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.asked: list[dict] = []

    def finish(self, answer):
        return answer.strip()

    async def stream(self, history, note, memory, *, outside=False, check=None, tools=True):
        self.asked.append({"note": note, "tools": tools, "outside": outside})
        yield self.answer


def agent(answer: str = "Ich habe lange geschlafen. Mittags kam Besuch.", keep_ok: bool = True) -> tuple[OneAgent, Orch, Engine, Brain]:
    a = OneAgent.__new__(OneAgent)
    orch, engine, brain = Orch(keep_ok), Engine(), Brain(answer)
    a._orch, a._engine, a._apps, a._brain = orch, engine, LocalApps(orch), brain
    a._spoke_since_hello, a._next_note, a._next_say, a._aloud, a._next_outside = False, None, None, False, False
    a._user_name = a._memory_text = a._name_text = a._lessons_text = ""
    return a, orch, engine, brain


def answer_of(a: OneAgent) -> str:
    async def collect():
        ctx = type("Ctx", (), {"items": []})()
        return "".join([piece async for piece in a.llm_node(ctx, [], None)])

    return run(collect())


@pytest.mark.parametrize("said", ["One, Tagebuch", "Tagebuch.", "Neuer Tagebucheintrag", "Ich möchte Tagebuch schreiben", "Schreib bitte was ins Tagebuch", "Tagebuch bitte"])
def test_the_start_is_recognised(said):
    assert diary.asked(said)


@pytest.mark.parametrize("said", ["Zeig mir das Tagebuch", "Öffne den Reiter Tagebuch", "Mein Opa hat Tagebuch geführt", "Was steht im Tagebuch?", "Tagebuch der Anne Frank"])
def test_other_sentences_do_not_start_an_entry(said):
    assert not diary.asked(said)


def test_the_tab_is_opened_by_its_name():
    assert detect("Zeig mir das Tagebuch").arg == "tagebuch" and detect("Öffne den Reiter Dein Tagebuch").arg == "tagebuch"
    assert detect("Zeig mir Dein Tag").arg == "tag"


def test_done_and_cancel_words():
    assert diary.is_done("Fertig.") and diary.is_done("So, das war's") and diary.is_done("Ich bin fertig") and not diary.is_done("Dann war ich fertig mit der Arbeit")
    assert diary.split_done("Abends dann ins Bett. Fertig.") == ("Abends dann ins Bett.", True)
    assert diary.split_done("Ich war fix und fertig") == ("Ich war fix und fertig", False)
    assert diary.is_cancel("Abbrechen") and diary.is_cancel("Vergiss es") and not diary.is_cancel("Den Termin musste ich abbrechen")


def test_one_listens_quietly_writes_the_entry_and_saves_it_only_after_the_yes():
    a, orch, engine, brain = agent()
    assert run(a.handle_text("One, Tagebuch")) is not None and a._next_say == diary.START_SAY
    assert ("POST", "tab", {"tab": "tagebuch"}) in orch.calls
    assert answer_of(a) == diary.START_SAY and brain.asked == []  # said by the program, not the model
    # while they tell, One says nothing — also for sentences that would otherwise be commands
    assert run(a.handle_text("Also heute habe ich erst mal lange geschlafen.")) is None
    assert run(a.handle_text("Wie ist das Wetter? Das habe ich mich mittags gefragt, als der Besuch kam.")) is None
    assert engine.decided == [] and not any(c[1] == "weather" for c in orch.calls)
    note = run(a.handle_text("Abends dann früh ins Bett. Fertig."))
    assert "lange geschlafen" in note and "Wetter" in note and "früh ins Bett." in note and "Fertig" not in note.split('"""')[1]
    said = answer_of(a)
    assert brain.asked[0]["tools"] is False and brain.asked[0]["outside"] is False
    assert said == "Ich habe notiert: Ich habe lange geschlafen. Mittags kam Besuch. Soll ich das so speichern?"
    draft = next(c for c in orch.calls if c[1] == "diary/draft")
    assert draft[2]["text"] == "Ich habe lange geschlafen. Mittags kam Besuch." and draft[2]["told"].startswith("Also heute habe ich")
    assert not any(c[1] == "diary/draft/keep" for c in orch.calls)  # nothing is saved yet
    run(a.handle_text("Ja, bitte"))
    assert ("POST", "diary/draft/keep", {}) in orch.calls and a._next_say == diary.KEPT_SAY


def test_a_no_keeps_the_draft_and_a_later_yes_saves_nothing():
    a, orch, engine, _ = agent()
    run(a.handle_text("Tagebuch"))
    answer_of(a)
    run(a.handle_text("Heute war ich lange im Garten und habe Laub geharkt."))
    run(a.handle_text("Fertig"))
    answer_of(a)
    run(a.handle_text("Nein"))
    assert a._next_say == diary.DROPPED_SAY and not any(c[1] == "diary/draft/keep" for c in orch.calls)
    a._next_say = None
    assert run(a.handle_text("Ja")) is None and engine.decided == ["Ja"]  # the question is over: ordinary talk


def test_cancelling_an_empty_telling_and_a_failed_save_are_said_honestly():
    a, orch, _, brain = agent()
    run(a.handle_text("Tagebuch"))
    run(a.handle_text("Abbrechen"))
    assert a._next_say == diary.CANCEL_SAY and a._diary_told is None
    run(a.handle_text("Tagebuch"))
    run(a.handle_text("Fertig"))
    assert a._next_say == diary.NOTHING_SAY and brain.asked == [] and not any(c[1] == "diary/draft" for c in orch.calls)

    b, orch_b, _, _ = agent(answer="   ")
    run(b.handle_text("Tagebuch"))
    b._next_say = None
    run(b.handle_text("Heute ist eine ganze Menge passiert, wirklich viel."))
    run(b.handle_text("Fertig"))
    assert answer_of(b) == diary.FAILED_SAY and not any(c[1] == "diary/draft" for c in orch_b.calls) and b._diary_asked is None

    c, _, _, _ = agent(keep_ok=False)
    run(c.handle_text("Tagebuch"))
    c._next_say = None
    run(c.handle_text("Heute ist eine ganze Menge passiert, wirklich viel."))
    run(c.handle_text("Fertig"))
    answer_of(c)
    run(c.handle_text("Ja"))
    assert c._next_say == diary.NOT_KEPT_SAY
