"""4.1.0: the search over everything by voice."""

from __future__ import annotations

import pytest
from test_diary_voice import agent, answer_of, run

from osone_voice import find


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("One, was habe ich über Anna?", "Anna"),
        ("Was hab ich über Anna geschrieben?", "Anna"),
        ("Wann habe ich was über Anna geschrieben?", "Anna"),
        ("Was habe ich zu Weihnachten notiert?", "Weihnachten"),
        ("Durchsuche alles nach Steuerberater", "Steuerberater"),
        ("Durchsuche meine Sachen nach der Werkstatt", "Werkstatt"),
        ("Such in allen meinen Sachen nach Anna", "Anna"),
        ("Suche überall nach Anna", "Anna"),
        ("Wo steht etwas über den Zahnarzt?", "Zahnarzt"),
    ],
)
def test_it_is_heard(said, want):
    assert find.asked(said) == want


@pytest.mark.parametrize(
    "said",
    [
        "Was habe ich zu tun?", "Was habe ich heute?", "Was habe ich zum Frühstück gegessen?", "Such im Internet nach Anna", "Suche nach einem Rezept",
        "Was weißt du über Anna?", "Wann habe ich den Zahnarzt?", "Was habe ich morgen vor?", "Suche alles über Quantenphysik", "Wo steht der Eiffelturm?",
    ],
)  # fmt: skip
def test_other_questions_stay_what_they_are(said):
    assert find.asked(said) is None


def test_one_says_the_finished_sentence():
    a, orch, engine, brain = agent()

    async def local(method, path, *, json=None, params=None):
        orch.calls.append((method, path, json))
        return {"ok": True, "say": "Zu „Anna“ habe ich eine Stelle gefunden, im Tagebuch."}

    orch.local = local
    run(a.handle_text("Was habe ich über Anna?"))
    assert ("POST", "find", {"query": "Anna"}) in orch.calls and not engine.decided
    assert answer_of(a).strip() == "Zu „Anna“ habe ich eine Stelle gefunden, im Tagebuch." and not brain.asked
