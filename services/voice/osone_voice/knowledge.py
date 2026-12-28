"""Questions of knowledge are checked on the web before One answers, and the answer names where she looked.

Asked for by the user (1.3.0): "Die KI soll im Internet ihre Antwort überprüfen mit Quellenangabe", for
questions of knowledge only. So the program decides, not the model: it recognises such a question, searches
the web itself before the model writes a word, hands the results over as outside text, and afterwards makes
sure a source is named. Small talk, commands and everything about the person or their own data are left
alone and never sent to a search engine.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

# Said before the real question; taken off before looking at it ("Sag mir bitte, wie hoch …").
_LEAD = re.compile(
    r"^\s*(?:"
    r"(?:hey|hallo|hi|ok|okay|also|und|aber|sag mal|bitte|one)\b[,!.\s]*"
    r"|(?:kannst|könntest|magst|würdest)\s+du\s+(?:mir|uns)\s+(?:bitte\s+)?(?:mal\s+)?(?:sagen|erklären|verraten|erzählen)\b[,:\s]*"
    r"|wei(?:ß|ss)t\s+du\b[,:\s]*(?:eigentlich\b\s*)?"
    r"|(?:sag|sage|erklär|erkläre|erzähl|erzähle|verrat|verrate)\s+(?:mir|uns)\s+(?:bitte\s+)?(?:mal\s+)?[,:\s]*"
    r")",
    re.I,
)
_ASKED_TO_EXPLAIN = re.compile(r"(?:erklär|erkläre|erklären)\b", re.I)
# About the two of them, the person's own things, or One herself: never a matter for a search engine.
_PERSONAL = re.compile(
    r"\b(?:du|dir|dich|dein\w*|ich|mir|mich|mein\w*|wir|uns|unser\w*|ihr|euch|euer\w*|eure\w*|one|osone)\b", re.I
)
# What the program itself answers or does (clock, weather, calendar, mail, music, tabs, memory).
_OWN = re.compile(
    r"\b(?:wie\s+spät|wie\s?viel\s+uhr|uhrzeit|welcher\s+(?:wochen)?tag|welches\s+datum|der\s+wievielte|wetter\w*"
    r"|termin\w*|kalender\w*|e-?mails?|postfach|musik|spotify|reiter|gedächtnis\w*|einstellung\w*|sicherung\w*)\b",
    re.I,
)
_EMPTY = re.compile(
    r"^(?:was|wer|wie|wo|warum|wieso|wann)\s+(?:ist|war|geht|soll|heißt|bedeutet|meint|gibt|läuft|nun|jetzt|denn|bitte)"
    r"(?:\s+(?:das|dies|dieses|es|hier|los|denn|so|jetzt|nun|neues|da))*\W*$",
    re.I,
)
_QUESTION = re.compile(
    r"^(?:wer|was|wann|wo|woher|wohin|warum|wieso|weshalb|wozu|wie|wie\s?viele?|welche[rsnm]?|wem|wen|wessen"
    r"|seit\s+wann|bis\s+wann|(?:in|aus|bei|mit|von|für|an|auf|nach)\s+(?:welche[rsnm]?|wem|was)"
    r"|stimmt\s+es|ist\s+es\s+wahr|gibt\s+es)\b",
    re.I,
)
# "Ist Berlin größer als Hamburg?": a verb first, and then a real subject, not "das" or "es".
_VERB_FIRST = re.compile(
    r"^(?:ist|sind|war|waren|hat|haben|hatte|hatten|liegt|liegen|gehört|gehören|lebt|leben|lebte|gilt|heißt|kostet|kosten)"
    r"\s+(?!(?:das|dies\w*|es|hier|da|dort|jemand|alles|noch|schon|denn|jetzt)\b)\w",
    re.I,
)

CHECK_RULE = (
    "This is a question of knowledge. The program has just searched the web for it (results above). Answer only "
    "what the results support; where they differ from what you believed, the results count. If they do not "
    'answer the question, say so. End with one short sentence that names the site you took it from: "Quelle: …".'
)
NOTHING_FOUND = "The search for "  # how the text of a search without results begins (one.py)
NOT_CHECKED = "Im Internet konnte ich das gerade nicht prüfen."


def knowledge_question(said: str) -> str | None:
    """The words to search the web for when `said` is a question of knowledge; None for everything else."""
    text = " ".join(said.split())
    explain = False
    for _ in range(4):
        lead = _LEAD.match(text)
        if not lead or not lead.end():
            break
        explain = explain or bool(_ASKED_TO_EXPLAIN.search(lead.group(0)))
        text = text[lead.end():]
    text = text.strip(" ,.;:!?")
    if len(text.split()) < (2 if explain else 3) or len(text) > 240:
        return None
    if _PERSONAL.search(text) or _OWN.search(text) or _EMPTY.match(text):
        return None
    if _QUESTION.match(text) or (_VERB_FIRST.match(text) and said.rstrip().endswith("?")) or explain:
        return text
    return None


def source_name(url: str) -> str:
    """How a site is named aloud: "https://de.wikipedia.org/wiki/…" is "Wikipedia"."""
    labels = [part for part in (urlsplit(url.strip()).hostname or "").lower().split(".") if part]
    if len(labels) >= 3 and labels[-2] in ("co", "com", "org", "gv", "ac", "or"):
        labels = labels[:-1]
    if len(labels) < 2:
        return ""
    name = labels[-2]
    return name[:1].upper() + name[1:]


def short_results(found: str, limit: int = 3, width: int = 170) -> str:
    """The first results of a web search with short excerpts: the local model's prompt has little room."""
    kept: list[str] = []
    count = 0
    for line in found.splitlines():
        if re.match(r"^\d+\. ", line):
            count += 1
        if count > limit:
            break
        kept.append(line if len(line) <= width else line[: width - 1].rstrip() + "…")
    return "\n".join(kept)


def sources(found: str, limit: int = 2) -> list[str]:
    """The sites a web search led to, as names to say, in the order of the results."""
    if found.startswith(NOTHING_FOUND):
        return []  # an address in the reason why a search failed is no source (7.0.0)
    names: list[str] = []
    for url in re.findall(r"https?://[^\s<>\"')\]]+", found):
        name = source_name(url)
        if name and name not in names:
            names.append(name)
    return names[:limit]


_OWN_SENTENCES = re.compile(r"\s*(?:Nachgeschlagen bei\b[^.!?\n]*[.!?]?|" + re.escape(NOT_CHECKED) + r")")


def without_program_sentences(answer: str) -> str:
    """The answer without "Nachgeschlagen bei …" and "Im Internet konnte ich das gerade nicht prüfen.":
    only the program says these, after it has really searched (see `source_sentence`)."""
    return _OWN_SENTENCES.sub("", answer)


def source_sentence(answer: str, found: str) -> str:
    """The sentence to add to a checked answer: where it was looked up, unless the answer says so already;
    and, when the search brought nothing, that it could not be checked."""
    names = sources(found)
    if not names:
        return "" if NOT_CHECKED in answer else NOT_CHECKED
    if re.search(r"\bQuellen?\b\s*:?", answer):
        return ""
    return "Nachgeschlagen bei " + " und ".join(names) + "."
