"""Render one German sample sentence with several local voices so they can be compared by ear.

Usage: SPEACHES_BASE_URL=http://127.0.0.1:8000 python3 scripts/make_voice_samples.py <outDir> <model-id>...
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request

BASE = os.environ.get("SPEACHES_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
TEXT = (
    "Hallo, ich bin One. Schön, dass du da bist. "
    "Ich habe mir gerade deinen Posteingang angesehen: drei Nachrichten sind wichtig, der Rest kann warten."
)
MAX_VOICES_PER_MODEL = 3


def voices() -> list[str]:
    with urllib.request.urlopen(f"{BASE}/v1/audio/voices", timeout=30) as r:
        return [v["id"] for v in json.load(r).get("voices", [])]


def main() -> int:
    out_dir, models = sys.argv[1], sys.argv[2:]
    os.makedirs(out_dir, exist_ok=True)
    made = []
    for model in models:
        before = set(voices())
        got = subprocess.run(["uvx", "speaches-cli", "model", "download", model], capture_output=True, text=True)
        if got.returncode != 0:
            print(f"skip {model}: {got.stderr.strip()[-200:]}")
            continue
        new = [v for v in voices() if v not in before] or [model.rsplit("-", 2)[-2]]
        print(model, "voices:", new[:12], f"({len(new)} total)")
        for voice in new[:MAX_VOICES_PER_MODEL]:
            body = json.dumps({"input": TEXT, "model": model, "voice": voice, "response_format": "mp3"}).encode()
            req = urllib.request.Request(f"{BASE}/v1/audio/speech", data=body, headers={"Content-Type": "application/json"})
            name = f"{model.split('/')[-1].replace('piper-de_DE-', '')}__{voice}.mp3".replace("/", "_")
            try:
                with urllib.request.urlopen(req, timeout=180) as r, open(os.path.join(out_dir, name), "wb") as f:
                    f.write(r.read())
                made.append(name)
            except Exception as exc:  # noqa: BLE001
                print(f"  {voice}: failed ({exc})")
    print("made", made)
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
