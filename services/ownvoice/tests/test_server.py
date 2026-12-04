"""The own voice's server and the script that makes the voice, with the engine replaced by a stand-in."""

from __future__ import annotations

import io
import json
import sys
import types
import wave
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture()
def S(tmp_path, monkeypatch):
    monkeypatch.setenv("OSONE_OWNVOICE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("OSONE_OWNVOICE_CATALOGUE", raising=False)
    for name in ("server", "make_voice"):
        sys.modules.pop(name, None)
    import server

    return server


def speech_file(path: Path, seconds: float = 8.0, rate: int = 22050, lead: float = 1.0) -> Path:
    t = np.arange(int(rate * seconds)) / rate
    tone = 0.3 * np.sin(2 * np.pi * 180 * t) * (np.sin(2 * np.pi * 3 * t) > -0.5)
    data = np.concatenate([np.zeros(int(rate * lead)), tone]).astype("float32")
    sf.write(str(path), np.stack([data, data], axis=1), rate)  # stereo, like many recordings
    return path


def test_sentences_are_split_and_long_ones_cut(S):
    assert S.sentences("Hallo. Wie geht es dir? Gut!") == ["Hallo.", "Wie geht es dir?", "Gut!"]
    assert all(len(p) <= 400 for p in S.sentences("wort " * 300))


def test_a_recording_becomes_a_short_mono_prompt_also_from_mp3(S, tmp_path):
    for name in ("aufnahme.wav", "aufnahme.mp3", "aufnahme.flac"):
        target = tmp_path / "prompt.wav"
        seconds = S.prompt_wav(speech_file(tmp_path / name, seconds=50), target, seconds=30)
        assert 29.5 <= seconds <= 30.0, name
        with wave.open(str(target)) as w:
            assert w.getnchannels() == 1 and w.getsampwidth() == 2
            first = np.frombuffer(w.readframes(w.getframerate() // 2), dtype="<i2")
        assert np.abs(first).max() > 3000, name  # the silence before the first word is skipped
    with pytest.raises(ValueError):
        S.prompt_wav(speech_file(tmp_path / "kurz.wav", seconds=1.5), tmp_path / "p.wav")


def test_without_a_voice_the_server_says_so(S):
    client = TestClient(S.app)
    assert client.get("/health").json()["ok"] is False
    assert client.post("/v1/audio/speech", json={"input": "Hallo"}).status_code == 503


class FakeModel:
    sample_rate = 24000

    def __init__(self, gated: bool = False) -> None:
        self.gated = gated
        self.asked: list[str] = []

    def get_state_for_audio_prompt(self, source: str):
        self.asked.append(source)
        if self.gated and source.endswith(".wav"):
            raise ValueError("We could not download the weights for the model with voice cloning")
        return {"voice": source}

    def generate_audio(self, voice, text: str):
        class Tensor:
            def __init__(self, data):
                self.data = data

            def detach(self):
                return self

            def cpu(self):
                return self

            def numpy(self):
                return self.data

        return Tensor(0.4 * np.sin(np.arange(24000) / 20).astype("float32"))


def fake_engine(monkeypatch, model: FakeModel) -> None:
    engine = types.ModuleType("pocket_tts")
    engine.TTSModel = types.SimpleNamespace(load_model=lambda language="german": model)
    engine.export_model_state = lambda voice, path: Path(path).write_bytes(b"voice")
    monkeypatch.setitem(sys.modules, "pocket_tts", engine)
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(set_num_threads=lambda n: None))


def test_the_voice_is_made_stored_and_spoken_with(S, tmp_path, monkeypatch):
    model = FakeModel()
    fake_engine(monkeypatch, model)
    import make_voice

    recording = speech_file(tmp_path / "stimme.mp3", seconds=40)
    before = recording.read_bytes()
    result = make_voice.make(recording, "OSone Voice Lumen")
    assert result == {"ok": True, "name": "OSone Voice Lumen", "seconds": 30.0}
    assert recording.read_bytes() == before  # the recording is only read
    assert S.VOICE_FILE.read_bytes() == b"voice" and oct(S.VOICE_FILE.stat().st_mode)[-3:] == "600"
    assert json.loads(S.META_FILE.read_text())["name"] == "OSone Voice Lumen"
    assert model.asked[0].endswith("prompt.wav")  # a short stretch, not the whole recording

    client = TestClient(S.app)
    S.speaker.load()
    health = client.get("/health").json()
    assert health["ok"] and health["loaded"] and health["name"] == "OSone Voice Lumen" and health["rate"] == 24000
    wav = client.post("/v1/audio/speech", json={"input": "Hallo. Ich bin One.", "response_format": "wav"}).content
    with wave.open(io.BytesIO(wav)) as w:
        assert w.getframerate() == 24000 and 2.0 < w.getnframes() / 24000 < 3.0  # two sentences with their pauses
        peak = np.abs(np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")).max()
    assert 28000 < peak < 30000  # equally loud, never clipped
    pcm = client.post("/v1/audio/speech", json={"input": "Hallo."}).content
    assert len(pcm) == (24000 + int(24000 * 0.3)) * 2
    assert client.post("/v1/audio/speech", json={"input": "x" * 9000}).status_code == 400


def test_when_the_maker_has_not_released_cloning_the_user_is_told_what_to_do(S, tmp_path, monkeypatch):
    fake_engine(monkeypatch, FakeModel(gated=True))
    import make_voice

    result = make_voice.make(speech_file(tmp_path / "stimme.wav", seconds=12), "Lumen")
    assert result["ok"] is False and result["terms"] is True
    assert "huggingface.co/kyutai/pocket-tts" in result["message"] and "uvx hf auth login" in result["message"]
    assert not S.VOICE_FILE.exists()
    assert make_voice.make(tmp_path / "fehlt.mp3", "Lumen")["message"] == "Die Aufnahme wurde nicht gefunden."
    (tmp_path / "kaputt.mp3").write_bytes(b"kein ton")
    assert "konnte nicht gelesen werden" in make_voice.make(tmp_path / "kaputt.mp3", "Lumen")["message"]
