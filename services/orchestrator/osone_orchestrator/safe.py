"""Der Texttresor (5.0.0): memory, diary and notes, encrypted on this computer.

The same sealing as in "Meine Angaben" (vault.py: AES-256-GCM, the key in Ubuntu's keyring), with a key of its own.
Every sealed text names its key, so it can be read as long as that key is in the keyring, also after OSone was set up anew.

Three rules keep a diary from getting lost:
- What cannot be opened is never taken for empty and never written over: `VaultLocked` goes up to the window.
- A readable file is removed only after its sealed copy was read back from the disk and is the same.
- The uninstaller first puts everything back as readable text (`python -m osone_orchestrator.safe lesbar`).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
import threading
from pathlib import Path

from .vault import Vault, VaultLocked, write_private

MARK = "osone-tresor-1:"  # what a sealed value inside the memory's database begins with
SUFFIX = ".tresor"


class TextSafe(Vault):
    LABEL = "OSone: Schlüssel zu Gedächtnis, Tagebuch und Notizen"

    def __init__(self, state_dir: Path) -> None:
        super().__init__(state_dir)
        self.marker = self.dir / "texttresor.json"
        self.key_file = self.dir / "texttresor.key"
        self._ident = ""
        self._make = threading.RLock()
        self._asking: threading.Thread | None = None

    def _key(self, ident: str) -> bytes:
        """The keyring may wait for the person to unlock it. The service itself must not stand still meanwhile: asked
        from its main loop, the question goes to a thread and the texts count as locked until the answer is there."""
        if ident in self._keys or self.key_file.exists():
            return super()._key(ident)
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return super()._key(ident)
        if self._asking is None or not self._asking.is_alive():
            self._asking = threading.Thread(target=self._ask, args=(ident,), daemon=True)
            self._asking.start()
        raise VaultLocked

    def _ask(self, ident: str) -> None:
        with contextlib.suppress(VaultLocked):
            super()._key(ident)

    def ident(self) -> str:
        """The key new texts are sealed with; made at the first use."""
        with self._make:
            if not self._ident:
                try:
                    self._ident = str(json.loads(self.marker.read_text(encoding="utf-8"))["key"])
                except FileNotFoundError:
                    ident = self._new_key()
                    write_private(self.marker, json.dumps({"key": ident}).encode())
                    self._ident = ident
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    raise VaultLocked("Die Datei texttresor.json lässt sich nicht lesen. Es wurde nichts verändert.") from exc
            return self._ident

    def own_ident(self) -> str:
        return self.ident()

    # --- a text for a file elsewhere (the weekly backup)

    def seal_text(self, text: str) -> bytes:
        return self._seal(self.ident(), text.encode(), "text")

    # --- values in the database

    def seal_value(self, text: str) -> str:
        return MARK + self._seal(self.ident(), text.encode(), "gedaechtnis").decode()

    def open_value(self, value: str) -> str:
        if not value.startswith(MARK):
            return value  # from before 5.0.0
        return self._open(value[len(MARK) :].encode(), "gedaechtnis")[1].decode()

    # --- files

    def read(self, path: Path) -> str:
        """The text of a sealed file. FileNotFoundError when there is none, VaultLocked when it cannot be opened."""
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            raise
        except OSError as exc:
            raise VaultLocked(f"Die Datei {path.name} lässt sich nicht lesen.") from exc
        return self._open(raw, "text")[1].decode()

    def write(self, path: Path, text: str) -> None:
        """Sealed, and believed only once it was read back. The old file stays in place until then."""
        box = self._seal(self.ident(), text.encode(), "text")
        if self._open(box, "text")[1].decode() != text:
            raise VaultLocked("Das Verschlüsseln hat nicht geklappt. Es wurde nichts verändert.")
        write_private(path, box)
        if self.read(path) != text:
            raise VaultLocked("Das Speichern hat nicht geklappt.")

    def state_words(self) -> dict[str, str]:
        """For the settings: can it be opened, and where does its key lie?"""
        try:
            self._key(self.ident())
            locked = ""
        except (VaultLocked, OSError) as exc:
            locked = str(exc)
        return {"key": "datei" if self.key_file.exists() else "schluesselbund", "locked": locked}


def make_readable(state_dir: Path, documents: Path) -> int:
    """Everything back into readable files in the documents folder (before OSone is removed). Returns how many texts
    could NOT be opened; those stay sealed, and their key must stay, too."""
    from .diary import Diary
    from .notes import Notes

    safe = TextSafe(state_dir)
    failed = 0
    for store in (Diary(lambda: documents / "Tagebuch", state_dir, safe), Notes(lambda: documents / "Notizen.md", safe)):
        failed += store.make_readable()
    return failed


if __name__ == "__main__":
    from . import office

    if sys.argv[1:] != ["lesbar"]:
        sys.exit("Aufruf: python -m osone_orchestrator.safe lesbar")
    left = make_readable(Path(os.environ.get("OSONE_STATE_DIR", Path.home() / ".osone")), office.documents_dir())
    sys.exit(1 if left else 0)
