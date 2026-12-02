"""Local or online brain: stored privately, the key never shown to the interface."""

from __future__ import annotations

import asyncio
import importlib
import stat

import httpx
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    monkeypatch.setenv("OSONE_BRAIN_PROVIDER", "local")
    monkeypatch.setenv("JEV_TRANSPORT", "mock")
    monkeypatch.setenv("HERMES_API_URL", "")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    return TestClient(app_module.app, headers={"Authorization": "Bearer test-token"}), tmp_path


def test_default_is_what_the_installer_set(client):
    c, _ = client
    assert c.get("/osone/brain").json() == {"provider": "local", "claude_model": "claude-sonnet-5-5", "has_key": False, "key_hint": ""}


def test_switching_to_claude_keeps_the_key_private(client):
    c, tmp = client
    out = c.patch("/osone/brain", json={"provider": "claude", "api_key": "sk-ant-test-1234567890"}).json()
    assert out == {"provider": "claude", "claude_model": "claude-sonnet-5-5", "has_key": True, "key_hint": "…7890"}
    assert "api_key" not in c.get("/osone/brain").json()
    assert "sk-ant" not in c.get("/osone/system/status").text
    assert c.get("/osone/brain", params={"secret": 1}).json()["api_key"] == "sk-ant-test-1234567890"
    assert stat.S_IMODE((tmp / "brain.json").stat().st_mode) == 0o600
    # switching back keeps the key for later
    assert c.patch("/osone/brain", json={"provider": "local"}).json()["has_key"] is True
    assert c.patch("/osone/brain", json={"provider": "somewhere"}).status_code == 400
    assert c.get("/osone/brain", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_connection_test_reports_in_plain_words():
    from osone_orchestrator.brain_settings import check_claude as check

    def run(coro):
        return asyncio.new_event_loop().run_until_complete(coro)

    settings = {"provider": "claude", "claude_model": "claude-sonnet-5-5", "api_key": "sk-ant-x"}
    seen = {}

    def ok(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.headers["x-api-key"]
        seen["host"] = request.url.host
        return httpx.Response(200, json={"content": []})

    assert run(check(settings, httpx.AsyncClient(transport=httpx.MockTransport(ok))))["ok"] is True
    assert seen == {"key": "sk-ant-x", "host": "api.anthropic.com"}
    bad = run(check(settings, httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"error": {"message": "invalid x-api-key"}})))))
    assert bad["ok"] is False and "nicht akzeptiert" in bad["message"]
    assert run(check({**settings, "api_key": ""}))["ok"] is False
