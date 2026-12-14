"""Local speech settings: everything points at this computer and uses the tested audio format."""

from __future__ import annotations

from osone_voice.local_speech import LocalSpeech


def test_local_options(monkeypatch):
    for name in ("OSONE_SPEECH_URL", "OSONE_POCKET_URL"):
        monkeypatch.delenv(name, raising=False)
    sp = LocalSpeech.from_env()
    assert sp.vad_turns
    tts = sp.tts_options(speed=0.96)
    # One has one voice (2.0.1): Jürgen from his own service on this computer, raw samples at his rate and
    # his one pace, whatever speed the voice profile asks for.
    assert (tts["model"], tts["voice"], tts["sample_rate"], tts["speed"]) == ("pocket-tts", "juergen", 24000, 1.0)
    assert tts["base_url"] == "http://127.0.0.1:8004/v1" and tts["response_format"] == "pcm" and tts["api_key"] == "local"
    # the operator of the first-run interview speaks with the same voice
    assert sp.tts_options(operator=True, speed=0.98) == tts
    stt = sp.stt_options()
    assert stt["language"] == "de" and stt["use_realtime"] is False and stt["base_url"] == "http://127.0.0.1:8003/v1"
    assert sp.tts(operator=True) is not None and sp.stt() is not None


def test_juergen_is_the_only_voice_whatever_was_chosen_before(tmp_path, monkeypatch):
    import json

    from osone_voice import local_speech as LS

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    # Settings of the voice Ramona left over in the environment change nothing.
    monkeypatch.setenv("OSONE_LOCAL_TTS_MODEL", "speaches-ai/piper-de_DE-ramona-low")
    monkeypatch.setenv("OSONE_LOCAL_TTS_VOICE", "ramona")
    monkeypatch.setenv("OSONE_LOCAL_TTS_RATE", "16000")
    monkeypatch.delenv("OSONE_POCKET_URL", raising=False)
    sp = LS.LocalSpeech.from_env()
    # Choices and keys left over from older versions change nothing either: nothing goes anywhere else.
    (tmp_path / "openai.json").write_text(json.dumps({"key": "sk-test-0123456789abcdef", "voice": "marin"}))
    for old in ("standard", "hires", "openai", "local", "eleven", "own"):
        (tmp_path / "voice.json").write_text(json.dumps({"engine": old, "voice": "eva_k", "pace": "normal"}))
        tts = sp.tts_options()
        assert (tts["voice"], tts["base_url"], tts["speed"]) == ("juergen", "http://127.0.0.1:8004/v1", 1.0), old
        assert "sk-test" not in json.dumps(tts) and "ramona" not in json.dumps(tts)
    assert not hasattr(LS, "PACES") and not hasattr(LS, "reading_speed")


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


def test_no_second_voice_when_juergens_service_does_not_answer(monkeypatch):
    from osone_voice import local_speech as LS

    # He answers: One speaks, and nothing is started.
    started = []
    monkeypatch.setattr(LS, "start_pocket", lambda: started.append(1))
    monkeypatch.setattr(LS, "pocket_ready", lambda timeout=1.0: True)
    assert LS.voice_ready(wait=0) is True and started == []
    # He does not answer: his service is started again; if it still does not answer, One answers as text.
    monkeypatch.setattr(LS, "pocket_ready", lambda timeout=1.0: False)
    assert LS.voice_ready(wait=0) is False and started == [1]
    # He answers after the restart.
    answers = iter([False, True])
    monkeypatch.setattr(LS, "pocket_ready", lambda timeout=1.0: next(answers))
    monkeypatch.setattr(LS.time, "sleep", lambda s: None)
    assert LS.voice_ready(wait=5) is True and started == [1, 1]
    # Not running at all (nothing listens on the port): the real checks say no, quickly.
    monkeypatch.undo()
    monkeypatch.setenv("OSONE_POCKET_URL", "http://127.0.0.1:9")
    assert LS.pocket_ready(0.5) is False and LS.warm_pocket(0.5) is False
