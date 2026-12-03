"""One listens for her name; "Mute" silences her until "Computer"."""

from __future__ import annotations

import pytest

from osone_voice.wake import Heard, WakeGate, strip_name


@pytest.mark.parametrize(
    ("said", "rest"),
    [
        ("One, wie spät ist es?", "wie spät ist es?"),
        ("Hey One spiel Musik", "Hey spiel Musik"),
        ("Wan, gute Nacht", "gute Nacht"),  # misheard name
        ("Spiel Musik, One.", "Spiel Musik."),
    ],
)
def test_the_name_makes_it_a_command(said, rest):
    assert WakeGate().hear(said, "One") == Heard("pass", rest)


@pytest.mark.parametrize("said", ["Wie spät ist es?", "Spiel Musik", "Gute Nacht", "Ja", "Das Wetter ist schön heute", ""])
def test_without_the_name_nothing_happens(said):
    assert WakeGate().hear(said, "One").kind == "ignore"


def test_a_yes_or_no_counts_only_while_she_waits_for_an_answer():
    gate = WakeGate()
    assert gate.hear("Ja, mach das", "One", awaiting_answer=True) == Heard("pass", "Ja, mach das")
    assert gate.hear("Nein", "One", awaiting_answer=True).kind == "pass"
    assert gate.hear("Ja und dann sind wir gestern noch lange spazieren gegangen im Wald", "One", awaiting_answer=True).kind == "ignore"
    assert gate.hear("Ja", "One").kind == "ignore"


def test_mute_then_only_computer_wakes_her():
    gate = WakeGate()
    assert gate.hear("Mute", "One").kind == "mute" and gate.muted
    assert gate.hear("One, wie spät ist es?", "One").kind == "ignore"
    assert gate.hear("One, gute Nacht", "One").kind == "ignore"
    assert gate.hear("Computer", "One").kind == "unmute" and not gate.muted
    assert gate.hear("One, wie spät ist es?", "One").kind == "pass"


@pytest.mark.parametrize("said", ["Mute.", "One, mute bitte", "Stumm", "Schalte dich stumm"])
def test_ways_to_say_mute(said):
    assert WakeGate().hear(said, "One").kind == "mute"


def test_talking_about_mute_is_not_the_command():
    assert WakeGate().hear("One, was bedeutet mute eigentlich?", "One").kind == "pass"


def test_a_name_from_the_settings_is_used_and_heard_loosely():
    gate = WakeGate()
    assert gate.hear("Samantha, wie geht es dir?", "Samantha") == Heard("pass", "wie geht es dir?")
    assert gate.hear("Samanta, wie geht es dir?", "Samantha").kind == "pass"
    assert gate.hear("One, wie geht es dir?", "Samantha").kind == "ignore"
    assert strip_name("Hallo Welt", "Samantha") == (False, "Hallo Welt")


@pytest.mark.parametrize("said", ["Ohne, wie spät ist es?", "1, spiel Musik", "Eins, was steht heute an?", "On, gute Nacht"])
def test_misheard_name_at_the_start_still_counts(said):
    assert WakeGate().hear(said, "One").kind == "pass"


@pytest.mark.parametrize("said", ["Wann kommt der Bus?", "Das geht nicht ohne dich", "Ohne", "Ich nehme eins davon"])
def test_similar_words_elsewhere_do_not_wake_her(said):
    assert WakeGate().hear(said, "One").kind == "ignore"
