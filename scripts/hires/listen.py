"""Probe: what a recogniser understands of each sample, compared word by word with what was meant."""
import difflib
import glob
import re
import sys
import wave
from collections import defaultdict

import numpy as np
from faster_whisper import WhisperModel

import importlib.util

sys.path.insert(0, sys.argv[2])
from sentences import SENTENCES  # noqa: E402

spec = importlib.util.spec_from_file_location("speech_text", sys.argv[3])
speech_text = importlib.util.module_from_spec(spec)
spec.loader.exec_module(speech_text)

model = WhisperModel("small", device="cpu", compute_type="int8")


def words(text):
    # Digits the recogniser wrote are turned into words first, so "7 Grad" equals "sieben Grad".
    return re.findall(r"[a-zäöü]+", speech_text.for_speech(text).lower().replace("ß", "ss"))


scores = defaultdict(list)
for path in sorted(glob.glob(f"{sys.argv[1]}/*.wav")):
    name = path.split("/")[-1][:-4]
    m = re.match(r"(.+)-(\d\d)$", name)
    with wave.open(path) as w:
        rate, channels, width, frames = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(frames)
    if width != 2 or not m:
        continue
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32).reshape(-1, channels).mean(axis=1) / 32768
    at16k = np.interp(np.arange(0, len(audio), rate / 16000), np.arange(len(audio)), audio).astype(np.float32)
    segments, _ = model.transcribe(at16k, language="de")
    heard = " ".join(s.text.strip() for s in segments)
    wanted = SENTENCES[int(m.group(2)) - 1]
    a, b = words(wanted), words(heard)
    same = sum(block.size for block in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
    score = same / max(len(a), 1)
    scores[m.group(1)].append((score, len(a) / (frames / rate) * 60, float(np.abs(audio).max())))
    if score < 1:
        print(f"{name}: {score:.0%}  wanted {wanted!r}\n{' ' * len(name)}         heard  {heard!r}")
print("RESULT")
for voice, rows in sorted(scores.items(), key=lambda kv: -sum(r[0] for r in kv[1]) / len(kv[1])):
    print(f"  {voice}: understood {sum(r[0] for r in rows) / len(rows):.1%}, worst {min(r[0] for r in rows):.0%}, {sum(r[1] for r in rows) / len(rows):.0f} words/min, peak {max(r[2] for r in rows):.2f}, {len(rows)} sentences")
