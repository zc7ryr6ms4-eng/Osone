"""The Einstellungen panel's status: built from local services only."""

from __future__ import annotations

import asyncio

import httpx
from osone_orchestrator.system_status import collect_status


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def test_status_when_everything_runs(monkeypatch):
    monkeypatch.setenv("OSONE_LOCAL_LLM_URL", "http://127.0.0.1:11435")
    monkeypatch.setenv("OSONE_LOCAL_LLM_MODEL", "qwen3.5:4b")
    monkeypatch.setenv("OSONE_SPEECH", "local")
    monkeypatch.setenv("OSONE_LOCAL_TTS_VOICE", "ramona")
    monkeypatch.setenv("LIVEKIT_URL", "ws://127.0.0.1:7880")
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        path = request.url.path
        if path == "/api/version":
            return httpx.Response(200, json={"version": "0.40.19"})
        if path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3.5:4b"}, {"name": "other:1b"}]})
        if path == "/api/ps":
            return httpx.Response(200, json={"models": []})
        return httpx.Response(200, text="OK")

    status = run(collect_status(httpx.AsyncClient(transport=httpx.MockTransport(handler))))
    assert status["ollama"] == {"url": "http://127.0.0.1:11435", "reachable": True, "version": "0.40.19", "kind": "eigenes"}
    assert status["model"] == {"name": "qwen3.5:4b", "installed": True, "loaded": False}
    assert status["speech"]["reachable"] and status["speech"]["voice"] == "ramona"
    assert status["livekit"]["reachable"]
    assert all(u.startswith("http://127.0.0.1") for u in seen)


def test_status_when_nothing_runs(monkeypatch):
    monkeypatch.setenv("OSONE_LOCAL_LLM_URL", "http://127.0.0.1:11434")
    monkeypatch.delenv("LIVEKIT_URL", raising=False)

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    status = run(collect_status(httpx.AsyncClient(transport=httpx.MockTransport(refuse))))
    assert status["ollama"]["reachable"] is False and status["ollama"]["kind"] == "vorhandenes"
    assert status["model"]["installed"] is False and status["model"]["loaded"] is False
    assert status["speech"]["reachable"] is False and status["livekit"]["reachable"] is False
