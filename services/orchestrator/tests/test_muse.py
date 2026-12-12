"""1.5.1: Muse von Meta is the page muse.ai in a web view. Off until switched on; only the switch is kept.

(1.5.0 reached Muse through Meta's SDK, a second package and a service. None of that is left: these tests also
hold that nothing of it can be reached any more.)
"""

from __future__ import annotations

import importlib
import json

import pytest

from osone_orchestrator import muse


def test_muse_is_off_until_it_is_switched_on(tmp_path):
    store = muse.MuseStore(tmp_path / "state")
    assert store.read() == {"enabled": False, "show_tab": True, "mic": False, "page": "https://muse.ai/"}
    assert not (tmp_path / "state" / "muse.json").exists()  # reading writes nothing


def test_the_switch_the_tab_and_the_microphone_are_kept_one_by_one(tmp_path):
    store = muse.MuseStore(tmp_path / "state")
    assert store.patch(enabled=True)["enabled"] is True
    assert store.read()["mic"] is False  # switching Muse on does not give the page the microphone
    assert store.patch(mic=True)["mic"] is True
    assert store.patch(show_tab=False) == {"enabled": True, "show_tab": False, "mic": True, "page": "https://muse.ai/"}
    assert muse.MuseStore(tmp_path / "state").read()["enabled"] is True  # kept over a restart
    assert store.patch(enabled=False)["enabled"] is False
    assert store.read()["mic"] is True  # switching off forgets nothing else


def test_what_1_5_0_kept_is_dropped_and_a_broken_file_counts_as_off(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    (state / "muse.json").write_text(json.dumps({"enabled": True, "session_id": "abc", "chat": [{"who": "du", "text": "Hallo"}]}))
    store = muse.MuseStore(state)
    assert store.read()["enabled"] is True
    store.patch(show_tab=True)
    assert set(json.loads((state / "muse.json").read_text())) == {"enabled", "show_tab", "mic"}
    (state / "muse.json").write_text("{not json")
    assert store.read()["enabled"] is False
    (state / "muse.json").write_text(json.dumps({"enabled": "yes", "mic": 1}))  # only a real true counts
    assert store.read()["enabled"] is False and store.read()["mic"] is False


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "devkey")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "devsecret-devsecret-devsecret-devsecret")
    monkeypatch.setenv("JEV_TRANSPORT", "mock")
    monkeypatch.setenv("HERMES_API_URL", "")
    monkeypatch.setenv("OSONE_REGULAR_CHECKS", "0")
    monkeypatch.setenv("OSONE_OFFICE_AUTOSTART", "0")
    import osone_orchestrator.app as app_module

    app_module = importlib.reload(app_module)
    return TestClient(app_module.app, headers={"Authorization": "Bearer test-token"}), app_module


def test_the_window_sees_muse_off_and_cannot_open_its_tab(client):
    http, _ = client
    state = http.get("/osone/local/muse").json()
    assert state["enabled"] is False and state["mic"] is False and state["page"] == "https://muse.ai/"
    opened = http.post("/osone/local/tab", json={"tab": "muse"}).json()
    assert opened["ok"] is False and "Muse ist aus" in opened["message"]
    unknown = http.post("/osone/local/tab", json={"tab": "Keller"}).json()
    assert "Dein Muse" not in unknown["tabs"]  # One is not told of a tab that is switched off


def test_muse_needs_the_client_token_like_everything_else(client):
    _, app_module = client
    from fastapi.testclient import TestClient

    bare = TestClient(app_module.app)
    assert bare.get("/osone/local/muse").status_code in (401, 403)
    assert bare.put("/osone/local/muse", json={"enabled": True}).status_code in (401, 403)


def test_switching_on_opens_the_tab_to_the_window_and_switching_off_closes_it(client, monkeypatch):
    http, app_module = client
    sent = []

    async def record(event=None):
        sent.append(event)

    monkeypatch.setattr(app_module.hub, "broadcast", record)
    on = http.put("/osone/local/muse", json={"enabled": True}).json()
    assert on["ok"] is True and on["enabled"] is True and on["mic"] is False
    assert {"type": "muse", "enabled": True, "show_tab": True, "mic": False} in sent
    opened = http.post("/osone/local/tab", json={"tab": "Muse"}).json()
    assert opened["ok"] is True and opened["label"] == "Dein Muse"
    assert http.post("/osone/local/tab", json={"tab": "Dein Muse"}).json()["tab"] == "muse"
    assert {"type": "tab", "tab": "muse"} in sent
    assert "Dein Muse" in http.post("/osone/local/tab", json={"tab": "Keller"}).json()["tabs"]
    assert http.put("/osone/local/muse", json={"mic": True}).json()["mic"] is True
    off = http.put("/osone/local/muse", json={"enabled": False}).json()
    assert off["enabled"] is False
    assert http.post("/osone/local/tab", json={"tab": "muse"}).json()["ok"] is False


def test_one_is_told_that_she_cannot_read_the_page_or_ask_muse(client):
    http, _ = client
    off = http.get("/osone/local/tab/read", params={"tab": "muse"}).json()
    assert off["ok"] is True and "switched off" in off["text"]
    http.put("/osone/local/muse", json={"enabled": True})
    on = http.get("/osone/local/tab/read", params={"tab": "muse"}).json()
    assert "not you" in on["text"] and "cannot read that page" in on["text"]


def test_nothing_of_the_sdk_of_1_5_0_can_be_reached_any_more(client):
    http, app_module = client
    http.put("/osone/local/muse", json={"enabled": True})
    for method, path in (("post", "/osone/local/muse/ask"), ("post", "/osone/local/muse/setup"), ("post", "/osone/local/muse/pair"), ("delete", "/osone/local/muse/chat")):
        assert getattr(http, method)(path).status_code in (404, 405), path
    assert http.delete("/osone/local/muse").status_code == 405
    assert not hasattr(muse, "Muse") and not hasattr(app_module, "muse_inbox_now")
