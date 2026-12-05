"""„Lokale Stimme": the user's own speech service on this computer. A small HTTP server stands in for it;
no test needs the real model server."""

from __future__ import annotations

import importlib
import io
import json
import threading
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient


def wav_file(seconds: float = 1.0, rate: int = 22050, channels: int = 2, width: int = 2) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes((b"\x10\x20"[:width] if width <= 2 else b"\x00" * (width - 2) + b"\x10\x20") * channels * int(rate * seconds))
    return buf.getvalue()


class Service:
    """Answers GET /health and POST /speak the way the user's service does; records what it was asked."""

    def __init__(self) -> None:
        self.asked: list[dict] = []
        self.mode = "ok"
        service = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a) -> None:
                pass

            def do_GET(self) -> None:
                body = b'{"status": "ok", "model": "qwen3-tts"}' if self.path == "/health" else b"{}"
                self.send_response(200 if self.path == "/health" else 404)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                service.asked.append({"path": self.path, **asked})
                if service.mode == "error":
                    body, status, kind = b"model crashed", 500, "text/plain"
                elif service.mode == "nowav":
                    body, status, kind = b'{"detail": "busy"}', 200, "application/json"
                else:
                    body, status, kind = wav_file(), 200, "audio/wav"
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def service():
    s = Service()
    yield s
    s.stop()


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


def test_the_service_state_is_shown_and_only_this_computer_is_asked(app_module, client, service):
    start = client.get("/osone/local/local-voice").json()
    assert start["port"] == 8010 and start["address"] == "http://127.0.0.1:8010" and start["up"] is False and "nicht erreichbar" in start["status"]
    # OSone's own ports are refused with a plain sentence; port 8000 is its speech server.
    refused = client.put("/osone/local/local-voice", json={"port": 8000}).json()
    assert refused["ok"] is False and "OSones Sprachdienst" in refused["message"] and refused["port"] == 8010
    assert client.put("/osone/local/local-voice", json={"port": 80}).json()["ok"] is False
    assert client.put("/osone/local/local-voice", json={"port": "abc"}).status_code == 422
    up = client.put("/osone/local/local-voice", json={"port": service.port}).json()
    assert up["ok"] and up["up"] is True and up["address"] == f"http://127.0.0.1:{service.port}" and "qwen3-tts" in up["status"]
    assert client.get("/osone/local/voice").json()["local"]["up"] is True
    with pytest.raises(app_module.local_voice.LocalVoiceError):
        app_module.local_voice._open("GET", "http://example.com/health", None, 2)  # never anywhere else
    assert client.get("/osone/local/local-voice", headers={"Authorization": "Bearer falsch"}).status_code in (401, 403)


def test_text_is_sent_the_wav_is_kept_and_played(app_module, client, service):
    client.put("/osone/local/local-voice", json={"port": service.port})
    chosen = client.put("/osone/local/voice", json={"engine": "local"}).json()
    assert chosen["chosen"]["engine"] == "local"
    # The sample is the WAV file as the service made it.
    sample = client.get("/osone/local/voice/sample", params={"voice": "local"})
    assert sample.status_code == 200 and sample.content == wav_file()
    assert service.asked[-1]["path"] == "/speak" and set(service.asked[-1]) == {"path", "text"} and service.asked[-1]["text"]
    kept = app_module.local_voice_store.dir / "last.wav"
    assert kept.read_bytes() == wav_file()
    # In a conversation: sentence by sentence, as 16-bit mono at 24 kHz for the voice worker.
    service.asked.clear()
    spoken = client.post("/osone/localvoice/v1/audio/speech", json={"input": "Hallo. Ich bin One.", "voice": "local", "model": "local", "response_format": "pcm", "speed": 1.0})
    assert spoken.status_code == 200
    assert [a["text"] for a in service.asked] == ["Hallo.", "Ich bin One."]
    one = 24000 + int(24000 * 0.25)  # one second of stereo 22.05 kHz became one second of mono 24 kHz, plus a pause
    assert len(spoken.content) == 2 * 2 * one
    assert client.get("/osone/local/local-voice").json()["problem"] == ""
    assert client.post("/osone/localvoice/v1/audio/speech", json={"input": "x"}, headers={"Authorization": "Bearer falsch"}).status_code in (401, 403)


