"""Einstellungen › Display (7.0.0): the person's own pictures for the background.

A picture is copied into OSone's own folder as it is, so it stays when the original is moved or deleted.
Beside it stands what the window measured in it: the colours of its sky, for letters that stay readable.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from pathlib import Path
from typing import Any

MAX_BYTES = 40 * 1024 * 1024
MAX_PICTURES = 60
_ID = re.compile(r"^[0-9a-f]{12}$")
_COLOUR = re.compile(r"^#[0-9a-f]{6}$")
TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "avif": "image/avif"}


def kind_of(data: bytes) -> str | None:
    """What the picture is, by its first bytes, not by its name."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[4:8] == b"ftyp" and data[8:12] in (b"avif", b"avis"):
        return "avif"
    return None


class BackgroundStore:
    def __init__(self, state_dir: Path) -> None:
        self.folder = state_dir / "hintergruende"
        self.index = self.folder / "liste.json"
        self._lock = threading.Lock()

    def items(self) -> list[dict[str, Any]]:
        try:
            listed = json.loads(self.index.read_text())
        except (OSError, ValueError):
            return []
        return [i for i in listed if isinstance(i, dict) and self.file(i) is not None] if isinstance(listed, list) else []

    def file(self, item: dict[str, Any]) -> Path | None:
        if not _ID.match(str(item.get("id"))) or item.get("type") not in TYPES:
            return None
        path = self.folder / f"{item['id']}.{item['type']}"
        return path if path.is_file() else None

    def find(self, picture: str) -> tuple[Path, str] | None:
        for item in self.items():
            if item["id"] == picture and (path := self.file(item)):
                return path, TYPES[item["type"]]
        return None

    def _write(self, items: list[dict[str, Any]]) -> None:
        part = self.index.with_suffix(".teil")
        part.write_text(json.dumps(items, ensure_ascii=False))
        part.replace(self.index)

    def add(self, data: bytes, name: str, sky: list[str]) -> dict[str, Any]:
        kind = kind_of(data)
        if kind is None:
            return {"ok": False, "message": "Das ist kein Bild, das OSone zeigen kann. Es gehen JPG, PNG, WebP und AVIF."}
        if len(sky) != 3 or not all(_COLOUR.match(c) for c in sky):
            return {"ok": False, "message": "Das Bild konnte nicht gelesen werden."}
        with self._lock:
            items = self.items()
            if len(items) >= MAX_PICTURES:
                return {"ok": False, "message": f"Es sind schon {MAX_PICTURES} Bilder. Entferne erst eines."}
            item = {"id": uuid.uuid4().hex[:12], "name": " ".join(name.split())[:80] or "Bild", "type": kind, "sky": sky}
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                (self.folder / f"{item['id']}.{kind}").write_bytes(data)
                self._write([*items, item])
            except OSError:
                (self.folder / f"{item['id']}.{kind}").unlink(missing_ok=True)
                return {"ok": False, "message": "Das Bild konnte nicht gespeichert werden. Ist die Platte voll?"}
        return {"ok": True, "item": item}

    def remove(self, picture: str) -> bool:
        """Only OSone's copy goes; the person's own file is never touched."""
        with self._lock:
            items = self.items()
            gone = next((i for i in items if i["id"] == picture), None)
            if gone is None:
                return False
            path = self.file(gone)
            self._write([i for i in items if i["id"] != picture])
            if path:
                path.unlink(missing_ok=True)
        return True
