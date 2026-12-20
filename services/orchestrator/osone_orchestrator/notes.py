"""Deine Notizen (2.8.0): short notes said to One or typed, hanging in their own tab until they are taken off.

They are kept as one plain text file, ``Dokumente/OSone/Notizen.md``, one line per note
(``- [2026-12-20 10:57] Milch kaufen``), readable and editable without OSone. Nothing leaves this computer.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

HEAD = "# Deine Notizen"
MAX_TEXT = 300
MAX_NOTES = 200
_LINE = re.compile(r"^- (?:\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\] )?(.+)$")
_WORD = re.compile(r"[a-z0-9äöüß]+")
_SMALL = {"der", "die", "das", "den", "dem", "ein", "eine", "einen", "mit", "zu", "zum", "zur", "für", "und", "von", "vom", "über", "an", "am", "im", "in"}


def _id(when: str, text: str) -> str:
    return hashlib.sha1(f"{when}|{text}".encode()).hexdigest()[:10]


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _SMALL}


class Notes:
    def __init__(self, file: Callable[[], Path]) -> None:
        self._file = file

    def file(self) -> Path:
        return self._file()

    def all(self) -> list[dict[str, Any]]:
        """Every note, the newest first: {id, text, at} (at "" for a line written by hand without a time)."""
        try:
            lines = self.file().read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out: list[dict[str, Any]] = []
        seen: dict[str, int] = {}
        for line in lines:
            m = _LINE.match(line.rstrip())
            if not m:
                continue
            when, text = m.group(1) or "", m.group(2).strip()
            key = _id(when, text)
            seen[key] = seen.get(key, 0) + 1
            out.append({"id": key if seen[key] == 1 else f"{key}-{seen[key]}", "text": text, "at": when.replace(" ", "T") if when else ""})
        out.reverse()
        return out

    def _write(self, notes: list[dict[str, Any]]) -> None:
        """`notes` newest first, as `all()` gives them; the file holds the oldest first."""
        lines = [HEAD, ""]
        for n in reversed(notes):
            stamp = f"[{n['at'].replace('T', ' ')}] " if n["at"] else ""
            lines.append(f"- {stamp}{n['text']}")
        self.file().parent.mkdir(parents=True, exist_ok=True)
        self.file().write_text("\n".join(lines) + "\n", encoding="utf-8")

    def add(self, text: str, now: datetime | None = None) -> dict[str, Any]:
        text = " ".join(text.split()).strip(" .")[:MAX_TEXT]
        if len(text) < 2:
            raise ValueError("Eine leere Notiz wird nicht angeheftet.")
        notes = self.all()
        if len(notes) >= MAX_NOTES:
            raise ValueError(f"Es hängen schon {MAX_NOTES} Notizen. Nimm zuerst welche ab.")
        when = (now or datetime.now()).strftime("%Y-%m-%dT%H:%M")
        self._write([{"id": "", "text": text, "at": when}, *notes])
        return self.all()[0]

    def remove(self, note_id: str) -> dict[str, Any] | None:
        notes = self.all()
        hit = next((n for n in notes if n["id"] == note_id), None)
        if hit is None:
            return None
        self._write([n for n in notes if n["id"] != note_id])
        return hit

    def find(self, words: str) -> list[dict[str, Any]]:
        """The notes that fit spoken words ("Milch"), the best first; a note that holds every word wins alone."""
        want = _words(words)
        if not want:
            return []
        scored = []
        for n in self.all():
            have = _words(n["text"])
            hits = sum(1 for w in want if any(w == h or (len(w) >= 4 and (w in h or h in w)) for h in have))
            if hits:
                scored.append((hits, n))
        if not scored:
            return []
        best = max(s for s, _ in scored)
        full = [n for s, n in scored if s == len(want)]
        return full if full else [n for s, n in scored if s == best]
