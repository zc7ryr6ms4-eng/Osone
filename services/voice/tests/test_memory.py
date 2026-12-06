"""One's memory reaches the model, and "Merk dir …" is recognised."""

from __future__ import annotations

import pytest
from osone_voice.brain import BrainSettings, local_request
from osone_voice.memory import MAX_ITEMS, format_memories, guess_category, name_note, parse_changes, parse_remember

ITEMS = [
    {"category": "people", "summary": "Meine Schwester heißt Jana", "detail": "wohnt in Köln"},
    {"category": "things_you_love", "summary": "Kaffee ohne Zucker", "detail": ""},
    {"category": "promises", "summary": "", "detail": "leer"},
]


def test_memories_become_a_block_for_the_model():
    text = format_memories(ITEMS, "Theo")
    assert "about Theo" in text
    assert "- [Menschen] Meine Schwester heißt Jana (wohnt in Köln)" in text
    assert "- [Was du liebst] Kaffee ohne Zucker" in text
    assert "leer" not in text
    assert format_memories([]) == ""


def test_memory_is_part_of_every_local_request():
    settings = BrainSettings(model="x", effort="low", fallbacks=False, provider="local")
    memory = format_memories(ITEMS, "Theo")
    body = local_request(settings, "PERSONA", [{"role": "user", "content": "Wie heißt meine Schwester?"}], "NOTE", memory)
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][0]["content"].startswith("PERSONA")
    assert "Meine Schwester heißt Jana" in body["messages"][0]["content"]
    assert body["messages"][-1] == {"role": "system", "content": "NOTE"}
    # without memories the persona stands alone
    assert local_request(settings, "PERSONA", [], None)["messages"][0]["content"] == "PERSONA"


@pytest.mark.parametrize(
    ("said", "fact"),
    [
        ("Merk dir, dass ich montags frei habe.", "ich montags frei habe"),
        ("merke dir bitte: Jana hat am 3. Mai Geburtstag", "Jana hat am 3. Mai Geburtstag"),
        ("One, merk dir meine Lieblingsfarbe ist Blau", "meine Lieblingsfarbe ist Blau"),
        ("Vergiss nicht, dass ich keinen Fisch mag", "ich keinen Fisch mag"),
        ("Wie wird das Wetter?", None),
        ("Ich merke mir das selbst.", None),
    ],
)
def test_remember_requests(said, fact):
    assert parse_remember(said) == fact


def test_category_guess():
    assert guess_category("Jana hat am 3. Mai Geburtstag") == "people"
    assert guess_category("ich wohne in Bergheim") == "places"
    assert guess_category("ich keinen Fisch mag, ich hasse ihn") == "things_that_hurt"
    assert guess_category("ich muss bis Freitag den Bericht abgeben") == "promises"
    assert guess_category("meine Lieblingsfarbe ist Blau") == "things_you_love"


def test_a_chosen_name_is_told_to_the_model():
    assert name_note("One") == "" and name_note("  ") == ""
    assert "named you Mira" in name_note("Mira")


# --- 1.0.2: older entries are known when they fit; filler is no fact; "… in …" can be cut in several places


def test_an_older_entry_reaches_the_model_when_it_fits_what_was_said():
    items = [{"category": "things_you_love", "summary": f"Notiz {i}"} for i in range(MAX_ITEMS)]
    items += [{"category": "people", "summary": "Meine Schwester heißt Anna"}, {"category": "things_you_love", "summary": "Ich mag Tomaten"}]
    assert "Anna" not in format_memories(items) and "Anna" not in format_memories(items, said="Hallo, wie geht es dir?")
    block = format_memories(items, said="Wie heißt meine Schwester?")
    assert "Meine Schwester heißt Anna" in block and "Tomaten" not in block and "Notiz 0" in block


@pytest.mark.parametrize("said", ["Merk dir das für später", "Merk dir das bitte", "Merk dir das mal gut"])
def test_filler_is_not_a_fact(said):
    assert parse_remember(said) is None


def test_a_change_with_several_in_is_read_every_way_longest_first():
    assert parse_changes("Ändere im Gedächtnis Tom in Tim") == [("Tom", "Tim")]
    ways = parse_changes("Ändere im Gedächtnis Urlaub in Spanien in Urlaub in Italien")
    assert ("Urlaub in Spanien", "Urlaub in Italien") in ways and ways[-1] == ("Urlaub", "Spanien in Urlaub in Italien")
    assert [len(old) for old, _new in ways] == sorted((len(old) for old, _new in ways), reverse=True)
    assert parse_changes("Wie geht es dir?") == []
