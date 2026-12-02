"""Exploratory check of the local pieces One needs: speech out, speech in, and a local model.

Run from services/voice so the worker's own libraries are used:
    cd services/voice && uv run python ../../scripts/probe_local_ai.py
Needs a Speaches server (SPEACHES_BASE_URL) and, for the brain part, Ollama.
"""

from __future__ import annotations

import asyncio
import inspect
import os
import sys
import traceback

sys.path.insert(0, os.getcwd())  # run from services/voice: makes osone_voice importable

BASE = os.environ.get("SPEACHES_BASE_URL", "http://127.0.0.1:8000").rstrip("/") + "/v1"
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


async def brain() -> bool:
    os.environ["OSONE_BRAIN_PROVIDER"] = "local"
    from osone_voice.brain import Brain

    b = Brain("drama3")
    out = "".join([t async for t in b.stream([{"role": "user", "content": "Hallo One, wie geht es dir?"}])])
    print("BRAIN said:", repr(out[:400]))
    bad = ("erreiche mein lokales", "antwortet nicht richtig", "Fehler gemeldet")
    ok = bool(out.strip()) and not any(x in out for x in bad)
    print("BRAIN", "OK" if ok else "FAILED")
    return ok


async def main() -> int:
    results = {}
    for name, fn in (("speech", speech), ("brain", brain)):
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
