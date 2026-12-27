"""Die Wochensicherung (6.2.1): diary, notes and memory, once a week, onto a stick or another disk.

Everything in it is encrypted with the key of the texts (safe.py). That key is not in it: whoever finds the stick reads
nothing, and the person needs the key kept under Einstellungen › Schlüssel to bring it back on another computer.

A drive that is not plugged in is never replaced by a folder of the same name on the computer's own disk: the backup
waits until the drive is there. Bringing back only adds what is missing; nothing that is here is changed or removed.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from .backup import BackupError, BackupStore
from .diary import Diary, parse_day
from .notes import HEAD, Notes
from .safe import SUFFIX, TextSafe
from .vault import VaultLocked, write_private

WEEK = 7 * 86400
KEEP = 8
FOLDER = "OSone-Wochensicherung"
MEMORY, NOTES, DIARY = f"Gedaechtnis{SUFFIX}", f"Notizen{SUFFIX}", "Tagebuch"
_ID = re.compile(r"^OSone-(\d{4}-\d{2}-\d{2})_(\d{6})$")


def drives(own: Path) -> list[Path]:
    """What is mounted where Ubuntu puts sticks and further disks, can be written to, and is not the disk `own` is on."""
    while not own.exists():
        own = own.parent
    disk = own.stat().st_dev
    found: list[Path] = []
    for base, pattern in (("/media", "*"), ("/media", "*/*"), ("/run/media", "*/*"), ("/mnt", "*")):
        try:
            for p in sorted(Path(base).glob(pattern)):
                if os.path.ismount(p) and os.access(p, os.W_OK) and p.stat().st_dev != disk:
                    found.append(p)
        except OSError:
            continue
    return found


def _write(path: Path, data: bytes) -> None:
    """Written, and believed only once it was read back. No file rights: a stick (FAT, exFAT) has none."""
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if path.read_bytes() != data:
        raise OSError("read back differently")


class Weekly:
    def __init__(self, state_dir: Path, safe: TextSafe, diary: Diary, notes: Notes, memory: BackupStore, find: Callable[[], list[Path]] | None = None) -> None:
        self.settings_path = Path(state_dir) / "weekly.json"
        self._safe, self._diary, self._notes, self._memory = safe, diary, notes, memory
        self._find = find or (lambda: drives(diary.folder()))
        self._lock = threading.Lock()

    # --- where to

    def settings(self) -> dict[str, Any]:
        try:
            data = json.loads(self.settings_path.read_text(encoding="utf-8"))
            return {"drive": str(data["drive"]), "last": float(data["last"])}
        except (OSError, ValueError, KeyError, TypeError):
            return {"drive": "", "last": 0.0}

    def _keep(self, drive: str, last: float) -> None:
        write_private(self.settings_path, json.dumps({"drive": drive, "last": last}, ensure_ascii=False).encode())

    def choose(self, drive: str) -> None:
        """A drive that is there now, or "" for none."""
        if drive and drive not in [str(p) for p in self._find()]:
            raise BackupError("Dieses Laufwerk ist nicht angesteckt oder nicht beschreibbar.")
        now = self.settings()
        if drive != now["drive"]:
            self._keep(drive, 0.0)

    def _folder(self) -> Path:
        drive = self.settings()["drive"]
        if not drive:
            raise BackupError("Es ist noch kein Laufwerk ausgewählt.")
        if drive not in [str(p) for p in self._find()]:
            raise BackupError(f"„{Path(drive).name}“ ist nicht angesteckt.")
        return Path(drive) / FOLDER

    def list(self) -> list[dict[str, Any]]:
        """The backups on the drive, newest first."""
        try:
            names = [p.name for p in self._folder().iterdir() if _ID.match(p.name) and (p / MEMORY).is_file()]
        except (BackupError, OSError):
            return []
        return [{"id": n, "at": datetime.strptime(n[6:], "%Y-%m-%d_%H%M%S").timestamp()} for n in sorted(names, reverse=True)]

    def overview(self) -> dict[str, Any]:
        s, found = self.settings(), self._find()
        return {
            **s,
            "name": Path(s["drive"]).name if s["drive"] else "",
            "connected": s["drive"] in [str(p) for p in found],
            "next": s["last"] + WEEK if s["last"] else 0.0,
            "drives": [{"path": str(p), "name": p.name} for p in found],
            "backups": self.list(),
        }

    def due(self, now: float | None = None) -> bool:
        s = self.settings()
        return bool(s["drive"]) and (time.time() if now is None else now) - s["last"] >= WEEK

    # --- make one

    def create(self, now: float | None = None) -> str:
        with self._lock:
            return self._create(time.time() if now is None else now)

    def _create(self, stamp: float) -> str:
        folder = self._folder()
        name = "OSone-" + datetime.fromtimestamp(stamp).strftime("%Y-%m-%d_%H%M%S")
        part = folder / f"{name}.teil"
        try:
            self._diary.move_in()  # a readable file that was just put there goes along, sealed
            self._notes.move_in()
            memory = {"memories": self._memory._memories(), "lessons": self._memory._lessons()}
            box = self._safe.seal_text(json.dumps(memory, ensure_ascii=False))
        except VaultLocked as exc:
            raise BackupError(str(exc)) from exc
        except OSError as exc:
            raise BackupError("Tagebuch oder Notizen lassen sich gerade nicht lesen.") from exc
        try:
            folder.mkdir(exist_ok=True)
            for old in folder.glob("OSone-*.teil"):  # from a stick that was pulled out while writing
                shutil.rmtree(old, ignore_errors=True)
            (part / DIARY).mkdir(parents=True)
            for f in self._sealed_days(self._diary.folder()):
                _write(part / DIARY / f.name, f.read_bytes())
            if self._notes.file().exists():
                _write(part / NOTES, self._notes.file().read_bytes())
            _write(part / MEMORY, box)
            part.rename(folder / name)
        except OSError as exc:
            shutil.rmtree(part, ignore_errors=True)
            raise BackupError("Die Sicherung ließ sich nicht schreiben. Ist das Laufwerk voll oder abgezogen?") from exc
        self._keep(self.settings()["drive"], stamp)
        for old_one in self.list()[KEEP:]:
            shutil.rmtree(folder / old_one["id"], ignore_errors=True)
        return name

    @staticmethod
    def _sealed_days(folder: Path) -> list[Path]:
        try:
            return sorted(f for f in folder.iterdir() if f.suffix == SUFFIX and parse_day(f.stem) is not None)
        except FileNotFoundError:
            return []

    # --- bring one back

    def sealed_files(self) -> list[Path]:
        """Every sealed text here and in the newest backup: what a key that is put in can be tried on."""
        out = [*self._sealed_days(self._diary.folder()), self._notes.file(), self._memory.lessons_path.with_suffix(SUFFIX)]
        if newest := self.list()[:1]:
            at = self._folder() / newest[0]["id"]
            out += [*self._sealed_days(at / DIARY), at / NOTES, at / MEMORY]
        return [f for f in out if f.is_file()]

    def restore(self, backup_id: str) -> dict[str, int]:
        """Add what is missing here. All of the backup is opened before the first thing is written."""
        if not _ID.match(backup_id):
            raise BackupError("Diese Sicherung gibt es nicht.")
        with self._lock:
            at = self._folder() / backup_id
            try:
                memory = json.loads(self._safe.read(at / MEMORY))
                days = [(parse_day(f.stem), self._safe.read(f)) for f in self._sealed_days(at / DIARY)]
                lines = self._safe.read(at / NOTES).splitlines() if (at / NOTES).exists() else []
            except (OSError, ValueError) as exc:
                raise BackupError("Diese Sicherung ist nicht vollständig lesbar. Es wurde nichts verändert.") from exc
            except VaultLocked as exc:
                raise BackupError("Zu dieser Sicherung fehlt hier der Schlüssel. Setz ihn zuerst ein.") from exc
            try:
                here = self._notes._lines()
                missing_days = [(d, text) for d, text in days if d is not None and self._diary._content(d) is None]
                self._memory._memories()  # readable? else nothing is begun
                entries = self._add_memories(memory)
                for day, text in missing_days:
                    self._diary._write(day, text)
                more = [x for x in lines if x.startswith("- ") and x not in here]
                if more:
                    rest = [x for x in here if x and x != HEAD]
                    self._notes._save([HEAD, "", *more, *rest])
            except VaultLocked as exc:
                raise BackupError(str(exc)) from exc
            except (OSError, sqlite3.Error) as exc:
                raise BackupError("Nicht alles ließ sich zurückholen. Vorhandenes ist unverändert, du kannst es noch einmal versuchen.") from exc
        return {"days": len(missing_days), "notes": len(more), "entries": entries}

    def _add_memories(self, memory: dict[str, Any]) -> int:
        safe, rows = self._safe, []
        for m in memory.get("memories") or []:
            rows.append((str(m["id"]), str(m["category"]), safe.seal_value(str(m["summary"])), safe.seal_value(str(m.get("detail") or "")), str(m.get("source") or "voice"), float(m["created_at"])))
        conn = sqlite3.connect(self._memory.db_path, timeout=5.0)
        try:
            with conn:
                before = conn.total_changes
                conn.executemany("INSERT OR IGNORE INTO memories (id, category, summary, detail, source, created_at) VALUES (?, ?, ?, ?, ?, ?)", rows)
                added = conn.total_changes - before
        finally:
            conn.close()
        here = self._memory._lessons()
        known = {x.get("text") for x in here if isinstance(x, dict)}
        lessons = [x for x in memory.get("lessons") or [] if isinstance(x, dict) and x.get("text") not in known]
        if lessons:
            safe.write(self._memory.lessons_path.with_suffix(SUFFIX), json.dumps([*here, *lessons], ensure_ascii=False))
        return added
