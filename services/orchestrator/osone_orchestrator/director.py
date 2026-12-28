"""UI director: which page fits what was just said. Rules on the words only; no model is asked.

A page opens at once when its word is said, and closes again after two sentences in a row that name none.
"""

from __future__ import annotations

import re

PAGES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(rf"\b({words})\b"), page)
    for words, page in (
        ("inbox|email|mail|newsletters|messages", "inbox_cascade"),
        ("her computer|your computer|your screen|while i was away", "her_computer"),
        ("my ubuntu|my pc|my computer|my screen|let me drive|on my machine", "your_computer"),
        ("swarm|running in the background|everything running|all tasks", "swarm"),
        ("connector|permissions|connected apps|stripe|spotify|calendar access", "connectors"),
        ("remember|memories|forget|memory ledger", "memory"),
        ("compare|comparison|draft|timeline|sketch|show me", "made_just_now"),
    )
]
CLOSE_AFTER = 2


class Director:
    def __init__(self) -> None:
        self._without = 0

    def follow(self, said: str, page: str) -> str:
        """The page that should stand on the screen after this sentence."""
        low = said.lower()
        for words, target in PAGES:
            if words.search(low):
                self._without = 0
                return target
        if page in ("conversation", "home"):
            self._without = 0
            return page
        self._without += 1
        if self._without < CLOSE_AFTER:
            return page
        self._without = 0
        return "conversation"
