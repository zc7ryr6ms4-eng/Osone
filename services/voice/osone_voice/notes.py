"""Deine Notizen by voice (2.8.0): "One, notiere: Milch kaufen", "Nimm den Zettel Milch ab", "Lies meine Notizen vor".

Recognised and answered without the language model: the note is what was said, word for word, and what One
says about it is put together by the program.
"""

from __future__ import annotations

import re

_ONE = r"(?:one[,!]? +)?(?:bitte +)?"
_ADD = re.compile(
    _ONE
    + r"(?:"
    r"notier\w*(?! +dir\b)(?: +(?:bitte|mal|mir))*"  # "Notier dir, dass …" is One's memory, not a note
    r"|schreib\w*(?: +(?:bitte|mal|mir))* +auf"
    r"|(?:mach\w*|erstell\w*|schreib\w*)(?: +(?:bitte|mal|mir))* +(?:eine +|ne +)?(?:neue +)?notiz"
    r"|häng\w*(?: +(?:bitte|mal|mir))* +(?:einen +|nen +)?(?:neuen +)?zettel(?: +(?:an die tafel|auf|hin))?"
    r"|(?:neue +)?notiz|(?:neuer +)?zettel"
    r")\s*[:,]?\s+(?P<text>\S.*)$",
    re.IGNORECASE,
)
_TAKE = re.compile(
    _ONE
    + r"(?:nimm|nehm\w*|streich\w*|lösch\w*|entfern\w*|häng\w*)(?: +(?:bitte|mal))* +(?:den +|die +|das +)?(?:zettel|notiz)"
    r"(?: +(?:mit|zu|zum|zur|über|für|von))?(?: +(?:dem|der|den))? +(?P<words>.+?)(?: +(?:wieder +)?(?:ab|weg|runter))?[.!?]*$",
    re.IGNORECASE,
)
_READ = re.compile(
    r"\b(?:lies|lese|les|sag)\w*\b.{0,30}\b(?:notizen|zettel)\b|\bwas steht (?:auf|in) (?:meinen|den|deinen) (?:notizen|zetteln)\b|\bwelche (?:notizen|zettel)\b",
    re.IGNORECASE,
)
MAX_READ = 8

EMPTY_SAY = "Es hängt keine Notiz da."
UNREACHABLE_SAY = "Die Notizen erreiche ich gerade nicht. Der Teil von mir, der das am Rechner macht, antwortet nicht."


def to_add(text: str) -> str | None:
    """The words of a note to pin, or None. "Notiere: Milch kaufen" gives "Milch kaufen"."""
    m = _ADD.fullmatch(text.strip())
    if not m:
        return None
    words = m.group("text").strip(" .!?\"'„“")
    # "Notiz ins Tagebuch …" and the like are no note; a single letter is a mishearing.
    return words if len(words) >= 2 and not re.match(r"(?:ins|in mein|im) tagebuch\b", words, re.IGNORECASE) else None


def to_take(text: str) -> str | None:
    """The words that name the note to take off ("Nimm den Zettel Milch ab" gives "Milch"), or None."""
    m = _TAKE.fullmatch(text.strip())
    if not m:
        return None
    words = m.group("words").strip(" .!?\"'„“")
    return words if len(words) >= 2 else None


def to_read(text: str) -> bool:
    return len(text) <= 100 and bool(_READ.search(text))


def added_say(note: str) -> str:
    return f"Notiert: {note}."


def taken_say(note: str) -> str:
    return f"Der Zettel „{note}“ ist abgenommen."


def choose_say(found: list[dict]) -> str:
    if not found:
        return "Dazu finde ich keinen Zettel."
    names = " oder ".join(f"„{n['text']}“" for n in found[:3])
    return f"Dazu passen mehrere Zettel: {names}. Sag mir genauer, welchen ich abnehmen soll."


def read_say(notes: list[dict]) -> str:
    if not notes:
        return EMPTY_SAY
    head = "Du hast eine Notiz: " if len(notes) == 1 else f"Du hast {len(notes)} Notizen: "
    said = ". ".join(str(n["text"]).rstrip(".") for n in notes[:MAX_READ]) + "."
    more = len(notes) - MAX_READ
    return head + said + (f" Und {more} weitere stehen im Reiter Deine Notizen." if more > 0 else "")
