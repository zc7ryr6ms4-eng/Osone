"""Der Tagesüberblick by voice: "Was liegt an?".

Recognised without a language model. The sentences One says come finished from the orchestrator
(``/osone/local/briefing``) and are spoken word for word, so no appointment or number is made up.
"""

from __future__ import annotations

import re

from .local_apps import norm

CONFIRM_SECONDS = 120.0  # the yes to "Soll ich dir noch die Schlagzeilen vorlesen?" has to follow soon

_ASKED = re.compile(
    r"\bwas liegt (?:(?:denn|heute|so|gerade|jetzt|noch|alles|bei mir|für mich) ){0,3}an(?: heute)?\s*[?.!]*$"
    r"|\b(?:gib|sag|lies|erzähl|mach|zeig)\w*\b.{0,30}\b(?:tages)?überblick\b"
    r"|\b(?:mein|den|dein|einen) tagesüberblick\b"
    r"|\bwie sieht (?:mein|der) tag (?:heute )?aus\b"
)

UNREACHABLE_SAY = "Den Überblick kann ich gerade nicht zusammenstellen. Der Teil von mir, der das am Rechner macht, antwortet nicht."


def asked(text: str) -> bool:
    """True for "Was liegt an?", "Was liegt heute so an", "Gib mir meinen Tagesüberblick", "Wie sieht mein Tag aus"."""
    said = norm(text)
    return bool(said) and len(said) <= 120 and bool(_ASKED.search(said))
