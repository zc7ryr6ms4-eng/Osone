from __future__ import annotations

import importlib
import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "devkey")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "devsecret-devsecret-devsecret-devsecret")
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    return TestClient(app_module.app, headers={"Authorization": "Bearer test-token"})


def test_memory_ledger_and_two_step_forget(client):
    created = client.post(
        "/osone/memories",
        json={"category": "places", "summary": "Watched the sunset at Ocean Beach", "detail": "Cold wind, warm coffee"},
    ).json()
    assert created["id"].startswith("mem_")
    assert len(client.get("/osone/memories").json()["items"]) == 1

    # Unconfirmed forget opens a high-stakes read-back PendingAction
    step1 = client.post("/osone/memories/forget", json={"query": "Ocean Beach"}).json()
    assert step1["requires_confirmation"] is True
    pa = step1["pending_action"]
    assert pa["stakes"] == "forget"

    # Speaking "Yes, forget it" resolves the PendingAction via zero-LLM pill matcher and truly deletes it
    res = client.post("/osone/actions", json={"phrase": "Yes, forget it", "source": "voice"}).json()
    assert res["matched"] is True
    assert client.get("/osone/memories").json()["items"] == []


def test_pages_open_and_close_with_the_words(client):
    # High-need turn opens surface immediately
    t1 = client.post("/osone/director/tick", json={"latest": "Can you show me my inbox?"}).json()
    assert t1["activeSurface"] == "inbox_cascade"

    # First low-need turn holds surface (anti-flicker hysteresis needs 2 consecutive low ticks)
    t2 = client.post("/osone/director/tick", json={"latest": "Hmm yeah I like rainy days"}).json()
    assert t2["activeSurface"] == "inbox_cascade"

    # Second consecutive low-need turn dismisses cleanly back to calm conversation
    t3 = client.post("/osone/director/tick", json={"latest": "Tell me a joke"}).json()
    assert t3["activeSurface"] == "conversation"


def test_no_way_in_from_outside(client):
    # 2.0.1: the sign-in through Composio, its webhook, the remote view of a cloud computer and the page "Stimme" of the
    # original project are gone; 7.0.0: also what was left of them, the table of connections, cards, undo and voice tweaks.
    assert client.post("/osone/webhooks/composio", content=b"{}", headers={"Content-Type": "application/json"}).status_code == 404
    for path in ("her-computer/vnc-session", "her-computer/activity", "canvas", "runs/sync", "inbox/sync", "undo", "approvals"):
        assert client.post(f"/osone/{path}", json={}).status_code == 404, path
    for path in ("voices", "connectors", "inbox"):
        assert client.get(f"/osone/{path}").status_code == 404, path
    for said in ("connect to gmail", "sprich langsamer", "mach das rückgängig"):
        assert client.post("/osone/actions", json={"phrase": said, "source": "voice"}).json() == {"matched": False}, said


def test_a_number_in_the_inbox_is_only_told(client):
    import osone_orchestrator.app as app_module

    app_module.store.set_inbox_items([{"sender": "Anna", "subject": "Hallo"}])
    client.post("/osone/actions", json={"target": "surface", "action": "inbox_cascade"})
    say = lambda phrase: client.post("/osone/actions", json={"phrase": phrase, "source": "voice"}).json()["reply"]  # noqa: E731
    assert say("öffne Nummer eins") == "Nummer 1 ist von Anna: Hallo."
    assert "gibt es im Posteingang nicht" in say("öffne Nummer drei")
    assert "nur zum Lesen" in say("lösche Nummer eins") and len(client.get("/osone/state").json()["inbox"]) == 1
    assert client.post("/osone/actions", json={"phrase": "zurück"}).json()["action"] == "conversation"


def test_ws_events_and_cua_tunnel_revoke(client):
    with client.websocket_connect("/osone/events?token=test-token") as ws:
        snap = json.loads(ws.receive_text())
        assert snap["type"] == "snapshot"
        assert "cua" in snap and "inbox" in snap

    with client.websocket_connect("/osone/your-computer/tunnel?token=test-token") as cua_ws:
        assert client.get("/osone/your-computer/status").json()["connected"] is True
        rev = client.post("/osone/actions", json={"phrase": "let me drive", "source": "voice"}).json()
        assert rev["matched"] is True
        msg = json.loads(cua_ws.receive_text())
        assert msg["type"] == "revoke"
