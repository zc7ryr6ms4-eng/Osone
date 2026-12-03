"""Listening rules for spoken turns.

- One only reacts when her name is said: a spoken sentence without the name is not a command.
  (A plain yes or no is let through while she is waiting for an answer to her own question.)
- "Mute" makes her say "Mute" and then ignore everything she hears, until the word "Computer".
- Typed text is never held back: writing to her is deliberate.

Speech recognition often mishears a short name, so close-sounding words count as the name.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

# What the recogniser tends to write when someone says "One" in a German sentence.
# Ordinary German words that merely sound similar ("wann", "wen") are left out on purpose.
ONE_SOUNDALIKES = {"one", "wan", "won", "van", "uan", "oan", "wane", "juan", "rune", "wun", "uane"}
WAKE_WORDS = {"computer", "komputer", "kompjuter", "computa", "compute", "kompüter"}
# At the very start of a sentence the recogniser's other spellings of "One" count too. Question
# words ("wann", "wen") stay out even there: "Wann kommt der Bus?" must not wake her.
ONE_AT_START = {"ohne", "on", "1", "eins", "oh", "wahn", "wonne", "wanne", "ohn", "ohni", "wonn", "vorn", "wow"}
MUTE_WORDS = {"mute", "mjut", "mut", "stumm", "stummschalten", "muten", "gemutet", "miut", "mjute"}
MUTE_FILLERS = {"bitte", "mal", "jetzt", "dich", "schalte", "schalt", "auf", "mach", "geh", "mikrofon", "mikro", "das", "aus", "kurz"}
ANSWER = re.compile(
    r"^\W*(ja+|jo|jep|jawohl|klar|sicher|gern\w*|okay|ok|in ordnung|mach( das| ruhig| mal)?|tu das|einverstanden|"
    r"nein|nee+|nö+|lass( es| das)?|lieber nicht|doch nicht|abbrechen)\b[\s\w,]{0,24}[.!?]*$",
    re.IGNORECASE,
)
_WORD = re.compile(r"[\wäöüß]+", re.IGNORECASE)


@dataclass(frozen=True)
class Heard:
    kind: str  # "pass" | "ignore" | "mute" | "unmute"
    text: str = ""  # for "pass": what was said, without the name


def _is_name(word: str, name: str) -> bool:
    word, name = word.lower(), name.lower()
    if word == name:
        return True
    if name == "one":
        return word in ONE_SOUNDALIKES
    return len(name) >= 4 and SequenceMatcher(None, word, name).ratio() >= 0.75


def strip_name(text: str, name: str) -> tuple[bool, str]:
    """(was the name said, the sentence without it). Names of several words match word by word."""
    parts = [p.lower() for p in _WORD.findall(name) if p] or ["one"]
    found = False
    out = text
    for position, match in enumerate(_WORD.finditer(text)):
        word = match.group(0)
        at_start = position == 0 and parts == ["one"] and word.lower() in ONE_AT_START and len(_WORD.findall(text)) > 1
        if at_start or any(_is_name(word, p) for p in parts):
            found = True
            out = text[: match.start()] + text[match.end() :]
            break
    if not found:
        return False, text
    out = re.sub(r"\s+([,.!?])", r"\1", out)
    out = re.sub(r",+([.!?])", r"\1", out)
    out = re.sub(r"^[\s,.!?:;-]+", "", out)
    out = re.sub(r"\s{2,}", " ", out).strip()
    return True, out


class WakeGate:
    """Decides, for one conversation, what a spoken sentence is allowed to do."""

    def __init__(self) -> None:
        self.muted = False

    def hear(self, text: str, name: str, *, awaiting_answer: bool = False) -> Heard:
        words = [w.lower() for w in _WORD.findall(text)]
        if not words:
            return Heard("ignore")
        if self.muted:
            if any(w in WAKE_WORDS for w in words):
                self.muted = False
                return Heard("unmute")
            return Heard("ignore")
        named, rest = strip_name(text, name or "One")
        rest_words = [w.lower() for w in _WORD.findall(rest)]
        if any(w in MUTE_WORDS for w in rest_words) and all(w in MUTE_WORDS or w in MUTE_FILLERS for w in rest_words):
            self.muted = True
            return Heard("mute")
        if named:
            return Heard("pass", rest or text)
        if awaiting_answer and ANSWER.match(text.strip()):
            return Heard("pass", text.strip())
        return Heard("ignore")
