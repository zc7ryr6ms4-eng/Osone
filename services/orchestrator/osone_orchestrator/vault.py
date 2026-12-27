"""Der Tresor (4.1.0): the logins a person enters in "Meine Angaben", encrypted on this computer.

One file, ``~/.osone/tresor.bin``, sealed with AES-256-GCM. A 256-bit key is what is asked for against quantum
computers, too: the best known attack (Grover) leaves 128 bits. The key itself is random, made once, and lies in the
desktop's keyring, not next to the file. Only where there is no keyring does it lie in a file of its own that only
this user can read; `state` says so, and the settings show it.

Nothing is ever thrown away because it cannot be read: a vault whose key is missing stays where it is.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

LOCKED = "Der Schlüsselbund von Ubuntu ist gerade nicht erreichbar. Es ist noch alles da; melde dich am Rechner neu an oder entsperre ihn."
RETRY_SECONDS = 60


class VaultLocked(Exception):
    """The key cannot be had right now, or the file does not fit it. The text is German and is shown as it is."""

    def __init__(self, text: str = LOCKED) -> None:
        super().__init__(text)


def keyring(*args: str, secret: str | None = None) -> tuple[bool, str]:
    """The desktop's keyring through secret-tool. The secret goes in by standard input, never as an argument."""
    if os.environ.get("OSONE_NO_KEYRING") == "1" or not shutil.which("secret-tool"):
        return False, ""
    try:
        r = subprocess.run(["secret-tool", *args], input=secret, capture_output=True, text=True, timeout=25, check=False)  # noqa: S603, S607
    except (OSError, subprocess.SubprocessError):
        return False, ""
    return r.returncode == 0, r.stdout.rstrip("\n")


