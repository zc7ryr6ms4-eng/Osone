"""Deine Notizen: one encrypted file, notes added, found by spoken words and taken off."""

from __future__ import annotations

from datetime import datetime

import pytest

from osone_orchestrator import notes as N
from osone_orchestrator.safe import TextSafe

NOW = datetime(2026, 12, 20, 10, 57)


def book(tmp_path):
    return N.Notes(lambda: tmp_path / "Dokumente" / "OSone" / "Notizen.md", TextSafe(tmp_path / "state"))


def test_notes_are_lines_of_one_sealed_file_newest_first(tmp_path):
    b = book(tmp_path)
    assert b.all() == []
    first = b.add("  Milch   kaufen. ", NOW)
    b.add("Reifen wechseln lassen", NOW.replace(hour=11))
    assert b.file().name == "Notizen.tresor" and "Milch" not in b.file().read_text()
    assert b._safe.read(b.file()) == "# Deine Notizen\n\n- [2026-12-20 10:57] Milch kaufen\n- [2026-12-20 11:57] Reifen wechseln lassen\n"
    assert [n["text"] for n in b.all()] == ["Reifen wechseln lassen", "Milch kaufen"]
    assert first == {"id": first["id"], "text": "Milch kaufen", "at": "2026-12-20T10:57"} and len(first["id"]) == 10


def test_a_line_written_by_hand_counts_and_other_lines_are_left_out(tmp_path):
    b = book(tmp_path)
    b.file().parent.mkdir(parents=True)
    b.file().with_suffix(".md").write_text("# Deine Notizen\n\nkein Zettel\n- Von Hand\n- Von Hand\n")
    got = b.all()
    assert [n["text"] for n in got] == ["Von Hand", "Von Hand"] and got[0]["at"] == "" and got[0]["id"] != got[1]["id"]
    assert b.remove(got[0]["id"])["text"] == "Von Hand" and len(b.all()) == 1  # only one of the twins goes


def test_taking_a_note_off_and_what_is_refused(tmp_path):
    b = book(tmp_path)
    kept = b.add("Milch kaufen", NOW)
    gone = b.add("Geschenk besorgen", NOW)
    assert b.remove(gone["id"])["text"] == "Geschenk besorgen" and b.remove(gone["id"]) is None
    assert [n["id"] for n in b.all()] == [kept["id"]]
    with pytest.raises(ValueError):
        b.add(" . ")
    assert len(b.add("x" * 900, NOW)["text"]) == N.MAX_TEXT


def test_notes_are_found_by_the_words_that_were_said(tmp_path):
    b = book(tmp_path)
    b.add("Milch kaufen", NOW)
    b.add("Milchreis kochen", NOW)
    b.add("Geschenk für Samstag besorgen", NOW)
    assert [n["text"] for n in b.find("Geschenk")] == ["Geschenk für Samstag besorgen"]
    assert [n["text"] for n in b.find("den Zettel mit dem Geschenk für Samstag")] == ["Geschenk für Samstag besorgen"]
    assert [n["text"] for n in b.find("Milch kaufen")] == ["Milch kaufen"]  # every word: this one alone
    assert sorted(n["text"] for n in b.find("Milch")) == ["Milch kaufen", "Milchreis kochen"]  # two fit: One has to ask
    assert b.find("Zahnarzt") == [] and b.find("der die das") == []


def test_endpoints_add_take_by_words_and_remove(tmp_path, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    monkeypatch.setattr(app_module, "notes_book", N.Notes(lambda: tmp_path / "Notizen.md", app_module.text_safe))
    c = TestClient(app_module.app, headers={"Authorization": "Bearer test-token"})
    assert c.get("/osone/local/notes", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert c.get("/osone/local/notes").json()["notes"] == []
    milk = c.post("/osone/local/notes", json={"text": "Milch kaufen"}).json()["note"]
    c.post("/osone/local/notes", json={"text": "Milchreis kochen"})
    c.post("/osone/local/notes", json={"text": "Geschenk besorgen"})
    assert c.post("/osone/local/notes", json={"text": " "}).json()["ok"] is False
    # two notes fit "Milch": none is taken off, both come back
    two = c.post("/osone/local/notes/take", json={"words": "Milch"}).json()
    assert two["ok"] is False and len(two["found"]) == 2 and len(c.get("/osone/local/notes").json()["notes"]) == 3
    one = c.post("/osone/local/notes/take", json={"words": "Geschenk"}).json()
    assert one["ok"] and one["note"]["text"] == "Geschenk besorgen"
    assert c.post("/osone/local/notes/take", json={"words": "Zahnarzt"}).json() == {"ok": False, "found": []}
    assert c.delete("/osone/local/notes", params={"id": milk["id"]}).json()["ok"] is True
    assert [n["text"] for n in c.get("/osone/local/notes").json()["notes"]] == ["Milchreis kochen"]
    assert "Milchreis kochen" in c.get("/osone/local/tab/read", params={"tab": "Deine Notizen"}).json()["text"]
