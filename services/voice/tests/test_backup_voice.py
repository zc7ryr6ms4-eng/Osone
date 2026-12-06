"""Backing up One's memory by voice: the sentences, the question first, and only a spoken yes restores."""

from __future__ import annotations

import asyncio
from datetime import datetime

import pytest
from osone_voice import backup_voice as V
from osone_voice.memory import parse_forget, parse_remember
from osone_voice.one import OneAgent

NOW = datetime(2026, 12, 5, 21, 0).timestamp()
TODAY, YESTERDAY, OLDER = datetime(2026, 12, 5, 3, 0).timestamp(), datetime(2026, 12, 4, 18, 42).timestamp(), datetime(2026, 11, 3, 3, 0).timestamp()


@pytest.mark.parametrize(
    ("said", "means"),
    [
        ("Sichere dein Gedächtnis", ("make", "")),
        ("One, sichere bitte dein Gedächtnis.", ("make", "")),
        ("Mach eine Sicherung", ("make", "")),
        ("Erstelle bitte ein Backup vom Gedächtnis", ("make", "")),
        ("Kannst du dein Gedächtnis sichern?", ("make", "")),
        ("Wann wurde zuletzt gesichert?", ("when", "")),
        ("Wann war die letzte Sicherung?", ("when", "")),
        ("Gibt es eine Sicherung von deinem Gedächtnis?", ("when", "")),
        ("Stell die letzte Sicherung wieder her", ("restore", "latest")),
        ("Hol die Sicherung von gestern zurück", ("restore", "yesterday")),
        ("Stelle dein Gedächtnis von gestern wieder her", ("restore", "yesterday")),
        ("Kannst du das Backup wiederherstellen?", ("restore", "latest")),
        ("Bist du sicher?", None),
        ("Das ist sicher ein schöner Tag", None),
        ("Merk dir, dass ich die Sicherung am Sonntag prüfe", None),
        ("Öffne den Reiter Gedächtnis", None),
        ("Wie ist das Wetter?", None),
        ("", None),
    ],
)
def test_the_sentences_one_understands(said, means):
    assert V.parse_backup(said) == means


def test_backup_sentences_are_not_taken_for_remembering_or_forgetting():
    for said in ("Sichere dein Gedächtnis", "Stell die letzte Sicherung wieder her", "Wann wurde zuletzt gesichert?"):
        assert parse_remember(said) is None and parse_forget(said) is None


@pytest.mark.parametrize("said", ["Ja", "ja bitte", "Ja, mach das.", "Okay", "Genau", "Jawohl!", "Mach das"])
def test_a_clear_yes(said):
    assert V.is_yes(said) is True


@pytest.mark.parametrize("said", ["Nein", "Ja, nein, lieber nicht", "Jahreszeiten sind schön", "", "Vielleicht", "Was ist das Wetter", "Ja aber erzähl mir vorher noch was über den Stand von gestern bitte"])
def test_everything_else_is_not_a_yes(said):
    assert V.is_yes(said) is False


def test_times_are_said_the_way_people_say_them():
    assert V.spoken_when(TODAY, NOW) == "heute um 03:00 Uhr"
    assert V.spoken_when(YESTERDAY, NOW) == "gestern um 18:42 Uhr"
    assert V.spoken_when(OLDER, NOW) == "am 3. November um 03:00 Uhr"
    assert V.entries(1) == "1 Eintrag" and V.entries(3) == "3 Einträge" and V.entries(None) == "0 Einträge"
    assert V.with_entries(1) == "einem Eintrag" and V.with_entries(3) == "3 Einträgen" and V.with_entries(None) == "0 Einträgen"
    assert V.through_entries(1) == "einen Eintrag" and V.through_entries(2) == "2 Einträge"
    assert V.stand(TODAY, NOW) == "von heute um 03:00 Uhr" and V.stand(YESTERDAY, NOW) == "von gestern um 18:42 Uhr"
    assert V.stand(OLDER, NOW) == "vom dritten November um 03:00 Uhr"
    assert [V.day_word(d) for d in (1, 7, 12, 19, 20, 21, 30, 31)] == ["ersten", "siebten", "zwölften", "neunzehnten", "zwanzigsten", "einundzwanzigsten", "dreißigsten", "einunddreißigsten"]
    backups = [{"id": "a", "created_at": TODAY}, {"id": "b", "created_at": YESTERDAY}]
    assert V.pick(backups, "latest", NOW)["id"] == "a" and V.pick(backups, "yesterday", NOW)["id"] == "b"
    assert V.pick(backups[:1], "yesterday", NOW) is None and V.pick([], "latest", NOW) is None


