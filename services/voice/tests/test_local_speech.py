"""Local speech settings: everything points at this computer and uses the tested audio format."""

from __future__ import annotations

from osone_voice.local_speech import LocalSpeech


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("OSONE_SPEECH", raising=False)
    assert LocalSpeech.from_env().enabled is False


def test_local_options(monkeypatch):
    monkeypatch.setenv("OSONE_SPEECH", "local")
    monkeypatch.setenv("OSONE_LOCAL_TTS_MODEL", "speaches-ai/piper-de_DE-mls-medium")
    monkeypatch.setenv("OSONE_LOCAL_TTS_VOICE", "mls")
    monkeypatch.setenv("OSONE_LOCAL_TTS_RATE", "22050")
    sp = LocalSpeech.from_env()
    assert sp.enabled and sp.vad_turns
    tts = sp.tts_options(speed=0.96)
    assert tts["base_url"] == "http://127.0.0.1:8003/v1"
    assert tts["response_format"] == "pcm" and tts["sample_rate"] == 22050
    # One reads at the slow pace of the settings (rule 2), whatever speed the voice profile asks for.
    assert (tts["model"], tts["voice"], tts["speed"]) == ("speaches-ai/piper-de_DE-mls-medium", "mls", 0.75)
    assert sp.tts_options(operator=True, speed=0.96)["speed"] == 0.96  # the operator of the first-run interview keeps its own
    stt = sp.stt_options()
    assert stt["language"] == "de" and stt["use_realtime"] is False and stt["base_url"].startswith("http://127.0.0.1")
    # the operator falls back to One's voice unless it gets its own
    assert sp.tts_options(operator=True)["voice"] == "mls"
    assert sp.tts(operator=True) is not None and sp.stt() is not None


def test_ramona_is_the_only_voice_whatever_was_chosen_before(tmp_path, monkeypatch):
    import json

    from osone_voice import local_speech as LS

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    for name in ("ORCHESTRATOR_URL", "OSONE_SPEECH_URL", "OSONE_LOCAL_TTS_MODEL", "OSONE_LOCAL_TTS_VOICE", "OSONE_LOCAL_TTS_RATE"):
        monkeypatch.delenv(name, raising=False)
    sp = LS.LocalSpeech.from_env()
    ramona = sp.tts_options()
    assert (ramona["model"], ramona["voice"], ramona["sample_rate"], ramona["speed"]) == ("speaches-ai/piper-de_DE-ramona-low", "ramona", 16000, 0.75)
    assert ramona["base_url"] == "http://127.0.0.1:8003/v1" and ramona["api_key"] == "local"
    # Choices and keys left over from older versions change nothing: nothing goes anywhere else.
    (tmp_path / "openai.json").write_text(json.dumps({"key": "sk-test-0123456789abcdef", "voice": "marin"}))
    for old in ("hires", "openai", "local", "eleven", "own"):
        (tmp_path / "voice.json").write_text(json.dumps({"engine": old, "voice": "eva_k", "pace": "normal"}))
        tts = sp.tts_options()
        assert (tts["voice"], tts["base_url"], tts["speed"]) == ("ramona", "http://127.0.0.1:8003/v1", 1.0), old
        assert "sk-test" not in json.dumps(tts)
    assert sp.tts_options(operator=True)["voice"] == "ramona"


def test_one_speaks_aloud_unless_it_is_switched_off(tmp_path, monkeypatch):
    from osone_voice import local_speech as LS

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    assert LS.speak_aloud() is True  # nothing stored: she speaks
    (tmp_path / "output.json").write_text('{"speak": false}')
    assert LS.speak_aloud() is False
    (tmp_path / "output.json").write_text('{"speak": true}')
    assert LS.speak_aloud() is True
    (tmp_path / "output.json").write_text("kaputt")
    assert LS.speak_aloud() is True
