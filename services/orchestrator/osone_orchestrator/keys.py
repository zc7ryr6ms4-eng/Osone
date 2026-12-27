"""Schlüssel (6.2.1): the keys OSone uses, to look at, to copy, and to put in again on another computer.

A key leaves the service only when the person asks for that one (`show`); the overview never holds a key. The two keys
worth keeping carry a check at their end, so one typed from paper with a slip in it is noticed.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from pathlib import Path

from cryptography.exceptions import InvalidTag

from .vault import Vault, VaultLocked

_TEXT = re.compile(r"osone-(texte|angaben)-([0-9a-f]{8})-([0-9a-f]{64})-([0-9a-f]{4})")


class KeyProblem(Exception):
    """Something the person should read (German)."""


def _check(kind: str, ident: str, key: str) -> str:
    return hashlib.sha256(f"{kind}-{ident}-{key}".encode()).hexdigest()[:4]


def as_text(kind: str, ident: str, key: bytes) -> str:
    return f"osone-{kind}-{ident}-{key.hex()}-{_check(kind, ident, key.hex())}"


def parse(text: str) -> tuple[str, str, bytes]:
    """(kind, id, key) from what was typed or pasted; spaces, line breaks and capitals do not matter."""
    m = _TEXT.fullmatch("".join(text.split()).lower())
    if not m:
        raise KeyProblem("Das ist kein Schlüssel von OSone. Er beginnt mit „osone-texte-“ oder „osone-angaben-“ und muss vollständig sein.")
    kind, ident, key, check = m.groups()
    if _check(kind, ident, key) != check:
        raise KeyProblem("In diesem Schlüssel steckt ein Tippfehler. Es wurde nichts verändert.")
    return kind, ident, bytes.fromhex(key)


def named_in(path: Path) -> str:
    """The id of the key a sealed file was made with; "" when it is none."""
    try:
        return str(json.loads(path.read_bytes())["key"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def insert(vault: Vault, ident: str, key: bytes, sealed: Iterable[tuple[Path, str]]) -> int:
    """Take a kept key in. It is tried on every sealed file that names it, and a key that is already here and works is
    never replaced. Returns how many files it opened."""
    try:
        have: bytes | None = vault.key_of(ident)
    except VaultLocked:
        have = None
    if have is not None and have != key:
        raise KeyProblem("Unter dieser Kennung liegt hier schon ein anderer Schlüssel. Es wurde nichts verändert.")
    opened = 0
    for path, what in sealed:
        if named_in(path) != ident:
            continue
        try:
            vault.try_key(key, path.read_bytes(), what)
        except InvalidTag as exc:
            raise KeyProblem("Dieser Schlüssel passt nicht zu deinen Dateien. Es wurde nichts verändert.") from exc
        except (OSError, ValueError, KeyError):
            continue
        opened += 1
    if have is None:
        vault.keep_key(ident, key)
    return opened
