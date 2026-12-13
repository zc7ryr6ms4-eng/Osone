"""One's persona with the real local model: the answers of this version next to those of an earlier one.

    cd services/voice && OSONE_LOCAL_LLM_MODEL=qwen3.5:4b uv run python ../../scripts/probe_persona.py [old-commit]

Asks the model on this computer the same questions twice: once with the persona of an earlier commit
(read from git, default 6f43436 = 1.5.1) and once with today's. Prints every answer, the lookups the
model asked for, the time to the answer and the tokens Ollama counted, and how long the warm-up takes
and what it saves. Nothing is asserted about the wording: a person reads the answers.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.getcwd())  # run from services/voice: makes osone_voice importable

from osone_voice import brain as B  # noqa: E402

OLD = sys.argv[1] if len(sys.argv) > 1 else "6f43436"
QUESTIONS: list[tuple[str, str | None]] = [
    ("Hallo One, wie geht es dir heute?", None),
    ("Wie wird das Wetter morgen in Köln?", None),
    ("Wie hoch ist der Kölner Dom?", "Kölner Dom Höhe"),
    ("Was steht heute in meinem Kalender?", None),
    ("Starte bitte Firefox.", None),
    ("Ich bin heute ziemlich müde und ein bisschen traurig.", None),
    ("Erklär mir in zwei Sätzen, was ein Snap-Paket ist.", None),
    ("Vergiss bitte alles über meinen Hund.", None),
]
FOUND = {
    "weather": "Köln, morgen: 6 bis 11 Grad, vormittags Regen, nachmittags trocken, Wind aus West mit 20 km/h.",
    "web_search": "Results (via DuckDuckGo):\n1. Kölner Dom – Wikipedia\n   Der Kölner Dom ist 157,22 Meter hoch.\n   https://de.wikipedia.org/wiki/K%C3%B6lner_Dom",
    "read_page": "Kölner Dom (https://de.wikipedia.org/wiki/K%C3%B6lner_Dom)\nDer Kölner Dom ist mit 157,22 Metern die dritthöchste Kirche der Welt.",
    "read_tab": "Dein Tag, heute: 09:30 Zahnarzt in Bergheim. 18:00 Abendessen mit Anna.",
    "remember": "Saved to your memory.",
}
MEMORY = "# What you remember about them\n- Sie heißen Lux.\n- Ihr Hund heißt Bello.\n- Sie wohnen in Bergheim."


def old_persona() -> str:
    def show(path: str) -> str:
        return subprocess.run(["git", "show", f"{OLD}:{path}"], capture_output=True, text=True, check=True).stdout

    src = show("services/voice/osone_voice/brain.py")

    def grab(name: str) -> str:
        return re.search(name + r' = """(.*?)"""', src, re.S).group(1).strip()  # type: ignore[union-attr]

    cues = re.search(r'CUES_LOCAL = "(.*?)"', src).group(1)  # type: ignore[union-attr]
    soul = show("hermes/profile/SOUL.md").strip()
    return f"{soul}\n\n{grab('PROGRAM_GUIDE')}\n\n{grab('VOICE_RULES')}\n- {cues}"


class Counts(logging.Handler):
    """Reads Ollama's own token counts out of the brain's log lines."""

    def __init__(self) -> None:
        super().__init__()
        self.prompt: list[int] = []

    def emit(self, record: logging.LogRecord) -> None:
        text = record.getMessage()
        if m := re.search(r"prompt (\d+) tokens", text):
            self.prompt.append(int(m.group(1)))
        if "refused" in text or "takes no lookups" in text:
            print("      log:", text)


async def ask(brain: B.Brain, counts: Counts, question: str, check: str | None) -> None:
    asked: list[tuple[str, dict]] = []

    async def lookup(name: str, args: dict) -> str:
        asked.append((name, args))
        return FOUND.get(name, "Unknown lookup.")

    brain.lookup = lookup
    counts.prompt.clear()
    started = time.perf_counter()
    answer = "".join([t async for t in brain.stream([{"role": "user", "content": question}], B_NOTE, MEMORY, check=check)])
    answer = brain.finish(answer)
    took = time.perf_counter() - started
    print(f"  Q: {question}")
    print(f"     lookups: {[(n, a) for n, a in asked] or 'none'}")
    print(f"     {took:5.1f}s, prompt tokens per round {counts.prompt}, cut off: {brain.cut_off}")
    print(f"     A: {answer!r}")


B_NOTE = "Answer from what you know and what you remember about them."


async def main() -> int:
    counts = Counts()
    logging.getLogger("osone.brain").addHandler(counts)
    logging.getLogger("osone.brain").setLevel(logging.INFO)
    new = B.persona()
    old = old_persona()
    print(f"model {B.BrainSettings.from_env().local_model}; persona: {len(old)} characters in {OLD}, {len(new)} now")

    # Warm-up: how long it takes on a model that is not loaded yet, and the first answer after it.
    brain = B.Brain()
    brain.lookup = None
    t = time.perf_counter()
    ok = await brain.warm_up()
    print(f"\nWARM-UP (model not loaded before): ok={ok}, {time.perf_counter() - t:.1f}s")
    print("\n=== TODAY'S PERSONA ===")
    for question, check in QUESTIONS:
        await ask(brain, counts, question, check)

    print(f"\n=== PERSONA OF {OLD} ===")
    brain_old = B.Brain()
    brain_old._persona = old
    for question, check in QUESTIONS:
        await ask(brain_old, counts, question, check)

    # What the warm-up saves once the model is in memory: the first answer with a persona Ollama has never
    # read (a changed first line, so nothing of it is kept) against the first answer after a warm-up.
    cold = B.Brain()
    cold._persona = "(probe: read anew)\n" + new
    cold.lookup = None
    t = time.perf_counter()
    "".join([x async for x in cold.stream([{"role": "user", "content": "Hallo One."}], B_NOTE, MEMORY)])
    without = time.perf_counter() - t
    warm = B.Brain()
    warm._persona = "(probe: warmed)\n" + new
    warm.lookup = None
    t = time.perf_counter()
    await warm.warm_up()
    warming = time.perf_counter() - t
    t = time.perf_counter()
    "".join([x async for x in warm.stream([{"role": "user", "content": "Hallo One."}], B_NOTE, MEMORY)])
    with_ = time.perf_counter() - t
    print(f"\nFIRST ANSWER without warm-up: {without:.1f}s; with warm-up: {with_:.1f}s (the warm-up itself took {warming:.1f}s, in the background)")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