class Orch:
    def __init__(self):
        self.calls: list[tuple[str, str]] = []
        this_morning = datetime.now().replace(hour=3, minute=0, second=0, microsecond=0).timestamp()
        self.backups = [{"id": "gedaechtnis-2026-12-05_030000", "created_at": this_morning, "memories": 2}]
        self.fail = False

    async def local(self, method, path, *, json=None, params=None):
        self.calls.append((method, path))
        if path == "activity":
            return {"ok": True}
        if self.fail:
            return {"ok": False, "message": "Diese Sicherung gibt es nicht."}
        if method == "GET":
            return {"auto": True, "dir": "~/OSone-Sicherung", "backups": self.backups, "today": {"memories": 3}}
        if path == "backup":
            return {"ok": True, "backup": {"memories": 3}, "dir": "~/OSone-Sicherung"}
        return {"ok": True, "restored": self.backups[0]}


def agent() -> tuple[OneAgent, Orch]:
    a = OneAgent.__new__(OneAgent)
    a._orch = Orch()
    return a, a._orch


def did(orch: Orch) -> list[tuple[str, str]]:
    return [c for c in orch.calls if c[1] != "activity"]


def test_backing_up_and_asking_when():
    a, orch = agent()
    note = asyncio.run(a._backup_command("Sichere dein Gedächtnis"))
    assert "just backed up" in note and "3 Einträge" in note and did(orch) == [("POST", "backup")]
    note = asyncio.run(a._backup_command("Wann wurde zuletzt gesichert?"))
    assert "last backed up" in note and "03:00 Uhr" in note and "2 Einträge" in note
    orch.backups = []
    assert "no backup of your memory yet" in asyncio.run(a._backup_command("Wann war die letzte Sicherung?"))
    assert asyncio.run(a._backup_command("Wie geht es dir?")) is None


def test_restoring_needs_the_spoken_yes():
    a, orch = agent()
    note = asyncio.run(a._backup_command("Stell die letzte Sicherung wieder her"))
    assert "Nothing has been restored yet" in note and "Soll ich den Stand von" in note and "3 Einträge durch 2 Einträge" in note
    assert did(orch) == [("GET", "backup")]  # asked only; nothing was changed
    # The question is said word for word by the program, not phrased by a model.
    assert a._next_say == "Soll ich den Stand von heute um 03:00 Uhr zurückholen? Das ersetzt mein heutiges Gedächtnis mit 3 Einträgen durch 2 Einträge. Sag Ja, dann mache ich es."
    note = asyncio.run(a._backup_command("Ja, mach das"))
    assert "brought your memory back" in note and did(orch)[-1] == ("POST", "backup/gedaechtnis-2026-12-05_030000/restore")
    assert a._next_say.startswith("Erledigt. Mein Gedächtnis ist wieder auf dem Stand von heute um 03:00 Uhr, mit 2 Einträgen.")
    # The yes is used up: a second "Ja" restores nothing.
    assert asyncio.run(a._backup_command("Ja")) is None and len(did(orch)) == 2


def test_no_or_anything_else_restores_nothing():
    a, orch = agent()
    asyncio.run(a._backup_command("Stell die letzte Sicherung wieder her"))
    assert "nothing was restored" in asyncio.run(a._backup_command("Nein, lieber nicht"))
    assert a._next_say == "Gut, dann bleibt mein Gedächtnis, wie es ist."
    assert asyncio.run(a._backup_command("Ja")) is None  # the question is gone with the no
    asyncio.run(a._backup_command("Hol die Sicherung zurück"))
    assert asyncio.run(a._backup_command("Wie wird das Wetter?")) is None  # another sentence drops the question
    assert asyncio.run(a._backup_command("Ja")) is None
    assert [c for c in did(orch) if c[0] == "POST"] == []


