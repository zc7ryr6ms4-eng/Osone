"""6.2.1: a key that was kept opens everything again, and the weekly backup can be brought back on a new computer."""

from __future__ import annotations

import importlib
import json
from datetime import date

import pytest
from osone_orchestrator import keys as K
from osone_orchestrator import weekly as W
from osone_orchestrator.backup import BackupError, BackupStore
from osone_orchestrator.diary import Diary
from osone_orchestrator.notes import Notes
from osone_orchestrator.safe import TextSafe
from osone_orchestrator.store import OsoneStore
from osone_orchestrator.vault import Vault, VaultLocked

DAY = date(2026, 12, 19)
NOW = 1_798_000_000.0


class Computer:
    """One computer with its own state, documents and key; the stick can be moved between them."""

    def __init__(self, at, stick):
        self.state, self.docs, self.plugged = at / "state", at / "OSone", [stick]
        self.safe = TextSafe(self.state)
        self.store = OsoneStore(self.state, self.safe)
        self.diary, self.notes = Diary(lambda: self.docs / "Tagebuch", self.state, self.safe), Notes(lambda: self.docs / "Notizen.md", self.safe)
        self.backups = BackupStore(self.state, self.safe)
        self.weekly = W.Weekly(self.state, self.safe, self.diary, self.notes, self.backups, lambda: self.plugged)

    def text(self):
        return K.as_text("texte", self.safe.ident(), self.safe.key_of(self.safe.ident()))

    def insert(self, text):
        _kind, ident, key = K.parse(text)
        return K.insert(self.safe, ident, key, [(f, "text") for f in self.weekly.sealed_files()])


@pytest.fixture
def two(tmp_path):
    stick = tmp_path / "Stick"
    stick.mkdir()
    old, new = Computer(tmp_path / "alt", stick), Computer(tmp_path / "neu", stick)
    old.diary.save(DAY, "Ein guter Tag.")
    old.notes.add("Milch kaufen")
    old.store.add_memory(category="people", summary="Anna mag Tee")
    old.weekly.choose(str(stick))
    new.weekly.choose(str(stick))
    return old, new, stick


def test_from_the_old_computer_to_a_new_one(two):
    old, new, stick = two
    name = old.weekly.create(NOW)
    held = b"".join(f.read_bytes() for f in stick.rglob("*") if f.is_file())
    assert not any(x in held for x in (b"guter Tag", b"Milch", b"Anna", old.safe.key_of(old.safe.ident()).hex().encode()))
    new.diary.save(date(2026, 12, 20), "Neu hier.")
    new.notes.add("Brot")
    with pytest.raises(BackupError, match="Schlüssel"):
        new.weekly.restore(name)
    assert new.insert(old.text().upper().replace("-", "- ")) >= 3  # as typed from paper
    assert new.weekly.restore(name) == {"days": 1, "notes": 1, "entries": 1}
    assert new.diary.read(DAY)["text"] == "Ein guter Tag." and new.diary.read(date(2026, 12, 20))["text"] == "Neu hier."
    assert {n["text"] for n in new.notes.all()} == {"Milch kaufen", "Brot"}
    assert [m["summary"] for m in new.store.list_memories()] == ["Anna mag Tee"]
    assert new.weekly.restore(name) == {"days": 0, "notes": 0, "entries": 0}


def test_what_is_here_is_never_replaced(two):
    old, _new, _stick = two
    name = old.weekly.create(NOW)
    old.diary.save(DAY, "Später verbessert.")
    old.weekly.restore(name)
    assert old.diary.read(DAY)["text"] == "Später verbessert."


def test_a_lost_keyring_is_healed_by_the_kept_key(two):
    old, _new, _stick = two
    kept = old.text()
    (old.state / "texttresor.key").unlink()
    fresh = Computer(old.state.parent, old.plugged[0])
    with pytest.raises(VaultLocked):
        fresh.diary.read(DAY)
    assert fresh.insert(kept) >= 2 and fresh.diary.read(DAY)["text"] == "Ein guter Tag."
    assert Computer(old.state.parent, old.plugged[0]).notes.all()[0]["text"] == "Milch kaufen"  # also after a new start