def test_errors_are_said_plainly_and_ramona_takes_over(app_module, client, service, monkeypatch):
    client.put("/osone/local/local-voice", json={"port": service.port})
    monkeypatch.setattr(app_module.voice_quality, "_post", lambda url, body, timeout: b"\x05\x00" * 16000)  # Ramona, one second
    service.mode = "error"
    said = client.post("/osone/localvoice/v1/audio/speech", json={"input": "Hallo. Ich bin One."})
    assert said.status_code == 200 and len(said.content) == 48000  # Ramona spoke everything, once
    problem = client.get("/osone/local/local-voice").json()["problem"]
    assert "Fehler 500" in problem and "model crashed" in problem
    sample = client.get("/osone/local/voice/sample", params={"voice": "local"})
    assert sample.status_code == 503 and "Fehler 500" in sample.json()["detail"]
    service.mode = "nowav"
    client.post("/osone/localvoice/v1/audio/speech", json={"input": "Hallo."})
    assert "keine WAV-Datei" in client.get("/osone/local/local-voice").json()["problem"]
    service.mode = "ok"
    client.post("/osone/localvoice/v1/audio/speech", json={"input": "Hallo."})
    assert client.get("/osone/local/local-voice").json()["problem"] == ""
    # The service is not running at all.
    service.stop()
    down = client.get("/osone/local/local-voice").json()
    assert down["up"] is False and "nicht erreichbar" in down["status"] and "Läuft der Dienst?" in down["status"]
    assert len(client.post("/osone/localvoice/v1/audio/speech", json={"input": "Hallo."}).content) == 48000
    assert "nicht erreichbar" in client.get("/osone/local/local-voice").json()["problem"]


def test_a_slow_service_keeps_the_connection_open_and_a_too_slow_one_is_given_up(app_module, client, service, monkeypatch):
    import time

    client.put("/osone/local/local-voice", json={"port": service.port})
    real = app_module.local_voice.synthesize

    def slow(store, text):
        time.sleep(2.6)  # longer than one waiting step
        return real(store, text)

    monkeypatch.setattr(app_module.local_voice, "synthesize", slow)
    spoken = client.post("/osone/localvoice/v1/audio/speech", json={"input": "Hallo."})
    one = 24000 + int(24000 * 0.25)
    assert len(spoken.content) == 2 * one + 2 * int(24000 * 0.1)  # one piece of silence was sent while waiting

    def too_slow(store, text):
        raise app_module.local_voice.LocalVoiceError("Die lokale Stimme hat nach 600 Sekunden noch keinen Ton geliefert.")

    monkeypatch.setattr(app_module.local_voice, "synthesize", too_slow)
    monkeypatch.setattr(app_module.voice_quality, "_post", lambda url, body, timeout: b"\x05\x00" * 16000)
    assert len(client.post("/osone/localvoice/v1/audio/speech", json={"input": "Hallo."}).content) == 48000
    assert "600 Sekunden" in client.get("/osone/local/local-voice").json()["problem"]


def test_wav_files_of_any_common_shape_are_understood(app_module):
    L = app_module.local_voice
    for channels, width, rate in ((1, 2, 24000), (2, 2, 44100), (1, 1, 16000), (1, 3, 48000), (2, 4, 22050)):
        pcm, got = L.pcm16_mono(wav_file(0.5, rate, channels, width))
        assert got == rate and len(pcm) == 2 * int(rate * 0.5), (channels, width, rate)
    with pytest.raises(L.LocalVoiceError):
        L.pcm16_mono(b"RIFF....WAVEkaputt")
    assert L.sentences("Hallo. Wie geht es dir? Gut!") == ["Hallo.", "Wie geht es dir?", "Gut!"]
    assert all(len(p) <= 300 for p in L.sentences("wort " * 200))
