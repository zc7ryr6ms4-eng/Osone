"""One's own voice: made on this computer from a recording the user points to (engine: Pocket TTS).

The recording is only read where it lies. The voice made from it is stored in the user's state
folder and never leaves this computer. Making it needs a step only the user can take: accepting the
maker's terms on Hugging Face and logging in on this computer.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SERVICES = Path(__file__).resolve().parents[2]
SOURCE = Path(os.environ.get("OSONE_OWNVOICE_SOURCE", SERVICES / "ownvoice"))
ENV_DIR = Path(os.environ.get("OSONE_OWNVOICE_ENV", SERVICES.parent / "ownvoice"))
URL = os.environ.get("OSONE_OWNVOICE_URL", "http://127.0.0.1:8002").rstrip("/")
UNIT = "osone-ownvoice"
FORMATS = (".mp3", ".wav", ".flac", ".ogg")
PACKAGES = ("pocket-tts", "numpy", "soundfile", "fastapi", "uvicorn")
DEFAULT_NAME = "OSone Voice Lumen"


def health(timeout: float = 1.5) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(f"{URL}/health", timeout=timeout) as r:  # noqa: S310 - fixed local address
            data = json.loads(r.read())
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def recording_error(path: str) -> str:
    """Why this file cannot be used as a recording; empty when it can."""
    if not path.strip():
        return "Bitte den Pfad zur Aufnahme angeben."
    file = Path(path.strip()).expanduser()
    if not file.is_absolute():
        return "Bitte den vollständigen Pfad angeben, zum Beispiel /home/du/Musik/stimme.mp3."
    if not file.is_file():
        return "Diese Datei gibt es nicht."
    if file.suffix.lower() not in FORMATS:
        return "Die Aufnahme muss eine MP3-, WAV-, FLAC- oder OGG-Datei sein."
    if file.stat().st_size > 500 * 1024 * 1024:
        return "Die Aufnahme ist größer als 500 MB."
    return ""


class OwnVoice:
    def __init__(self, state_dir: Path) -> None:
        self.dir = state_dir / "ownvoice"
        self.busy = ""  # what is being done right now, in the user's words
        self.message = ""  # the last result worth showing
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ what there is
    def meta(self) -> dict[str, Any]:
        try:
            data = json.loads((self.dir / "meta.json").read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def made(self) -> bool:
        return (self.dir / "voice.safetensors").is_file()

    def status(self) -> dict[str, Any]:
        up = health() if self.made() else {}
        return {
            "ok": True,
            "made": self.made(),
            "ready": bool(up.get("ok") and up.get("loaded")),
            "name": str(self.meta().get("name") or DEFAULT_NAME),
            "rate": int(up.get("rate") or 24000),
            "busy": self.busy,
            "message": self.message or str(up.get("error") or ""),
            "default_name": DEFAULT_NAME,
        }

    # ------------------------------------------------------------------ making it
    def setup(self, recording: str, name: str) -> dict[str, Any]:
        problem = recording_error(recording)
        if problem:
            self.message = problem
            return {**self.status(), "ok": False}
        with self._lock:
            if self.busy:
                return self.status()
            self.busy, self.message = "Die Stimme wird vorbereitet …", ""
        clean = " ".join(name.split())[:40] or DEFAULT_NAME
        threading.Thread(target=self._run, args=(str(Path(recording.strip()).expanduser().resolve()), clean), daemon=True).start()
        return self.status()

    def _python(self) -> Path:
        return ENV_DIR / ".venv" / "bin" / "python"

    def _prepare(self) -> str:
        """The engine's own Python environment; returns an error text or ''."""
        if self._python().exists() and (ENV_DIR / "ready").exists():
            return ""
        uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
        if not Path(uv).exists():
            return "Das Werkzeug uv fehlt. Bitte OSone einmal neu einrichten lassen (App neu starten)."
        self.busy = "Programmteile für die eigene Stimme werden geladen (rund 1 GB) …"
        ENV_DIR.mkdir(parents=True, exist_ok=True)
        steps = [
            [uv, "venv", "--allow-existing", "--python", "3.12", str(ENV_DIR / ".venv")],
            [uv, "pip", "install", "--python", str(self._python()), *PACKAGES,
             "--extra-index-url", "https://download.pytorch.org/whl/cpu", "--index-strategy", "unsafe-best-match"],
        ]  # fmt: skip
        for step in steps:
            done = subprocess.run(step, capture_output=True, text=True, timeout=2400, check=False)  # noqa: S603
            if done.returncode != 0:
                return f"Die Programmteile konnten nicht geladen werden: {done.stderr.strip()[-300:]}"
        (ENV_DIR / "ready").write_text("ok", encoding="utf-8")
        return ""

    def _make(self, recording: str, name: str) -> str:
        self.busy = "Die Stimme wird aus der Aufnahme erzeugt (einige Minuten) …"
        env = {**os.environ, "OSONE_OWNVOICE_DIR": str(self.dir)}
        done = subprocess.run(  # noqa: S603
            [str(self._python()), str(SOURCE / "make_voice.py"), recording, name],
            cwd=str(SOURCE), env=env, capture_output=True, text=True, timeout=2400, check=False,
        )  # fmt: skip
        last = next((line for line in reversed(done.stdout.strip().splitlines()) if line.startswith("{")), "")
        try:
            result = json.loads(last)
        except ValueError:
            result = {}
        if result.get("ok"):
            return ""
        return str(result.get("message") or f"Die Stimme konnte nicht erzeugt werden: {done.stderr.strip()[-300:]}")

    def _unit_text(self) -> str:
        return (
            "[Unit]\nDescription=OSone own voice (Pocket TTS on 127.0.0.1:8002)\n\n[Service]\n"
            f"WorkingDirectory={SOURCE}\nEnvironment=OSONE_OWNVOICE_DIR={self.dir}\n"
            f"ExecStart={ENV_DIR / '.venv' / 'bin' / 'uvicorn'} server:app --host 127.0.0.1 --port 8002\n"
            "Restart=on-failure\nRestartSec=4\n\n[Install]\nWantedBy=default.target\n"
        )

    def _start(self) -> str:
        """(Re)start the voice's own service and wait until it has loaded the voice."""
        self.busy = "Die Stimme wird geladen …"
        units = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "systemd" / "user"
        try:
            units.mkdir(parents=True, exist_ok=True)
            (units / f"{UNIT}.service").write_text(self._unit_text(), encoding="utf-8")
            subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True, timeout=20, check=False)  # noqa: S603, S607
            # Not started at login: the app starts the services when it opens and stops them when it quits.
            subprocess.run(["systemctl", "--user", "disable", f"{UNIT}.service"], capture_output=True, timeout=20, check=False)  # noqa: S603, S607
            subprocess.run(["systemctl", "--user", "restart", f"{UNIT}.service"], capture_output=True, timeout=40, check=False)  # noqa: S603, S607
        except (OSError, subprocess.SubprocessError) as exc:
            return f"Der Dienst der eigenen Stimme ließ sich nicht starten: {exc}"
        deadline = time.time() + 300
        while time.time() < deadline:
            up = health()
            if up.get("ok") and up.get("loaded"):
                return ""
            if up.get("error"):
                return f"Die Stimme ließ sich nicht laden: {up['error']}"
            time.sleep(2)
        return "Der Dienst der eigenen Stimme antwortet nicht. Protokoll: journalctl --user -u osone-ownvoice"

    def _run(self, recording: str, name: str) -> None:
        try:
            problem = self._prepare() or self._make(recording, name) or self._start()
            self.message = problem or f"„{name}“ ist bereit. Wähle sie oben unter „Stimme von One“."
        except (OSError, subprocess.SubprocessError) as exc:
            self.message = f"Die Stimme konnte nicht erzeugt werden: {exc}"
        finally:
            self.busy = ""

    def remove(self) -> dict[str, Any]:
        """Delete the voice that was made. The recording is not touched."""
        subprocess.run(["systemctl", "--user", "stop", f"{UNIT}.service"], capture_output=True, timeout=40, check=False)  # noqa: S603, S607
        for name in ("voice.safetensors", "voice.part", "meta.json"):
            (self.dir / name).unlink(missing_ok=True)
        self.message = "Die eigene Stimme wurde entfernt. Die Aufnahme selbst wurde nicht angefasst."
        return self.status()


def sample(text: str) -> bytes | None:
    body = json.dumps({"input": text, "response_format": "wav"}).encode()
    req = urllib.request.Request(f"{URL}/v1/audio/speech", data=body, headers={"Content-Type": "application/json"})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310 - fixed local address
            return r.read()
    except (OSError, urllib.error.URLError):
        return None


if __name__ == "__main__":  # the build's check: python -m osone_orchestrator.own_voice <state dir> <recording> <name>
    voice = OwnVoice(Path(sys.argv[1]))
    voice._run(sys.argv[2], sys.argv[3])
    print(json.dumps(voice.status(), ensure_ascii=False))
