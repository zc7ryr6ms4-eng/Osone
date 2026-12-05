"""0.9.9: an online voice from the user's own OpenAI account, by the Speech API or the Realtime API.
OpenAI itself is replaced by stand-ins."""

from __future__ import annotations

import base64
import importlib
import io
import json
import stat
import urllib.error
import wave

import pytest
from fastapi.testclient import TestClient

KEY = "sk-test-0123456789abcdef"  # a made-up test value, not a real key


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


class FakeOpenAI:
    """Answers like OpenAI's HTTP API for one account; records what it was asked."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.down = False

    def __call__(self, method, path, key, *, body=None, timeout=30):
        self.calls.append((method, path, key, body))
        if self.down:
            raise urllib.error.URLError("no network")
        if key != KEY:
            raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b'{"error": {"message": "Incorrect API key provided", "code": "invalid_api_key"}}'))
        if path == "/v1/models":
            return Answer(b'{"object": "list", "data": []}')
        if path == "/v1/audio/speech":
            if body["voice"] == "gibtsnicht":
                raise urllib.error.HTTPError("u", 400, "Bad Request", {}, io.BytesIO(b'{"error": {"message": "Unknown voice"}}'))
            return Answer(b"\x10\x20" * 24000 + b"\x01")  # one second, with one stray byte at the end
        raise urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b"{}"))


class FakeSocket:
    """A Realtime connection that plays back the given server events."""

    def __init__(self, events: list[dict]) -> None:
        self.events = list(events)
        self.sent: list[dict] = []
        self.closed = False

    def send(self, message: str) -> None:
        self.sent.append(json.loads(message))

    def recv(self, timeout: float | None = None) -> str:
        if not self.events:
            raise TimeoutError
        return json.dumps(self.events.pop(0))

    def close(self) -> None:
        self.closed = True


def audio(data: bytes) -> dict:
    return {"type": "response.output_audio.delta", "delta": base64.b64encode(data).decode()}


@pytest.fixture
def fake(app_module, monkeypatch):
    f = FakeOpenAI()
    monkeypatch.setattr(app_module.openai_voice, "_open", f)
    return f


def test_the_key_is_checked_stored_privately_and_never_handed_back(app_module, client, fake):
    start = client.get("/osone/local/openai").json()
    assert start["configured"] is False and start["voice"] == "marin" and start["method"] == "speech" and "cedar" in start["voices"]
    refused = client.put("/osone/local/openai", json={"key": "sk-falsch-0123456789"}).json()
    assert refused["ok"] is False and "nimmt den Schlüssel nicht an" in refused["message"] and refused["configured"] is False
    taken = client.put("/osone/local/openai", json={"key": f"  {KEY} "}).json()
    assert taken["ok"] and taken["configured"] and taken["ready"] and taken["key_hint"] == "…cdef"
    path = app_module.openai_store.path
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and json.loads(path.read_text())["key"] == KEY
    for answer in (client.get("/osone/local/openai"), client.get("/osone/local/voice"), client.put("/osone/local/openai", json={"voice": "cedar"})):
        assert KEY not in answer.text
    assert client.get("/osone/local/openai").json()["voice"] == "cedar"
    assert client.put("/osone/local/openai", json={"voice": "voice_abc123"}).json()["voice"] == "voice_abc123"  # a custom voice id
    for bad in ({"voice": "../x"}, {"method": "telepathie"}, {"realtime_model": "a b"}):
        assert client.put("/osone/local/openai", json=bad).status_code == 400
    assert client.get("/osone/local/openai", headers={"Authorization": "Bearer falsch"}).status_code in (401, 403)


def test_one_speaks_through_the_speech_api_and_ramona_takes_over_when_openai_cannot(app_module, client, fake, monkeypatch):
    client.put("/osone/local/openai", json={"key": KEY})
    view = client.put("/osone/local/voice", json={"engine": "openai"}).json()
    assert view["chosen"]["engine"] == "openai" and view["openai"]["ready"]
    online = []

    async def record(message=None):
        if message and message.get("type") == "online":
            online.append(message["active"])

    monkeypatch.setattr(app_module.hub, "broadcast", record)
    spoken = client.post("/osone/openai/v1/audio/speech", json={"input": "Hallo, ich bin One.", "voice": "openai", "model": "openai", "response_format": "pcm", "speed": 1.0})
    assert spoken.status_code == 200 and len(spoken.content) == 48000  # whole samples only
    said = [c for c in fake.calls if c[1] == "/v1/audio/speech"][-1]
    assert said[3] == {"model": "gpt-4o-mini-tts", "voice": "marin", "input": "Hallo, ich bin One.", "response_format": "pcm"}
    assert online[0] is True and online[-1] is False  # the Internet sign was on while the text was online
    assert client.post("/osone/openai/v1/audio/speech", json={"input": "x"}, headers={"Authorization": "Bearer falsch"}).status_code in (401, 403)

    sample = client.get("/osone/local/voice/sample", params={"voice": "openai"})
    with wave.open(io.BytesIO(sample.content)) as w:
        assert w.getframerate() == 24000 and w.getnframes() == 24000

    # OpenAI cannot be reached: the same sentence comes from Ramona, at the same rate.
    fake.down = True
    monkeypatch.setattr(app_module.voice_quality, "_post", lambda url, body, timeout: b"\x05\x00" * 16000)
    local = client.post("/osone/openai/v1/audio/speech", json={"input": "Hallo."})
    assert local.status_code == 200 and len(local.content) == 48000  # one second at 16 kHz became one second at 24 kHz
    assert "nicht erreichbar" in client.get("/osone/local/openai").json()["problem"]
    assert client.get("/osone/local/voice/sample", params={"voice": "openai"}).status_code == 503
    fake.down = False
    client.put("/osone/local/openai", json={"voice": "gibtsnicht"})
    client.post("/osone/openai/v1/audio/speech", json={"input": "Hallo."})
    assert "kennt diese Stimme" in client.get("/osone/local/openai").json()["problem"]
    client.put("/osone/local/openai", json={"voice": "marin"})
    client.post("/osone/openai/v1/audio/speech", json={"input": "Hallo."})
    assert client.get("/osone/local/openai").json()["problem"] == ""


def test_one_speaks_through_the_realtime_api(app_module, client, fake, monkeypatch):
    client.put("/osone/local/openai", json={"key": KEY})
    chosen = client.put("/osone/local/openai", json={"method": "realtime", "voice": "cedar"}).json()
    assert chosen["method"] == "realtime" and chosen["realtime_model"] == "gpt-realtime-2.1-mini"
    sockets: list[FakeSocket] = []
    asked: list[tuple[str, str]] = []
    script = [{"type": "session.created"}, {"type": "session.updated"}, audio(b"\x01\x02\x03"), {"type": "response.output_audio_transcript.delta", "delta": "Hallo"}, audio(b"\x04" * 5), {"type": "response.done", "response": {"status": "completed"}}]

    def connect(url, key):
        asked.append((url, key))
        sockets.append(FakeSocket(script))
        return sockets[-1]

    monkeypatch.setattr(app_module.openai_voice, "_connect", connect)
    spoken = client.post("/osone/openai/v1/audio/speech", json={"input": "Hallo, ich bin One."})
    assert spoken.status_code == 200 and spoken.content == b"\x01\x02\x03\x04" + b"\x04" * 4  # whole samples, in order
    assert asked == [("wss://api.openai.com/v1/realtime?model=gpt-realtime-2.1-mini", KEY)]
    ws = sockets[0]
    assert [m["type"] for m in ws.sent] == ["session.update", "conversation.item.create", "response.create"] and ws.closed
    session = ws.sent[0]["session"]
    assert session["type"] == "realtime" and session["output_modalities"] == ["audio"] and "wortwörtlich" in session["instructions"]
    assert session["audio"]["output"] == {"format": {"type": "audio/pcm", "rate": 24000}, "voice": "cedar"}
    assert ws.sent[1]["item"] == {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Hallo, ich bin One."}]}

    # An error before any sound: Ramona speaks and the settings say why.
    monkeypatch.setattr(app_module.voice_quality, "_post", lambda url, body, timeout: b"\x05\x00" * 16000)
    script[:] = [{"type": "error", "error": {"message": "Model not found"}}]
    assert len(client.post("/osone/openai/v1/audio/speech", json={"input": "Hallo."}).content) == 48000
    assert "Model not found" in client.get("/osone/local/openai").json()["problem"] and sockets[-1].closed
    # The connection cannot be made at all.
    def refused(url, key):
        raise OSError("refused")

    monkeypatch.setattr(app_module.openai_voice, "_connect", refused)
    assert len(client.post("/osone/openai/v1/audio/speech", json={"input": "Hallo."}).content) == 48000
    assert "kam nicht zustande" in client.get("/osone/local/openai").json()["problem"]
    # A failure after the first sound ends it there; nothing is said twice.
    script[:] = [audio(b"\x01\x02"), {"type": "response.done", "response": {"status": "failed", "status_details": {"error": {"message": "overloaded"}}}}]
    monkeypatch.setattr(app_module.openai_voice, "_connect", connect)
    assert client.post("/osone/openai/v1/audio/speech", json={"input": "Hallo."}).content == b"\x01\x02"


def test_removing_the_key_removes_it_from_this_computer_and_ramona_speaks_again(app_module, client, fake):
    client.put("/osone/local/openai", json={"key": KEY})
    client.put("/osone/local/voice", json={"engine": "openai"})
    gone = client.request("DELETE", "/osone/local/openai").json()
    assert gone["configured"] is False and not app_module.openai_store.path.exists()
    assert client.get("/osone/local/voice").json()["chosen"]["engine"] == "standard"
