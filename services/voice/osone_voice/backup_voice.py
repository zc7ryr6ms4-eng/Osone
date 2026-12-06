"""Backing up One's memory by voice.

"Sichere dein Gedächtnis" makes a backup at once. "Wann wurde zuletzt gesichert?" tells when.
"Stell die letzte Sicherung wieder her" changes nothing by itself: One asks first, and only the
person's spoken "Ja" in their next sentence brings the old state back. These are fixed commands
of the person; the language model has no tool for any of it, so no text it reads can trigger them.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta
from typing import Any

CONFIRM_SECONDS = 180.0  # One speaks the question slowly; the yes has to be the very next sentence anyway
MONTHS = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")

_WORD = r"(?:sicherung|sicherungskopie|backup)"
_MAKE = re.compile(
    r"\bsicher(?:e|st|n)?\s+(?:(?:bitte|mal|jetzt)\s+)*(?:dein|das|mein)\s+gedächtnis\b"
    r"|\b(?:mach|mache|machst|erstell|erstelle|erstellst|leg|lege|legst)\b[^.?!]{0,30}\b" + _WORD + r"\b"
    r"|\bgedächtnis\b[^.?!]{0,20}\bsichern\b",
    re.IGNORECASE,
)
_WHEN = re.compile(
    r"\bwann\b[^.?!]{0,60}\b(?:gesichert|" + _WORD + r")\b|\b(?:gibt\s+es|hast\s+du)\b[^.?!]{0,30}\b" + _WORD + r"\b"
    r"|\bletzte[nr]?\s+" + _WORD + r"\b[^.?!]{0,20}\bwann\b",
    re.IGNORECASE,
)
_RESTORE = re.compile(
    r"\b(?:" + _WORD + r"|gedächtnis)\b[^.?!]{0,60}\b(?:wieder\s*her(?:stellen|gestellt)?|zurück(?:holen|spielen|setzen)?|wiederherstellen)\b"
    r"|\b(?:wiederherstellen|stell\w*|hol\w*|spiel\w*)\b[^.?!]{0,60}\b(?:" + _WORD + r"|gedächtnis)\b[^.?!]{0,40}\b(?:wieder\s*her|zurück|ein)\b",
    re.IGNORECASE,
)
# A yes is a short sentence that is a yes and nothing else. "Bitte warte kurz", "Mach Musik an" or "Okay, wie
# spät ist es?" begin like one and mean something else, so every word of the sentence has to belong to a yes.
_YES_PHRASE = re.compile(r"\b(?:mach|tu)\s+(?:das|es)\b|\bmach(?:'s|s)\b")
_YES_WORDS = frozenset({"jawohl", "jep", "jo", "genau", "ok", "okay", "einverstanden", "klar", "unbedingt"})
_YES_FILLERS = frozenset({"bitte", "gerne", "gern", "doch", "dann", "one", "so", "natürlich", "sicher"})
_NO = re.compile(r"\b(?:nein|nee|nicht|stopp?|abbrechen|lass)\b", re.IGNORECASE)


def parse_backup(text: str) -> tuple[str, str] | None:
    """('make', '') | ('when', '') | ('restore', 'latest'|'yesterday') | None. A question about when wins over the rest."""
    said = text or ""
    if not re.search(r"sicher|backup|gedächtnis", said, re.IGNORECASE):
        return None
    if _RESTORE.search(said):
        return ("restore", "yesterday" if re.search(r"\bgestern|gestrig", said, re.IGNORECASE) else "latest")
    if _WHEN.search(said):
        return ("when", "")
    if _MAKE.search(said):
        return ("make", "")
    return None


def is_yes(text: str) -> bool:
    """A clear yes in a short sentence; anything with a no in it is not a yes."""
    said = (text or "").strip().lower()
    if not said or _NO.search(said) or len(said.split()) > 6:
        return False
    rest, phrases = _YES_PHRASE.subn(" ", said)
    words = re.findall(r"[a-zäöüß]+", rest)
    clear = phrases + sum(1 for w in words if w in _YES_WORDS or re.fullmatch(r"ja+", w))
    return clear > 0 and all(w in _YES_WORDS or w in _YES_FILLERS or re.fullmatch(r"ja+", w) for w in words)


def is_no(text: str) -> bool:
    return bool(_NO.search(text or "")) and len((text or "").split()) <= 8


def spoken_when(stamp: float, now: float | None = None) -> str:
    """'heute um 03:00 Uhr', 'gestern um 18:42 Uhr', 'am 3. Dezember um 03:00 Uhr'."""
    then, today = datetime.fromtimestamp(stamp), datetime.fromtimestamp(time.time() if now is None else now)
    clock = f"um {then:%H:%M} Uhr"
    if then.date() == today.date():
        return f"heute {clock}"
    if then.date() == (today - timedelta(days=1)).date():
        return f"gestern {clock}"
    return f"am {then.day}. {MONTHS[then.month - 1]} {clock}"


def pick(backups: list[dict[str, Any]], which: str, now: float | None = None) -> dict[str, Any] | None:
    """The backup the person means: the newest one, or the newest one of yesterday."""
    if which != "yesterday":
        return backups[0] if backups else None
    yesterday = (datetime.fromtimestamp(time.time() if now is None else now) - timedelta(days=1)).date()
    return next((b for b in backups if datetime.fromtimestamp(float(b.get("created_at") or 0)).date() == yesterday), None)


def entries(n: Any) -> str:
    return "1 Eintrag" if n == 1 else f"{int(n or 0)} Einträge"


def with_entries(n: Any) -> str:
    """After "mit": 'einem Eintrag', '3 Einträgen'."""
    return "einem Eintrag" if n == 1 else f"{int(n or 0)} Einträgen"


def through_entries(n: Any) -> str:
    """After "durch": 'einen Eintrag', '3 Einträge'."""
    return "einen Eintrag" if n == 1 else f"{int(n or 0)} Einträge"


_UNITS = ("", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun")
_FIRST = ("", "ersten", "zweiten", "dritten", "vierten", "fünften", "sechsten", "siebten", "achten", "neunten", "zehnten", "elften", "zwölften",
          "dreizehnten", "vierzehnten", "fünfzehnten", "sechzehnten", "siebzehnten", "achtzehnten", "neunzehnten")  # fmt: skip


def day_word(day: int) -> str:
    """The day of the month as it is said after "vom": 'dritten', 'einundzwanzigsten'."""
    if day < 20:
        return _FIRST[day]
    tens = "zwanzigsten" if day < 30 else "dreißigsten"
    return tens if day % 10 == 0 else f"{_UNITS[day % 10]}und{tens}"


def stand(stamp: float, now: float | None = None) -> str:
    """For "der Stand …": 'von heute um 03:00 Uhr', 'von gestern um 18:42 Uhr', 'vom dritten Dezember um 03:00 Uhr'."""
    said = spoken_when(stamp, now)
    if said.startswith("am "):
        then = datetime.fromtimestamp(stamp)
        return f"vom {day_word(then.day)} {MONTHS[then.month - 1]} um {then:%H:%M} Uhr"
    return f"von {said}"
