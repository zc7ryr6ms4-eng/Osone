"""Strict test of One's speech output, run against the installed services.

For every voice: the test sentences are spoken at the slow reading pace, written back by the speech
recogniser, and compared word by word. Measured as well: speaking rate, loudness, clipping, and that
"slow" really is slower than "normal". The build fails when a voice One may use is not understood.

Usage: speech_test.py <orchestrator url> <client token> <speech server url> <output dir>
"""

from __future__ import annotations

import difflib
import importlib.util
import io
import json
import re
import struct
import sys
import time
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path

ORCH, TOKEN, SPEECH, OUT = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3].rstrip("/"), Path(sys.argv[4])
OUT.mkdir(parents=True, exist_ok=True)
spec = importlib.util.spec_from_file_location("speech_text", Path(__file__).resolve().parents[1] / "services/voice/osone_voice/speech_text.py")
speech_text = importlib.util.module_from_spec(spec)
spec.loader.exec_module(speech_text)

# What One really says, as she writes it (numbers, units and signs included).
SENTENCES = [
    "Guten Morgen. Heute wird es regnerisch bei 7 °C.",
    "Dein nächster Termin ist morgen um 14:30 Uhr beim Zahnarzt.",
    "Du hast 3 neue Nachrichten in deinem Posteingang.",
    "Ich habe den Browser für dich geöffnet.",
    "Der Kölner Dom ist 157 m hoch.",
    "Soll ich dir die Schlagzeilen von heute vorlesen?",
    "Ich habe mir gemerkt, dass deine Schwester Anna heißt.",
    "Die Musik ist jetzt angehalten.",
    "Der Wind weht mit 15 km/h, die Luftfeuchte liegt bei 80 %.",
    "Morgen scheint die Sonne, es bleibt aber kalt.",
]
# Ramona is the only voice on this computer since 0.9.9, so she has to pass: understood well enough, loud
# enough, not clipped, and clearly slower at the slow pace. Her pace is compared over all ten sentences:
# a single reading of hers varies by several percent in length, which two sentences cannot tell from a pace.
SLOW = 0.75
POCKET = "http://127.0.0.1:8004"
MIN_ACCURACY, MIN_SENTENCE = 0.85, 0.55
MIN_SLOWER = 1.05  # measured: 1.08 to 1.22 at this pace


def call(url: str, *, method: str = "GET", body: bytes | None = None, headers: dict[str, str] | None = None, timeout: float = 120) -> bytes:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})  # noqa: S310 - local services
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return r.read()


def orch(method: str, path: str, body: dict | None = None) -> bytes:
    headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    return call(f"{ORCH}{path}", method=method, body=json.dumps(body).encode() if body is not None else None, headers=headers)


def speak(voice: str, text: str, speed: float) -> bytes:
    """A WAV file with `text` in `voice`, made the way One's voice worker asks for it."""
    said = speech_text.for_speech(text)
    if voice == "standard":
        pcm = call(
            f"{SPEECH}/v1/audio/speech",
            method="POST",
            headers={"Content-Type": "application/json"},
            body=json.dumps({"input": said, "model": STANDARD["model"], "voice": STANDARD["voice"], "response_format": "pcm", "speed": speed}).encode(),
        )
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(STANDARD["rate"])
            w.writeframes(pcm)
        return buf.getvalue()
    # Jürgen (Pocket TTS, 1.2.0): asked the way the voice worker asks him. He has one pace.
    pcm = call(
        f"{POCKET}/v1/audio/speech",
        method="POST",
        headers={"Content-Type": "application/json"},
        body=json.dumps({"input": said, "model": "pocket-tts", "voice": "juergen", "response_format": "pcm", "speed": 1.0}).encode(),
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm)
    return buf.getvalue()


def hear(wav: bytes) -> str:
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in (("model", "Systran/faster-whisper-small"), ("language", "de"), ("response_format", "json")):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="s.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode() + wav + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    out = call(f"{SPEECH}/v1/audio/transcriptions", method="POST", body=b"".join(parts), headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return str(json.loads(out).get("text", ""))


def words(text: str) -> list[str]:
    spoken = speech_text.for_speech(text).lower().replace("ß", "ss")
    return re.findall(r"[a-zäöü]+", spoken)


