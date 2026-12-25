"""Erinnerungen und Timer by voice (5.0.0): the sentences, the moments they mean, and what they must leave alone."""

import asyncio
from datetime import datetime

import pytest

from osone_voice import reminders as r

NOW = datetime(2026, 12, 25, 10, 0)  # a Friday


@pytest.mark.parametrize(
    ("said", "text", "due"),
    [
        ("One, erinnere mich morgen um 9 Uhr an den Zahnarzt.", "Zahnarzt", datetime(2026, 12, 26, 9, 0)),
        ("Erinnere mich um halb vier daran, Anna anzurufen", "Anna anzurufen", datetime(2026, 12, 25, 15, 30)),
        ("Kannst du mich übermorgen um 14:30 Uhr an die Werkstatt erinnern?", "Werkstatt", datetime(2026, 12, 27, 14, 30)),
        ("Erinnere mich am Montag um acht Uhr dreißig an den Müll", "Müll", datetime(2026, 12, 28, 8, 30)),
        ("Bitte erinnere mich am 3. Januar um 10 Uhr an die Steuer", "Steuer", datetime(2027, 1, 3, 10, 0)),
        ("Erinnere mich heute Abend um 8, dass ich die Blumen gießen muss", "die Blumen gießen", datetime(2026, 12, 25, 20, 0)),
        ("Erinner mich morgen um drei an den Kuchen", "Kuchen", datetime(2026, 12, 26, 15, 0)),
        ("Erinnere mich morgen früh um 5 an den Zug", "Zug", datetime(2026, 12, 26, 5, 0)),
        ("Erinnere mich um 9 Uhr an die Tabletten", "Tabletten", datetime(2026, 12, 25, 21, 0)),
        ("Erinnere mich um viertel nach zwölf an das Essen", "Essen", datetime(2026, 12, 25, 12, 15)),
        ("Erinnere mich Freitag um 11 Uhr ans Backen", "Backen", datetime(2027, 1, 1, 11, 0)),
        ("Weck mich morgen um 7 Uhr", "aufstehen", datetime(2026, 12, 26, 7, 0)),
        ("Erinnere mich in drei Tagen um 12 Uhr an das Paket", "Paket", datetime(2026, 12, 28, 12, 0)),
        ("Erinnere mich um zehn vor elf an den Braten", "Braten", datetime(2026, 12, 25, 10, 50)),
    ],
)
def test_a_moment_is_understood(said, text, due):
    wish = r.parse(said, NOW)
    assert wish is not None and wish.kind == "add"
    assert (wish.text, wish.due) == (text, due)


@pytest.mark.parametrize(
    ("said", "text", "seconds", "timer"),
    [
        ("Erinnere mich in 20 Minuten an die Wäsche", "Wäsche", 1200, False),
        ("Erinnere mich in einer halben Stunde an den Ofen", "Ofen", 1800, False),
        ("Erinnere mich in einer Stunde und 15 Minuten an den Ofen", "Ofen", 4500, False),
        ("Stell einen Timer auf zehn Minuten", "", 600, True),
        ("One, stell mir bitte einen Timer für die Nudeln auf 8 Minuten.", "Nudeln", 480, True),
        ("Timer 5 Minuten für die Eier", "Eier", 300, True),
        ("Starte einen 25-Minuten-Timer", "", 1500, True),
        ("Stell einen Timer auf anderthalb Stunden", "", 5400, True),
        ("Timer auf fünfundvierzig Sekunden", "", 45, True),
    ],
)
def test_a_span_is_understood(said, text, seconds, timer):
    wish = r.parse(said, NOW)
    assert wish is not None and wish.kind == "add"
    assert (wish.text, wish.seconds, wish.timer) == (text, seconds, timer)


@pytest.mark.parametrize(
    "said",
    [
        "Das erinnert mich an meine Oma",
        "Ich erinnere mich an den Urlaub",
        "Kannst du dich an gestern erinnern?",
        "Erinnerst du dich an Anna?",
        "Was liegt an?",
        "Merk dir, dass ich montags frei habe",
        "Wie ist das Wetter morgen um 9 Uhr?",
        "Stell die letzte Sicherung wieder her",
    ],
)
def test_other_sentences_are_left_alone(said):
    assert r.parse(said, NOW) is None


def test_what_is_missing_is_asked_for():
    wish = r.parse("Erinnere mich morgen an den Zahnarzt", NOW)
    assert wish.kind == "ask" and r.ask_say(wish) == "Um wie viel Uhr soll ich dich erinnern?"
    assert r.parse("Stell einen Timer", NOW).kind == "ask"
    assert r.parse("Erinnere mich jeden Morgen um 8 an die Tabletten", NOW).kind == "again"


