"""Dein Tagebuch: one encrypted file per day, the look back for "Dein Tag", the draft before the yes."""

from __future__ import annotations

from datetime import date

import pytest

from osone_orchestrator import diary as D
from osone_orchestrator.safe import TextSafe

DAY = date(2026, 12, 19)


def book(tmp_path):
    return D.Diary(lambda: tmp_path / "Dokumente" / "OSone" / "Tagebuch", tmp_path / "state", TextSafe(tmp_path / "state"))


def test_an_entry_is_sealed_and_a_readable_file_is_taken_in(tmp_path):
    b = book(tmp_path)
    saved = b.save(DAY, "Lange geschlafen. Mittags kam Besuch.", "Also heute hab ich lange geschlafen …", "2026/schnee.jpg")
    f = tmp_path / "Dokumente/OSone/Tagebuch/2026-12-19.md"
    assert not f.exists() and "geschlafen" not in f.with_suffix(".tresor").read_text()
    assert b.make_readable() == 0 and not f.with_suffix(".tresor").exists()
    assert f.read_text() == (
        "# Tagebuch · Samstag, 19. Dezember 2026\n\nLange geschlafen. Mittags kam Besuch.\n\n"
        "## So hast du es erzählt\n\nAlso heute hab ich lange geschlafen …\n\nFoto: 2026/schnee.jpg\n"
    )
    assert saved["day"] == "Samstag, 19. Dezember 2026" and saved["photo"] == "2026/schnee.jpg"
    # changed by hand in an editor, without the heading: still read, and sealed at the next start
    f.write_text("Nur ein Satz von Hand.\n")
    assert b.read(DAY) == {"date": "2026-12-19", "day": "Samstag, 19. Dezember 2026", "text": "Nur ein Satz von Hand.", "told": "", "photo": ""}
    assert b.move_in() == 1 and not f.exists() and b.read(DAY)["text"] == "Nur ein Satz von Hand."


def test_changing_keeps_what_was_told_and_the_picture_and_a_second_telling_is_added(tmp_path):
    b = book(tmp_path)
    b.save(DAY, "Erster Text.", "erzählt eins", "a.jpg")
    changed = b.save(DAY, "Geänderter Text.")
    assert changed["text"] == "Geänderter Text." and changed["told"] == "erzählt eins" and changed["photo"] == "a.jpg"
    more = b.save(DAY, "Abends noch ein Film.", "erzählt zwei", "", add=True)
    assert more["text"] == "Geänderter Text.\n\nAbends noch ein Film." and more["told"] == "erzählt eins\n\nerzählt zwei" and more["photo"] == "a.jpg"
    with pytest.raises(ValueError):
        b.save(DAY, "   ")


def test_the_list_is_newest_first_and_other_files_are_left_out(tmp_path):
    b = book(tmp_path)
    assert b.entries() == [] and b.read(DAY) is None  # no folder yet
    b.save(date(2026, 12, 17), "Viel am Rechner. Abends Sport.")
    b.save(DAY, "Lange geschlafen, dann im Garten das Laub zusammengeharkt und danach noch lange draußen gewesen, bis es dunkel wurde. Mehr nicht.")
    (b.folder() / "Notizen.md").write_text("kein Tag")
    (b.folder() / "2026-13-40.md").write_text("kein Datum")
    got = b.entries()
    assert [e["date"] for e in got] == ["2026-12-19", "2026-12-17"]
    assert got[1]["first"] == "Viel am Rechner." and got[0]["first"].endswith("…") and len(got[0]["first"]) <= 90
    assert b.delete(DAY) and not b.delete(DAY) and [e["date"] for e in b.entries()] == ["2026-12-17"]


def test_only_a_day_becomes_a_file_name():
    assert D.parse_day("2026-12-19") == DAY
    for bad in ("../../etc/passwd", "2026-12-19.md", "2026-2-3", "", "2026-02-30", "19.12.2026"):
        assert D.parse_day(bad) is None


def test_the_note_looks_back_a_year_else_a_month_else_a_week(tmp_path):
    b = book(tmp_path)
    today = date(2026, 12, 20)
    assert b.lookback(today) is None
    b.save(date(2026, 12, 13), "Dritter Advent. Besuch zum Kaffee. Abends gelesen.")
    assert b.lookback(today) == {"label": "Heute vor einer Woche", "date": "2026-12-13", "day": "Sonntag, 13. Dezember 2026", "text": "Dritter Advent. Besuch zum Kaffee.", "photo": ""}
    b.save(date(2026, 11, 20), "Ein Monat her.")
    assert b.lookback(today)["label"] == "Heute vor einem Monat"
    b.save(date(2025, 12, 20), "Erster Schnee.", photo="2025/schnee.jpg")
    assert b.lookback(today)["label"] == "Heute vor einem Jahr" and b.lookback(today)["photo"] == "2025/schnee.jpg"
    # the days at the ends of months and in leap years exist
    assert [d for _, d in D.back(date(2028, 2, 29))] == [date(2027, 2, 28), date(2028, 1, 29), date(2028, 2, 22)]
    assert [d for _, d in D.back(date(2026, 3, 31))][1] == date(2026, 2, 28)
    assert [d for _, d in D.back(date(2026, 1, 15))][1] == date(2025, 12, 15)


