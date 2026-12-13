"""Turn router: decides what a finished user utterance is, without asking a model.

- chip: the person said one of the phrases shown on screen, word for word;
- chat: everything else, answered by the language model on this computer.

Spoken commands (weather, tabs, programs, memory, backups) are recognised before this, in OneAgent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

RouteKind = Literal["chat", "chip"]


@dataclass(frozen=True)
class Route:
    kind: RouteKind
    chip: str | None = None


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9äöüß ]+", "", text.lower()).strip()


def exact_chip(latest: str, chips: list[str]) -> str | None:
    said = _norm(latest)
    for chip in chips:
        if _norm(chip) == said:
            return chip
    return None


def route(latest: str, chips: list[str]) -> Route:
    if hit := exact_chip(latest, chips):
        return Route(kind="chip", chip=hit)
    return Route(kind="chat")
