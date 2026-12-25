"""Erinnerungen und Timer (5.0.0): what One says by herself when its time has come.

One file in OSone's own folder (``~/.osone/erinnerungen.json``). A reminder stays until the person has done with it, so
one that came due while OSone was closed is said at the next start. `claim` hands every due one to One exactly once.
The times are those of this computer's clock; a timer runs by the clock as well, so it survives a restart.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from .vault import write_private

MAX_TEXT = 200
MAX_OPEN = 100
MAX_AHEAD = 5 * 366 * 86400
MAX_TIMER = 24 * 3600
KINDS = ("erinnerung", "timer")


def length(seconds: float) -> str:
    """A span of time as One says it: "10 Minuten", "eine Stunde und 30 Minuten", "45 Sekunden"."""
    s = max(0, round(seconds))
    h, m, sec = s // 3600, s % 3600 // 60, s % 60
    parts = []
    if h:
        parts.append("eine Stunde" if h == 1 else f"{h} Stunden")
    if m:
        parts.append("eine Minute" if m == 1 else f"{m} Minuten")
    if sec and not h and m < 5:
        parts.append("eine Sekunde" if sec == 1 else f"{sec} Sekunden")
    return " und ".join(parts) or "0 Sekunden"


def say(item: dict[str, Any], now: float) -> str:
    """The finished sentence for a due one. The words are the person's own; nothing here comes from a stranger."""
    text = str(item["text"]).strip(" .")
    late = now - item["due"]
    if item["kind"] == "timer":
        what = f"Dein Timer für {text}" if text else f"Dein Timer über {length(item['seconds'])}"
        return f"{what} ist abgelaufen." if late < 90 else f"{what} ist schon seit {length(late // 60 * 60)} abgelaufen."
    if late < 300:
        return f"Ich soll dich erinnern: {text}."
    due = datetime.fromtimestamp(item["due"])
    day = "" if due.date() == datetime.fromtimestamp(now).date() else f"am {due.day}.{due.month}. "
    return f"Ich sollte dich {day}um {due.hour}:{due.minute:02d} Uhr erinnern: {text}."


class Reminders:
    def __init__(self, state_dir: Path, clock: Callable[[], float] = time.time) -> None:
        self.path = Path(state_dir) / "erinnerungen.json"
        self.clock = clock
        self._lock = threading.RLock()

    def _read(self) -> list[dict[str, Any]]:
        try:
            items = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except ValueError:  # damaged: kept aside, never written over
            self.path.replace(self.path.with_suffix(f".defekt-{int(self.clock())}"))
            return []
        return [i for i in items if isinstance(i, dict) and isinstance(i.get("due"), (int, float)) and i.get("kind") in KINDS and "id" in i and "text" in i]

    def _write(self, items: list[dict[str, Any]]) -> None:
        write_private(self.path, json.dumps(items, ensure_ascii=False).encode())

    def all(self) -> list[dict[str, Any]]:
        """Everything still open, the next one first. `rung`: its time has come and it waits for "Erledigt"."""
        now = self.clock()
        with self._lock:
            items = sorted(self._read(), key=lambda i: i["due"])
        return [{**i, "rung": i["due"] <= now} for i in items]

    def add(self, text: str, due: float, kind: str = "erinnerung") -> dict[str, Any]:
        now = self.clock()
        text = " ".join(text.split()).strip(" .")[:MAX_TEXT]
        if kind not in KINDS:
            raise ValueError("Das kenne ich nicht.")
        if kind == "erinnerung" and len(text) < 2:
            raise ValueError("Woran soll ich dich erinnern?")
        if due <= now:
            raise ValueError("Diese Zeit ist schon vorbei.")
        if due - now > (MAX_TIMER if kind == "timer" else MAX_AHEAD):
            raise ValueError("Ein Timer läuft höchstens 24 Stunden." if kind == "timer" else "So weit im Voraus erinnere ich nicht.")
        item = {"id": f"er_{uuid.uuid4().hex[:8]}", "kind": kind, "text": text, "due": due, "seconds": due - now, "said": False}
        with self._lock:
            items = self._read()
            if len(items) >= MAX_OPEN:
                raise ValueError(f"Es sind schon {MAX_OPEN} Erinnerungen offen.")
            self._write([*items, item])
        return {**item, "rung": False}

    def remove(self, item_id: str) -> dict[str, Any] | None:
        with self._lock:
            items = self._read()
            hit = next((i for i in items if i["id"] == item_id), None)
            if hit is not None:
                self._write([i for i in items if i["id"] != item_id])
        return hit

    def claim(self) -> list[dict[str, Any]]:
        """What is due and was not said yet, each with its sentence; from now on it counts as said."""
        now = self.clock()
        with self._lock:
            items = self._read()
            due = sorted((i for i in items if i["due"] <= now and not i.get("said")), key=lambda i: i["due"])
            if due:
                ids = {i["id"] for i in due}
                self._write([{**i, "said": True} if i["id"] in ids else i for i in items])
        return [{**i, "rung": True, "say": say(i, now)} for i in due]

    def unclaim(self, item_id: str) -> None:
        """One could not say it after all (the conversation ended): it is due again."""
        with self._lock:
            self._write([{**i, "said": False} if i["id"] == item_id else i for i in self._read()])
