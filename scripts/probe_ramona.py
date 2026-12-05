"""How well is Ramona understood at each reading pace? Reads the speech test's sentences at several
paces, lets the recogniser write them back and prints the share of letters and words that arrived."""

import difflib
import importlib.util
import io
import json
import re
import sys
import urllib.request
import uuid
import wave
from pathlib import Path

SPEECH = "http://127.0.0.1:8000"
MODEL, VOICE = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("speech_text", Path(__file__).resolve().parents[1] / "services/voice/osone_voice/speech_text.py")
speech_text = importlib.util.module_from_spec(spec)
spec.loader.exec_module(speech_text)

SENTENCES = [
    "Hallo, hörst du mich?",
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


def call(url, body, headers):
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    with urllib.request.urlopen(req, timeout=180) as r:
        return r.read()


def speak(text, speed, lead=0.0):
    said = speech_text.for_speech(text)
    pcm = call(f"{SPEECH}/v1/audio/speech", json.dumps({"input": said, "model": MODEL, "voice": VOICE, "response_format": "pcm", "speed": speed}).encode(), {"Content-Type": "application/json"})
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * int(16000 * lead) + pcm + b"\x00\x00" * int(16000 * lead))
    return buf.getvalue(), len(pcm) / 2 / 16000


def hear(wav):
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in (("model", "Systran/faster-whisper-small"), ("language", "de"), ("response_format", "json")):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="s.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode() + wav + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return str(json.loads(call(f"{SPEECH}/v1/audio/transcriptions", b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={boundary}"})).get("text", ""))


def words(text):
    return re.findall(r"[a-zäöü]+", speech_text.for_speech(text).lower().replace("ß", "ss"))


def share(wanted, heard, joined):
    a, b = (("".join(words(wanted)), "".join(words(heard))) if joined else (words(wanted), words(heard)))
    same = sum(block.size for block in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
    return same / max(len(a), 1)


for lead in (0.0, 0.4):
    for speed in (1.0, 0.85, 0.75, 0.65):
        for run in (1, 2):
            letters, whole, seconds, worst = [], [], 0.0, (1.0, "", "")
            for s in SENTENCES:
                wav, length = speak(s, speed, lead)
                heard = hear(wav)
                letters.append(share(s, heard, True))
                whole.append(share(s, heard, False))
                seconds += length
                if letters[-1] < worst[0]:
                    worst = (letters[-1], s, heard)
            wpm = sum(len(words(s)) for s in SENTENCES) / seconds * 60
            print(f"silence {lead}s  speed {speed:<4} run {run}: letters {sum(letters) / len(letters):.1%}  words {sum(whole) / len(whole):.1%}  first sentence {letters[0]:.0%}  worst {worst[0]:.0%}  {wpm:.0f} wpm  {seconds:.1f}s")
            print(f"      worst: {worst[1]!r} -> {worst[2]!r}")