def write_private(path: Path, data: bytes) -> None:
    """Written beside the old file and then put in its place, so a power cut leaves the one or the other."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(path.name + ".neu")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o600)
    tmp.replace(path)


class Vault:
    LABEL = "OSone: Schlüssel zu „Meine Angaben“"

    def __init__(self, state_dir: Path) -> None:
        self.dir = Path(state_dir)
        self.path = self.dir / "tresor.bin"
        self.key_file = self.dir / "tresor.key"
        self._lock = threading.RLock()
        self._keys: dict[str, bytes] = {}
        self._data: dict[str, Any] | None = None
        self._failed = 0.0

    # --- the key

    def _key(self, ident: str) -> bytes:
        if ident in self._keys:
            return self._keys[ident]
        raw = ""
        try:
            kept = json.loads(self.key_file.read_text(encoding="utf-8"))
            raw = str(kept.get("key") or "") if kept.get("id") == ident else ""
        except (OSError, ValueError, AttributeError):
            pass
        if not raw:
            try:  # a kept key that was put in again where there is no keyring (6.2.1)
                raw = str(json.loads(self._extra(ident).read_text(encoding="utf-8")).get("key") or "")
            except (OSError, ValueError, AttributeError):
                pass
        if not raw:
            if time.monotonic() - self._failed < RETRY_SECONDS and self._failed:
                raise VaultLocked
            _ok, raw = keyring("lookup", "service", "osone", "account", f"tresor-{ident}")
        try:
            key = bytes.fromhex(raw)
        except ValueError:
            key = b""
        if len(key) != 32:
            self._failed = time.monotonic()
            raise VaultLocked
        self._keys[ident] = key
        return key

    def _new_key(self) -> str:
        ident, key = secrets.token_hex(4), secrets.token_bytes(32)
        where = ("service", "osone", "account", f"tresor-{ident}")
        ok, _ = keyring("store", f"--label={self.LABEL}", *where, secret=key.hex())
        if not ok or keyring("lookup", *where) != (True, key.hex()):  # believed only once it has been read back
            write_private(self.key_file, json.dumps({"id": ident, "key": key.hex()}).encode())
        self._keys[ident] = key
        return ident

    def _extra(self, ident: str) -> Path:
        return self.dir / f"schluessel-{ident}.key"

    def own_ident(self) -> str:
        """The id of the key in use; "" while there is none."""
        try:
            return str(json.loads(self.path.read_bytes())["key"])
        except (OSError, ValueError, KeyError, TypeError):
            return ""

    def key_of(self, ident: str) -> bytes:
        self._failed = 0.0  # the person is at the computer: ask the keyring again
        return self._key(ident)

    def try_key(self, key: bytes, raw: bytes, what: str) -> None:
        """Raises InvalidTag when this key does not open the sealed text."""
        outer = json.loads(raw)
        AESGCM(key).decrypt(base64.b64decode(outer["nonce"]), base64.b64decode(outer["data"]), f"osone:{what}".encode())

    def keep_key(self, ident: str, key: bytes) -> None:
        where = ("service", "osone", "account", f"tresor-{ident}")
        ok, _ = keyring("store", f"--label={self.LABEL}", *where, secret=key.hex())
        if not ok or keyring("lookup", *where) != (True, key.hex()):
            write_private(self._extra(ident), json.dumps({"id": ident, "key": key.hex()}).encode())
        self._keys[ident] = key
        self._failed = 0.0

    # --- sealing

    def _seal(self, ident: str, plain: bytes, what: str) -> bytes:
        nonce = secrets.token_bytes(12)
        box = AESGCM(self._key(ident)).encrypt(nonce, plain, f"osone:{what}".encode())
        return json.dumps({"v": 1, "key": ident, "nonce": base64.b64encode(nonce).decode(), "data": base64.b64encode(box).decode()}).encode()

    def _open(self, raw: bytes, what: str) -> tuple[str, bytes]:
        try:
            outer = json.loads(raw)
            ident, nonce, box = str(outer["key"]), base64.b64decode(outer["nonce"]), base64.b64decode(outer["data"])
        except (ValueError, KeyError, TypeError) as exc:
            raise VaultLocked("Der Tresor ist beschädigt. Er bleibt unverändert liegen.") from exc
        try:
            return ident, AESGCM(self._key(ident)).decrypt(nonce, box, f"osone:{what}".encode())
        except InvalidTag as exc:
            raise VaultLocked("Der Tresor passt nicht zu seinem Schlüssel. Er bleibt unverändert liegen.") from exc

    def _load(self) -> tuple[str, dict[str, Any]]:
        """(key id, content) as it stands on the disk. ("", {}) when there is no vault yet."""
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            return "", {}
        except OSError as exc:
            raise VaultLocked("Der Tresor mit deinen Angaben lässt sich nicht lesen.") from exc
        ident, plain = self._open(raw, "angaben")
        return ident, json.loads(plain)

    # --- what the program uses

    def get(self, name: str) -> dict[str, Any] | None:
        """One entry, or None when there is none. Raises VaultLocked, also while another thread waits for the keyring."""
        if self._data is None:
            if not self._lock.acquire(timeout=0.3):
                raise VaultLocked
            try:
                if self._data is None:
                    self._data = self._load()[1]
            finally:
                self._lock.release()
        got = self._data.get(name)
        return dict(got) if isinstance(got, dict) else None

    def put(self, name: str, value: dict[str, Any] | None) -> None:
        """Keep one entry (None takes it out). Counts only once it has been read back from the disk."""
        with self._lock:
            self._failed = 0.0  # the person is at the computer: ask the keyring again
            ident, data = self._load()
            if value is None and name not in data:
                return
            data = {k: v for k, v in data.items() if k != name}
            if value is not None:
                data[name] = value
            write_private(self.path, self._seal(ident or self._new_key(), json.dumps(data, ensure_ascii=False).encode(), "angaben"))
            if self._load()[1] != data:
                raise VaultLocked("Das Speichern hat nicht geklappt.")
            self._data = data

    def put_text(self, name: str, text: str) -> None:
        """A larger text in a sealed file of its own (the appointments from a calendar server)."""
        with self._lock:
            ident = self._load()[0]
            if ident:
                write_private(self.dir / f"{name}.bin", self._seal(ident, text.encode(), name))

    def get_text(self, name: str) -> str:
        try:
            return self._open((self.dir / f"{name}.bin").read_bytes(), name)[1].decode()
        except (OSError, VaultLocked):
            return ""

    def drop_text(self, name: str) -> None:
        (self.dir / f"{name}.bin").unlink(missing_ok=True)

    def state(self) -> dict[str, Any]:
        """For the settings: is something kept, and where does its key lie?"""
        try:
            self.get("mail")
            locked = ""
        except VaultLocked as exc:
            locked = str(exc)
        return {"kept": self.path.exists(), "key": "datei" if self.key_file.exists() else "schluesselbund", "locked": locked}
