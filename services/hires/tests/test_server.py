"""The high-resolution voice server, tested without the real model."""

import importlib.util
import wave
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient

spec = importlib.util.spec_from_file_location("hires_server", Path(__file__).parents[1] / "server.py")
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)


def test_numbers_and_signs_become_words():
    assert S.number_words(21) == "einundzwanzig"
    assert S.number_words(1999) == "eintausendneunhundertneunundneunzig"
    assert S.readable("7 °C um 14:30, 80 % und 1,5 l") == "sieben Grad um vierzehn Uhr dreißig, achtzig Prozent und eins Komma fünf l"
    assert S.readable("Um 9:00 sind es -3 Grad") == "Um neun Uhr sind es minus drei Grad"
    assert not any(c.isdigit() for c in S.readable("Im Jahr 2026 kamen 12.500 Gäste, Telefon 0221123456"))


def test_text_is_split_into_sentences():
    assert S.sentences("Hallo. Wie geht es dir? Gut!") == ["Hallo.", "Wie geht es dir?", "Gut!"]
    assert all(len(p) <= 600 for p in S.sentences("wort " * 400))


def test_speech_is_48k_and_unknown_voices_are_refused(tmp_path, monkeypatch):
    model = tmp_path / "v3_de.pt"
    client = TestClient(S.app)
    monkeypatch.setattr(S.speaker, "path", model)
    assert client.get("/health").json() == {"ok": False, "rate": 48000}
    assert client.post("/v1/audio/speech", json={"input": "Hallo", "voice": "eva_k"}).status_code == 503
    model.write_bytes(b"x")
    said = []
    monkeypatch.setattr(S.speaker, "speak", lambda sentence, voice, speed=1.0: said.append((sentence, voice)) or b"\x01\x00" * 4800)
    assert client.post("/v1/audio/speech", json={"input": "Hallo", "voice": "jemand"}).status_code == 400
    r = client.post("/v1/audio/speech", json={"input": "Es sind 7 Grad. Schön!", "voice": "eva_k", "response_format": "wav"})
    w = wave.open(BytesIO(r.content))
    assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (48000, 1, 2)
    assert said == [("Es sind sieben Grad.", "eva_k"), ("Schön!", "eva_k")]
    raw = client.post("/v1/audio/speech", json={"input": "Hallo.", "voice": "karlsson"})
    assert raw.headers["content-type"].startswith("audio/pcm") and len(raw.content) == 2 * (4800 + int(48000 * 0.22))
