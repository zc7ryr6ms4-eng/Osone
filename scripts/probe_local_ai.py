"""Exploratory check of the local pieces One needs: speech out, speech in, and a local model.

Run from services/voice so the worker's own libraries are used:
    cd services/voice && uv run python ../../scripts/probe_local_ai.py
Needs a Speaches server (SPEACHES_BASE_URL) and, for the brain part, Ollama.
"""

from __future__ import annotations

import asyncio
import inspect
import os
import time
import sys
import traceback

sys.path.insert(0, os.getcwd())  # run from services/voice: makes osone_voice importable

BASE = os.environ.get("SPEACHES_BASE_URL", "http://127.0.0.1:8003").rstrip("/") + "/v1"
TTS_MODEL = os.environ.get("PROBE_TTS_MODEL", "")
TTS_VOICE = os.environ.get("PROBE_TTS_VOICE", "")
TTS_RATE = int(os.environ.get("PROBE_TTS_RATE", "16000"))
STT_MODEL = os.environ.get("PROBE_STT_MODEL", "Systran/faster-whisper-small")
SENTENCE = "Hallo, ich bin One. Schön, dass du da bist."


async def speech() -> bool:
    from livekit import rtc
    from livekit.plugins import openai as lk_openai

    print("TTS signature:", inspect.signature(lk_openai.TTS.__init__))
    print("STT signature:", inspect.signature(lk_openai.STT.__init__))

    # Speaches streams raw samples at the voice's own rate, so ask for pcm and say which rate it is.
    tts = lk_openai.TTS(
        model=TTS_MODEL, voice=TTS_VOICE, base_url=BASE, api_key="local", response_format="pcm", sample_rate=TTS_RATE
    )
    frames = []
    async for ev in tts.synthesize(SENTENCE):
        frames.append(ev.frame)
    if not frames:
        print("TTS: no audio frames")
        return False
    audio = rtc.combine_audio_frames(frames)
    print(f"TTS ok: {audio.duration:.2f}s at {audio.sample_rate} Hz, {audio.num_channels} channel(s)")

    stt = lk_openai.STT(model=STT_MODEL, base_url=BASE, api_key="local", language="de")
    result = await stt.recognize(audio)
    text = result.alternatives[0].text if result.alternatives else ""
    print("STT heard:", repr(text))
    expected = float(os.environ.get("PROBE_TTS_SECONDS", "0") or 0)
    if expected and abs(audio.duration - expected) > 0.25 * expected:
        print(f"TTS duration {audio.duration:.2f}s does not match the server's own {expected:.2f}s: wrong sample rate?")
        return False
    ok = "hallo" in text.lower()
    print("ROUND TRIP", "OK" if ok else "MISMATCH")
    return ok


async def session() -> bool:
    """The worker's own local speech objects, and a session that ends turns on a pause."""
    if TTS_MODEL:  # probing a bare server; otherwise use the installed settings from .env
        os.environ["OSONE_SPEECH"] = "local"
        os.environ["OSONE_LOCAL_TTS_MODEL"], os.environ["OSONE_LOCAL_TTS_VOICE"] = TTS_MODEL, TTS_VOICE
        os.environ["OSONE_LOCAL_TTS_RATE"] = str(TTS_RATE)
    from livekit import rtc
    from livekit.agents import AgentSession
    from livekit.plugins import silero
    from osone_voice.brain import BrainSettings
    from osone_voice.local_speech import LocalSpeech

    sp = LocalSpeech.from_env()
    print("SESSION settings:", sp)
    if not sp.enabled:
        print("SESSION: local speech is not switched on")
        return False
    frames = [ev.frame async for ev in sp.tts(speed=0.96).synthesize("Hallo, hörst du mich?")]
    audio = rtc.combine_audio_frames(frames)
    heard = await sp.stt().recognize(audio)
    print("SESSION speech:", f"{audio.duration:.2f}s", repr(heard.alternatives[0].text if heard.alternatives else ""))
    print("AgentSession signature:", inspect.signature(AgentSession.__init__))
    sess = AgentSession(
        vad=silero.VAD.load(),
        stt=sp.stt(),
        llm=sp.placeholder_llm(BrainSettings.from_env()),
        tts=sp.tts(),
        turn_handling={"turn_detection": "vad"},
    )
    print("SESSION built:", type(sess).__name__)
    return bool(frames)


async def brain() -> bool:
    if os.environ.get("PROBE_FORCE_LOCAL_BRAIN", "1") == "1":
        os.environ["OSONE_BRAIN_PROVIDER"] = "local"
    from osone_voice.brain import Brain

    b = Brain("drama3")
    print("BRAIN settings:", b.settings.provider, b.settings.local_model)
    if not b.settings.is_local:
        print("BRAIN: local brain is not switched on")
        return False
    out = "".join([t async for t in b.stream([{"role": "user", "content": "Hallo One, wie geht es dir?"}])])
    print("BRAIN said:", repr(out[:400]))
    bad = ("erreiche mein lokales", "antwortet nicht richtig", "Fehler gemeldet")
    ok = bool(out.strip()) and not any(x in out for x in bad)
    # One's own lookups with the local model: does it ask for a search when it should, and not for small talk?
    asked: list = []

    async def lookup(name, args):
        asked.append((name, args))
        return 'Results (via DuckDuckGo):\n1. Kölner Dom – Wikipedia\n   Der Kölner Dom ist 157,22 Meter hoch.\n   https://de.wikipedia.org/wiki/K%C3%B6lner_Dom'

    b.lookup = lookup
    small = "".join([t async for t in b.stream([{"role": "user", "content": "Hallo One, wie geht es dir?"}])])
    print("BRAIN lookups on small talk:", asked, "| said:", repr(small[:160]))
    asked.clear()
    started = time.perf_counter()
    found = "".join([t async for t in b.stream([{"role": "user", "content": "Schau bitte im Internet nach, wie hoch der Kölner Dom ist."}])])
    print(f"BRAIN lookups on a question: {asked} | takes lookups: {not b._no_local_tools} | {time.perf_counter() - started:.1f}s")
    print("BRAIN said after looking up:", repr(found[:400]))
    ok = ok and bool(small.strip()) and bool(found.strip())
    print("BRAIN", "OK" if ok else "FAILED")
    return ok


async def main() -> int:
    results = {}
    for name, fn in (("speech", speech), ("session", session), ("brain", brain)):
        if name in os.environ.get("PROBE_SKIP", ""):
            continue
        try:
            results[name] = await fn()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            results[name] = False
    print("RESULTS", results)
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
