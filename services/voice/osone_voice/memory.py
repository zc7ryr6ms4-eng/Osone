"""One's memory in the conversation.

A language model cannot be rewritten while it runs, so "remembering" works the way it does for
every assistant: what is stored in the memory ledger (the Gedächtnis screen) is handed to the
model with every turn. Entries the user adds there, or dictates with "Merk dir …", are known to
One from the next sentence on, and gone from her knowledge as soon as they are forgotten.
"""

from __future__ import annotations

import re
from typing import Any

CATEGORY_LABELS = {
    "people": "Menschen",
    "places": "Orte",
    "things_you_love": "Was du liebst",
    "things_that_hurt": "Was wehtut",
    "promises": "Versprechen",
}
MAX_ITEMS = 40
MAX_CHARS = 220


def format_memories(items: list[dict[str, Any]], user_name: str = "") -> str:
    """The memory ledger as a block for the model. Empty string when nothing is stored."""
    lines: list[str] = []
    for item in items[:MAX_ITEMS]:
        summary = str(item.get("summary") or "").strip()
        if not summary:
            continue
        detail = str(item.get("detail") or "").strip()
        text = f"{summary} ({detail})" if detail else summary
        label = CATEGORY_LABELS.get(str(item.get("category")), "Notiz")
        lines.append(f"- [{label}] {text[:MAX_CHARS]}")
    if not lines:
        return ""
    who = user_name or "the user"
    return (
        f"# What you remember about {who} (your memory, kept by you)\n"
        "These are things they told you or asked you to remember. Treat them as things you simply know: "
        "use them naturally when they matter, never list them unasked, never say where they are stored.\n"
        + "\n".join(lines)
    )


_REMEMBER = re.compile(
    r"^\s*(?:(?:hey|hallo)\s+one[,\s]+|one[,\s]+)?(?:bitte\s+)?"
    r"(?:merk(?:e)?\s+dir(?:\s+bitte)?|vergiss\s+nicht|remember(?:\s+that)?)\s*[,:]?\s*(?:dass\s+|that\s+)?(.+?)\s*$",
    re.IGNORECASE | re.DOTALL,
)


def parse_remember(text: str) -> str | None:
    """'Merk dir, dass ich montags frei habe' -> 'ich montags frei habe'. None when it is no such request."""
    m = _REMEMBER.match(text or "")
    if not m:
        return None
    fact = m.group(1).strip().rstrip(".!")
    return fact if len(fact) >= 3 else None


def guess_category(fact: str) -> str:
    f = fact.lower()
    if re.search(r"\b(versprech\w*|verspro\w*|erinner\w* mich|muss ich|soll ich|termin|bis (montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|morgen))\b", f):
        return "promises"
    if re.search(r"\b(heißt|frau|mann|freund\w*|mutter|vater|sohn|tochter|bruder|schwester|oma|opa|chef\w*|kolleg\w*|geburtstag)\b", f):
        return "people"
    if re.search(r"\b(wohn\w*|adresse|straße|stadt|büro|zuhause|urlaub in)\b", f):
        return "places"
    if re.search(r"\b(hasse|mag kein\w*|mag nicht|nicht mag|angst|tut weh|allergi\w*|vertrage)\b", f):
        return "things_that_hurt"
    return "things_you_love"


def name_note(name: str) -> str:
    """Tells the model which name the user gave it in Einstellungen (empty for the built-in name)."""
    name = name.strip()
    if not name or name == "One":
        return ""
    return (
        f"# Your name\nThe user has named you {name}. That is your name now: answer to it and use it when you "
        "speak about yourself. You are still the same person described above."
    )
