"""Die Suche über alles by voice (4.1.0): "Was habe ich über Anna geschrieben?", "Durchsuche alles nach Anna".

Recognised without the language model. The sentence One says comes finished from the orchestrator.
"""

from __future__ import annotations

import re

_ONE = r"(?:one[,!]? +)?(?:bitte +)?"
_MINE = r"(?:all(?:es|em|en)?(?: +meine[nr]?)?|meine[nr]?|überall|dem ganzen rechner)(?: +(?:sachen|daten|unterlagen|dingen|einträgen|eintragungen))?"
_ASK = [
    re.compile(_ONE + r"(?:was|wo|wann) (?:hab\w*|hatte) ich (?:(?:etwas|was|alles|schon|schon mal|zuletzt|mal|denn) +)*(?:über|zu|zum|zur|von) +(?P<q>.+?)"
               r"(?: +(?:geschrieben|notiert|aufgeschrieben|festgehalten|erzählt|gespeichert|stehen))?", re.IGNORECASE),
    re.compile(_ONE + rf"durchsuch\w* +(?:(?:bitte|mal) +)*{_MINE} +nach +(?P<q>.+?)", re.IGNORECASE),
    re.compile(_ONE + rf"(?:such\w*|schau\w*) +(?:(?:bitte|mal|mir) +)*(?:(?:in|bei) +)?{_MINE} +nach +(?P<q>.+?)", re.IGNORECASE),
    re.compile(_ONE + r"(?:wo|in welche\w+) steht (?:(?:etwas|was|bei mir) +)+(?:über|zu|von) +(?P<q>.+?)", re.IGNORECASE),
]  # fmt: skip
# "Was habe ich zu tun?", "Was habe ich zum Frühstück gegessen?" ask for something else.
_NOT = re.compile(r"^(?:tun|erledigen|machen|essen|trinken|hause|heute|morgen|dir|mir|ihr|dem|das|was|allem)\b|\b(?:gegessen|getrunken|gekauft|gesagt|gemacht|bezahlt|bekommen|gehört|geträumt|gegoogelt)$", re.IGNORECASE)

UNREACHABLE_SAY = "Deine Sachen kann ich gerade nicht durchsuchen. Der Teil von mir, der das am Rechner macht, antwortet nicht."


def asked(text: str) -> str | None:
    """What to look for, or None when the sentence asks for something else."""
    said = " ".join(text.split()).strip(" .!?")
    for pattern in _ASK:
        m = pattern.fullmatch(said)
        if m:
            q = m.group("q").strip(" .!?,\"'„“")
            if _NOT.search(q):
                return None
            q = re.sub(r"^(?:der|die|das|den|dem|des|einen?|einem|einer|meine[nmr]?|mein|unsere[nmr]?) +", "", q, flags=re.IGNORECASE)
            return q if 2 <= len(q) <= 60 and len(q.split()) <= 6 else None
    return None