def accuracy(wanted: str, heard: str) -> float:
    """Share of the wanted letters that were heard, in order. Compared without spaces, so that
    "Kölner Dom" heard as "Kölnerdom" is not counted as two wrong words; a wrong letter still counts."""
    a, b = "".join(words(wanted)), "".join(words(heard))
    same = sum(block.size for block in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
    return same / max(len(a), 1)


def word_accuracy(wanted: str, heard: str) -> float:
    """The harder count, reported next to the first: whole words that were heard exactly."""
    a, b = words(wanted), words(heard)
    same = sum(block.size for block in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
    return same / max(len(a), 1)


def measure(wav: bytes) -> dict[str, float]:
    with wave.open(io.BytesIO(wav)) as w:
        rate, n = w.getframerate(), w.getnframes()
        samples = struct.unpack(f"<{n}h", w.readframes(n))
    peak = max((abs(s) for s in samples), default=0) / 32768
    rms = (sum(s * s for s in samples) / max(n, 1)) ** 0.5 / 32768
    clipped = sum(1 for s in samples if abs(s) >= 32760)
    return {"rate": rate, "seconds": n / rate, "peak": peak, "rms": rms, "clipped": clipped}


view = json.loads(orch("GET", "/osone/local/voice"))
STANDARD = {"model": "speaches-ai/piper-de_DE-ramona-low", "voice": "ramona", "rate": int(view["standard"]["rate"])}
for line in Path(sys.argv[5]).read_text().splitlines() if len(sys.argv) > 5 else []:
    key, _, value = line.partition("=")
    if key == "OSONE_LOCAL_TTS_MODEL":
        STANDARD["model"] = value.strip()
    if key == "OSONE_LOCAL_TTS_VOICE":
        STANDARD["voice"] = value.strip()
voices = ["standard"]
# Since 1.2.0 there is one more voice on this computer: Jürgen (Pocket TTS). Any other is a mistake.
others = [v for v in view["voices"] if (v.get("engine"), v.get("id")) != ("pocket", "juergen")]
if others:
    print("SPEECH TEST FAILED\n  - voices are offered that should not be there:", others)
    sys.exit(1)
if any(v.get("ready") for v in view["voices"]):
    voices.append("pocket")
elif "--need-pocket" in sys.argv:
    print("SPEECH TEST FAILED\n  - Jürgen is not ready:", view["voices"])
    sys.exit(1)
print(f"voice under test: {STANDARD['voice']} ({STANDARD['model']}, {STANDARD['rate']} Hz)")

failures: list[str] = []
table = []
for voice in voices:
    scores, whole, rates, seconds_slow, seconds_normal, took = [], [], [], 0.0, 0.0, 0.0
    worst = (1.0, "", "")
    for i, sentence in enumerate(SENTENCES):
        started = time.time()
        wav = speak(voice, sentence, SLOW)
        took += time.time() - started
        m = measure(wav)
        heard = hear(wav)
        score = accuracy(sentence, heard)
        scores.append(score)
        whole.append(word_accuracy(sentence, heard))
        seconds_slow += m["seconds"]
        rates.append(len(words(sentence)) / m["seconds"] * 60)
        if score < worst[0]:
            worst = (score, sentence, heard)
        if m["clipped"] > 5:
            failures.append(f"{voice}: sentence {i + 1} is clipped ({m['clipped']} samples)")
        if m["peak"] < 0.2:
            failures.append(f"{voice}: sentence {i + 1} is too quiet (peak {m['peak']:.2f})")
        if i < 2:
            (OUT / f"{voice}-{i + 1}.wav").write_bytes(wav)
        if voice == "standard":
            seconds_normal += measure(speak(voice, sentence, 1.0))["seconds"]
    if voice != "standard":
        seconds_normal = seconds_slow  # one pace
    slower = seconds_slow / max(seconds_normal, 0.01)
    mean = sum(scores) / len(scores)
    wpm = sum(rates) / len(rates)
    table.append((voice, mean, min(scores), wpm, slower, seconds_slow / max(took, 0.01)))
    print(f"{voice}: understood {mean:.1%} (worst sentence {min(scores):.0%}; whole words exactly: {sum(whole) / len(whole):.1%}), {wpm:.0f} words/min, slow is {slower:.2f}x as long as normal, made {seconds_slow / max(took, 0.01):.1f}x faster than real time")
    if worst[0] < 1:
        print(f"   worst: wanted {worst[1]!r}\n          heard  {worst[2]!r}")
    if mean < MIN_ACCURACY:
        failures.append(f"{voice}: only {mean:.1%} of what was said was understood (needed {MIN_ACCURACY:.0%})")
    if min(scores) < MIN_SENTENCE:
        failures.append(f"{voice}: one sentence was understood only to {min(scores):.0%}: {worst[1]!r} -> {worst[2]!r}")
    if voice != "standard":
        continue  # one pace: nothing to compare, and how fast he reads is printed above
    if slower < MIN_SLOWER:
        failures.append(f"{voice}: the slow pace is not clearly slower than normal ({slower:.2f}x, needed {MIN_SLOWER}x)")
    if not 80 <= wpm <= 165:
        failures.append(f"{voice}: reads {wpm:.0f} words per minute at the slow pace; clear reading is 80 to 165")

best = max(table, key=lambda row: (round(row[1], 3), row[2]))
print(f"BEST UNDERSTOOD: {best[0]} ({best[1]:.1%})")
print("SPEECH TEST", "FAILED" if failures else "PASSED")
for f in failures:
    print("  -", f)
sys.exit(1 if failures else 0)
