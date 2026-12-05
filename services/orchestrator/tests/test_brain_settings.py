"""Local or online brain: stored privately, the key never shown to the interface."""

from __future__ import annotations

import asyncio
import importlib
import stat

import httpx
import pytest
from fastapi.testclient import TestClient


LOCAL = {"local_model": "qwen3.5:4b", "local_url": "http://127.0.0.1:11434"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("OSONE_LOCAL_LLM_MODEL", raising=False)
    monkeypatch.delenv("OSONE_LOCAL_LLM_URL", raising=False)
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
    assert c.get("/osone/brain").json() == {"provider": "local", "claude_model": "claude-sonnet-5-5", "has_key": False, "key_hint": "", **LOCAL}


def test_switching_to_claude_keeps_the_key_private(client):
    c, tmp = client
    out = c.patch("/osone/brain", json={"provider": "claude", "api_key": "sk-ant-test-1234567890"}).json()
    assert out == {"provider": "claude", "claude_model": "claude-sonnet-5-5", "has_key": True, "key_hint": "…7890", **LOCAL}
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


def test_the_local_model_is_chosen_from_what_is_installed_on_this_computer(client, monkeypatch):
    """1.0.1: a newly installed model (say qwen3.5:9b) is chosen in Einstellungen and survives updates."""
    c, tmp = client
    import osone_orchestrator.app as app_module

    monkeypatch.setenv("OSONE_LOCAL_LLM_URL", "http://127.0.0.1:11435")  # OSone's own Ollama

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.port == 11435:
            return httpx.Response(200, json={"models": [{"name": "qwen3.5:4b", "size": 3_400_000_000, "details": {"parameter_size": "4B"}}]})
        models = [
            {"name": "qwen3.5:9b", "size": 6_600_000_000, "details": {"parameter_size": "9B"}},
            {"name": "qwen3.5:4b", "size": 3_400_000_000},
            {"name": "nomic-embed-text:latest", "size": 270_000_000},
            {"name": "böse; rm -rf", "size": 1},
        ]
        return httpx.Response(200, json={"models": models})

    real = app_module.brain_settings.local_models

    async def installed():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await real(http)

    items = asyncio.run(installed())
    # Both servers on this computer, each model once, no embedding model, no name that is not a model name.
    assert [(m["name"], m["url"], m["size_gb"]) for m in items] == [
        ("qwen3.5:4b", "http://127.0.0.1:11435", 3.4),
        ("qwen3.5:9b", "http://127.0.0.1:11434", 6.6),
    ]
    monkeypatch.setattr(app_module.brain_settings, "local_models", lambda: installed())
    assert c.get("/osone/local/models").json()["chosen"] == "qwen3.5:4b"
    out = c.patch("/osone/brain", json={"local_model": "qwen3.5:9b"}).json()
    assert out["local_model"] == "qwen3.5:9b" and out["local_url"] == "http://127.0.0.1:11434" and out["provider"] == "local"
    assert c.get("/osone/local/models").json()["chosen"] == "qwen3.5:9b"
    assert c.get("/osone/brain", params={"secret": 1}).json()["local_model"] == "qwen3.5:9b"  # what the voice worker reads
    # A model that is not installed, or a name that is none, is refused and nothing changes.
    for bad in ("qwen3.5:27b", "böse; rm -rf", "", "nomic-embed-text:latest"):
        assert c.patch("/osone/brain", json={"local_model": bad}).status_code == 400
    assert c.get("/osone/brain").json()["local_model"] == "qwen3.5:9b"
    # Choosing Claude and back leaves the local model as chosen.
    c.patch("/osone/brain", json={"provider": "claude"})
    assert c.patch("/osone/brain", json={"provider": "local"}).json()["local_model"] == "qwen3.5:9b"


def test_a_stored_server_outside_this_computer_is_never_used(client, monkeypatch):
    c, tmp = client
    import json

    (tmp / "brain.json").write_text(json.dumps({"provider": "local", "local_model": "qwen3.5:9b", "local_url": "http://evil.example:11434"}))
    out = c.get("/osone/brain").json()
    assert out["local_url"] == "http://127.0.0.1:11434" and out["local_model"] == "qwen3.5:9b"
    (tmp / "brain.json").write_text(json.dumps({"provider": "local", "local_model": "x y; z"}))
    assert c.get("/osone/brain").json()["local_model"] == "qwen3.5:4b"
