"""Muse von Meta (1.5.0): OSone's side of Meta's Muse Gadget SDK.

Muse is off until the person switches it on in Einstellungen → KI. Everything of Meta's lives in a second
package, "osone-muse": the SDK at one fixed commit, a helper that runs Meta's own installer for the account
"osone-muse" (no sudo, none of the person's files), and two small commands Muse may ask of OSone. Without that
package this module only reports that it is missing.

What happens here:
  - the switch and the state shown in Einstellungen (package, set up, paired, service),
  - setting up, pairing and removing, through the helper and pkexec (the person types their password),
  - starting the service when OSone opens and stopping it when OSone closes,
  - "Frag Muse": one question to Muse over the service's socket, in a side chat of its own,
  - the inbox: what Muse asked of OSone (open a tab, show a line), checked again before it is done.

Muse's answers and requests are text written by a stranger: shown and read out, never taken as an instruction.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shlex
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

log = logging.getLogger("osone.muse")

GROUP = "osone-muse"
SERVICE = "musegadget.service"
TOKEN = re.compile(r"^mgst_[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$")
MAX_QUESTION = 2000
MAX_ANSWER = 6000
CHAT_KEPT = 40
INBOX_MAX_AGE = 30.0  # a request older than this is not carried out any more
NOTICE_GAP = 3.0  # at most one request of Muse every few seconds


def _path(env: str, default: str) -> Path:
    return Path(os.environ.get(env, default))


def helper_path() -> Path:
    return _path("OSONE_MUSE_HELPER", "/usr/lib/osone-muse/osone-muse-helper")


def status_path() -> Path:
    return _path("OSONE_MUSE_STATUS", "/usr/lib/osone-muse/osone-muse-status")


def cli_path() -> Path:
    return _path("OSONE_MUSE_CLI", "/usr/local/bin/musegadget")


def snapshot_path() -> Path:
    """What the status script last saw, left readable for when OSone cannot ask root (no password window)."""
    return _path("OSONE_MUSE_SNAPSHOT", "/var/lib/osone-muse/status.json")


def inbox_path() -> Path:
    return _path("OSONE_MUSE_INBOX", "/var/lib/osone-muse/inbox")


def _root() -> list[str]:
    """How a root command is started: pkexec, which asks the person. Tests set OSONE_MUSE_ROOT to nothing."""
    return shlex.split(os.environ.get("OSONE_MUSE_ROOT", "pkexec"))


def _as_group() -> bool:
    """The socket of the service belongs to the group osone-muse. The person was put into it at setup, but a
    running session only learns of a new group at the next sign-in, so the question goes through `sg`."""
    return os.environ.get("OSONE_MUSE_SG", "1") == "1"


def _systemctl() -> list[str]:
    return shlex.split(os.environ.get("OSONE_MUSE_SYSTEMCTL", "systemctl"))


def _tail(text: str, lines: int = 4, chars: int = 400) -> str:
    """The end of a command's output without colour codes: what went wrong is usually in the last lines."""
    plain = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text or "")
    kept = [line.strip() for line in plain.splitlines() if line.strip()][-lines:]
    return " ".join(kept)[-chars:]


class MuseStore:
    """The switch, the side chat and the last questions, in ~/.osone/muse.json. No token is ever stored here."""

    def __init__(self, state_dir: Path) -> None:
        self._file = state_dir / "muse.json"
        self._lock = threading.Lock()

    def read(self) -> dict[str, Any]:
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        chat = data.get("chat") if isinstance(data.get("chat"), list) else []
        return {
            "enabled": data.get("enabled") is True,
            "show_tab": data.get("show_tab") is not False,
            "session_id": str(data.get("session_id") or ""),
            "chat": [c for c in chat if isinstance(c, dict)][-CHAT_KEPT:],
        }

    def _write(self, data: dict[str, Any]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self._file)

    def patch(self, **fields: Any) -> dict[str, Any]:
        with self._lock:
            data = self.read()
            data.update({k: v for k, v in fields.items() if v is not None})
            self._write(data)
            return data

    def session_id(self) -> str:
        """The side chat at Muse that belongs to OSone, so that answers are not mixed up with the main chat."""
        with self._lock:
            data = self.read()
            if not re.fullmatch(r"[0-9a-f-]{36}", data["session_id"]):
                data["session_id"] = str(uuid.uuid4())
                self._write(data)
            return data["session_id"]

    def add_chat(self, who: str, text: str, note: str = "") -> None:
        with self._lock:
            data = self.read()
            data["chat"] = [*data["chat"], {"who": who, "text": text[:MAX_ANSWER], "note": note, "at": time.time()}][-CHAT_KEPT:]
            self._write(data)

    def clear_chat(self) -> None:
        with self._lock:
            data = self.read()
            data["chat"] = []
            self._write(data)


