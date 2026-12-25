"""Der Texttresor (5.0.0): memory, diary and notes are encrypted, and nothing of them can get lost on the way."""

from __future__ import annotations

import asyncio
import sqlite3
from datetime import date

import pytest
from osone_orchestrator import safe as S
from osone_orchestrator.diary import Diary
from osone_orchestrator.notes import Notes
from osone_orchestrator.store import OsoneStore
from osone_orchestrator.vault import VaultLocked

DAY = date(2026, 12, 19)


@pytest.fixture
def home(tmp_path):
    state, docs = tmp_path / "state", tmp_path / "OSone"
    safe = S.TextSafe(state)
    return state, docs, safe, Diary(lambda: docs / "Tagebuch", state, safe), Notes(lambda: docs / "Notizen.md", safe)


def lose_key(state):
    """The key is gone, as with a locked keyring; a new program starts."""
    (state / "texttresor.key").rename(state / "weg")
    return S.TextSafe(state)


def test_an_old_memory_is_sealed_and_no_readable_rest_stays_in_the_file(home):
    state, _docs, safe, *_ = home
    store = OsoneStore(state, safe)
    with sqlite3.connect(store.db_path) as conn:
        for i in range(300):
            conn.execute("INSERT INTO memories VALUES (?, 'people', ?, ?, 'voice', ?)", (f"m{i}", f"Geheimnis Nummer {i}", "im Garten", i))
    conn.close()
    assert len(store.list_memories(limit=999)) == 300  # readable before it is moved
    assert store.move_memories_in() == 300 and store.move_memories_in() == 0
    raw = store.db_path.read_bytes()
    assert b"Geheimnis" not in raw and b"Garten" not in raw
    assert store.list_memories(query="nummer 7", limit=1)[0]["detail"] == "im Garten"
    store.add_memory(category="places", summary="Köln")
    assert "Köln".encode() not in store.db_path.read_bytes() and store.list_memories()[0]["summary"] == "Köln"


def test_old_files_go_only_after_their_sealed_copy_was_read_back(home, monkeypatch):
    _state, docs, safe, diary, notes = home
    (docs / "Tagebuch").mkdir(parents=True)
    old = docs / "Tagebuch" / "2026-12-19.md"
    old.write_text("# Tagebuch\n\nLange geschlafen.\n", encoding="utf-8")
    (docs / "Notizen.md").write_text("# Deine Notizen\n\n- Milch\nvon Hand, kein Zettel\n", encoding="utf-8")
    with monkeypatch.context() as m:
        m.setattr(S, "write_private", lambda path, data: (_ for _ in ()).throw(OSError("full")))
        with pytest.raises(OSError):
            diary.move_in()
    assert old.exists() and diary.read(DAY)["text"] == "Lange geschlafen."
    assert diary.move_in() == 1 and notes.move_in() == 1
    assert not old.exists() and not (docs / "Notizen.md").exists()
    assert diary.read(DAY)["text"] == "Lange geschlafen." and notes.all()[0]["text"] == "Milch"
    assert "von Hand, kein Zettel" in safe.read(notes.file())  # every line, also one that is no note


def test_without_the_key_nothing_counts_as_empty_and_nothing_is_written_over(home):
    state, docs, _safe, diary, notes = home
    store = OsoneStore(state, _safe)
    store.add_memory(category="people", summary="Anna")
    diary.save(DAY, "Ein guter Tag.")
    notes.add("Milch kaufen")
    before = {f: f.read_bytes() for f in docs.rglob("*") if f.is_file()}
    locked = lose_key(state)
    d, n, st = Diary(lambda: docs / "Tagebuch", state, locked), Notes(lambda: docs / "Notizen.md", locked), OsoneStore(state, locked)
    for job in (d.entries, lambda: d.save(DAY, "Neu"), n.all, lambda: n.add("Brot"), st.list_memories, lambda: st.add_memory(category="people", summary="Max")):
        with pytest.raises(VaultLocked):
            job()
    assert {f: f.read_bytes() for f in docs.rglob("*") if f.is_file()} == before
    (state / "weg").rename(state / "texttresor.key")
    assert [m["summary"] for m in OsoneStore(state, S.TextSafe(state)).list_memories()] == ["Anna"]


def test_a_readable_and_a_sealed_file_of_one_day_are_joined(home):
    _state, docs, _safe, diary, notes = home
    diary.save(DAY, "Vormittags im Garten.", "erzählt")
    (docs / "Tagebuch" / "2026-12-19.md").write_text("Abends im Kino.", encoding="utf-8")
    diary.move_in()
    assert diary.read(DAY)["text"] == "Vormittags im Garten.\n\nAbends im Kino." and diary.read(DAY)["told"] == "erzählt"
    notes.add("Milch")
    (docs / "Notizen.md").write_text("# Deine Notizen\n\n- Brot\n", encoding="utf-8")
    notes.move_in()
    assert {x["text"] for x in notes.all()} == {"Milch", "Brot"}


def test_before_osone_is_removed_everything_is_readable_again(home):
    state, docs, _safe, diary, notes = home
    diary.save(DAY, "Ein guter Tag.")
    notes.add("Milch kaufen")
    assert S.make_readable(state, docs) == 0
    assert "Ein guter Tag." in (docs / "Tagebuch" / "2026-12-19.md").read_text() and "Milch kaufen" in (docs / "Notizen.md").read_text()
    assert not list(docs.rglob("*.tresor"))


def test_what_cannot_be_opened_is_counted_and_stays(home):
    state, docs, _safe, diary, _notes = home
    diary.save(DAY, "Ein guter Tag.")
    lose_key(state)
    assert S.make_readable(state, docs) == 1 and list(docs.rglob("*.tresor"))


def test_a_waiting_keyring_does_not_stop_the_service(home, monkeypatch):
    state, _docs, safe, *_ = home
    box = safe.seal_value("Anna")
    key = safe._keys[safe.ident()].hex()
    (state / "texttresor.key").unlink()
    fresh = S.TextSafe(state)
    monkeypatch.setattr("osone_orchestrator.vault.keyring", lambda *a, **k: (True, key))

    async def ask():
        with pytest.raises(VaultLocked):
            fresh.open_value(box)  # asked from the main loop: not waited for
        fresh._asking.join(5)
        return fresh.open_value(box)

    assert asyncio.run(ask()) == "Anna"
