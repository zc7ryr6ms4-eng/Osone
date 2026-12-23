"""The MMP-1 in OSone: its library, its display and its settings, without the program itself."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from osone_orchestrator import mmp1 as P

SCHEMA = """CREATE TABLE tracks (path TEXT PRIMARY KEY, mtime REAL, size INTEGER, title TEXT, artist TEXT, albumartist TEXT, album TEXT, track INTEGER,
 disc INTEGER, year TEXT, genre TEXT, composer TEXT, duration REAL, codec TEXT, bitrate INTEGER, samplerate INTEGER, bits INTEGER, cover TEXT, added REAL,
 plays INTEGER DEFAULT 0, lastplayed REAL DEFAULT 0, loved INTEGER DEFAULT 0)"""

GETALL = """({'PlaybackStatus': <'Playing'>, 'LoopStatus': <'None'>, 'Rate': <1.0>, 'Shuffle': <false>, 'Metadata': <{'mpris:trackid': <objectpath '/io/github/thisismade/mmp1/track/1'>, 'mpris:length': <int64 233000000>, 'xesam:title': <'Nachtzug nach Süden'>, 'xesam:artist': <['Mara Linden']>, 'xesam:album': <'Nachtzug'>, 'xesam:url': <'file:///musik/Nachtzug/2%20S%C3%BCden.flac'>, 'xesam:trackNumber': <2>}>, 'Volume': <1.0>, 'Position': <int64 48500000>},)"""


def rows():
    for n, (title, name) in enumerate((("Bahnsteig 9", "1 Bahnsteig"), ("Nachtzug nach Süden", "2 Süden"), ("Regen", "10 Regen")), 1):
        yield {"path": f"/musik/Nachtzug/{name}.flac", "title": title, "artist": "Mara Linden", "albumartist": "Mara Linden", "album": "Nachtzug", "track": n, "disc": 1,
               "year": "2024-01-02", "genre": "Pop", "duration": 233.0, "bitrate": 900000, "samplerate": 96000, "bits": 24, "cover": "ab" * 10 + ".jpg", "added": 5.0,
               "plays": n, "loved": n == 2}  # fmt: skip
    yield {"path": "/musik/lose.mp3", "title": None, "artist": "Der Zweite", "albumartist": None, "album": None, "track": None, "disc": None, "year": None, "genre": None,
           "duration": 60.0, "bitrate": 320000, "samplerate": 44100, "bits": 0, "cover": None, "added": 9.0, "plays": 0, "loved": 0}  # fmt: skip


@pytest.fixture(params=["mmp-1", "mmp-1r"])
def desk(request, tmp_path, monkeypatch):
    for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(var, str(tmp_path / sub))
    ed = next(e for e in P.EDITIONS if e["slug"] == request.param)
    lib = P.library_file(ed)
    lib.parent.mkdir(parents=True)
    if lib.suffix == ".db":
        db = sqlite3.connect(lib)
        db.execute(SCHEMA)
        for r in rows():
            db.execute(f"INSERT INTO tracks ({','.join(r)}) VALUES ({','.join('?' * len(r))})", list(r.values()))
        db.commit()
        db.close()
    else:
        lib.write_text(json.dumps([{k: v for k, v in r.items() if v is not None} for r in rows()]))
    d = P.Mmp1(tmp_path / "state")
    d.ed, d.calls, d.up, d.answer = ed, [], [False], [GETALL]
    monkeypatch.setattr(P.L, "find_desktop_id", lambda ids: ids[0] if ids[0] == ed["desktop"] else None)
    monkeypatch.setattr(P.L, "_bus_running", lambda name: d.up[0] and name == ed["bus"])
    monkeypatch.setattr(P.L, "launch_app", lambda ident, command=None: d.calls.append(("start", ident)) or d.up.__setitem__(0, True) or True)
    monkeypatch.setattr(P.time, "sleep", lambda s: None)

    def gdbus(*args, timeout=3.0):
        method, rest = args[5].rpartition(".")[2], args[6:]
        if method == "GetAll":
            return True, d.answer[0]
        d.calls.append((method, *rest))
        if method == "Quit":
            d.up[0] = False
        return True, "()"

    monkeypatch.setattr(P.L, "_gdbus", gdbus)
    return d


def test_the_library_of_both_editions(desk):
    got = desk.library("albums")
    assert [(a["artist"], a["album"], a["count"], a["year"]) for a in got["albums"]] == [("Mara Linden", "Nachtzug", 3, "2024"), ("Der Zweite", "Unbekanntes Album", 1, "")]
    assert desk.library("recent")["albums"][0]["artist"] == "Der Zweite" and got["total"] == 4
    tracks = desk.library("album", got["albums"][0]["key"])["tracks"]
    assert [t["title"] for t in tracks] == ["Bahnsteig 9", "Nachtzug nach Süden", "Regen"] and tracks[0]["format"] == "96 kHz · 24 bit · FLAC"
    assert [t["title"] for t in desk.library("loved")["tracks"]] == ["Nachtzug nach Süden"]
    assert desk.library("played")["tracks"][0]["title"] == "Regen"
    assert desk.library("search", "linden süd")["tracks"][0]["title"] == "Nachtzug nach Süden" and desk.library("search", "")["tracks"] == []
    assert [n["name"] for n in desk.library("genres")["names"]] == ["Pop"] and desk.library("titles")["tracks"][-1]["title"] == "Regen"
    assert "path" not in json.dumps(got)


def test_what_the_display_shows(desk):
    assert desk.status()["running"] is False
    desk.up[0] = True
    now = desk.status()
    assert (now["state"], now["title"], now["artist"], now["track"], now["total"]) == ("playing", "Nachtzug nach Süden", "Mara Linden", 2, 3)
    assert (now["position"], now["length"], now["bit_perfect"], now["format"], now["loved"]) == (48.5, 233.0, True, "96 kHz · 24 bit · FLAC", True)
    desk.answer[0] = GETALL.replace("'Volume': <1.0>", "'Volume': <0.29999999999999999>")
    assert desk.status()["bit_perfect"] is False and desk.status()["volume"] == 30


def test_playing_an_album_from_a_chosen_title(desk):
    key = desk.library("albums")["albums"][0]["key"]
    out = desk.play("album", key, 1)
    assert out["ok"] and out["message"] == "Mara Linden: Nachtzug nach Süden"
    assert desk.calls == [("start", desk.ed["desktop"]), ("OpenUri", desk.queue_file.as_uri())]
    assert [Path(p).name for p in desk.queue_file.read_text().splitlines()[1:]] == ["2 Süden.flac", "10 Regen.flac", "1 Bahnsteig.flac"]
    assert desk.play("album", "gibt es nicht")["ok"] is False


def test_the_keys(desk):
    assert desk.action("pause")["message"] == "Der MMP-1 läuft gerade nicht." and desk.calls == []
    assert desk.action("tanzen")["ok"] is False
    desk.up[0] = True
    desk.action("next")
    desk.action("seek", 100)
    desk.action("shuffle")
    desk.action("repeat")
    assert desk.calls == [("Next",), ("SetPosition", "/io/github/thisismade/mmp1/track/1", "100000000"), ("Set", P.PLAYER, "Shuffle", "<true>"), ("Set", P.PLAYER, "LoopStatus", "<'Playlist'>")]


def test_quieter_while_one_speaks_and_back_to_exactly_what_it_was(desk):
    desk.up[0] = True
    desk.duck(True)
    desk.duck(True)
    desk.duck(False)
    desk.duck(False)
    assert [c[-1] for c in desk.calls] == ["<0.300>", "<1.000>"]


def test_settings_end_the_player_first_and_keep_what_osone_does_not_know(desk, tmp_path):
    folder = tmp_path / "Musik"
    folder.mkdir()
    file = P.config_file(desk.ed)
    file.parent.mkdir(parents=True)
    file.write_text(json.dumps({"playlists": {"Abends": ["/musik/lose.mp3", "/weg.mp3"]}, "volume": 100, "locations": []}))
    assert [t["title"] for t in desk.library("playlist", "Abends")["tracks"]] == ["lose"]
    desk.up[0] = True
    out = desk.save_settings({"locations": [str(folder), str(folder)], "auto_covers": False, "volume": 3})
    assert out["ok"] and "beendet" in out["message"] and desk.calls == [("Quit",)]
    stored = json.loads(file.read_text())
    assert stored["locations"] == [str(folder)] and stored["auto_covers"] is False and stored["volume"] == 100 and stored["playlists"]
    assert desk.save_settings({"locations": ["/gibt/es/nicht"]})["ok"] is False and desk.save_settings({"import_format": "8-Spur"})["ok"] is False


def test_which_player_is_meant(desk, monkeypatch):
    assert desk.preferred() == "mmp1" and desk.save_prefs(player="spotify", duck=True)["duck"] is True and desk.preferred() == "spotify"
    assert desk.cover("../../etc/passwd") is None and desk.cover("ab" * 10 + ".jpg") is None
