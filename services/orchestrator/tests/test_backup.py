"""Backups of One's memory: what goes in, what never does, restoring, the daily backup, the folder."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path

import pytest
from osone_orchestrator import backup as B
from osone_orchestrator.store import OsoneStore


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    state = tmp_path / ".osone"
    store = OsoneStore(state)
    store.add_memory(category="people", summary="Mama macht sonntags Zitronenpasta")
    store.add_memory(category="places", summary="Der Rhein bei Nebel")
    (state / "lessons.json").write_text(json.dumps([{"id": "les_1", "text": "Sprich kürzer", "created_at": 1.0}]))
    store.write_profile({"name": "Lux"})
    (state / "mail.json").write_text(json.dumps({"password": "GEHEIM-MAIL"}))
    (state / "brain.json").write_text(json.dumps({"api_key": "sk-ant-GEHEIM"}))
    return tmp_path, store, B.BackupStore(state)


def test_a_backup_holds_the_memory_and_never_the_mail_access_or_the_key(home):
    tmp, _store, backups = home
    made = backups.create("manual")
    assert made["memories"] == 2 and made["lessons"] == 1 and made["kind_label"] == "von dir gestartet"
    folder = tmp / "OSone-Sicherung"
    files = list(folder.iterdir())
    assert [f.name for f in files] == [made["id"] + ".json"]  # one file, nothing half-written left behind
    text = files[0].read_text()
    assert "Zitronenpasta" in text and "Sprich kürzer" in text and '"Lux"' in text
    assert "GEHEIM" not in text and "password" not in text and "api_key" not in text
    assert oct(files[0].stat().st_mode & 0o777) == "0o600" and oct(folder.stat().st_mode & 0o777) == "0o700"
    assert backups.overview()["last"]["id"] == made["id"] and backups.overview()["today"] == {"memories": 2, "lessons": 1}


def test_restoring_brings_the_old_state_back_and_backs_up_todays_first(home):
    _tmp, store, backups = home
    old = backups.create("manual", now=time.time() - 3600)
    store.forget_memory(query="Zitronenpasta")
    store.add_memory(category="promises", summary="Erin bis Freitag antworten")
    backups.lessons_path.write_text("[]")
    store.write_profile({"name": "Jemand"})
    done = backups.restore(old["id"])
    assert sorted(m["summary"] for m in store.list_memories()) == ["Der Rhein bei Nebel", "Mama macht sonntags Zitronenpasta"]
    assert json.loads(backups.lessons_path.read_text())[0]["text"] == "Sprich kürzer"
    assert store.read_profile()["name"] == "Jemand"  # the profile is a setting: a restore leaves it alone (1.0.2)
    # Today's state was saved first, so the restore itself can be taken back.
    assert done["before"]["kind"] == "before-restore" and done["before"]["memories"] == 2 and done["before"]["lessons"] == 0
    backups.restore(done["before"]["id"])
    assert sorted(m["summary"] for m in store.list_memories()) == ["Der Rhein bei Nebel", "Erin bis Freitag antworten"]
    assert store.read_profile()["name"] == "Jemand"


@pytest.mark.parametrize("bad", ["", "../../etc/passwd", "gedaechtnis-2026-12-05_030000/../x", "gedaechtnis-2026-12-05_030000.json", "mail"])
def test_only_real_backups_can_be_restored(home, bad):
    _tmp, store, backups = home
    with pytest.raises(B.BackupError):
        backups.restore(bad)
    assert len(store.list_memories()) == 2


def test_a_damaged_or_foreign_file_changes_nothing(home):
    tmp, store, backups = home
    folder = tmp / "OSone-Sicherung"
    folder.mkdir()
    (folder / "gedaechtnis-2026-12-01_030000.json").write_text("{kaputt")
    (folder / "gedaechtnis-2026-12-02_030000.json").write_text(json.dumps({"format": 99, "memories": []}))
    (folder / "gedaechtnis-2026-12-03_030000.json").write_text(json.dumps({"format": 1, "memories": [{"id": 5}]}))
    assert [b["id"] for b in backups.list()] == ["gedaechtnis-2026-12-03_030000"]  # readable, but its entry is broken
    for name in ("gedaechtnis-2026-12-01_030000", "gedaechtnis-2026-12-02_030000", "gedaechtnis-2026-12-03_030000"):
        with pytest.raises(B.BackupError):
            backups.restore(name)
    assert len(store.list_memories()) == 2
    assert len(list(folder.glob("gedaechtnis-2026-12-0*.json"))) == 3  # unreadable files are left alone, never deleted


def test_only_the_newest_fourteen_are_kept(home):
    _tmp, _store, backups = home
    start = datetime(2026, 11, 1, 3, 0).timestamp()
    for day in range(17):
        backups.create("auto", now=start + day * 86400)
    kept = backups.list()
    assert len(kept) == B.KEEP == 14
    assert kept[0]["created_at"] == start + 16 * 86400 and kept[-1]["created_at"] == start + 3 * 86400
    # Restoring the oldest one makes a 15th file, and the one being restored is not the one removed for it.
    backups.restore(kept[-1]["id"])
    assert kept[-1]["id"] in [b["id"] for b in backups.list()]


def test_the_daily_backup_is_due_once_a_day_from_three_oclock(home):
    _tmp, _store, backups = home
    at = lambda h, m=0, day=5: datetime(2026, 12, day, h, m).timestamp()  # noqa: E731
    backups.create("manual", now=at(10, day=4))
    assert backups.due(at(2, 59)) is False  # before 03:00 yesterday's backup still counts
    assert backups.due(at(3, 0)) is True
    backups.create("auto", now=at(3, 0))
    assert backups.due(at(14)) is False  # made today
    assert backups.due(at(9, day=6)) is True  # the computer was off at 03:00: caught up at the next start
    backups.set(auto=False)
    assert backups.due(at(9, day=6)) is False and backups.settings()["auto"] is False


def test_the_folder_must_be_a_place_of_the_persons_own(home):
    tmp, _store, backups = home
    for bad in ["", "Sicherung", "/etc/osone", "/", "/tmp/x", str(tmp), str(tmp / ".osone" / "sicherung"), "~/.osone", "/home"]:
        with pytest.raises(B.BackupError):
            backups.set(folder=bad)
    (tmp / "weg").symlink_to("/etc")
    with pytest.raises(B.BackupError):  # a link out of the home folder does not make /etc a place of their own
        backups.set(folder=str(tmp / "weg" / "osone"))
    assert backups.settings()["dir"] == "~/OSone-Sicherung"
    assert backups.set(folder="~/Dokumente/Ones Gedächtnis")["dir"] == "~/Dokumente/Ones Gedächtnis"
    assert backups.set(folder="/media/lux/STICK/OSone")["dir"] == "/media/lux/STICK/OSone"
    backups.set(folder="~/Dokumente/Ones Gedächtnis")
    made = backups.create()
    assert (tmp / "Dokumente" / "Ones Gedächtnis" / f"{made['id']}.json").exists()
    # A settings file changed by hand to a forbidden place falls back to the default folder.
    backups.settings_path.write_text(json.dumps({"dir": "/etc", "auto": True}))
    assert backups.folder() == Path(os.path.abspath(tmp / "OSone-Sicherung"))


def test_a_folder_that_cannot_be_written_is_reported_in_words(home):
    tmp, _store, backups = home
    (tmp / "datei").write_text("x")
    backups.set(folder=str(tmp / "datei" / "unter"))
    with pytest.raises(B.BackupError) as err:
        backups.create()
    assert "lässt sich nicht anlegen" in str(err.value)


# --- 1.0.2


def test_a_computer_that_only_runs_at_night_catches_up_too(home):
    _tmp, _store, backups = home
    at = lambda day, h: datetime(2026, 12, day, h).timestamp()  # noqa: E731
    assert backups.due(at(6, 1)) is True  # 01:00, and there is no backup at all
    backups.create("auto", now=at(4, 10))
    assert backups.due(at(5, 1)) is False  # made since yesterday's 03:00
    assert backups.due(at(6, 1)) is True  # two days old


def test_a_restore_that_cannot_be_finished_changes_nothing(home, monkeypatch):
    _tmp, store, backups = home
    old = backups.create("manual", now=time.time() - 3600)
    store.add_memory(category="promises", summary="Erin bis Freitag antworten")
    real = os.replace

    def full_disk(src, dst):
        if str(dst).endswith("lessons.json"):
            raise OSError("no space left")
        return real(src, dst)

    monkeypatch.setattr(B.os, "replace", full_disk)
    with pytest.raises(B.BackupError, match="unverändert"):
        backups.restore(old["id"])
    assert len(store.list_memories()) == 3 and json.loads(backups.lessons_path.read_text())[0]["text"] == "Sprich kürzer"
