"""2.6.0: "Was liegt an?" — the overview of the day is said word for word, as the orchestrator put it together."""

from __future__ import annotations

import asyncio

import pytest

from osone_voice import briefing
from osone_voice.local_apps import LocalApps
from osone_voice.one import OneAgent
from osone_voice.speech_text import for_speech
from osone_voice.turns import TurnResult

SPOKEN = "Guten Morgen. Heute hast du 2 Termine. Als Nächstes um 11:00 Uhr: Frühstück. Soll ich dir noch die Schlagzeilen vorlesen?"


def run(coro):
    return asyncio.run(coro)


class Orch:
    def __init__(self, answer: dict | None) -> None:
        self.answer = answer
        self.calls: list[tuple[str, str]] = []

    async def local(self, method, path, *, json=None, params=None):
        self.calls.append((method, path))
        if path == "briefing":
            return self.answer
        if path == "press":
            return {"ok": True, "sources": [{"name": "Quelle", "ok": True, "items": [{"title": "Erste Meldung", "link": "https://example.org/1"}]}]}
        return {"ok": True, "label": "Dein Tag"}


class Engine:
    def __init__(self) -> None:
        self.recent: list[str] = []
        self.decided: list[str] = []

    async def decide(self, text):
        self.decided.append(text)
        return TurnResult(None)


def agent(answer: dict | None) -> tuple[OneAgent, Orch, Engine]:
    a = OneAgent.__new__(OneAgent)
    orch, engine = Orch(answer), Engine()
    a._orch, a._engine, a._apps = orch, engine, LocalApps(orch)
    a._spoke_since_hello, a._next_note, a._next_say, a._aloud = False, None, None, True
    return a, orch, engine


@pytest.mark.parametrize(
    "said",
    ["Was liegt an?", "One, was liegt heute an", "Was liegt denn heute so an?", "Gib mir meinen Tagesüberblick", "Lies mir den Überblick vor", "Wie sieht mein Tag aus?"],
)
def test_the_question_is_recognised(said):
    assert briefing.asked(said)


@pytest.mark.parametrize(
    "said",
    ["Was liegt dir an mir?", "Was liegt an der Wand?", "Was steht heute an?", "Ich habe keinen Überblick mehr", "Zeig mir Dein Tag", "Was liegt da auf dem Tisch"],
)
def test_other_sentences_are_left_alone(said):
    assert not briefing.asked(said)


def test_the_overview_is_said_word_for_word_and_the_board_is_opened():
    a, orch, engine = agent({"ok": True, "spoken": SPOKEN, "ask_press": True})
    note = run(a.handle_text("Was liegt an?"))
    assert note is not None and a._next_say == SPOKEN and engine.decided == []
    assert ("POST", "tab") in orch.calls and ("GET", "briefing") in orch.calls
    assert "elf Uhr" in for_speech(a._next_say) and "zwei Termine" in for_speech(a._next_say)
    # her question was asked: a yes right after reads the headlines, through the ordinary press command
    a._next_say = None
    note = run(a.handle_text("Ja, gern"))
    assert ("GET", "press") in orch.calls and "Erste Meldung" in note and a._next_outside is True and a._next_say is None


def test_a_no_or_another_sentence_after_the_question():
    a, orch, engine = agent({"ok": True, "spoken": SPOKEN, "ask_press": True})
    run(a.handle_text("Was liegt an?"))
    run(a.handle_text("Nein danke"))
    assert a._next_say == "Gut, dann lasse ich die Schlagzeilen." and ("GET", "press") not in orch.calls
    # the offer is gone after one sentence: a later yes is ordinary talk
    a._next_say = None
    assert run(a.handle_text("Ja")) is None and engine.decided == ["Ja"]


def test_without_headlines_nothing_is_offered_and_a_missing_overview_is_said_honestly():
    a, orch, engine = agent({"ok": True, "spoken": "Guten Tag. Heute steht nichts im Kalender.", "ask_press": False})
    run(a.handle_text("Was liegt an?"))
    assert a._press_offered is None
    assert run(a.handle_text("Ja")) is None and engine.decided == ["Ja"]
    b, _, _ = agent(None)
    run(b.handle_text("Was liegt an?"))
    assert b._next_say == briefing.UNREACHABLE_SAY and b._press_offered is None
