"""Measures how long each standard (Piper) voice speaks the same sentences at several speeds."""

import json
import sys
import urllib.request

SENTENCES = [
    "Guten Morgen. Heute wird es regnerisch bei sieben Grad.",
    "Dein nächster Termin ist morgen um vierzehn Uhr dreißig beim Zahnarzt.",
    "Ich habe den Browser für dich geöffnet.",
    "Der Wind weht mit fünfzehn Kilometern pro Stunde, die Luftfeuchte liegt bei achtzig Prozent.",
]


def seconds(model: str, voice: str, text: str, speed: float) -> float:
    body = json.dumps({"input": text, "model": model, "voice": voice, "response_format": "pcm", "speed": speed}).encode()
    req = urllib.request.Request("http://127.0.0.1:8000/v1/audio/speech", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return len(r.read()) / 2 / 16000


for spec in sys.argv[1:]:
    model, voice = spec.split("=")
    print(model)
    base = None
    for speed in (1.0, 1.0, 0.85, 0.85, 0.75, 0.6, 1.3):
        total = sum(seconds(model, voice, s, speed) for s in SENTENCES)
        base = base or total
        print(f"  speed {speed:<4}: {total:6.2f} s  ({total / base:.2f}x of the first run at 1.0)")