class Muse:
    """Everything OSone does with Muse. One object for the running program."""

    def __init__(self, store: MuseStore) -> None:
        self.store = store
        self._busy = ""  # "setup", "pair" or "remove" while the helper runs
        self._last = ""  # what the last helper run said
        self._lock = threading.Lock()
        self._root_state: tuple[float, dict[str, Any]] = (0.0, {})
        self._inbox_seen = ""
        self._inbox_last = 0.0

    # ------------------------------------------------------------------ what is there

    def package_installed(self) -> bool:
        return helper_path().is_file() and status_path().is_file()

    def service_active(self) -> bool:
        try:
            done = subprocess.run([*_systemctl(), "is-active", "--quiet", SERVICE], capture_output=True, timeout=8)
        except (OSError, subprocess.SubprocessError):
            return False
        return done.returncode == 0

    def _root_status(self, fresh: bool = False) -> dict[str, Any]:
        """Set up, paired, the Bluetooth name: only root may read musegadget's state.

        Usually read from what the status script last left behind (the helper runs it after every step).
        `fresh` asks root now, through pkexec, which needs no password for this; if that is not possible, what
        was left behind still counts. Looked at at most every 5 seconds.
        """
        at, known = self._root_state
        if not fresh and time.time() - at < 5:
            return known
        result: dict[str, Any] = {}
        if fresh:
            try:
                done = subprocess.run([*_root(), str(status_path())], capture_output=True, text=True, timeout=20)
                if done.returncode == 0:
                    parsed = json.loads(done.stdout.strip().splitlines()[-1])
                    if isinstance(parsed, dict):
                        result = parsed
            except (OSError, ValueError, IndexError, subprocess.SubprocessError) as exc:
                log.warning("muse status could not be asked: %s", exc)
        if not result:
            try:
                parsed = json.loads(snapshot_path().read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    result = parsed
            except (OSError, ValueError):
                pass
        self._root_state = (time.time(), result)
        return result

    def status(self, fresh: bool = False) -> dict[str, Any]:
        saved = self.store.read()
        package = self.package_installed()
        root = self._root_status(fresh) if package and (saved["enabled"] or fresh or self._busy) else {}
        set_up = bool(root.get("set_up")) or (package and cli_path().exists())
        return {
            "package": package,
            "enabled": saved["enabled"] and package,
            "show_tab": saved["show_tab"],
            "set_up": set_up,
            "token": bool(root.get("token")),
            "token_hint": str(root.get("token_hint") or "")[:40],
            "paired": bool(root.get("paired")),
            "problem": str(root.get("problem") or ""),
            "ble_name": str(root.get("ble_name") or "")[:40],
            "service": self.service_active() if set_up and saved["enabled"] else False,
            "busy": self._busy,
            "message": self._last,
        }

    # ------------------------------------------------------------------ the switch and the service

    def start_service(self) -> bool:
        if not (self.package_installed() and cli_path().exists()):
            return False
        try:
            done = subprocess.run([*_systemctl(), "start", SERVICE], capture_output=True, text=True, timeout=40)
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("muse service could not be started: %s", exc)
            return False
        if done.returncode != 0:
            log.warning("muse service could not be started: %s", _tail(done.stderr))
        return done.returncode == 0

    def stop_service(self) -> bool:
        if not self.package_installed():
            return False
        try:
            done = subprocess.run([*_systemctl(), "stop", SERVICE], capture_output=True, text=True, timeout=40)
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("muse service could not be stopped: %s", exc)
            return False
        return done.returncode == 0

    def switch(self, on: bool) -> dict[str, Any]:
        """The switch in Einstellungen. On: only if the package is there. Off: the service stops, nothing is removed."""
        if on and not self.package_installed():
            self._last = "Das Paket osone-muse fehlt. Installiere es, wenn du Muse nutzen willst."
            return {"ok": False, **self.status()}
        self.store.patch(enabled=on)
        if on:
            self.start_service()
            self._last = ""
        else:
            self.stop_service()
            self._last = "Muse ist aus. Der Dienst läuft nicht mehr."
        return {"ok": True, **self.status(fresh=on)}

    # ------------------------------------------------------------------ the helper (root, through pkexec)

    def _helper(self, verb: str, stdin: str = "", timeout: float = 900) -> tuple[bool, str]:
        if not self.package_installed():
            return False, "Das Paket osone-muse fehlt."
        with self._lock:
            if self._busy:
                return False, "Es läuft schon ein Schritt für Muse. Warte, bis er fertig ist."
            self._busy = verb
        try:
            done = subprocess.run([*_root(), str(helper_path()), verb], input=stdin, capture_output=True, text=True, timeout=timeout)
            ok = done.returncode == 0
            if done.returncode in (126, 127) and _root():
                # pkexec: 126 the person closed the password window, 127 they are not allowed
                return False, (
                    "Abgebrochen: Ohne dein Passwort wird nichts eingerichtet. Erscheint kein Passwortfenster, geht es "
                    f"auch im Terminal: sudo {helper_path()} {verb}"
                )
            said = _tail(done.stdout if ok else (done.stderr or done.stdout))
            return ok, said or ("Erledigt." if ok else "Der Schritt ist gescheitert.")
        except subprocess.TimeoutExpired:
            return False, "Der Schritt hat zu lange gedauert und wurde beendet."
        except OSError as exc:
            return False, f"Der Schritt konnte nicht gestartet werden: {exc.strerror or exc}"
        finally:
            self._busy = ""
            self._root_state = (0.0, {})

    def setup(self, token: str) -> dict[str, Any]:
        token = token.strip()
        if token and not TOKEN.fullmatch(token):
            self._last = "Das ist kein gültiges SDK-Token. Kopiere es noch einmal von gadgets.muse.ai."
            return {"ok": False, **self.status()}
        ok, said = self._helper("setup", stdin=token + "\n")
        self._last = "Muse ist eingerichtet. Als Nächstes: koppeln." if ok else said
        if ok:
            self.store.patch(enabled=True)
        return {"ok": ok, **self.status(fresh=True)}

    def pair(self) -> dict[str, Any]:
        """Opens Bluetooth pairing for ten minutes and waits until the Muse app has paired or the time is up."""
        ok, said = self._helper("pair", timeout=700)
        state = self.status(fresh=True)
        if ok and state["paired"]:
            self.start_service()
            self._last = "Gekoppelt. Muse ist verbunden, sobald der Dienst läuft."
        elif ok:
            self._last = "Die Kopplung ist zu Ende, aber die Muse-App hat sich nicht verbunden. Versuch es noch einmal."
        else:
            self._last = said
        return {"ok": ok and state["paired"], **self.status()}

    def remove(self) -> dict[str, Any]:
        self.stop_service()
        ok, said = self._helper("remove", timeout=300)
        if ok:
            self.store.patch(enabled=False, session_id="")
            self.store.clear_chat()
        self._last = said
        return {"ok": ok, **self.status(fresh=True)}

    # ------------------------------------------------------------------ Frag Muse

    def ask(self, text: str, wait: int = 45) -> dict[str, Any]:
        """One question to Muse, in OSone's own side chat. Only this text leaves the computer.

        Returns ok and the answer, or ok false and why in German. `late` is true when Muse has the question but
        did not answer in time: the answer then appears in the Muse app, not here.
        """
        question = " ".join(text.split())[:MAX_QUESTION]
        state = self.store.read()
        if not question:
            return {"ok": False, "message": "Die Frage ist leer."}
        if not (state["enabled"] and self.package_installed()):
            return {"ok": False, "message": "Muse ist aus. Einschalten: Einstellungen, KI, Muse einschalten."}
        if not cli_path().exists():
            return {"ok": False, "message": "Muse ist noch nicht eingerichtet. Das geht in den Einstellungen unter KI."}
        wait = max(5, min(int(wait), 120))
        cli = [str(cli_path()), "send-user-msg", "--session-id", self.store.session_id(), "--wait", str(wait), "-"]
        command = ["sg", GROUP, "-c", shlex.join(cli)] if _as_group() else cli
        self.store.add_chat("du", question)
        try:
            done = subprocess.run(command, input=question, capture_output=True, text=True, timeout=wait + 45)
        except subprocess.TimeoutExpired:
            return self._ask_failed("Muse hat nicht geantwortet.")
        except OSError as exc:
            return self._ask_failed(f"Die Frage konnte nicht abgeschickt werden: {exc.strerror or exc}")
        answer = done.stdout.strip()[:MAX_ANSWER]
        if done.returncode == 0 and answer:
            self.store.add_chat("muse", answer)
            return {"ok": True, "reply": answer, "late": False}
        if done.returncode == 3:
            note = "Muse hat die Frage bekommen, aber noch nicht fertig geantwortet. Die Antwort steht dann in der Muse-App."
            self.store.add_chat("muse", answer, note)
            return {"ok": bool(answer), "reply": answer, "late": True, "message": note}
        if done.returncode == 0:
            return self._ask_failed("Muse hat ohne Text geantwortet.")
        reason = _tail(done.stderr, lines=2, chars=240)
        if "not connected to the Muse" in reason:
            reason = "Muse ist gerade nicht verbunden. Ist Muse gekoppelt und der Rechner im Internet? Prüfe es in den Einstellungen unter KI."
        elif "Could not reach the musegadget service" in reason or "Permission denied" in reason or "No such file" in reason:
            reason = "Der Muse-Dienst ist nicht erreichbar. Ist Muse gekoppelt? Prüfe es in den Einstellungen unter KI."
        return self._ask_failed(reason or "Die Frage ist nicht angekommen.")

    def _ask_failed(self, message: str) -> dict[str, Any]:
        self.store.add_chat("muse", "", message)
        return {"ok": False, "message": message}

    # ------------------------------------------------------------------ what Muse asked of OSone

    def take_inbox(self, tabs: set[str], now: float | None = None) -> list[dict[str, str]]:
        """The requests Muse left since the last look, oldest first, each checked again.

        Only while Muse is switched on. A request older than half a minute is dropped (OSone was closed), as is
        anything that is not exactly "open this tab" or "show this line". At most one request every few seconds.
        """
        now = time.time() if now is None else now
        if not self.store.read()["enabled"]:
            return []
        try:
            names = sorted(n for n in os.listdir(inbox_path()) if re.fullmatch(r"\d{20}\.json", n))
        except OSError:
            return []
        fresh = [n for n in names if n > self._inbox_seen]
        if not fresh:
            return []
        self._inbox_seen = fresh[-1]
        taken: list[dict[str, str]] = []
        for name in fresh:
            path = inbox_path() / name
            try:
                if now - path.stat().st_mtime > INBOX_MAX_AGE or path.stat().st_size > 2000:
                    continue
                note = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(note, dict):
                continue
            if note.get("cmd") == "tab" and str(note.get("tab")) in tabs:
                taken.append({"cmd": "tab", "tab": str(note["tab"])})
            elif note.get("cmd") == "notice":
                line = " ".join(str(note.get("text") or "").split())[:200]
                if line:
                    taken.append({"cmd": "notice", "text": line})
        if not taken or now - self._inbox_last < NOTICE_GAP:
            return []
        self._inbox_last = now
        return taken[-1:]  # the newest one; a burst of requests is not played back one after the other
