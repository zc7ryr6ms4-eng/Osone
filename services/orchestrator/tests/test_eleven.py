"""0.9.6: an online voice from the user's own ElevenLabs account. ElevenLabs itself is replaced by a stand-in."""

from __future__ import annotations

import importlib
import io
import json
import stat
import urllib.error
import wave

import pytest
from fastapi.testclient import TestClient

KEY = "sk_test_0123456789abcdef"  # a made-up test value, not a real key
VOICE = "JBFqnCBsd6RMkjVDRZzb"


@pytest.fixture
def app_module(tmp_path, monkeypatch):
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

    return importlib.reload(app_module)


@pytest.fixture
def client(app_module):
    with TestClient(app_module.app, headers={"Authorization": "Bearer test-token"}) as c:
        yield c


class Answer:
    def __init__(self, data: bytes) -> None:
        self.body = io.BytesIO(data)

    def read(self, n: int = -1) -> bytes:
        return self.body.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeEleven:
    """Answers like ElevenLabs' API for one account; records what it was asked."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.down = False

    def __call__(self, method, path, key, *, query=None, body=None, timeout=30):
        self.calls.append((method, path, key, query, body))
        if self.down:
            raise urllib.error.URLError("no network")
        if key != KEY:
            raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b'{"detail": {"status": "invalid_api_key", "message": "Invalid API key"}}'))
        if path == "/v2/voices":
            voices = [
                {"voice_id": "premade00000000000001", "name": "Alice", "category": "premade"},
                {"voice_id": VOICE, "name": "Lumen", "category": "cloned"},
                {"voice_id": "../etc/passwd", "name": "böse", "category": "cloned"},
            ]
            return Answer(json.dumps({"voices": voices, "has_more": False, "next_page_token": None}).encode())
        if path == "/v1/models":
            return Answer(json.dumps([{"model_id": "eleven_multilingual_v2", "name": "Multilingual v2", "can_do_text_to_speech": True}, {"model_id": "scribe_v1", "name": "Scribe", "can_do_text_to_speech": False}]).encode())
        if path == f"/v1/text-to-speech/{VOICE}/stream":
            return Answer(b"\x10\x20" * 24000 + b"\x01")  # one second, with one stray byte at the end
        raise urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b"{}"))


@pytest.fixture
def fake(app_module, monkeypatch):
    f = FakeEleven()
    monkeypatch.setattr(app_module.eleven, "_open", f)
    return f


def test_the_key_is_checked_stored_privately_and_never_handed_back(app_module, client, fake):
    assert client.get("/osone/local/eleven").json()["configured"] is False
    refused = client.put("/osone/local/eleven", json={"key": "sk_falsch_0123456789"}).json()
    assert refused["ok"] is False and "nimmt den Schlüssel nicht an" in refused["message"] and refused["configured"] is False
    taken = client.put("/osone/local/eleven", json={"key": f"  {KEY} "}).json()
    assert taken["ok"] and taken["configured"] and taken["key_hint"] == "…cdef" and taken["ready"] is False
    path = app_module.eleven_store.path
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and json.loads(path.read_text())["key"] == KEY
    for answer in (client.get("/osone/local/eleven"), client.get("/osone/local/voice"), client.put("/osone/local/eleven", json={"model": "eleven_multilingual_v2"})):
        assert KEY not in answer.text
    assert client.get("/osone/local/eleven", headers={"Authorization": "Bearer falsch"}).status_code in (401, 403)


def test_the_accounts_voices_are_listed_and_one_becomes_ones_voice(app_module, client, fake):
    client.put("/osone/local/eleven", json={"key": KEY})
    listed = client.get("/osone/local/eleven/voices").json()
    assert listed["ok"] and [v["name"] for v in listed["voices"]] == ["Lumen", "Alice"]  # the user's own first; the unsafe id is left out
    assert listed["models"] == [{"id": "eleven_multilingual_v2", "name": "Multilingual v2"}]
    assert client.put("/osone/local/eleven", json={"voice_id": "../x"}).status_code == 400
    chosen = client.put("/osone/local/eleven", json={"voice_id": VOICE, "voice_name": "Lumen"}).json()
    assert chosen["ready"] and chosen["voice_name"] == "Lumen"
    view = client.put("/osone/local/voice", json={"engine": "eleven"}).json()
    assert view["chosen"]["engine"] == "eleven" and view["eleven"]["ready"]

    sample = client.get("/osone/local/voice/sample", params={"voice": "eleven"})
    with wave.open(io.BytesIO(sample.content)) as w:
        assert w.getframerate() == 24000 and w.getnframes() == 24000
    said = [c for c in fake.calls if c[1].endswith("/stream")][-1]
    assert said[3] == {"output_format": "pcm_24000"} and said[4]["model_id"] == "eleven_multilingual_v2" and said[4]["text"]


def test_one_speaks_through_elevenlabs_and_a_local_voice_takes_over_when_it_cannot(app_module, client, fake, monkeypatch):
    client.put("/osone/local/eleven", json={"key": KEY})
    client.put("/osone/local/eleven", json={"voice_id": VOICE, "voice_name": "Lumen"})
    online = []

    async def record(message=None):
        if message and message.get("type") == "online":
            online.append(message["active"])

    monkeypatch.setattr(app_module.hub, "broadcast", record)
    spoken = client.post("/osone/eleven/v1/audio/speech", json={"input": "Hallo, ich bin One.", "voice": "eleven", "model": "elevenlabs", "response_format": "pcm", "speed": 1.0})
    assert spoken.status_code == 200 and len(spoken.content) == 48000  # whole samples only
    assert online[0] is True and online[-1] is False  # the Internet sign was on while the text was online
    assert client.post("/osone/eleven/v1/audio/speech", json={"input": "x"}, headers={"Authorization": "Bearer falsch"}).status_code in (401, 403)

    # ElevenLabs cannot be reached: the same sentence comes from a voice on this computer, at the same rate.
    fake.down = True
    monkeypatch.setattr(app_module.voice_quality, "hires_available", lambda: True)
    monkeypatch.setattr(app_module.voice_quality, "_post", lambda url, body, timeout: b"\x05\x00" * 48000)
    local = client.post("/osone/eleven/v1/audio/speech", json={"input": "Hallo."})
    assert local.status_code == 200 and len(local.content) == 48000  # one second at 48 kHz became one second at 24 kHz
    assert "nicht erreichbar" in client.get("/osone/local/eleven").json()["problem"]
    monkeypatch.setattr(app_module.voice_quality, "hires_available", lambda: False)
    monkeypatch.setattr(app_module.voice_quality, "_post", lambda url, body, timeout: b"\x05\x00" * 16000)
    assert len(client.post("/osone/eleven/v1/audio/speech", json={"input": "Hallo."}).content) == 48000  # 16 kHz became 24 kHz
    assert client.get("/osone/local/voice/sample", params={"voice": "eleven"}).status_code == 503

    fake.down = False
    client.post("/osone/eleven/v1/audio/speech", json={"input": "Hallo."})
    assert client.get("/osone/local/eleven").json()["problem"] == ""


def test_removing_the_key_removes_it_from_this_computer_and_one_goes_back_to_a_local_voice(app_module, client, fake):
    client.put("/osone/local/eleven", json={"key": KEY})
    client.put("/osone/local/eleven", json={"voice_id": VOICE, "voice_name": "Lumen"})
    client.put("/osone/local/voice", json={"engine": "eleven"})
    gone = client.request("DELETE", "/osone/local/eleven").json()
    assert gone["configured"] is False and not app_module.eleven_store.path.exists()
    assert client.get("/osone/local/voice").json()["chosen"]["engine"] == "standard"
    assert client.get("/osone/local/eleven/voices").json()["ok"] is False