def test_the_other_wishes():
    assert r.parse("Welche Erinnerungen habe ich?", NOW).kind == "list"
    assert r.parse("Wie lange läuft der Timer noch?", NOW).kind == "left"
    assert r.parse("Stopp den Timer", NOW).kind == "drop"
    drop = r.parse("Lösche die Erinnerung an den Zahnarzt", NOW)
    assert (drop.kind, drop.text) == ("drop", "Zahnarzt")


def test_a_past_time_today_is_not_moved_silently():
    assert r.parse("Erinnere mich heute früh um 8 Uhr an den Bus", NOW).due < NOW  # the orchestrator says it is over


def test_what_one_repeats():
    assert r.added_say(r.parse("Erinnere mich morgen um 9 an den Zahnarzt", NOW), NOW) == "Gut, ich erinnere dich morgen um 9:00 Uhr: Zahnarzt."
    assert r.added_say(r.parse("Erinnere mich in einer Stunde an den Ofen", NOW), NOW) == "Gut, ich erinnere dich in einer Stunde: Ofen."
    assert r.added_say(r.parse("Timer auf 10 Minuten für den Tee", NOW), NOW) == "Der Timer für Tee läuft: 10 Minuten."


def test_right_after_a_reminder():
    assert r.done("Okay, danke") and r.done("Erledigt!") and not r.done("Wie ist das Wetter?") and not r.done("Ja")
    assert r.later("Später") == 600 and r.later("Noch mal in 5 Minuten") == 300 and r.later("Danke") == 0


def test_an_answer_completes_the_wish():
    asked = r.parse("Erinnere mich morgen an den Zahnarzt", NOW)
    assert r.answered(asked, "Um neun", NOW).due == datetime(2026, 12, 26, 9, 0)
    assert r.answered(asked, "Neun", NOW).due == datetime(2026, 12, 26, 9, 0)
    assert r.answered(asked, "Wie ist das Wetter?", NOW) is None
    assert r.answered(r.parse("Stell einen Timer", NOW), "Zehn", NOW).seconds == 600


class Orch:
    def __init__(self, due=()):
        self.calls, self.due = [], list(due)

    async def local(self, method, path, *, json=None, params=None):
        self.calls.append((method, path, json or params))
        if path == "reminders/claim":
            due, self.due = self.due, []
            return {"ok": True, "items": due, "next_in": None}
        return {"ok": True, "items": []}


def agent(orch):
    from types import SimpleNamespace

    from osone_voice.one import OneAgent

    one = OneAgent.__new__(OneAgent)
    one._orch, one._next_say, one._aloud = orch, None, True
    one._engine = SimpleNamespace(recent=[], first_meeting=False)
    one._diary_told = one._diary_capture = one._rung = one._reminder_asked = None
    return one


def test_one_takes_it_and_repeats_the_time():
    orch = Orch()
    one = agent(orch)
    assert asyncio.run(one._reminder_command("Erinnere mich in 20 Minuten an die Wäsche")) is not None
    assert orch.calls == [("POST", "reminders", {"text": "Wäsche", "kind": "erinnerung", "seconds": 1200.0})]
    assert one._next_say == "Gut, ich erinnere dich in 20 Minuten: Wäsche."


def test_one_speaks_by_herself_and_erledigt_ends_it(monkeypatch):
    from osone_voice.one import OneAgent

    item = {"id": "er_1", "kind": "timer", "text": "Nudeln", "say": "Dein Timer für Nudeln ist abgelaufen."}
    orch, said = Orch([item]), []

    class Session:
        user_state, agent_state = "listening", "listening"

        def say(self, text):
            said.append(text)
            one._watching = False

    monkeypatch.setattr(OneAgent, "session", property(lambda self: Session()), raising=False)
    one = agent(orch)
    one._watching = True

    async def run():
        await asyncio.wait_for(one._watch_reminders(), 5)
        await one._reminder_command("Danke")

    asyncio.run(run())
    assert said == ["Dein Timer für Nudeln ist abgelaufen."]
    assert ("DELETE", "reminders", {"id": "er_1"}) in orch.calls and one._next_say == "Alles klar."


def test_one_is_quiet_while_they_tell_about_their_day():
    one = agent(Orch())
    one._diary_told = (["Heute"], 0.0)
    assert not one._free_to_speak()
