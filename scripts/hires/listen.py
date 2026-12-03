"""Probe: what a recogniser hears in each sample, and the sample's format."""
import glob
import sys
import wave

from faster_whisper import WhisperModel

model = WhisperModel("small", device="cpu", compute_type="int8")
for path in sorted(glob.glob(f"{sys.argv[1]}/*.wav")):
    with wave.open(path) as w:
        fmt = f"{w.getframerate()} Hz, {w.getnchannels()} ch, {8 * w.getsampwidth()} bit, {w.getnframes() / w.getframerate():.2f}s"
    segments, _ = model.transcribe(path, language="de")
    print(f"{path.split('/')[-1]}: {fmt}\n   heard: {' '.join(s.text.strip() for s in segments)}")
