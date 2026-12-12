"""Muse von Meta (since 1.5.1): the switch for the tab that shows muse.ai inside OSone.

Muse is Meta's assistant. It runs at Meta. OSone shows its own page, muse.ai, in a web view with a store of its
own, the way Meine Lieferungen shows the shops' pages: the person signs in there themselves, OSone never sees or
keeps a password and reads nothing from the page. Muse gets no access to this computer.

Muse is off until the person switches it on in Einstellungen → KI. While it is off there is no tab, no page of
Meta is loaded, and One does not mention it. What is kept here is only the switch, whether the tab stands in the
bar, and whether the page may use the microphone (off unless they allow it).

1.5.0 reached Muse through Meta's Muse Gadget SDK and a second package, osone-muse. That is gone: no token, no
pairing, no service, and nothing Muse could run on this computer.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

HOME_PAGE = "https://muse.ai/"


class MuseStore:
    """~/.osone/muse.json: the switch, the tab in the bar, the microphone for the page. Nothing else."""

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
        return {
            "enabled": data.get("enabled") is True,
            "show_tab": data.get("show_tab") is not False,
            "mic": data.get("mic") is True,
            "page": HOME_PAGE,
        }

    def patch(self, *, enabled: bool | None = None, show_tab: bool | None = None, mic: bool | None = None) -> dict[str, Any]:
        with self._lock:
            data = self.read()
            if enabled is not None:
                data["enabled"] = enabled
            if show_tab is not None:
                data["show_tab"] = show_tab
            if mic is not None:
                data["mic"] = mic
            # What 1.5.0 kept here (the side chat, the last questions) is dropped with the first write.
            kept = {key: data[key] for key in ("enabled", "show_tab", "mic")}
            self._file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._file.with_suffix(".tmp")
            tmp.write_text(json.dumps(kept, indent=1), encoding="utf-8")
            os.replace(tmp, self._file)
            return self.read()
