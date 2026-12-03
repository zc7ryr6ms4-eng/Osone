"""Probe: what a recogniser hears in each sample, and the sample's format."""
import glob
import sys
import wave

import numpy as np
from faster_whisper import WhisperModel

model = WhisperModel("small", device="cpu", compute_type="int8")
for path in sorted(glob.glob(f"{sys.argv[1]}/*.wav")):
    with wave.open(path) as w:
        rate, channels, width, frames = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(frames)
    print(f"{path.split('/')[-1]}: {rate} Hz, {channels} ch, {8 * width} bit, {frames / rate:.2f}s")
    if width != 2:
        continue
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32).reshape(-1, channels).mean(axis=1) / 32768
    at16k = np.interp(np.arange(0, len(audio), rate / 16000), np.arange(len(audio)), audio).astype(np.float32)
    segments, _ = model.transcribe(at16k, language="de")
    print("   heard:", " ".join(s.text.strip() for s in segments))
