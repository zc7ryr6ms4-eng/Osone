"""thisismade MMP-1, the music player on this computer, inside OSone (4.0.0).

The player stays a program of its own and plays the music itself (bit-perfect, OSone never touches the sound). OSone
steers it through the desktop's media-player interface (MPRIS) and reads its library: the Python edition keeps it in
SQLite, the Rust edition in a JSON file. OSone only reads the library; the settings file is written on "Speichern".
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import urllib.parse
from pathlib import Path
from typing import Any

from . import local_apps as L

NAME = "MMP-1"
EDITIONS = (
    {"slug": "mmp-1", "bus": "org.mpris.MediaPlayer2.mmp1", "desktop": "io.github.thisismade.mmp1", "library": "library.db"},
    {"slug": "mmp-1r", "bus": "org.mpris.MediaPlayer2.mmp1r", "desktop": "io.github.thisismade.mmp1r", "library": "library.json"},
)
MISSING = "Der MMP-1 ist auf diesem Rechner nicht installiert. Es gibt ihn auf GitHub: zc7ryr6ms4-eng/thisismade-MMP-1."
MAX_FOLDERS = 40
FORMATS = (("flac", "FLAC"), ("alac", "Apple Lossless"), ("mp3", "MP3 320 kbit/s"), ("mp3v0", "MP3 VBR"), ("aac", "AAC"), ("opus", "Opus"),
           ("ogg", "Ogg Vorbis"), ("wav", "WAV"), ("aiff", "AIFF"), ("wavpack", "WavPack"))  # fmt: skip
SETTINGS = {"locations": [], "auto_covers": True, "covers_to_folder": True, "import_format": "flac", "import_dir": "",
            "import_paranoia": True, "import_cover": True, "import_eject": True, "cd_device": ""}  # fmt: skip
COVER_KEY = re.compile(r"^[0-9a-f]{8,40}\.(jpg|png)$")
VIEWS = ("recent", "artists", "albums", "titles", "genres", "loved", "played", "playlist", "artist", "genre", "album", "search")
PLAYER = "org.mpris.MediaPlayer2.Player"
OBJECT = "/org/mpris/MediaPlayer2"


def _dir(var: str, fallback: str, slug: str) -> Path:
    return Path(os.environ.get(var) or Path.home() / fallback) / slug


def config_file(ed: dict[str, str]) -> Path:
    return _dir("XDG_CONFIG_HOME", ".config", ed["slug"]) / "settings.json"


def library_file(ed: dict[str, str]) -> Path:
    return _dir("XDG_DATA_HOME", ".local/share", ed["slug"]) / ed["library"]


def covers_dir(ed: dict[str, str]) -> Path:
    return _dir("XDG_CACHE_HOME", ".cache", ed["slug"]) / "covers"


def edition() -> dict[str, str] | None:
    """The edition that is meant: the running one, else an installed one (the one with a library first)."""
    for ed in EDITIONS:
        if L._bus_running(ed["bus"]):  # noqa: SLF001
            return ed
    have = [ed for ed in EDITIONS if L.find_desktop_id((ed["desktop"],)) or L.shutil.which(ed["slug"])]
    return next((ed for ed in have if library_file(ed).exists()), have[0] if have else None)


# ---------------------------------------------------------------- the library


def _natural(text: str) -> list[Any]:
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", text.casefold())]


def _sort(text: str) -> list[Any]:
    return _natural(re.sub(r"^(the|der|die|das)\s+", "", text.strip(), flags=re.I))


def read_tracks(ed: dict[str, str]) -> list[dict[str, Any]]:
    path = library_file(ed)
    if not path.exists():
        return []
    if path.suffix == ".json":
        rows = json.loads(path.read_text(encoding="utf-8"))
    else:
        db = sqlite3.connect(f"file:{urllib.parse.quote(str(path))}?mode=ro", uri=True, timeout=3)
        try:
            db.row_factory = sqlite3.Row
            rows = [dict(r) for r in db.execute("SELECT * FROM tracks")]
        finally:
            db.close()
    out = []
    for t in rows:
        if not isinstance(t, dict) or not t.get("path"):
            continue
        artist = t.get("artist") or t.get("albumartist") or "Unbekannter Interpret"
        out.append({**t, "title": t.get("title") or Path(t["path"]).stem, "artist": artist, "albumartist": t.get("albumartist") or artist,
                    "album": t.get("album") or "Unbekanntes Album", "genre": t.get("genre") or "", "year": str(t.get("year") or "")[:4]})  # fmt: skip
    return out


def album_key(t: dict[str, Any]) -> str:
    return f"{t['albumartist'].casefold()}\x1f{t['album'].casefold()}"


def _in_album(t: dict[str, Any]) -> tuple[Any, ...]:
    return (t.get("disc") or 1, t.get("track") or 0, _natural(t["path"]))


def albums(tracks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for t in tracks:
        g = groups.setdefault(album_key(t), {"key": album_key(t), "album": t["album"], "artist": t["albumartist"], "year": "", "cover": "",
                                             "added": 0.0, "count": 0})  # fmt: skip
        g["year"] = g["year"] or t["year"]
        g["cover"] = g["cover"] or t.get("cover") or ""
        g["added"] = max(g["added"], float(t.get("added") or 0))
        g["count"] += 1
    return sorted(groups.values(), key=lambda g: (_sort(g["artist"]), _sort(g["album"])))


def describe(t: dict[str, Any]) -> str:
    """"96 kHz · 24 bit · FLAC", the way the player's own display puts it."""
    rate, bits = int(t.get("samplerate") or 0), int(t.get("bits") or 0)
    parts = [f"{rate / 1000:g} kHz" if rate else "", f"{bits} bit" if bits else (f"{int(t['bitrate']) // 1000 or t['bitrate']} kbps" if t.get("bitrate") else "")]
    return " · ".join(p for p in [*parts, Path(t["path"]).suffix[1:].upper()] if p)


