"""Probe: Silero German voices at 48 kHz on the CPU. Writes one WAV per speaker and prints timings."""
import sys
import time
import wave

import numpy as np
import torch

out = sys.argv[1]
text = "Hallo, ich bin One. Schön, dass du da bist. Heute wird es regnerisch bei sieben Grad, nimm also lieber eine Jacke mit."
torch.set_num_threads(4)
t = time.time()
model = torch.package.PackageImporter(sys.argv[2]).load_pickle("tts_models", "model")
model.to(torch.device("cpu"))
print(f"load: {time.time() - t:.2f}s")
print("speakers:", model.speakers)
for speaker in [s for s in model.speakers if s != "random"]:
    t = time.time()
    audio = model.apply_tts(text=text, speaker=speaker, sample_rate=48000)
    took = time.time() - t
    pcm = (audio.numpy().clip(-1, 1) * 32767).astype(np.int16)
    with wave.open(f"{out}/silero-{speaker}-48k.wav", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(pcm.tobytes())
    seconds = len(pcm) / 48000
    print(f"silero {speaker}: {seconds:.2f}s audio in {took:.2f}s (x{seconds / took:.1f} realtime)")
