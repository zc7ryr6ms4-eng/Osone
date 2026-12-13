"""Deterministic zero-LLM speakable-pill matcher (docs/architecture.md §5).

Every interactive control on screen carries a speakable phrase. Before any language model
call is spent, the orchestrator matches the utterance against visible phrases, active
modal options, the 60 s undo toast, and built-in OSone surface/safety phrases.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

FILLER_PREFIX = re.compile(
    r"^(?:hey\s+one|hallo\s+one|one|okay|ok|yeah|yes|sure|please|can\s+you|could\s+you|go\s+ahead\s+and|just"
    r"|ja|gut|bitte|kannst\s+du|könntest\s+du|mach\s+mal|einfach)\s+",
    re.IGNORECASE,
)

# Always-available OSone safety & navigation phrases (spoken voice-native navigation).
GLOBAL_PHRASES: list[dict[str, Any]] = [
    {"phrase": "let me drive", "aliases": ["take over", "stop computer use", "give me back my mouse", "hands off", "ich übernehme", "ich übernehme wieder", "finger weg", "stopp computer", "gib mir die maus zurück"], "target": "cua", "action": "revoke"},
    {"phrase": "undo that", "aliases": ["undo", "take that back", "reverse that", "mach das rückgängig", "rückgängig", "nimm das zurück"], "target": "undo", "action": "latest"},
    {"phrase": "show me your computer", "aliases": ["show me her computer", "open your computer", "let me watch your screen", "zeig mir deinen bildschirm", "öffne deinen computer", "zeig mir meine bilder", "zeig mir meine fotos", "zeig die bilder", "zeig die fotos", "öffne die bilder", "öffne die fotos", "zeig mir die bilder"], "target": "surface", "action": "her_computer"},
    # On this computer, "your computer" is this Ubuntu machine: open its file manager.
    {"phrase": "open the file manager", "aliases": ["zeig mir deinen computer", "zeige mir deinen computer", "öffne den dateimanager", "öffne die dateien", "zeig mir meine dateien", "open files"], "target": "local", "action": "files"},
    {"phrase": "show me my computer", "aliases": ["what are you doing on my computer", "what are you doing on my ubuntu", "show my screen activity", "zeig mir meinen computer", "was machst du auf meinem computer", "was machst du auf meinem ubuntu", "zeig mir mein ubuntu"], "target": "surface", "action": "your_computer"},
    {"phrase": "connect to gmail", "aliases": ["connect my email", "connect gmail", "link my gmail", "connect my gmail", "connect it to gmail", "connect mail", "verbinde gmail", "verbinde meine mails", "verbinde mein gmail", "verbinde mail"], "target": "connect", "action": "gmail"},
    {"phrase": "connect my calendar", "aliases": ["connect google calendar", "link my calendar", "connect calendar", "verbinde meinen kalender", "verbinde kalender"], "target": "connect", "action": "googlecalendar"},
    {"phrase": "connect my drive", "aliases": ["connect google drive", "link my files", "connect files", "verbinde mein drive", "verbinde meine dateien"], "target": "connect", "action": "googledrive"},
    {"phrase": "connect slack", "aliases": ["link slack", "connect my slack", "verbinde slack"], "target": "connect", "action": "slack"},
    {"phrase": "show me my inbox", "aliases": ["open my inbox", "show my email", "show me my mail", "look through my email", "check my email", "check my inbox", "zeig mir meinen posteingang", "öffne meinen posteingang", "zeig mir meine mails", "schau meine mails durch", "prüf meine mails"], "target": "inbox", "action": "open_inbox"},
    {"phrase": "show me what you remember", "aliases": ["open my memories", "show my memories", "show memory", "zeig mir, was du dir merkst", "zeig mir was du dir merkst", "zeig meine erinnerungen", "öffne das gedächtnis"], "target": "surface", "action": "memory"},
    {"phrase": "show connectors", "aliases": ["show my apps", "open connectors", "what are you connected to", "zeig die verbindungen", "zeig meine apps", "zeig die apps", "öffne die apps", "womit bist du verbunden"], "target": "surface", "action": "connectors"},
    {"phrase": "change your voice", "aliases": ["open voice settings", "show voices", "voice settings", "ändere deine stimme", "zeig die stimmen", "stimme einstellen"], "target": "surface", "action": "voice_picker"},
    {"phrase": "show everything running", "aliases": ["show swarm", "what are you working on", "show background tasks", "zeig alles, was läuft", "zeig alles was läuft", "woran arbeitest du", "zeig den schwarm"], "target": "surface", "action": "swarm"},
    {"phrase": "go home", "aliases": ["back to home", "clear the screen", "just talk", "zurück zum gespräch", "einfach reden", "bildschirm leeren"], "target": "surface", "action": "conversation"},
    {"phrase": "show desktop", "aliases": ["open home", "show home", "zeig den start", "zeig die startseite"], "target": "surface", "action": "home"},
    {"phrase": "a little warmer", "aliases": ["sound warmer", "warmer voice", "etwas wärmer", "ein bisschen wärmer", "wärmere stimme"], "target": "voice_tweak", "action": "warmer"},
    {"phrase": "slow down", "aliases": ["speak slower", "a little slower", "langsamer", "sprich langsamer", "etwas langsamer"], "target": "voice_tweak", "action": "slower"},
    {"phrase": "a little faster", "aliases": ["speed up", "speak faster", "etwas schneller", "schneller", "sprich schneller"], "target": "voice_tweak", "action": "faster"},
    {"phrase": "switch to voice two", "aliases": ["use bright voice", "try the brighter voice", "nimm stimme zwei", "wechsle zu stimme zwei", "die hellere stimme"], "target": "voice_tweak", "action": "voice_2_bright"},
    {"phrase": "switch to voice one", "aliases": ["use warm voice", "back to the warm voice", "nimm stimme eins", "wechsle zu stimme eins", "die warme stimme"], "target": "voice_tweak", "action": "voice_1_warm"},
]

# What the user sees and says in German -> other ways to say the same thing (English originals included).
PHRASE_ALIASES: dict[str, list[str]] = {
    "Mach das": ["go ahead", "ja", "ja mach das", "ja bitte", "okay", "ok", "in ordnung", "einverstanden", "mach"],
    "Lass es": ["don't do it", "nein", "nein lass es", "nicht machen", "lass das", "stopp"],
    "Ja, bestätigen": ["confirm it", "bestätigen", "ja bestätige das"],
    "Ja, in den Papierkorb": ["yes, trash them", "ja lösch sie", "ja in den papierkorb damit"],
    "Behalten": ["keep them", "behalt sie", "nein behalten"],
    "Ja, vergiss es": ["yes, forget it", "ja vergiss das", "ja vergessen"],
    "Behalt es": ["keep it", "nein behalt es", "behalten"],
    "In zehn Minuten": ["in ten", "später", "in zehn"],
    "Ich übernehme": ["let me drive", "ich übernehme wieder", "finger weg"],
    "Mach das rückgängig": ["undo that", "undo", "rückgängig"],
    "Übernehmen": ["take control", "ich will steuern"],
    "Nur zusehen": ["watch only", "nur zuschauen"],
    "Zurück zum Gespräch": ["back to talking", "zurück", "einfach reden"],
    "Lösch die Newsletter": ["trash the newsletters", "newsletter löschen", "lösch die werbung"],
    "Behalt die VIPs": ["keep the vips", "vips behalten"],
}

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "eins": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6,
    "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12,
    "dreizehn": 13, "vierzehn": 14, "fünfzehn": 15, "sechzehn": 16,
}

# German inbox verbs -> the action names the orchestrator understands.
INBOX_VERBS = {
    "open": "open", "read": "read", "archive": "archive", "trash": "trash", "delete": "delete", "keep": "keep",
    "öffne": "open", "lies": "read", "archiviere": "archive", "lösche": "trash", "lösch": "trash", "behalte": "keep", "behalt": "keep",
}


def norm(text: str) -> str:
    s = re.sub(r"[^a-z0-9äöüß'\s]+", " ", text.lower()).strip()
    s = re.sub(r"\s+", " ", s)
    return s


def strip_filler(text: str) -> str:
    s = norm(text)
    for _ in range(3):
        nxt = FILLER_PREFIX.sub("", s).strip()
        if nxt == s:
            break
        s = nxt
    return s


def _token_score(a: str, b: str) -> float:
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    if inter == 0:
        return 0.0
    return (2.0 * inter) / (len(ta) + len(tb))


@dataclass(frozen=True)
class PillMatch:
    phrase: str
    target: str
    action: str
    confidence: float
    payload: dict[str, Any]


def match_pill(
    utterance: str,
    visible_pills: list[dict[str, Any]],
    *,
    active_surface: str = "conversation",
    has_undo: bool = False,
) -> PillMatch | None:
    """Resolve an utterance against visible pills + global phrases without an LLM call."""
    raw = norm(utterance)
    stripped = strip_filler(utterance)
    if not raw:
        return None

    # 1. Exact & stripped-filler match against currently visible screen/modal pills first (highest priority).
    for pill in visible_pills:
        candidates = [pill["phrase"], *pill.get("aliases", []), *PHRASE_ALIASES.get(pill["phrase"], [])]
        for cand in candidates:
            nc = norm(cand)
            if not nc:
                continue
            if raw == nc or stripped == nc:
                return PillMatch(
                    phrase=pill["phrase"],
                    target=str(pill.get("target") or "chip"),
                    action=str(pill.get("action") or pill["phrase"]),
                    confidence=1.0,
                    payload=dict(pill.get("payload") or {}),
                )

    # 2. Spatial inbox voice addressing: "open number twelve" / "trash number 4" / "archive 3"
    if active_surface == "inbox_cascade":
        m = re.search(r"\b(" + "|".join(INBOX_VERBS) + r")\s+(?:(?:number|nummer)\s+)?(\d+|" + "|".join(NUMBER_WORDS) + r")\b", stripped)
        if m:
            verb = INBOX_VERBS[m.group(1)]
            tok = m.group(2)
            num = int(tok) if tok.isdigit() else NUMBER_WORDS[tok]
            return PillMatch(
                phrase=f"{verb} number {num}",
                target="inbox",
                action=verb,
                confidence=0.95,
                payload={"number": num},
            )

    # 3. High-confidence fuzzy match against visible pills (>= 0.80 Dice token overlap).
    best: PillMatch | None = None
    for pill in visible_pills:
        candidates = [pill["phrase"], *pill.get("aliases", []), *PHRASE_ALIASES.get(pill["phrase"], [])]
        for cand in candidates:
            score = _token_score(stripped, norm(cand))
            if score >= 0.80 and (best is None or score > best.confidence):
                best = PillMatch(
                    phrase=pill["phrase"],
                    target=str(pill.get("target") or "chip"),
                    action=str(pill.get("action") or pill["phrase"]),
                    confidence=score,
                    payload=dict(pill.get("payload") or {}),
                )
    if best is not None:
        return best

    # 4. Global navigation / safety / voice-tweak phrases.
    for entry in GLOBAL_PHRASES:
        if entry["target"] == "undo" and not has_undo:
            continue
        for cand in [entry["phrase"], *entry.get("aliases", [])]:
            nc = norm(cand)
            if raw == nc or stripped == nc or _token_score(stripped, nc) >= 0.84:
                return PillMatch(
                    phrase=entry["phrase"],
                    target=entry["target"],
                    action=entry["action"],
                    confidence=0.95 if (raw == nc or stripped == nc) else 0.85,
                    payload={},
                )

    return None
