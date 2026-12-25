"""Erinnerungen und Timer (5.0.0): kept over a restart, said once, late ones said as late."""

from __future__ import annotations

from datetime import datetime

import pytest
from osone_orchestrator.reminders import Reminders, length

T0 = datetime(2026, 12, 25, 10, 0).timestamp()


class Clock:
    now = T0

    def __call__(self):
        return self.now


def test_a_reminder_is_said_once_and_stays_until_it_is_done(tmp_path):
    clock = Clock()
    book = Reminders(tmp_path, clock)
    item = book.add("Wäsche", T0 + 1200)
    assert book.claim() == [] and book.all()[0]["rung"] is False
    clock.now = T0 + 1201
    assert [i["say"] for i in Reminders(tmp_path, clock).claim()] == ["Ich soll dich erinnern: Wäsche."]  # a restart in between
    assert book.claim() == [] and book.all()[0]["rung"] is True
    book.unclaim(item["id"])
    assert len(book.claim()) == 1
    assert book.remove(item["id"])["text"] == "Wäsche" and book.all() == [] and book.remove("nichts") is None


def test_what_came_due_while_osone_was_closed_is_said_with_its_time(tmp_path):
    clock = Clock()
    start = clock.now = datetime(2026, 12, 25, 10, 0).timestamp()  # another test may have changed the time zone
    book = Reminders(tmp_path, clock)
    book.add("Zahnarzt", start + 3600)
    book.add("Nudeln", start + 600, "timer")
    clock.now = start + 86400
    assert [i["say"] for i in book.claim()] == [
        "Dein Timer für Nudeln ist schon seit 23 Stunden und 50 Minuten abgelaufen.",
        "Ich sollte dich am 25.12. um 11:00 Uhr erinnern: Zahnarzt.",
    ]


def test_what_is_refused(tmp_path):
    book = Reminders(tmp_path, Clock())
    for args in (("Bus", T0 - 1), ("", T0 + 60), ("Bus", T0 + 9 * 366 * 86400), ("", T0 + 90000, "timer"), ("x", T0 + 5, "anderes")):
        with pytest.raises(ValueError):
            book.add(*args)
    book.add("", T0 + 600, "timer")
    assert book.all()[0]["kind"] == "timer"


def test_a_damaged_file_is_kept_aside(tmp_path):
    (tmp_path / "erinnerungen.json").write_text("{kaputt")
    book = Reminders(tmp_path, Clock())
    book.add("Bus", T0 + 60)
    assert len(book.all()) == 1 and len(list(tmp_path.glob("*.defekt-*"))) == 1


def test_lengths_as_one_says_them():
    assert [length(s) for s in (45, 60, 600, 90, 5400, 3600)] == ["45 Sekunden", "eine Minute", "10 Minuten", "eine Minute und 30 Sekunden", "eine Stunde und 30 Minuten", "eine Stunde"]


def test_endpoints(tmp_path, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    monkeypatch.setenv("OSONE_REGULAR_CHECKS", "0")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    c = TestClient(app_module.app, headers={"Authorization": "Bearer test-token"})
    assert c.get("/osone/local/reminders", headers={"Authorization": "Bearer wrong"}).status_code == 401
    made = c.post("/osone/local/reminders", json={"text": "Nudeln", "kind": "timer", "seconds": 600}).json()
    assert made["ok"] and c.post("/osone/local/reminders", json={"text": "Bus", "at": "2020-01-01T10:00"}).json() == {"ok": False, "message": "Diese Zeit ist schon vorbei."}
    assert c.post("/osone/local/reminders", json={"text": "Bus", "at": "bald"}).json()["ok"] is False
    claimed = c.post("/osone/local/reminders/claim").json()
    assert claimed["items"] == [] and 590 < claimed["next_in"] <= 600
    assert c.delete("/osone/local/reminders", params={"id": made["item"]["id"]}).json()["ok"] and c.get("/osone/local/reminders").json()["items"] == []
    # 5.0.0: a locked safe is said plainly, in the window's own way and for One
    c.post("/osone/memories", json={"category": "people", "summary": "Anna"})
    (tmp_path / "state" / "texttresor.key").unlink()
    app_module.text_safe._keys.clear()
    assert c.get("/osone/memories").status_code == 423
    state = c.get("/osone/state").json()
    assert "memories" not in state and "Schlüsselbund" in state["memoryLocked"]
    assert c.post("/osone/local/lessons", json={"text": "Sprich kürzer"}).json()["locked"] is True
