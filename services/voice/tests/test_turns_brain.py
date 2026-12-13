"""Offline tests for the shared turn engine and the brain's message shaping."""

from __future__ import annotations

import asyncio

from osone_voice.brain import _normalize, persona
from osone_voice.turns import CHAT_NOTE, TurnEngine


def run(coro):
    return asyncio.run(coro)


class FakeUi:
    def __init__(self) -> None:
        self.phase = "active"
        self.chips: list[str] = []

    async def set_phase(self, phase):
        self.phase = phase

    async def set_chips(self, chips):
        self.chips = chips


def engine(chips: list[str] | None = None, **kw) -> tuple[TurnEngine, FakeUi]:
    ui = FakeUi()
    ui.chips = list(chips or [])
    return TurnEngine(ui=ui, asleep_phase="asleep", active_phase="active", **kw), ui


def test_chat_note():
    eng, _ = engine()
    result = run(eng.decide("how are you"))
    assert result.note == CHAT_NOTE and result.chat


def test_hold_chip_interrupts_quietly():
    eng, _ = engine(["Warte kurz"])
    result = run(eng.decide("Warte kurz!"))
    assert result.note is None and result.interrupt


def test_first_meeting_overlay_until_named():
    eng, ui = engine(user_name="Nick", first_meeting=True)
    assert "first time" in run(eng.decide("hi")).note
    ui.chips = ["Gefällt mir", "Lieber ein anderer"]
    assert not run(eng.decide("Gefällt mir")).chat
    assert "first time" not in run(eng.decide("so")).note


def test_goodnight_sleeps_and_next_turn_wakes():
    eng, ui = engine(["Gute Nacht, One"])
    run(eng.decide("Gute Nacht, One"))
    assert ui.phase == "asleep"
    run(eng.decide("morning"))
    assert ui.phase == "active"


def test_the_chips_on_screen_are_the_fixed_ones():
    eng, _ = engine()
    assert eng.chips() == ["Zeig mal", "Warte kurz", "Gute Nacht, One"]


def test_normalize_merges_and_starts_with_user():
    msgs = _normalize(
        [
            {"role": "assistant", "content": "Hello, I'm here."},
            {"role": "user", "content": "hi"},
            {"role": "user", "content": "you there?"},
            {"role": "system", "content": "ignored"},
            {"role": "assistant", "content": "Yes."},
        ]
    )
    assert msgs == [{"role": "user", "content": "hi\nyou there?"}, {"role": "assistant", "content": "Yes."}]


def test_persona_forbids_stage_directions_and_names_no_other_model():
    text = persona()
    assert "Never write bracketed" in text
    for word in ("Claude", "Hermes", "Fish", "Muse", "helpers"):
        assert word not in text, word
