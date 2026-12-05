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
    assert tts["base_url"] == "http://127.0.0.1:8000/v1"
    assert tts["response_format"] == "pcm" and tts["sample_rate"] == 22050
    # One reads at the slow pace of the settings (rule 2), whatever speed the voice profile asks for.
    assert (tts["model"], tts["voice"], tts["speed"]) == ("speaches-ai/piper-de_DE-mls-medium", "mls", 0.75)
    assert sp.tts_options(operator=True, speed=0.96)["speed"] == 0.96  # the operator of the first-run interview keeps its own
    stt = sp.stt_options()
    assert stt["language"] == "de" and stt["use_realtime"] is False and stt["base_url"].startswith("http://127.0.0.1")
    # the operator falls back to One's voice unless it gets its own
    assert sp.tts_options(operator=True)["voice"] == "mls"
    assert sp.tts(operator=True) is not None and sp.stt() is not None


def test_ramona_speaks_unless_the_openai_voice_is_chosen_and_has_a_key(tmp_path, monkeypatch):
    import json

    from osone_voice import local_speech as LS

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    for name in ("ORCHESTRATOR_URL", "OSONE_LOCAL_TTS_MODEL", "OSONE_LOCAL_TTS_VOICE", "OSONE_LOCAL_TTS_RATE"):
        monkeypatch.delenv(name, raising=False)
    sp = LS.LocalSpeech.from_env()
    ramona = sp.tts_options()
    assert (ramona["model"], ramona["voice"], ramona["sample_rate"], ramona["speed"]) == ("speaches-ai/piper-de_DE-ramona-low", "ramona", 16000, 0.75)
    assert ramona["base_url"] == "http://127.0.0.1:8000/v1"
    # A choice left over from an older version (a 48 kHz voice) is Ramona now.
    (tmp_path / "voice.json").write_text(json.dumps({"engine": "hires", "voice": "eva_k", "pace": "normal"}))
    assert (sp.tts_options()["voice"], sp.tts_options()["speed"]) == ("ramona", 1.0)

    (tmp_path / "voice.json").write_text(json.dumps({"engine": "openai", "voice": "", "pace": "slow"}))
    assert sp.tts_options()["voice"] == "ramona"  # chosen, but no key stored
    (tmp_path / "openai.json").write_text(json.dumps({"key": "sk-test-0123456789abcdef", "voice": "marin"}))
    tts = sp.tts_options()
    assert (tts["base_url"], tts["api_key"], tts["sample_rate"], tts["response_format"]) == ("http://127.0.0.1:8787/osone/openai/v1", "test-token", 24000, "pcm")
    assert "sk-test" not in json.dumps(tts)  # the worker never holds the OpenAI key
    assert sp.tts_options(operator=True)["voice"] == "ramona"
    (tmp_path / "voice.json").write_text(json.dumps({"engine": "standard", "voice": ""}))
    assert sp.tts_options()["voice"] == "ramona"
    # „Lokale Stimme": the user's own service on this computer, asked through the orchestrator.
    (tmp_path / "voice.json").write_text(json.dumps({"engine": "local", "voice": ""}))
    local = sp.tts_options()
    assert (local["base_url"], local["api_key"], local["sample_rate"], local["response_format"]) == ("http://127.0.0.1:8787/osone/localvoice/v1", "test-token", 24000, "pcm")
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
