"""Dein Tagebuch (2.7.0): one file per day in ``Dokumente/OSone/Tagebuch``.

The person tells One about the day, One writes a short entry from it, and it is saved only after their yes.
Since 5.0.0 the files are encrypted (``2026-12-19.tresor``, see safe.py); a readable ``2026-12-19.md`` from before, or
one put there by hand, is taken in. They never leave this computer. The picture of the day is not copied: the entry only names it (its path inside the photo folder).
Until the yes, what One wrote waits as a draft in OSone's own state folder.
"""

from __future__ import annotations

import calendar
import json
import re
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from .safe import SUFFIX, TextSafe
from .vault import VaultLocked

_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
_MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
TOLD_HEAD = "## So hast du es erzählt"
PHOTO_LINE = "Foto: "
MAX_TEXT = 4000
MAX_TOLD = 12000


def parse_day(value: str) -> date | None:
    """A day written 2026-12-19, or None. Nothing else may become a file name."""
    if not _DAY.match(value or ""):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def long_day(day: date) -> str:
    return f"{_DAYS[day.weekday()]}, {day.day}. {_MONTHS[day.month - 1]} {day.year}"


def render(day: date, text: str, told: str, photo: str) -> str:
    """The file of one day, as text a person can read in any editor."""
    parts = [f"# Tagebuch · {long_day(day)}", "", text.strip(), ""]
    if told.strip():
        parts += [TOLD_HEAD, "", told.strip(), ""]
    if photo.strip():
        parts += [PHOTO_LINE + photo.strip(), ""]
    return "\n".join(parts)


def parse(content: str) -> dict[str, str]:
    """{text, told, photo} out of a day's file, also when it was changed by hand."""
    photo = ""
    lines = []
    for line in content.splitlines():
        if line.startswith(PHOTO_LINE):
            photo = line[len(PHOTO_LINE) :].strip()
        elif not (line.startswith("# ") and not lines):
            lines.append(line)
    body = "\n".join(lines)
    text, _, told = body.partition(TOLD_HEAD)
    return {"text": text.strip(), "told": told.strip(), "photo": photo}


def first_sentences(text: str, count: int = 2, limit: int = 220) -> str:
    """The beginning of an entry for a list or a note: whole sentences, not more than `limit` characters."""
    flat = " ".join(text.split())
    parts = re.findall(r"[^.!?…]+[.!?…]+(?:[\"”“»)]+)?|[^.!?…]+$", flat)
    out = ""
    for part in parts[:count]:
        if out and len(out) + len(part) > limit:
            break
        out += part
    out = out.strip() or flat
    return out if len(out) <= limit else out[: limit - 1].rstrip() + "…"


def back(today: date) -> list[tuple[str, date]]:
    """The days a note looks back to, the farthest first: a year, a month, a week ago."""
    year = today.year - 1
    a_year = date(year, today.month, min(today.day, calendar.monthrange(year, today.month)[1]))
    month_year, month = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    a_month = date(month_year, month, min(today.day, calendar.monthrange(month_year, month)[1]))
    return [("Heute vor einem Jahr", a_year), ("Heute vor einem Monat", a_month), ("Heute vor einer Woche", today - timedelta(days=7))]


def photo_of(day: date, photos: list[dict[str, Any]]) -> str:
    """The first picture taken (changed) on that day, as its path inside the photo folder; "" when there is none."""
    of_day = []
    for p in photos:
        try:
            when = datetime.fromisoformat(str(p.get("modified"))).astimezone()
        except (TypeError, ValueError):
            continue
        if when.date() == day and p.get("path"):
            of_day.append((when, str(p["path"])))
    return min(of_day)[1] if of_day else ""


