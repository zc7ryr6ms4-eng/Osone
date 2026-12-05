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
    assert (tts["model"], tts["voice"], tts["speed"]) == ("speaches-ai/piper-de_DE-mls-medium", "mls", 0.85)
    assert sp.tts_options(operator=True, speed=0.96)["speed"] == 0.96  # the operator of the first-run interview keeps its own
    stt = sp.stt_options()
    assert stt["language"] == "de" and stt["use_realtime"] is False and stt["base_url"].startswith("http://127.0.0.1")
    # the operator falls back to One's voice unless it gets its own
    assert sp.tts_options(operator=True)["voice"] == "mls"
    assert sp.tts(operator=True) is not None and sp.stt() is not None


def test_the_48k_voice_is_used_only_when_chosen_and_its_server_is_up(tmp_path, monkeypatch):
    import json

    from osone_voice import local_speech as LS

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    sp = LS.LocalSpeech.from_env()
    standard = sp.tts_options()
    (tmp_path / "voice.json").write_text(json.dumps({"engine": "hires", "voice": "eva_k"}))

    class Up:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"ok": true}'

    monkeypatch.setattr(LS.urllib.request, "urlopen", lambda *a, **k: Up())
    chosen = sp.tts_options()
    assert (chosen["voice"], chosen["sample_rate"], chosen["response_format"]) == ("eva_k", 48000, "pcm")
    assert chosen["base_url"].endswith(":8001/v1")
    assert sp.tts_options(operator=True) == sp.tts_options(operator=True) and sp.tts_options(operator=True)["sample_rate"] != 48000 or standard["sample_rate"] == 48000

    def down(*a, **k):
        raise OSError("refused")

    monkeypatch.setattr(LS.urllib.request, "urlopen", down)
    assert sp.tts_options() == standard  # server down: the standard voice keeps working
    (tmp_path / "voice.json").write_text(json.dumps({"engine": "hires", "voice": "../x"}))
    monkeypatch.setattr(LS.urllib.request, "urlopen", lambda *a, **k: Up())
    assert sp.tts_options() == standard


def test_without_a_choice_the_best_understood_voice_speaks_when_its_server_is_up(tmp_path, monkeypatch):
    from osone_voice import local_speech as LS

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))  # no voice.json: nothing chosen yet

    class Up:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"ok": true}'

    monkeypatch.setattr(LS.urllib.request, "urlopen", lambda *a, **k: Up())
    sp = LS.LocalSpeech.from_env()
    assert (sp.tts_options()["voice"], sp.tts_options()["sample_rate"], sp.tts_options()["speed"]) == ("eva_k", 48000, 0.85)

    def down(*a, **k):
        raise OSError("refused")

    monkeypatch.setattr(LS.urllib.request, "urlopen", down)
    assert sp.tts_options()["sample_rate"] != 48000  # the standard voice takes over


def test_the_elevenlabs_voice_goes_through_the_orchestrator_on_this_computer(tmp_path, monkeypatch):
    import json

    from osone_voice import local_speech as LS

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    monkeypatch.delenv("ORCHESTRATOR_URL", raising=False)

    def down(*a, **k):
        raise OSError("refused")

    monkeypatch.setattr(LS.urllib.request, "urlopen", down)
    (tmp_path / "voice.json").write_text(json.dumps({"engine": "eleven", "voice": "", "pace": "slow"}))
    sp = LS.LocalSpeech.from_env()
    assert sp.tts_options()["base_url"].endswith(":8000/v1")  # chosen, but no key stored: the standard voice
    (tmp_path / "eleven.json").write_text(json.dumps({"key": "sk_test_0123456789abcdef", "voice_id": "JBFqnCBsd6RMkjVDRZzb"}))
    tts = sp.tts_options()
    assert (tts["base_url"], tts["api_key"], tts["sample_rate"], tts["response_format"]) == ("http://127.0.0.1:8787/osone/eleven/v1", "test-token", 24000, "pcm")
    assert "sk_test" not in json.dumps(tts)  # the worker never holds the ElevenLabs key
    assert sp.tts_options(operator=True)["base_url"].endswith(":8000/v1")
    (tmp_path / "voice.json").write_text(json.dumps({"engine": "standard", "voice": ""}))
    assert sp.tts_options()["base_url"].endswith(":8000/v1")
