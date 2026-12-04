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
elif ENGINE == "pocket":
    # Pocket TTS, German, with a voice taken from a reference recording (argv[3]) on this machine.
    import inspect

    import pocket_tts
    from pocket_tts import TTSModel

    print("pocket_tts", getattr(pocket_tts, "__version__", "?"), "| load_model", inspect.signature(TTSModel.load_model))
    reference = sys.argv[3]
    for variant in sys.argv[4:] or ["german"]:
        try:
            started = time.time()
            model = TTSModel.load_model(language=variant)
            print(f"pocket-{variant}: model loaded in {time.time() - started:.1f}s, {model.sample_rate} Hz")
            started = time.time()
            try:
                voice = model.get_state_for_audio_prompt(reference)
                print(f"pocket-{variant}: voice taken from the reference in {time.time() - started:.1f}s")
            except ValueError as exc:
                # The cloning weights need the terms accepted on Hugging Face with an account. Without that the
                # engine itself can still be measured, with voices from its catalogue.
                print(f"pocket-{variant}: no cloning here ({str(exc)[:90]} ...); measuring with catalogue voices instead")
                for name in ("juergen", "anna", "estelle"):
                    try:
                        v = model.get_state_for_audio_prompt(name)
                    except Exception as inner:  # noqa: BLE001
                        print(f"pocket-{variant}-{name}: not usable: {inner!r}")
                        continue
                    run(f"pocket-{variant}-{name}", int(model.sample_rate), lambda text, m=model, vv=v: m.generate_audio(vv, text).detach().cpu().numpy())
                    if variant != "german":
                        break  # the big variant is slow: one voice is enough to time it
                continue
            try:
                from pocket_tts import export_model_state

                export_model_state(voice, f"/tmp/pocket-{variant}.safetensors")
                started = time.time()
                voice = model.get_state_for_audio_prompt(f"/tmp/pocket-{variant}.safetensors")
                import os

                print(f"pocket-{variant}: stored voice is {os.path.getsize(f'/tmp/pocket-{variant}.safetensors') / 1e6:.1f} MB, reloads in {time.time() - started:.2f}s")
            except Exception as exc:  # noqa: BLE001
                print(f"pocket-{variant}: storing the voice failed: {exc!r}")
            if hasattr(model, "generate_audio_stream"):
                started = time.time()
                first = next(iter(model.generate_audio_stream(voice, SENTENCES[0])))
                print(f"pocket-{variant}: streaming, first piece after {time.time() - started:.2f}s ({len(first) / model.sample_rate:.2f}s of sound)")
            run(f"pocket-{variant}", int(model.sample_rate), lambda text, m=model, v=voice: m.generate_audio(v, text).detach().cpu().numpy())
        except Exception as exc:  # noqa: BLE001 - report and go on with the next variant
            import traceback

            print(f"pocket-{variant}: FAILED: {exc!r}")
            traceback.print_exc()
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
