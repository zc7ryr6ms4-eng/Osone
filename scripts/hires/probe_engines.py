"""Probe: newer German voices on a plain CPU. Each engine reads the same sentences; this prints how
long it took and writes WAV files. What a recogniser understands is measured afterwards by listen.py.

Usage: probe_engines.py <engine> <output dir> [model file]      engine: kitten | supertonic | silero
"""

from __future__ import annotations

import sys
import time
import wave

import numpy as np

ENGINE, OUT = sys.argv[1], sys.argv[2]
from sentences import SENTENCES  # noqa: E402


def save(name: str, audio, rate: int) -> float:
    samples = np.asarray(audio, dtype=np.float32).reshape(-1)
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    with wave.open(f"{OUT}/{name}.wav", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return len(pcm) / rate


def run(label: str, rate: int, speak) -> None:
    started = time.time()
    speak(SENTENCES[0])  # the first call loads and warms the model
    print(f"{label}: first sentence, cold: {time.time() - started:.2f}s")
    total_audio = total_time = 0.0
    for i, sentence in enumerate(SENTENCES):
        started = time.time()
        audio = speak(sentence)
        took = time.time() - started
        seconds = save(f"{label}-{i + 1:02d}", audio, rate)
        total_audio += seconds
        total_time += took
        if i == 0:
            print(f"{label}: first sentence, warm: {took:.2f}s for {seconds:.2f}s of speech")
    print(f"{label}: {total_audio:.1f}s of speech in {total_time:.1f}s = {total_audio / total_time:.1f}x real time, {rate} Hz")


if ENGINE == "kitten":
    from kittenml import KittenTTS

    model = KittenTTS("KittenML/kitten-tts-2-mini")
    for voice in ("Lena", "Greta"):
        run(f"kitten-{voice.lower()}", 24000, lambda text, v=voice: model.generate(text, voice=v, language="de"))
elif ENGINE == "supertonic":
    from supertonic import TTS

    tts = TTS(auto_download=True)
    for voice in ("F1", "F3"):
        style = tts.get_voice_style(voice_name=voice)
        rate = int(getattr(tts, "sample_rate", 44100))

        def speak(text, s=style):
            wav, _duration = tts.synthesize(text, voice_style=s, total_steps=6, speed=1.0, lang="de")
            return wav

        run(f"supertonic-{voice.lower()}", rate, speak)
elif ENGINE == "silero":
    import torch

    torch.set_num_threads(4)
    model = torch.package.PackageImporter(sys.argv[3]).load_pickle("tts_models", "model")
    model.to(torch.device("cpu"))
    for label, rate_word in (("silero-eva-normal", ""), ("silero-eva-slow", "slow")):

        def speak(text, r=rate_word):
            if r:
                return model.apply_tts(ssml_text=f'<speak><prosody rate="{r}">{text}</prosody></speak>', speaker="eva_k", sample_rate=48000).numpy()
            return model.apply_tts(text=text, speaker="eva_k", sample_rate=48000).numpy()

        run(label, 48000, speak)
else:
    raise SystemExit(f"unknown engine {ENGINE}")
