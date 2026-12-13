"""Offline tests: no LiveKit and no running services needed."""

from __future__ import annotations

import asyncio

import pytest

from osone_voice.cues import strip_cues, strip_cues_stream
from osone_voice.onboarding import Dossier, judge_hesitant, judge_voice, load_script
from osone_voice.router import Route, route


def run(coro):
    return asyncio.run(coro)


async def collect(chunks):
    async def gen():
        for c in chunks:
            yield c

    return "".join([x async for x in strip_cues_stream(gen())])


# --- cues -------------------------------------------------------------------


def test_strip_cues_keeps_words():
    assert strip_cues("[softly, amused] Okay, [small laugh] I have to hear it.") == "Okay, I have to hear it."


def test_strip_cues_stream_handles_split_brackets():
    assert run(collect(["[soft", "ly] Hello, I'm ", "here. [small ", "laugh] Hi."])) == "Hello, I'm here. Hi."


def test_strip_cues_leaves_long_brackets():
    long = "[" + "x" * 120 + "]"
    assert strip_cues(long) == long


# --- router -----------------------------------------------------------------


def test_exact_chip_is_a_chip():
    assert route("hold on a sec!", ["Hold on a sec"]) == Route(kind="chip", chip="Hold on a sec")


def test_everything_else_is_talk():
    assert route("how are you", []) == Route(kind="chat")
    assert route("check my email", ["Zeig mal"]) == Route(kind="chat")


# --- onboarding ---------------------------------------------------------------


def test_script_has_every_line():
    script = load_script()
    for key in ["welcome", "q1_social", "q1_hesitance", "q2_voice", "q3_mother", "q3_cutoff", "handoff"]:
        assert script["operator"][key]
    assert "{name}" in script["operator"]["welcome"]


@pytest.mark.parametrize(
    ("answer", "expected"),
    [("Um, I guess, I don't know, kind of social?", True), ("Social. Definitely.", False)],
)
def test_hesitance(answer, expected):
    assert judge_hesitant(answer) is expected


@pytest.mark.parametrize(
    ("answer", "expected"),
    [("Female", "female"), ("a man's voice please", "male"), ("you choose", "surprise"), ("hmm", None)],
)
def test_voice_answer(answer, expected):
    assert judge_voice(answer, ["Female", "Male", "Surprise me"]) == expected


def test_dossier_memory_text():
    d = Dossier(name="Theo", social="Not really", hesitant=True, mother="Well, she")
    text = d.as_memory_text()
    assert "Theo" in text and "hesitant" in text and "cut off" in text


def test_names_herself_only_when_naming():
    from osone_voice.turns import names_herself

    assert names_herself("Hm. One. I just picked it.")
    assert names_herself("You can call me One.")
    assert names_herself("I think my name is One!")
    assert names_herself("How about One?")
    assert names_herself("Nenn mich One.")
    assert names_herself("Ich glaube, ich heiße One!")
    assert names_herself("Hm. One. Hab ich mir gerade ausgesucht.")
    assert not names_herself("One second, let me look.")
    assert not names_herself("One of those is from your sister.")
    assert not names_herself("I found three, and the first one is cheapest.")
    assert not names_herself("Give me one moment.")
