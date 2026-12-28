"""Security tests for fail-closed auth."""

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
