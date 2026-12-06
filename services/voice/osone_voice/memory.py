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
MAX_OLDER = 6  # older entries that fit what was just said; few, because the local model's prompt has little room
MAX_CHARS = 220
_SMALL_WORDS = frozenset(
    "aber alle auch auf aus bei bin bist bitte das dass dein deine dem den der des die dies doch du ein eine einen einer es für hat "
    "habe haben hast ich ihr ihre im in ist ja kann mal man mein meine mich mir mit nach nicht noch nur oder one sein seine sich sie "
    "sind so und uns von war was wann wer wie wir wird wo zu zum zur über heute morgen gestern immer gerne gern weißt kennst".split()
)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zäöüß0-9]+", text.casefold()) if len(w) >= 3 and w not in _SMALL_WORDS}


def older_that_fit(items: list[dict[str, Any]], said: str) -> list[dict[str, Any]]:
    """Entries beyond the newest MAX_ITEMS that share a word with what the person just said, best fit first."""
    wanted = _words(said)
    if not wanted:
        return []
    scored = []
    for pos, item in enumerate(items[MAX_ITEMS:]):
        have = _words(f"{item.get('summary') or ''} {item.get('detail') or ''}")
        hits = sum(1 for w in wanted if w in have or any(len(w) >= 5 and (h.startswith(w) or w.startswith(h)) for h in have if len(h) >= 5))
        if hits:
            scored.append((-hits, pos, item))
    return [item for _hits, _pos, item in sorted(scored, key=lambda s: s[:2])[:MAX_OLDER]]


def format_memories(items: list[dict[str, Any]], user_name: str = "", said: str = "") -> str:
    """The memory ledger as a block for the model. Empty string when nothing is stored.
    The newest MAX_ITEMS entries are always in it; older ones only when they fit what was just said (`said`)."""
    lines: list[str] = []
    for item in [*items[:MAX_ITEMS], *older_that_fit(items, said)]:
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


_HEY = r"^\s*(?:(?:hey|hallo)\s+one[,\s]+|one[,\s]+)?(?:(?:bitte|kannst du|könntest du|würdest du)\s+)*"
_THAT = r"\s*[,:]?\s*(?:bitte\s+)?(?:dass\s+|das\s+(?=\w+\s+\w)|that\s+)?"
_REMEMBER = re.compile(
    _HEY
    + r"(?:"
    r"merk(?:e|st)?\s+dir(?:\s+(?:bitte|mal|doch))*"
    r"|dir(?:\s+(?:bitte|mal))*\s+merken"
    r"|vergiss\s+(?:bitte\s+)?nicht"
    r"|notier(?:e|st)?\s+dir(?:\s+(?:bitte|mal))*"
    r"|(?:trag(?:e|st)?|schreib(?:e|st)?|speicher(?:e|st)?|nimm)\s+(?:dir\s+)?(?:bitte\s+)?(?:(?:das|folgendes)\s+)?"
    r"(?:in(?:s|\s+dein|\s+das)|im)\s+gedächtnis(?:\s+(?:ein|auf))?"
    r"|remember"
    r")" + _THAT + r"(.+?)\s*$",
    re.IGNORECASE | re.DOTALL,
)
_NO_FACT = frozenset("das es dies dir bitte mal gut genau einfach für später spaeter die zukunft immer jetzt dann schon so auch noch".split())
_TAIL = re.compile(r"\s*(?:\bmerken|\bein(?:tragen)?|\bauf(?:nehmen)?|\bspeichern|\bnotieren)\s*[.!?]*$", re.IGNORECASE)


def parse_remember(text: str) -> str | None:
    """'Merk dir, dass ich montags frei habe' -> 'ich montags frei habe'. None when it is no such request."""
    m = _REMEMBER.match(text or "")
    if not m:
        return None
    fact = _TAIL.sub("", m.group(1)).strip().rstrip(".!?").strip()
    if not [w for w in re.findall(r"[a-zäöüß0-9]+", fact.lower()) if w not in _NO_FACT]:
        return None  # "Merk dir das für später": nothing in it that could be kept
    return fact if len(fact) >= 3 else None


_CHANGE = re.compile(
    _HEY + r"(?:ändere|änder|korrigiere|korrigier|berichtige)\s+(?:bitte\s+)?(?:(?:im|in\s+deinem|in\s+dem)\s+gedächtnis\s+)?"
    r"(?:den\s+eintrag\s+)?(.+?)\s+(?:in|zu|auf|durch)\s+(.+?)\s*$",
    re.IGNORECASE | re.DOTALL,
)
_FORGET = re.compile(
    _HEY + r"(?:vergiss|lösch(?:e)?|streich(?:e)?|entfern(?:e)?)[,\s]+(?:bitte\s+)?"
    r"(?:(?:aus|in|im)\s+(?:dem|deinem)?\s*gedächtnis\s+)?(?:den\s+eintrag\s+(?:mit\s+|über\s+)?)?"
    r"(?:,?\s*dass\s+)?(.+?)(?:\s+(?:aus|in|im)\s+(?:dem|deinem)?\s*gedächtnis)?\s*$",
    re.IGNORECASE | re.DOTALL,
)


def parse_change(text: str) -> tuple[str, str] | None:
    """'Ändere im Gedächtnis Bello in Rex' -> ('Bello', 'Rex'). Only with the word Gedächtnis or Eintrag in it."""
    if not re.search(r"gedächtnis|eintrag", text or "", re.IGNORECASE):
        return None
    m = _CHANGE.match(text)
    if not m:
        return None
    old, new = m.group(1).strip().strip("„“\"'"), m.group(2).strip().rstrip(".!?").strip("„“\"'")
    return (old, new) if len(old) >= 2 and len(new) >= 2 else None


def parse_changes(text: str) -> list[tuple[str, str]]:
    """Every way to read 'Ändere im Gedächtnis A in B', longest A first. 'Urlaub in Spanien in Urlaub in Italien'
    can be cut at each " in "; the caller takes the first reading whose A really stands in the memory."""
    first = parse_change(text)
    if first is None:
        return []
    whole = f"{first[0]} in {first[1]}" if re.search(re.escape(first[0]) + r"\s+in\s+" + re.escape(first[1]), text, re.IGNORECASE) else ""
    out = [first]
    if whole:
        cuts = [m for m in re.finditer(r"\s+in\s+", whole)]
        for cut in cuts[1:]:
            old, new = whole[: cut.start()].strip(), whole[cut.end() :].strip()
            if len(old) >= 2 and len(new) >= 2:
                out.append((old, new))
    return sorted(out, key=lambda pair: -len(pair[0]))


def parse_forget(text: str) -> str | None:
    """'Vergiss, dass mein Hund Bello heißt' / 'Lösche den Eintrag Bello aus dem Gedächtnis' -> the words to look for."""
    said = text or ""
    if re.search(r"vergiss\s+(?:bitte\s+)?(?:nicht|es|das\b\s*[.!?]*$)", said, re.IGNORECASE):
        return None  # "vergiss nicht …" is a request to remember; "vergiss es" is just talk
    if not re.search(r"^\W*(?:(?:hey|hallo)\s+)?(?:one[,\s]+)?(?:bitte\s+)?vergiss\b|gedächtnis|eintrag", said, re.IGNORECASE):
        return None
    m = _FORGET.match(said)
    if not m:
        return None
    words = m.group(1).strip().rstrip(".!?").strip("„“\"'")
    return words if len(words) >= 3 else None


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