def test_a_yes_that_comes_too_late_restores_nothing(monkeypatch):
    a, orch = agent()
    asyncio.run(a._backup_command("Stell die letzte Sicherung wieder her"))
    a._restore_pending = (a._restore_pending[0], a._restore_pending[1] - V.CONFIRM_SECONDS - 1)
    assert asyncio.run(a._backup_command("Ja")) is None and [c for c in did(orch) if c[0] == "POST"] == []


def test_a_yes_without_a_question_and_failures_are_said_honestly():
    a, orch = agent()
    assert asyncio.run(a._backup_command("Ja")) is None and did(orch) == []
    assert "no backup from yesterday" in asyncio.run(a._backup_command("Hol die Sicherung von gestern zurück"))
    assert a._restore_pending is None
    asyncio.run(a._backup_command("Stell die letzte Sicherung wieder her"))
    orch.fail = True
    note = asyncio.run(a._backup_command("Ja"))
    assert "did not work" in note and "Nothing was changed" in note
    assert a._next_say == "Das Wiederherstellen hat nicht geklappt. Diese Sicherung gibt es nicht. Dein Gedächtnis ist unverändert."
    assert "did not work" in asyncio.run(a._backup_command("Sichere dein Gedächtnis"))


# --- 1.0.2: a yes is a yes and nothing else; the model's own forgetting asks first


@pytest.mark.parametrize("said", ["Bitte warte kurz", "Mach Musik an", "Okay, wie spät ist es?", "Mach das Licht aus", "Ja, aber erst morgen", "Bitte", "Genau das meinte ich", "One"])
def test_a_sentence_that_only_begins_like_a_yes_is_none(said):
    assert V.is_yes(said) is False


@pytest.mark.parametrize("said", ["Ja, One, mach das bitte", "Jaaa", "Okay, mach's", "Ja klar", "Ja gerne", "Tu das"])
def test_a_yes_with_polite_words_is_still_a_yes(said):
    assert V.is_yes(said) is True


def test_another_sentence_after_the_question_restores_nothing():
    a, orch = agent()
    asyncio.run(a._backup_command("Stell die letzte Sicherung wieder her"))
    assert asyncio.run(a._backup_command("Bitte warte kurz")) is None
    assert did(orch) == [("GET", "backup")]


class Ledger(Orch):
    def __init__(self, entries):
        super().__init__()
        self.entries = entries
        self.removed: list[str] = []

    async def find_memories(self, query):
        return [e for e in self.entries if query.casefold() in e["summary"].casefold()]

    async def forget_memory(self, memory_id):
        self.removed.append(memory_id)
        return True


def test_the_model_cannot_remove_an_entry_without_the_persons_yes():
    a = OneAgent.__new__(OneAgent)
    a._orch = orch = Ledger([{"id": "mem_1", "summary": "Mein Hund heißt Bello"}, {"id": "mem_2", "summary": "Ich mag Tee"}])
    found = asyncio.run(a._lookup("forget_memory", {"entry": "Bello"}))
    assert "Nothing has been removed yet" in found and "Soll ich den Eintrag „Mein Hund heißt Bello“" in found and orch.removed == []
    # Something else said next: the question is gone, nothing is removed.
    assert asyncio.run(a._forget_answer("Mach Musik an")) is None and orch.removed == []
    assert asyncio.run(a._forget_answer("Ja")) is None and orch.removed == []
    asyncio.run(a._lookup("forget_memory", {"entry": "Bello"}))
    assert "stays in your memory" in asyncio.run(a._forget_answer("Nein")) and orch.removed == []
    asyncio.run(a._lookup("forget_memory", {"entry": "Bello"}))
    note = asyncio.run(a._forget_answer("Ja, mach das"))
    assert "removed this entry" in note and orch.removed == ["mem_1"]
    assert a._next_say == "Erledigt. Den Eintrag „Mein Hund heißt Bello“ habe ich aus meinem Gedächtnis entfernt."
    # No entry, or several: nothing to ask about.
    assert "no entry" in asyncio.run(a._lookup("forget_memory", {"entry": "Elefant"}))
    orch.entries.append({"id": "mem_3", "summary": "Bello mag Tee"})
    assert "Several entries" in asyncio.run(a._lookup("forget_memory", {"entry": "Tee"})) and a._forget_pending is None
