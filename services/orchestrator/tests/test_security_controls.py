"""Security tests for fail-closed auth and one-time approval verification."""

from __future__ import annotations

import importlib

from fastapi.testclient import TestClient


def test_auth_fails_closed_when_token_unset(tmp_path, monkeypatch):
    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "")
    monkeypatch.setenv("OSONE_DEV_NO_AUTH", "0")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    c = TestClient(app_module.app)
    assert c.get("/health").status_code == 200
    assert c.get("/osone/state").status_code == 503


def test_one_time_approval_token_verification(tmp_path, monkeypatch):
    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "tok-sec")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    c = TestClient(app_module.app, headers={"Authorization": "Bearer tok-sec"})

    pa = c.post("/osone/approvals", json={"source": "composio", "title": "Send email", "stakes": "shared"}).json()
    aid = pa["id"]

    # Before human approval, verify fails (403)
    assert c.post(f"/osone/approvals/{aid}/verify", json={"expected_source": "composio"}).status_code == 403

    # Human approves
    assert c.post(f"/osone/approvals/{aid}/respond", json={"choice": "allow"}).status_code == 200

    # First verify succeeds and consumes the one-time token
    assert c.post(f"/osone/approvals/{aid}/verify", json={"expected_source": "composio"}).status_code == 200
    # Replay fails (403)
    assert c.post(f"/osone/approvals/{aid}/verify", json={"expected_source": "composio"}).status_code == 403