def test_the_picture_of_the_day_is_the_first_one_of_that_day(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    photos = [
        {"path": "b.jpg", "modified": "2026-12-19T15:00:00+00:00"},
        {"path": "a.jpg", "modified": "2026-12-19T09:00:00+00:00"},
        {"path": "c.jpg", "modified": "2026-12-18T09:00:00+00:00"},
        {"path": "kaputt.jpg", "modified": "irgendwann"},
    ]
    assert D.photo_of(DAY, photos) == "a.jpg" and D.photo_of(date(2026, 12, 1), photos) == ""


def test_the_draft_waits_for_the_yes(tmp_path):
    b = book(tmp_path)
    assert b.draft() is None
    b.set_draft(DAY, "Ein ruhiger Tag.", "so hab ich es erzählt")
    got = b.draft()
    assert got["date"] == "2026-12-19" and got["text"] == "Ein ruhiger Tag." and got["told"] == "so hab ich es erzählt"
    assert b.entries() == []  # nothing is saved yet
    b.clear_draft()
    b.clear_draft()
    assert b.draft() is None
    with pytest.raises(ValueError):
        b.set_draft(DAY, "", "nichts")


def test_the_beginning_of_an_entry_is_whole_sentences():
    assert D.first_sentences("Eins. Zwei! Drei?") == "Eins. Zwei!"
    assert D.first_sentences("Ohne Punkt am Ende") == "Ohne Punkt am Ende"
    assert D.first_sentences("x" * 500).endswith("…") and len(D.first_sentences("x" * 500)) == 220


def test_endpoints_the_draft_becomes_an_entry_only_after_the_yes(tmp_path, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    folder = tmp_path / "Dokumente" / "OSone" / "Tagebuch"
    monkeypatch.setattr(app_module, "diary_book", D.Diary(lambda: folder, tmp_path / "state", app_module.text_safe))
    monkeypatch.setattr(app_module, "_photo_of_day", lambda day: "2026/heute.jpg")
    c = TestClient(app_module.app, headers={"Authorization": "Bearer test-token"})
    assert c.get("/osone/local/diary", headers={"Authorization": "Bearer wrong"}).status_code == 401
    start = c.get("/osone/local/diary").json()
    assert start["entries"] == [] and start["draft"] is None and start["folder"] == str(folder)
    assert c.post("/osone/local/diary/draft/keep", json={}).json()["ok"] is False  # nothing to keep

    assert c.post("/osone/local/diary/draft", json={"text": "Ein ruhiger Tag.", "told": "so war es"}).json()["ok"]
    waiting = c.get("/osone/local/diary").json()
    assert waiting["draft"]["text"] == "Ein ruhiger Tag." and waiting["entries"] == [] and not folder.exists()
    kept = c.post("/osone/local/diary/draft/keep", json={"text": "Ein ruhiger, guter Tag."}).json()
    assert kept["ok"] and kept["entry"]["text"] == "Ein ruhiger, guter Tag." and kept["entry"]["told"] == "so war es" and kept["entry"]["photo"] == "2026/heute.jpg"
    today = kept["entry"]["date"]
    after = c.get("/osone/local/diary").json()
    assert after["draft"] is None and [e["date"] for e in after["entries"]] == [today] and (folder / f"{today}.tresor").is_file()

    assert c.put("/osone/local/diary/entry", json={"date": today, "text": "Von Hand geändert."}).json()["entry"]["told"] == "so war es"
    assert c.get("/osone/local/diary/entry", params={"date": today}).json()["entry"]["text"] == "Von Hand geändert."
    assert c.get("/osone/local/diary/entry", params={"date": "../../etc/passwd"}).status_code == 400
    assert c.put("/osone/local/diary/entry", json={"date": "2026-99-99", "text": "x"}).status_code == 400
    assert c.get("/osone/local/diary/lookback").json() == {"ok": True, "note": None}

    # a draft that is dropped leaves no entry
    c.post("/osone/local/diary/draft", json={"text": "Doch nicht.", "told": ""})
    assert c.delete("/osone/local/diary/draft").json()["ok"] and c.get("/osone/local/diary").json()["draft"] is None
    assert c.delete("/osone/local/diary/entry", params={"date": today}).json() == {"ok": True}
    assert c.get("/osone/local/diary").json()["entries"] == []
    assert c.get("/osone/local/tab/read", params={"tab": "Dein Tagebuch"}).json()["text"].startswith("Dein Tagebuch is empty")
