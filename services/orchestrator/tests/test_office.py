"""Office: tokens, the documents folder, the editor's configuration and saving back."""

from __future__ import annotations

import importlib
import stat

import pytest
from fastapi.testclient import TestClient

from osone_orchestrator import office as O

SECRET = "nur-auf-diesem-rechner-nur-auf-diesem-rechner"


def test_tokens_are_checked():
    token = O.sign({"a": 1}, SECRET)
    assert O.verify(token, SECRET) == {"a": 1}
    assert O.verify(token, "anderes-geheimnis") is None
    assert O.verify(token[:-3] + "abc", SECRET) is None
    assert O.verify(O.sign({"exp": 1}, SECRET), SECRET) is None
    assert O.verify("kein.token", SECRET) is None


def test_document_types():
    assert [O.document_type(e) for e in ("docx", ".XLSX", "pptx", "pdf", "odt", "exe")] == ["word", "cell", "slide", "pdf", "word", None]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OSONE_OFFICE_FOLDER", str(tmp_path / "Dokumente" / "OSone"))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    monkeypatch.setenv("JEV_TRANSPORT", "mock")
    monkeypatch.setenv("HERMES_API_URL", "")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    return TestClient(app_module.app, headers={"Authorization": "Bearer test-token"}), app_module, tmp_path


def test_create_list_open_and_save_back(client, monkeypatch):
    c, app_module, tmp = client
    folder = tmp / "Dokumente" / "OSone"
    made = c.post("/osone/office/files", json={"kind": "docx", "name": "Brief an Anna"}).json()
    again = c.post("/osone/office/files", json={"kind": "docx", "name": "Brief an Anna"}).json()
    assert made["name"] == "Brief an Anna.docx" and again["name"] == "Brief an Anna 2.docx"  # never overwrites
    assert c.post("/osone/office/files", json={"kind": "xlsx"}).json()["name"].startswith("Tabelle ")
    assert c.post("/osone/office/files", json={"kind": "exe"}).status_code == 400
    listed = c.get("/osone/office/files").json()
    assert listed["folder"] == str(folder) and {i["type"] for i in listed["items"]} == {"word", "cell"}

    assert c.post("/osone/office/open", json={"path": "../../etc/passwd"}).status_code == 404
    url = c.post("/osone/office/open", json={"path": "Brief an Anna.docx"}).json()["url"]
    sid = url.split("s=")[1]
    page = c.get(f"/osone/office/editor?s={sid}", headers={"Authorization": ""})
    assert page.status_code == 200 and "api/documents/api.js" in page.text and "DocsAPI.DocEditor" in page.text
    assert f"http://{O.HOST_FROM_CONTAINER}:8787/osone/office/file?s={sid}" in page.text
    assert c.get("/osone/office/editor?s=falsch", headers={"Authorization": ""}).status_code == 404
    assert c.get(f"/osone/office/file?s={sid}", headers={"Authorization": ""}).content == (folder / "Brief an Anna.docx").read_bytes()

    secret = app_module.office_store.secret()
    assert stat.S_IMODE((tmp / "state" / "office.json").stat().st_mode) == 0o600
    monkeypatch.setattr(O, "_download", lambda url: b"NEUER INHALT")
    cb = f"/osone/office/callback?s={sid}"
    editing = {"token": O.sign({"status": 1, "key": "k"}, secret)}
    assert c.post(cb, json=editing).json() == {"error": 0} and (folder / "Brief an Anna.docx").read_bytes() != b"NEUER INHALT"
    forged = {"status": 2, "url": f"http://127.0.0.1:{O.PORT}/cache/x", "token": O.sign({"status": 2}, "falsch")}
    assert c.post(cb, json=forged).json() == {"error": 1}
    elsewhere = {"token": O.sign({"status": 2, "url": "http://example.com/x", "filetype": "docx"}, secret)}
    assert c.post(cb, json=elsewhere).json() == {"error": 1}
    save = {"token": O.sign({"status": 6, "url": f"http://127.0.0.1:{O.PORT}/cache/files/x", "filetype": "docx"}, secret)}
    assert c.post(cb, json=save).json() == {"error": 0}
    assert (folder / "Brief an Anna.docx").read_bytes() == b"NEUER INHALT"
    assert c.post("/osone/office/callback?s=falsch", json=save).json()["error"] == 1


def test_editor_configuration_is_signed():
    import tempfile
    from pathlib import Path

    path = Path(tempfile.mkdtemp()) / "Zahlen.xlsx"
    path.write_bytes(O.blank("xlsx"))
    sessions = O.Sessions()
    sid = sessions.open(path)
    assert sessions.open(path) == sid
    config = O.editor_config(sid, sessions.get(sid), orchestrator_port=8787, user_name="Tom", secret=SECRET)
    claims = O.verify(config["token"], SECRET)
    assert claims["document"]["title"] == "Zahlen.xlsx" and claims["documentType"] == "cell"
    assert claims["editorConfig"]["lang"] == "de" and claims["editorConfig"]["customization"]["forcesave"] is True
    assert claims["editorConfig"]["callbackUrl"].startswith(f"http://{O.HOST_FROM_CONTAINER}:8787/osone/office/callback?s=")


def test_status_without_podman(client, monkeypatch):
    c, _, _ = client
    monkeypatch.setattr(O.shutil, "which", lambda name: None)
    status = c.get("/osone/office/status").json()
    assert status["podman"] is False and status["ready"] is False
    assert "sudo apt install podman" in c.post("/osone/office/setup").json()["message"]
