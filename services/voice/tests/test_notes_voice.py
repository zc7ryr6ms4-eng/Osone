"""2.8.0: Deine Notizen by voice — the note is what was said, and One's words about it come from the program."""

from __future__ import annotations

import asyncio

import pytest

from osone_voice import notes
from osone_voice.local_apps import LocalApps, detect
from osone_voice.one import OneAgent
from osone_voice.turns import TurnResult


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("One, notiere: Milch kaufen", "Milch kaufen"),
        ("Notiere Milch kaufen.", "Milch kaufen"),
        ("Notiz: Reifen wechseln lassen", "Reifen wechseln lassen"),
        ("Schreib bitte auf, Geschenk für Samstag besorgen", "Geschenk für Samstag besorgen"),
        ("Mach mir eine Notiz: Steuerunterlagen", "Steuerunterlagen"),
        ("Häng einen Zettel an die Tafel: Milch kaufen", "Milch kaufen"),
    ],
)
def test_a_note_to_pin_is_what_was_said(said, want):
    assert notes.to_add(said) == want


@pytest.mark.parametrize("said", ["Ich habe mir eine Notiz gemacht", "Notier dir, dass ich Tee mag", "Zeig meine Notizen", "Notiz", "Schreib was ins Tagebuch"])
def test_other_sentences_pin_nothing(said):
    assert notes.to_add(said) is None


def test_taking_off_reading_and_the_tab():
    assert notes.to_take("Nimm den Zettel Milch ab") == "Milch"
    assert notes.to_take("One, streich die Notiz mit dem Geschenk") == "Geschenk"
    assert notes.to_take("Lösch bitte die Notiz Reifen wechseln") == "Reifen wechseln"
    assert notes.to_take("Nimm den Hörer ab") is None
    assert notes.to_read("Lies mir meine Notizen vor") and notes.to_read("Was steht auf meinen Notizen?") and not notes.to_read("Zeig meine Notizen")
    assert detect("Zeig meine Notizen").arg == "notizen" and detect("Öffne den Reiter Deine Notizen").arg == "notizen"


def test_what_one_says_is_put_together_by_the_program():
    assert notes.added_say("Milch kaufen") == "Notiert: Milch kaufen."
    assert notes.taken_say("Milch kaufen") == "Der Zettel „Milch kaufen“ ist abgenommen."
    assert notes.choose_say([]) == "Dazu finde ich keinen Zettel."
    assert "„Milch kaufen“ oder „Milchreis kochen“" in notes.choose_say([{"text": "Milch kaufen"}, {"text": "Milchreis kochen"}])
    assert notes.read_say([]) == notes.EMPTY_SAY
    assert notes.read_say([{"text": "Milch kaufen"}]) == "Du hast eine Notiz: Milch kaufen."
    many = [{"text": f"Zettel {n}"} for n in range(1, 11)]
    assert notes.read_say(many).startswith("Du hast 10 Notizen: Zettel 1. Zettel 2.") and notes.read_say(many).endswith("Und 2 weitere stehen im Reiter Deine Notizen.")


class Orch:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict | None]] = []
        self.take: dict | None = {"ok": True, "note": {"text": "Milch kaufen"}}

    async def local(self, method, path, *, json=None, params=None):
        self.calls.append((method, path, json))
        if (method, path) == ("POST", "notes"):
            return {"ok": True, "note": {"id": "x", "text": json["text"], "at": ""}}
        if path == "notes/take":
            return self.take
        if (method, path) == ("GET", "notes"):
            return {"ok": True, "notes": [{"text": "Milch kaufen"}, {"text": "Reifen wechseln"}]}
        return {"ok": True}


class Engine:
    def __init__(self) -> None:
        self.recent: list[str] = []
        self.decided: list[str] = []

    async def decide(self, text):
        self.decided.append(text)
        return TurnResult(None)


def agent() -> tuple[OneAgent, Orch, Engine]:
    a = OneAgent.__new__(OneAgent)
    orch, engine = Orch(), Engine()
    a._orch, a._engine, a._apps = orch, engine, LocalApps(orch)
    a._spoke_since_hello, a._next_note, a._next_say, a._aloud = False, None, None, True
    return a, orch, engine


def test_pinning_taking_off_and_reading_through_one():
    a, orch, engine = agent()
    assert run(a.handle_text("One, notiere: Milch kaufen")) is not None
    assert ("POST", "notes", {"text": "Milch kaufen"}) in orch.calls and a._next_say == "Notiert: Milch kaufen." and engine.decided == []
    run(a.handle_text("Nimm den Zettel Milch ab"))
    assert ("POST", "notes/take", {"words": "Milch"}) in orch.calls and a._next_say == "Der Zettel „Milch kaufen“ ist abgenommen."
    orch.take = {"ok": False, "found": [{"text": "Milch kaufen"}, {"text": "Milchreis kochen"}]}
    run(a.handle_text("Nimm den Zettel Milch ab"))
    assert a._next_say.startswith("Dazu passen mehrere Zettel")
    run(a.handle_text("Lies mir meine Notizen vor"))
    assert a._next_say == "Du hast 2 Notizen: Milch kaufen. Reifen wechseln."
    orch.take = None
    run(a.handle_text("Nimm den Zettel Milch ab"))
    assert a._next_say == notes.UNREACHABLE_SAY


def test_the_diary_and_the_memory_keep_their_sentences():
    a, orch, _ = agent()
    # while they tell their day, "Notiere …" is part of the telling
    run(a.handle_text("One, Tagebuch"))
    assert run(a.handle_text("Notiere mal, heute war ich im Garten")) is None
    assert not any(c[1] == "notes" for c in orch.calls)
