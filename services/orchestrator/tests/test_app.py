from __future__ import annotations

import importlib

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


def test_profile_roundtrip_and_reset(client):
    assert client.get("/osone/profile").json()["onboarded"] is False
    client.patch("/osone/profile", json={"name": "Theo", "onboarded": True, "voice_key": "voice_male"})
    assert client.get("/osone/profile").json()["voice_key"] == "voice_male"
    reset = client.post("/osone/dev/reset-onboarding").json()
    assert reset["name"] == "Theo" and reset["onboarded"] is False and reset["voice_key"] == "voice_1_warm"


def test_token_dispatches_agent_and_saves_name(client):
    resp = client.post("/osone/token", json={"name": "Theo"}).json()
    assert "engine" not in resp  # one way to speak: the worker on this computer
    assert resp["url"].startswith("wss://") and resp["token"].count(".") == 2
    assert client.get("/osone/profile").json()["name"] == "Theo"


def test_requires_token(client):
    assert client.get("/health").status_code == 200
    assert client.get("/osone/profile", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post("/osone/token", json={}, headers={"Authorization": ""}).status_code == 401


def test_what_earlier_versions_stored_for_other_models_is_removed(tmp_path):
    """2.0.0: the API key of the online model and the switch of the Muse tab are deleted, nothing else."""
    from osone_orchestrator.app import forget_other_models

    (tmp_path / "brain.json").write_text('{"provider": "claude", "api_key": "sk-ant-GEHEIM"}')
    (tmp_path / "muse.json").write_text('{"enabled": true}')
    (tmp_path / "voice.json").write_text('{"engine": "pocket"}')
    assert forget_other_models(tmp_path) == ["brain.json", "muse.json"]
    assert sorted(f.name for f in tmp_path.iterdir()) == ["voice.json"]
    assert forget_other_models(tmp_path) == []