def test_wrong_keys_change_nothing(two):
    old, new, _stick = two
    good = old.text()
    for bad in ("", "hallo", good[:-6], good[:-1] + ("0" if good[-1] != "0" else "1")):
        with pytest.raises(K.KeyProblem):
            K.parse(bad)
    ident = old.safe.ident()
    with pytest.raises(K.KeyProblem, match="anderer Schlüssel"):
        old.insert(K.as_text("texte", ident, b"\1" * 32))
    old.weekly.create(NOW)
    with pytest.raises(K.KeyProblem, match="passt nicht"):
        new.insert(K.as_text("texte", ident, b"\1" * 32))
    assert not list(new.state.glob("schluessel-*"))


def test_once_a_week_and_only_onto_the_real_drive(two):
    old, _new, stick = two
    assert old.weekly.due(NOW)
    old.weekly.create(NOW)
    assert not old.weekly.due(NOW + W.WEEK - 1) and old.weekly.due(NOW + W.WEEK)
    old.plugged = []
    with pytest.raises(BackupError, match="nicht angesteckt"):
        old.weekly.create(NOW + W.WEEK)
    assert old.weekly.due(NOW + W.WEEK) and not old.weekly.overview()["connected"]
    old.plugged = [stick]
    for i in range(1, W.KEEP + 3):
        old.weekly.create(NOW + i * W.WEEK)
    assert len(old.weekly.list()) == W.KEEP and old.weekly.list()[0]["at"] == pytest.approx(NOW + (W.KEEP + 2) * W.WEEK, abs=3600)
    with pytest.raises(BackupError):
        old.weekly.choose("/etc")
    with pytest.raises(BackupError):
        old.weekly.restore("../../etc")


def test_a_full_stick_leaves_no_half_backup(two, monkeypatch):
    old, _new, stick = two
    monkeypatch.setattr(W, "_write", lambda path, data: (_ for _ in ()).throw(OSError("full")))
    with pytest.raises(BackupError, match="voll"):
        old.weekly.create(NOW)
    assert not list((stick / W.FOLDER).iterdir()) and old.weekly.due(NOW)


def test_the_key_to_the_logins(tmp_path):
    v = Vault(tmp_path)
    assert v.own_ident() == ""
    v.put("mail", {"password": "geheim"})
    ident = v.own_ident()
    text = K.as_text("angaben", ident, v.key_of(ident))
    v.key_file.unlink()
    lost = Vault(tmp_path)
    kind, i, key = K.parse(text)
    assert kind == "angaben" and K.insert(lost, i, key, [(lost.path, "angaben")]) == 1
    assert lost.get("mail") == {"password": "geheim"} and Vault(tmp_path).get("mail") == {"password": "geheim"}


def test_the_endpoints_give_a_key_only_when_asked(tmp_path, monkeypatch):
    testclient = pytest.importorskip("fastapi.testclient")
    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    monkeypatch.setattr(app_module.office, "documents_dir", lambda: tmp_path / "Dokumente")
    c = testclient.TestClient(app_module.app, headers={"Authorization": "Bearer test-token"})
    c.post("/osone/local/notes", json={"text": "Milch"})
    value = c.post("/osone/local/keys/show", json={"id": "texte"}).json()["value"]
    assert K.parse(value)[0] == "texte" and value.split("-")[3] not in c.get("/osone/local/keys").text
    assert not c.post("/osone/local/keys/show", json={"id": "angaben"}).json()["ok"]
    assert c.post("/osone/local/keys/show", json={"id": "dienste"}).json()["value"] == "test-token"
    assert c.post("/osone/local/keys/insert", json={"text": value}).json()["ok"]
    assert "Tippfehler" in c.post("/osone/local/keys/insert", json={"text": value[:-1] + ("0" if value[-1] != "0" else "1")}).json()["message"]
    assert c.post("/osone/local/keys/show", json={"id": "texte"}, headers={"Authorization": "Bearer wrong"}).status_code == 401
    stick = tmp_path / "Stick"
    stick.mkdir()
    app_module.weekly_store._find = lambda: [stick]
    assert not c.post("/osone/local/weekly").json()["ok"]
    assert c.put("/osone/local/weekly", json={"drive": str(stick)}).json()["name"] == "Stick"
    made = c.post("/osone/local/weekly").json()
    assert made["ok"] and len(made["backups"]) == 1 and json.dumps(made).count("Milch") == 0
    back = c.post("/osone/local/weekly/restore", json={"id": made["backups"][0]["id"]}).json()
    assert back["message"] == "Hier fehlt nichts aus dieser Sicherung."