def _row(t: dict[str, Any]) -> dict[str, Any]:
    return {"title": t["title"], "artist": t["artist"], "album": t["album"], "album_key": album_key(t), "track": int(t.get("track") or 0),
            "duration": float(t.get("duration") or 0), "cover": t.get("cover") or "", "loved": bool(t.get("loved")), "format": describe(t)}  # fmt: skip


class Mmp1:
    def __init__(self, state_dir: Path) -> None:
        self.prefs_file = Path(state_dir) / "music.json"
        self.queue_file = Path(state_dir) / "mmp1-queue.m3u8"
        self._kept: tuple[str, float, list[dict[str, Any]]] | None = None
        self._loud: float | None = None

    # ---- what OSone itself remembers
    def prefs(self) -> dict[str, Any]:
        out: dict[str, Any] = {"player": "", "mini": True, "duck": False}
        try:
            got = json.loads(self.prefs_file.read_text())
            out.update({k: got[k] for k in out if k in got})
        except (OSError, ValueError, AttributeError):
            pass
        return out

    def save_prefs(self, **changes: Any) -> dict[str, Any]:
        now = self.prefs()
        if changes.get("player") in ("mmp1", "spotify"):
            now["player"] = changes["player"]
        now.update({k: bool(changes[k]) for k in ("mini", "duck") if changes.get(k) is not None})
        self.prefs_file.parent.mkdir(parents=True, exist_ok=True)
        self.prefs_file.write_text(json.dumps(now))
        return now

    def preferred(self) -> str:
        """Which player "Spiel Musik" means: the chosen one; without a choice the MMP-1 when it is installed."""
        return self.prefs()["player"] or ("mmp1" if edition() else "spotify")

    # ---- library
    def tracks(self) -> list[dict[str, Any]]:
        ed = edition()
        if ed is None:
            return []
        path = library_file(ed)
        try:
            stamp = max(p.stat().st_mtime for p in (path, path.with_name(path.name + "-wal")) if p.exists())
        except ValueError:
            return []
        if self._kept and self._kept[0] == str(path) and self._kept[1] == stamp:
            return self._kept[2]
        found = read_tracks(ed)
        self._kept = (str(path), stamp, found)
        return found

    def playlists(self) -> dict[str, list[str]]:
        ed = edition()
        lists = self.settings_of(ed).get("playlists") if ed else None
        return {str(k): [str(p) for p in v] for k, v in lists.items() if isinstance(v, list)} if isinstance(lists, dict) else {}

    def select(self, view: str, arg: str = "") -> list[dict[str, Any]]:
        """The tracks a view stands for, in the order they are shown and played."""
        have = self.tracks()
        by_album = lambda t: (_sort(t["albumartist"]), _sort(t["album"]), *_in_album(t))  # noqa: E731
        if view == "album":
            return sorted((t for t in have if album_key(t) == arg), key=_in_album)
        if view == "artist":
            return sorted((t for t in have if arg.casefold() in (t["albumartist"].casefold(), t["artist"].casefold())), key=by_album)
        if view == "genre":
            return sorted((t for t in have if t["genre"].casefold() == arg.casefold()), key=by_album)
        if view == "loved":
            return sorted((t for t in have if t.get("loved")), key=by_album)
        if view == "played":
            return sorted((t for t in have if t.get("plays")), key=lambda t: -int(t.get("plays") or 0))[:200]
        if view == "playlist":
            index = {t["path"]: t for t in have}
            return [index[p] for p in self.playlists().get(arg, []) if p in index]
        if view == "search":
            words = arg.casefold().split()
            return sorted((t for t in have if words and all(w in f"{t['title']} {t['artist']} {t['albumartist']} {t['album']}".casefold() for w in words)), key=by_album)
        return sorted(have, key=lambda t: (_sort(t["title"]), _sort(t["artist"])))

    def library(self, view: str, arg: str = "", limit: int = 600) -> dict[str, Any]:
        if view not in VIEWS:
            return {"ok": False, "message": "Diese Ansicht gibt es nicht."}
        have = self.tracks()
        out: dict[str, Any] = {"ok": True, "installed": edition() is not None, "message": "" if edition() else MISSING, "total": len(have),
                               "playlists": sorted(self.playlists(), key=_sort)}  # fmt: skip
        if view in ("albums", "recent"):
            found = albums(have)
            if view == "recent":
                found = sorted(found, key=lambda g: -g["added"])[:60]
            return {**out, "albums": found[:3000]}
        if view in ("artists", "genres"):
            field = "albumartist" if view == "artists" else "genre"
            names: dict[str, dict[str, Any]] = {}
            for t in have:
                if t[field]:
                    names.setdefault(t[field].casefold(), {"name": t[field], "count": 0})["count"] += 1
            return {**out, "names": sorted(names.values(), key=lambda n: _sort(n["name"]))}
        rows = self.select(view, arg)
        if view == "search":
            out["albums"] = albums(rows)[:60]
        return {**out, "tracks": [_row(t) for t in rows[:limit]], "more": max(0, len(rows) - limit)}

    def cover(self, key: str) -> Path | None:
        ed = edition()
        if ed is None or not COVER_KEY.match(key):
            return None
        path = covers_dir(ed) / key
        return path if path.is_file() else None

    # ---- the player
    def _call(self, ed: dict[str, str], method: str, *args: str, iface: str = PLAYER) -> bool:
        return L._gdbus("--dest", ed["bus"], "--object-path", OBJECT, "--method", f"{iface}.{method}", *args)[0]  # noqa: SLF001

    def _props(self, ed: dict[str, str]) -> str:
        ok, out = L._gdbus("--dest", ed["bus"], "--object-path", OBJECT, "--method", "org.freedesktop.DBus.Properties.GetAll", PLAYER)  # noqa: SLF001
        return out if ok else ""

    def _set(self, ed: dict[str, str], prop: str, value: str) -> bool:
        return self._call(ed, "Set", PLAYER, prop, value, iface="org.freedesktop.DBus.Properties")

    def status(self) -> dict[str, Any]:
        ed = edition()
        out: dict[str, Any] = {"player": NAME, "installed": ed is not None, "running": False, "state": "", "title": "", "artist": "", "album": "",
                               "track": 0, "total": 0, "position": 0.0, "length": 0.0, "shuffle": False, "repeat": "None", "cover": "",
                               "format": "", "bit_perfect": False, "volume": 100, "loved": False}  # fmt: skip
        if ed is None or not L._bus_running(ed["bus"]):  # noqa: SLF001
            return out
        return {**out, "running": True, **self.parse(self._props(ed))}

    def parse(self, text: str) -> dict[str, Any]:
        """gdbus's printed properties as plain values; what MPRIS does not say comes from the library."""

        def word(key: str) -> str:
            m = re.search(rf"'{key}': <'([^']*)'>", text)
            return m.group(1) if m else ""

        def number(key: str) -> float:
            m = re.search(rf"'{re.escape(key)}': <(?:u?int\d+ |double )?(-?[\d.]+(?:e[+-]?\d+)?)>", text)
            return float(m.group(1)) if m else 0.0

        meta = L.parse_metadata(text)
        m = re.search(r"'xesam:url': <(['\"])(.*?)\1>", text)
        path = urllib.parse.unquote(urllib.parse.urlsplit(m.group(2)).path) if m else ""
        t = next((t for t in self.tracks() if t["path"] == path), None) if path else None
        volume = number("Volume")
        return {**meta, "state": {"Playing": "playing", "Paused": "paused"}.get(word("PlaybackStatus"), "stopped"),
                "repeat": word("LoopStatus") or "None", "shuffle": "'Shuffle': <true>" in text,
                "position": number("Position") / 1e6, "length": number("mpris:length") / 1e6, "volume": round(volume * 100),
                "bit_perfect": round(volume, 3) == 1.0 and round(number("Rate") or 1.0, 3) == 1.0,
                "track": int(number("xesam:trackNumber")) or int((t or {}).get("track") or 0),
                "total": sum(1 for o in self.tracks() if album_key(o) == album_key(t)) if t else 0,
                "cover": (t or {}).get("cover") or "", "format": describe(t) if t else "", "loved": bool((t or {}).get("loved"))}  # fmt: skip

    def start(self) -> dict[str, str] | None:
        """The running player; started first when it is not. Returns None when that did not work."""
        ed = edition()
        if ed is None:
            return None
        if L._bus_running(ed["bus"]):  # noqa: SLF001
            return ed
        if not L.launch_app(L.find_desktop_id((ed["desktop"],)), ed["slug"]):
            return None
        for _ in range(50):
            time.sleep(0.3)
            if L._bus_running(ed["bus"]):  # noqa: SLF001
                time.sleep(0.8)  # it still puts its last queue back
                return ed
        return None

    def action(self, action: str, value: float = 0.0) -> dict[str, Any]:
        def said(ok: bool, message: str) -> dict[str, Any]:
            return {"ok": ok, "message": message, **self.status()}

        if edition() is None:
            return said(False, MISSING)
        if action not in (*L.MUSIC_ACTIONS, "open", "seek", "shuffle", "repeat"):
            return said(False, f"Unbekannte Aktion: {action}")
        if action in ("pause", "stop", "seek") and not self.status()["running"]:
            return said(True, "Der MMP-1 läuft gerade nicht.")
        ed = self.start()
        if ed is None:
            return said(False, "Der MMP-1 ließ sich nicht starten.")
        if action == "open":
            self._call(ed, "Raise", iface="org.mpris.MediaPlayer2")
            return said(True, "Der MMP-1 ist geöffnet.")
        if action == "seek":
            m = re.search(r"'mpris:trackid': <objectpath '([^']+)'>", self._props(ed))
            ok = bool(m) and self._call(ed, "SetPosition", m.group(1), str(int(max(0.0, value) * 1e6)))
            return said(ok, "" if ok else "Es läuft kein Titel.")
        now = self.status()
        if action == "shuffle":
            return said(self._set(ed, "Shuffle", "<false>" if now["shuffle"] else "<true>"), "")
        if action == "repeat":
            nxt = {"None": "Playlist", "Playlist": "Track"}.get(now["repeat"], "None")
            return said(self._set(ed, "LoopStatus", f"<'{nxt}'>"), "")
        if action in ("play", "toggle") and not now["title"]:
            return self.play("recent")  # nothing in its queue yet: the album added last
        ok = self._call(ed, L.MUSIC_ACTIONS[action])
        time.sleep(0.2)
        words = {"play": "Musik läuft.", "pause": "Musik pausiert.", "toggle": "Umgeschaltet.", "next": "Nächstes Stück.",
                 "previous": "Vorheriges Stück.", "stop": "Musik gestoppt."}  # fmt: skip
        return said(ok, words[action] if ok else "Der MMP-1 hat den Befehl nicht angenommen.")

    def play(self, view: str, arg: str = "", index: int = 0) -> dict[str, Any]:
        """Play what a view shows, beginning with the chosen title; what stands before it comes at the end."""
        if view in ("albums", "recent"):
            newest = max(albums(self.tracks()), key=lambda g: g["added"], default=None)
            view, arg = "album", newest["key"] if newest else ""
        rows = [t for t in self.select(view, arg)[:2000] if "\n" not in t["path"]]
        if not rows:
            return {"ok": False, "message": MISSING if edition() is None else "Hier ist keine Musik.", **self.status()}
        index = min(max(0, index), len(rows) - 1)
        ed = self.start()
        if ed is None:
            return {"ok": False, "message": "Der MMP-1 ließ sich nicht starten.", **self.status()}
        self.queue_file.parent.mkdir(parents=True, exist_ok=True)
        self.queue_file.write_text("#EXTM3U\n" + "\n".join(t["path"] for t in [*rows[index:], *rows[:index]]) + "\n", encoding="utf-8")
        ok = self._call(ed, "OpenUri", self.queue_file.as_uri())
        time.sleep(0.4)
        return {"ok": ok, "message": f"{rows[index]['artist']}: {rows[index]['title']}" if ok else "Der MMP-1 hat den Befehl nicht angenommen.", **self.status()}

    def duck(self, on: bool) -> dict[str, Any]:
        """Quieter while One speaks. The level from before comes back, so the player is bit-perfect again."""
        ed = edition()
        if ed is None or not L._bus_running(ed["bus"]):  # noqa: SLF001
            self._loud = None
            return {"ok": True}
        if on and self._loud is None and self.status()["state"] == "playing":
            self._loud = self.status()["volume"] / 100
            self._set(ed, "Volume", f"<{self._loud * 0.3:.3f}>")
        elif not on and self._loud is not None:
            self._set(ed, "Volume", f"<{self._loud:.3f}>")
            self._loud = None
        return {"ok": True}

    # ---- its settings
    @staticmethod
    def settings_of(ed: dict[str, str]) -> dict[str, Any]:
        try:
            got = json.loads(config_file(ed).read_text(encoding="utf-8"))
            return got if isinstance(got, dict) else {}
        except (OSError, ValueError):
            return {}

    def settings(self) -> dict[str, Any]:
        ed = edition()
        have = self.settings_of(ed) if ed else {}
        values = {k: have.get(k, v) for k, v in SETTINGS.items()}
        paths = [t["path"] for t in self.tracks()]
        folders = [{"path": p, "count": sum(1 for q in paths if q.startswith(p.rstrip("/") + "/")), "there": Path(p).is_dir()} for p in values["locations"]]
        return {"ok": True, "installed": ed is not None, "message": "" if ed else MISSING, "settings": values, "folders": folders,
                "max": MAX_FOLDERS, "formats": [{"id": i, "name": n} for i, n in FORMATS], "prefs": {**self.prefs(), "player": self.preferred()},
                "running": bool(ed and L._bus_running(ed["bus"]))}  # noqa: SLF001  # fmt: skip

    def save_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        """Write the player's settings file. It keeps its settings in memory and writes them when it ends, so it is
        asked to end first; with the next title it is there again."""
        ed = edition()
        if ed is None:
            return {**self.settings(), "ok": False}
        new: dict[str, Any] = {}
        for key, before in SETTINGS.items():
            if key not in changes:
                continue
            value = changes[key]
            if isinstance(before, bool):
                new[key] = bool(value)
            elif key == "locations":
                folders = [os.path.abspath(os.path.expanduser(str(p).strip())) for p in value if str(p).strip()]
                wrong = next((p for p in folders if not Path(p).is_dir() and p not in self.settings_of(ed).get("locations", [])), None)
                if wrong:
                    return {**self.settings(), "ok": False, "message": f"Den Ordner {wrong} gibt es nicht."}
                new[key] = list(dict.fromkeys(folders))[:MAX_FOLDERS]
            elif key == "import_format":
                if value not in dict(FORMATS):
                    return {**self.settings(), "ok": False, "message": "Dieses Format kennt der MMP-1 nicht."}
                new[key] = value
            else:
                text = str(value).strip()
                if key == "import_dir" and text:
                    text = os.path.abspath(os.path.expanduser(text))
                    if not Path(text).is_dir():
                        return {**self.settings(), "ok": False, "message": f"Den Ordner {text} gibt es nicht."}
                new[key] = text
        ended = False
        if L._bus_running(ed["bus"]):  # noqa: SLF001
            self._call(ed, "Quit", iface="org.mpris.MediaPlayer2")
            for _ in range(30):
                time.sleep(0.2)
                if not L._bus_running(ed["bus"]):  # noqa: SLF001
                    ended = True
                    break
            if not ended:
                return {**self.settings(), "ok": False, "message": "Der MMP-1 ließ sich nicht beenden. Bitte schließ ihn und speichere noch einmal."}
            time.sleep(0.5)  # it writes its own settings last
        path = config_file(ed)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".osone")
        tmp.write_text(json.dumps({**self.settings_of(ed), **new}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
        note = "Gespeichert. Der MMP-1 wurde dafür beendet und startet wieder, sobald du etwas abspielst." if ended else "Gespeichert."
        return {**self.settings(), "ok": True, "message": note}

    def rescan(self) -> dict[str, Any]:
        """The player reads its folders anew each time it starts."""
        ed = edition()
        if ed is None:
            return {"ok": False, "message": MISSING}
        if L._bus_running(ed["bus"]):  # noqa: SLF001
            self._call(ed, "Quit", iface="org.mpris.MediaPlayer2")
            for _ in range(30):
                time.sleep(0.2)
                if not L._bus_running(ed["bus"]):  # noqa: SLF001
                    break
        ok = self.start() is not None
        return {"ok": ok, "message": "Der MMP-1 liest deine Musikordner neu ein." if ok else "Der MMP-1 ließ sich nicht starten."}
