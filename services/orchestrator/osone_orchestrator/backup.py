"""Backups of One's memory: the entries, what she has learned, and the profile.

One backup is one readable JSON file in a folder the person chooses (default ~/OSone-Sicherung). It stays readable
although the memory itself is encrypted since 5.0.0: the key lies in this computer's keyring, and a backup that needs
it would be worth nothing on the day the disk dies.
What is never in it: the mail access (mail.json), the API key (brain.json), or anything else.

Restoring replaces today's memory with the backup's. Before that, today's state is itself
backed up, so every restore can be taken back.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .safe import TextSafe
from .vault import VaultLocked

DEFAULT_DIR = "~/OSone-Sicherung"
KEEP = 14
AUTO_HOUR = 3  # the daily backup is due from 03:00; a computer that was off catches up at its next start
FORMAT = 1
MAX_BYTES = 20 * 1024 * 1024
KINDS = {"manual": "von dir gestartet", "auto": "automatisch", "voice": "per Stimme", "before-restore": "vor dem Wiederherstellen"}
_ID = re.compile(r"^gedaechtnis-\d{4}-\d{2}-\d{2}_\d{6}(-\d{1,3})?$")
_COLUMNS = ("id", "category", "summary", "detail", "source", "created_at")
# Removable drives and second disks are mounted here; everything else must lie in the home folder.
_OUTSIDE_HOME = ("/media", "/mnt", "/run/media")


class BackupError(Exception):
    """Something the person should read (German), e.g. a folder that cannot be used."""


def folder_error(raw: str, state_dir: Path) -> str | None:
    """None when backups may be written there, else the reason in German."""
    text = (raw or "").strip()
    if not text or "\x00" in text:
        return "Bitte einen Ordner angeben."
    path = Path(text).expanduser()
    if not path.is_absolute():
        return "Bitte den ganzen Pfad angeben, zum Beispiel ~/OSone-Sicherung."
    path = Path(os.path.abspath(path))
    try:
        real = path.resolve()
        home = Path.home().resolve()
        state = state_dir.resolve()
    except (OSError, RuntimeError):
        return "Diesen Ordner kann OSone nicht lesen."
    if real == state or state in real.parents:
        return "Der Ordner darf nicht in OSones eigenem Ordner liegen: Er ginge mit ihm verloren."
    in_home = real == home or home in real.parents
    outside = any(real == Path(base) or Path(base) in real.parents for base in _OUTSIDE_HOME)
    if not (in_home or outside):
        return "Der Ordner muss in deinem persönlichen Ordner oder auf einem eingehängten Laufwerk liegen."
    if real == home:
        return "Bitte einen eigenen Ordner wählen, nicht den persönlichen Ordner selbst."
    return None


class BackupStore:
    def __init__(self, state_dir: Path, safe: TextSafe | None = None) -> None:
        self.state_dir = state_dir
        self.safe = safe or TextSafe(state_dir)
        self.settings_path = state_dir / "backup.json"
        self.db_path = state_dir / "osone.db"
        self.lessons_path = state_dir / "lessons.json"
        self.profile_path = state_dir / "profile.json"

    # ---------------------------------------------------------------- settings

    def settings(self) -> dict[str, Any]:
        try:
            data = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        folder = data.get("dir") if isinstance(data.get("dir"), str) else DEFAULT_DIR
        if folder_error(folder, self.state_dir):
            folder = DEFAULT_DIR
        return {"auto": data.get("auto") is not False, "dir": folder}

    def set(self, *, auto: bool | None = None, folder: str | None = None) -> dict[str, Any]:
        now = self.settings()
        if auto is not None:
            now["auto"] = bool(auto)
        if folder is not None:
            if reason := folder_error(folder, self.state_dir):
                raise BackupError(reason)
            now["dir"] = folder.strip()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.settings_path.write_text(json.dumps(now, ensure_ascii=False), encoding="utf-8")
        return now

    def folder(self) -> Path:
        return Path(os.path.abspath(Path(self.settings()["dir"]).expanduser()))

    # ---------------------------------------------------------------- reading today's memory

    def _memories(self) -> list[dict[str, Any]]:
        if not self.db_path.exists():
            return []
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(f"SELECT {', '.join(_COLUMNS)} FROM memories ORDER BY created_at").fetchall()
        except sqlite3.Error:
            return []
        finally:
            conn.close()
        try:
            return [{**dict(r), "summary": self.safe.open_value(r["summary"]), "detail": self.safe.open_value(r["detail"] or "")} for r in rows]
        except VaultLocked as exc:  # never a backup that holds less than there is
            raise BackupError(str(exc)) from exc

    def _lessons(self) -> list[Any]:
        try:
            kept = json.loads(self.safe.read(self.lessons_path.with_suffix(".tresor")))
        except FileNotFoundError:
            return self._json(self.lessons_path, list)
        except VaultLocked as exc:
            raise BackupError(str(exc)) from exc
        except ValueError:
            return []
        return kept if isinstance(kept, list) else []

    def _json(self, path: Path, kind: type) -> Any:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return kind()
        return data if isinstance(data, kind) else kind()

    # ---------------------------------------------------------------- backups

    def create(self, kind: str = "manual", now: float | None = None, spare: str = "") -> dict[str, Any]:
        """Write one backup file and remove the oldest ones beyond KEEP. Returns its summary."""
        kind = kind if kind in KINDS else "manual"
        stamp = time.time() if now is None else now
        folder = self.folder()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            os.chmod(folder, 0o700)
        except OSError as exc:
            raise BackupError(f"Der Ordner {self.settings()['dir']} lässt sich nicht anlegen oder beschreiben.") from exc
        memories = self._memories()
        lessons = [x for x in self._lessons() if isinstance(x, dict)]
        data = {
            "format": FORMAT,
            "created_at": stamp,
            "kind": kind,
            "memories": memories,
            "lessons": lessons,
            "profile": self._json(self.profile_path, dict),
        }
        base = "gedaechtnis-" + datetime.fromtimestamp(stamp).strftime("%Y-%m-%d_%H%M%S")
        name, n = base, 1
        while (folder / f"{name}.json").exists():
            n += 1
            name = f"{base}-{n}"
        target, part = folder / f"{name}.json", folder / f"{name}.json.part"
        try:
            fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=1)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(part, target)
        except OSError as exc:
            part.unlink(missing_ok=True)
            raise BackupError("Die Sicherung konnte nicht geschrieben werden (Ordner voll oder nicht beschreibbar?).") from exc
        self._prune(spare)
        return self._summary(name, data)

    def _summary(self, name: str, data: dict[str, Any]) -> dict[str, Any]:
        kind = data.get("kind") if data.get("kind") in KINDS else "manual"
        return {
            "id": name,
            "created_at": float(data.get("created_at") or 0),
            "kind": kind,
            "kind_label": KINDS[kind],
            "memories": len(data.get("memories") or []),
            "lessons": len(data.get("lessons") or []),
        }

    def _read(self, backup_id: str) -> dict[str, Any]:
        if not _ID.match(backup_id or ""):
            raise BackupError("Diese Sicherung gibt es nicht.")
        path = self.folder() / f"{backup_id}.json"
        try:
            if path.is_symlink() or path.stat().st_size > MAX_BYTES:
                raise BackupError("Diese Sicherung ist nicht lesbar.")
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise BackupError("Diese Sicherung gibt es nicht.") from exc
        except (OSError, ValueError) as exc:
            raise BackupError("Diese Sicherung ist beschädigt und nicht lesbar.") from exc
        if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("memories"), list):
            raise BackupError("Diese Datei ist keine Sicherung von OSone.")
        return data

    def list(self) -> list[dict[str, Any]]:
        """Newest first. Files that are not readable backups are left out, never deleted."""
        out: list[dict[str, Any]] = []
        try:
            names = sorted((p.stem for p in self.folder().glob("gedaechtnis-*.json")), reverse=True)
        except OSError:
            return []
        for name in names:
            try:
                out.append(self._summary(name, self._read(name)))
            except BackupError:
                continue
        return sorted(out, key=lambda b: b["created_at"], reverse=True)

    def _prune(self, spare: str = "") -> None:
        for old in self.list()[KEEP:]:
            if old["id"] != spare:  # the backup being restored is never the one that makes room
                (self.folder() / f"{old['id']}.json").unlink(missing_ok=True)

    def today(self) -> dict[str, int]:
        try:
            return {"memories": len(self._memories()), "lessons": len(self._lessons())}
        except BackupError:
            return {"memories": 0, "lessons": 0}

    def overview(self) -> dict[str, Any]:
        backups = self.list()
        return {**self.settings(), "keep": KEEP, "auto_hour": AUTO_HOUR, "backups": backups, "last": backups[0] if backups else None, "today": self.today()}

    def due(self, now: float | None = None) -> bool:
        """True when the daily backup is switched on and none has been made since the last 03:00."""
        if not self.settings()["auto"]:
            return False
        moment = datetime.fromtimestamp(time.time() if now is None else now)
        due_at = moment.replace(hour=AUTO_HOUR, minute=0, second=0, microsecond=0)
        if moment.hour < AUTO_HOUR:
            # Before 03:00 the last due time is yesterday's: a computer that only runs at night catches up too.
            due_at -= timedelta(days=1)
        return not any(b["created_at"] >= due_at.timestamp() for b in self.list())

    # ---------------------------------------------------------------- restore

    def restore(self, backup_id: str) -> dict[str, Any]:
        """Replace today's memory with the backup's. Today's state is backed up first."""
        data = self._read(backup_id)
        rows: list[tuple[Any, ...]] = []
        for item in data["memories"]:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not isinstance(item.get("summary"), str):
                raise BackupError("Diese Sicherung ist beschädigt: Ein Eintrag ist unvollständig.")
            rows.append(
                (
                    item["id"][:80],
                    str(item.get("category") or "things_you_love")[:40],
                    item["summary"][:2000],
                    str(item.get("detail") or "")[:4000],
                    str(item.get("source") or "voice")[:40],
                    float(item.get("created_at") or time.time()),
                )
            )
        lessons = [x for x in (data.get("lessons") or []) if isinstance(x, dict) and isinstance(x.get("text"), str)]
        # The profile (name, setup, choice of voice) is a setting, not memory: it is in the backup file to be
        # read, and a restore leaves today's profile as it is. An old one could name a voice that is gone.
        before = self.create("before-restore", spare=backup_id)
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        try:
            sealed = [(r[0], r[1], self.safe.seal_value(r[2]), self.safe.seal_value(r[3]), *r[4:]) for r in rows]
            conn.execute("PRAGMA secure_delete = ON")
            with conn:  # one transaction: either the whole backup is in, or nothing changed
                conn.execute("DELETE FROM memories")
                conn.executemany(f"INSERT INTO memories ({', '.join(_COLUMNS)}) VALUES (?, ?, ?, ?, ?, ?)", sealed)
                # What she has learned goes in before the entries are final: if it cannot be written, the
                # entries are taken back too, so "unverändert" is true.
                self.safe.write(self.lessons_path.with_suffix(".tresor"), json.dumps(lessons, ensure_ascii=False))
                self.lessons_path.unlink(missing_ok=True)
        except (sqlite3.Error, OSError, VaultLocked) as exc:
            raise BackupError("Das Gedächtnis ließ sich nicht zurückschreiben; es ist unverändert.") from exc
        finally:
            conn.close()
        return {"restored": self._summary(backup_id, data), "before": before}