class Diary:
    """Raises VaultLocked when an entry is there but cannot be opened; it is never taken for a day without one."""

    def __init__(self, folder: Callable[[], Path], state_dir: Path, safe: TextSafe) -> None:
        self._folder = folder
        self._safe = safe
        self._old_draft = Path(state_dir) / "diary-draft.json"
        self._draft = Path(state_dir) / f"diary-draft{SUFFIX}"

    def folder(self) -> Path:
        return self._folder()

    def _file(self, day: date) -> Path:
        return self.folder() / f"{day.isoformat()}{SUFFIX}"

    def _plain(self, day: date) -> Path:
        return self.folder() / f"{day.isoformat()}.md"

    def _content(self, day: date) -> str | None:
        """The day's file. A readable one still waiting to be taken in counts as well."""
        try:
            sealed = self._safe.read(self._file(day))
        except FileNotFoundError:
            sealed = None
        try:
            plain = self._plain(day).read_text(encoding="utf-8")
        except FileNotFoundError:
            plain = None
        except (OSError, UnicodeDecodeError) as exc:
            raise VaultLocked(f"Die Datei {self._plain(day).name} lässt sich nicht lesen.") from exc
        if sealed is None or plain is None or sealed == plain:
            return sealed if sealed is not None else plain
        one, two = parse(sealed), parse(plain)  # both: nothing of either may get lost
        if two["text"] in one["text"] and two["told"] in one["told"]:
            return sealed
        both = {k: "\n\n".join(t for t in (one[k], two[k]) if t) for k in ("text", "told")}
        return render(day, both["text"], both["told"], one["photo"] or two["photo"])

    def _days(self) -> list[date]:
        try:
            names = {f.stem for f in self.folder().iterdir() if f.suffix in (SUFFIX, ".md")}
        except OSError:
            return []
        return sorted((d for n in names if (d := parse_day(n)) is not None), reverse=True)

    def _write(self, day: date, content: str) -> None:
        self.folder().mkdir(parents=True, exist_ok=True)
        self._safe.write(self._file(day), content)
        self._plain(day).unlink(missing_ok=True)

    def move_in(self) -> int:
        """Readable days (from before 5.0.0, or put there by hand) are sealed; the readable file goes after that."""
        moved = 0
        for day in self._days():
            if self._plain(day).exists() and (content := self._content(day)) is not None:
                self._write(day, content)
                moved += 1
        if self._old_draft.exists():
            self._safe.write(self._draft, self._old_draft.read_text(encoding="utf-8"))
            self._old_draft.unlink()
        return moved

    def make_readable(self) -> int:
        """The way back (before OSone is removed). Returns how many days could not be opened; those stay sealed."""
        failed = 0
        for day in self._days():
            if not self._file(day).exists():
                continue
            try:
                content = self._content(day) or ""
                self._plain(day).write_text(content, encoding="utf-8")
                if self._plain(day).read_text(encoding="utf-8") == content:
                    self._file(day).unlink()
                    continue
            except (OSError, VaultLocked):
                pass
            failed += 1
        return failed

    # --- entries

    def read(self, day: date) -> dict[str, Any] | None:
        content = self._content(day)
        if content is None:
            return None
        return {"date": day.isoformat(), "day": long_day(day), **parse(content)}

    def entries(self) -> list[dict[str, Any]]:
        """Every day that has an entry, newest first, with its beginning."""
        out: list[dict[str, Any]] = []
        for day in self._days():
            entry = self.read(day)
            if entry is not None:
                out.append({"date": entry["date"], "day": entry["day"], "first": first_sentences(entry["text"], 1, 90), "photo": bool(entry["photo"])})
        return out

    def save(self, day: date, text: str, told: str | None = None, photo: str | None = None, *, add: bool = False) -> dict[str, Any]:
        """Write the day's entry. `told` and `photo` None keep what the file has; `add` puts text and told after
        what is already there (a second telling on the same day) instead of replacing it."""
        text = text.strip()[:MAX_TEXT]
        if not text:
            raise ValueError("Ein leerer Eintrag wird nicht gespeichert.")
        old = self.read(day) or {"text": "", "told": "", "photo": ""}
        new_told = old["told"] if told is None else told.strip()[:MAX_TOLD]
        if add and old["text"]:
            text = f"{old['text']}\n\n{text}"[:MAX_TEXT]
            new_told = "\n\n".join(t for t in (old["told"], (told or "").strip()) if t)[:MAX_TOLD]
        new_photo = old["photo"] if photo is None or (not photo and old["photo"]) else photo.strip()[:400]
        self._write(day, render(day, text, new_told, new_photo))
        return self.read(day) or {}

    def delete(self, day: date) -> bool:
        gone = False
        for f in (self._file(day), self._plain(day)):
            try:
                f.unlink()
                gone = True
            except FileNotFoundError:
                pass
            except OSError:
                return False
        return gone

    def lookback(self, today: date) -> dict[str, Any] | None:
        """The note for "Dein Tag": the entry of a year ago, else of a month ago, else of a week ago."""
        for label, day in back(today):
            entry = self.read(day)
            if entry is not None and entry["text"]:
                return {"label": label, "date": entry["date"], "day": entry["day"], "text": first_sentences(entry["text"]), "photo": entry["photo"]}
        return None

    # --- the draft: what One wrote, until the person says yes

    def draft(self) -> dict[str, Any] | None:
        try:
            d = json.loads(self._safe.read(self._draft))
        except (FileNotFoundError, ValueError):
            return None
        if not isinstance(d, dict) or not str(d.get("text") or "").strip() or parse_day(str(d.get("date") or "")) is None:
            return None
        return {"date": str(d["date"]), "text": str(d["text"]), "told": str(d.get("told") or ""), "at": str(d.get("at") or "")}

    def set_draft(self, day: date, text: str, told: str) -> dict[str, Any]:
        d = {"date": day.isoformat(), "text": text.strip()[:MAX_TEXT], "told": told.strip()[:MAX_TOLD], "at": datetime.now(UTC).isoformat(timespec="seconds")}
        if not d["text"]:
            raise ValueError("Ein leerer Entwurf wird nicht abgelegt.")
        self._draft.parent.mkdir(parents=True, exist_ok=True)
        self._safe.write(self._draft, json.dumps(d, ensure_ascii=False))
        return d

    def clear_draft(self) -> None:
        self._draft.unlink(missing_ok=True)
        self._old_draft.unlink(missing_ok=True)
