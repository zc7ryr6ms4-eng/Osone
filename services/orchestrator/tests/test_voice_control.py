"""0.9.2: everything One needs to run the program by voice: weather, tabs, memory editing, lessons, activity."""

from __future__ import annotations

import importlib
import json

import pytest
from fastapi.testclient import TestClient

FORECAST = json.dumps(
    {
        "current": {"temperature_2m": 7.2, "apparent_temperature": 4.1, "relative_humidity_2m": 80, "precipitation": 0.4, "weather_code": 61, "wind_speed_10m": 15, "wind_gusts_10m": 30},
        "daily": {
            "time": ["2026-12-04", "2026-12-05"],
            "weather_code": [61, 3],
            "temperature_2m_max": [8, 6],
            "temperature_2m_min": [3, 1],
            "precipitation_sum": [4.2, 0],
            "precipitation_probability_max": [90, 20],
            "wind_speed_10m_max": [25, 12],
            "sunrise": ["2026-12-04T08:15", "2026-12-05T08:16"],
            "sunset": ["2026-12-04T16:28", "2026-12-05T16:27"],
        },
    }
)


@pytest.fixture
def app_module(tmp_path, monkeypatch):
    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "devkey")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "devsecret-devsecret-devsecret-devsecret")
    monkeypatch.setenv("OSONE_REGULAR_CHECKS", "0")
    monkeypatch.setenv("OSONE_OFFICE_AUTOSTART", "0")
    import osone_orchestrator.app as app_module

    return importlib.reload(app_module)


@pytest.fixture
def client(app_module):
    return TestClient(app_module.app, headers={"Authorization": "Bearer test-token"})


def test_weather_for_the_chosen_place_and_for_a_named_one(app_module, client, monkeypatch):
    asked = []

    def fake_get(url, timeout=15.0):
        asked.append(url)
        if "geocoding" in url:
            if "Nirgendwo" in url:
                return url, "application/json", "{}"
            return url, "application/json", json.dumps({"results": [{"name": "Köln", "country": "Deutschland", "latitude": 50.94, "longitude": 6.96}]})
        return url, "application/json", FORECAST

    monkeypatch.setattr(app_module.web, "_get", fake_get)
    assert "noch kein Ort" in client.get("/osone/local/weather").json()["message"] and not asked  # 4.1.0: none set in advance
    client.put("/osone/local/weather/place", json={"name": "Bergheim", "country": "Deutschland", "latitude": 50.955, "longitude": 6.64})
    home = client.get("/osone/local/weather").json()
    assert home["ok"] and home["place"]["name"] == "Bergheim" and "latitude=50.955" in asked[-1]
    assert home["now"] == {"word": "leichter Regen", "temperature": 7.2, "feels": 4.1, "humidity": 80, "rain_mm": 0.4, "wind": 15, "gusts": 30}
    assert home["days"][1] == {"date": "2026-12-05", "word": "bedeckt", "max": 6, "min": 1, "rain_mm": 0, "rain_chance": 20, "wind": 12, "sunrise": "08:16", "sunset": "16:27"}

    assert client.put("/osone/local/weather/place", json={"name": "Aachen", "country": "Deutschland", "latitude": 50.78, "longitude": 6.08}).json()["ok"]
    assert client.get("/osone/local/weather").json()["place"]["name"] == "Aachen" and "latitude=50.78" in asked[-1]
    assert client.put("/osone/local/weather/place", json={"name": " ", "latitude": 1, "longitude": 1}).status_code == 400
    assert client.put("/osone/local/weather/place", json={"name": "X", "latitude": 99, "longitude": 1}).status_code == 400

    named = client.get("/osone/local/weather", params={"place": "Köln"}).json()
    assert named["place"]["name"] == "Köln" and "latitude=50.94" in asked[-1]
    assert client.get("/osone/local/weather", params={"place": "Nirgendwo"}).json()["ok"] is False

    tries = []

    def flaky(url, timeout=15.0):
        tries.append(url)
        if len(tries) == 1:
            raise OSError("handshake timed out")
        return url, "application/json", FORECAST

    monkeypatch.setattr(app_module.web, "_get", flaky)
    assert client.get("/osone/local/weather").json()["ok"] and len(tries) == 2  # one dropped connection is tried again

    def offline(url, timeout=15.0):
        raise OSError("offline")

    monkeypatch.setattr(app_module.web, "_get", offline)
    down = client.get("/osone/local/weather").json()
    assert down["ok"] is False and "nicht erreichbar" in down["message"]


def test_one_can_open_and_read_every_tab(app_module, client, monkeypatch):
    client.put("/osone/local/weather/place", json={"name": "Aachen", "country": "Deutschland", "latitude": 50.78, "longitude": 6.08})
    sent = []

    async def record(message=None):
        if message:
            sent.append(message)

    monkeypatch.setattr(app_module.hub, "broadcast", record)
    monkeypatch.setattr(app_module.local_apps, "read_calendar", lambda days: {"available": True, "items": [{"title": "Zahnarzt", "start": "2026-12-04T10:00:00+01:00", "all_day": False, "location": "Köln"}]})
    monkeypatch.setattr(app_module.local_apps, "fetch_inbox", lambda cfg, limit: {"ok": True, "unread": 1, "items": [{"from": "Anna", "subject": "Hallo", "date": "2026-12-03T09:00:00+01:00", "unread": True}]})
    monkeypatch.setattr(app_module.local_apps, "inbox_tiles", lambda items: [])
    monkeypatch.setattr(app_module.local_apps, "list_photos", lambda folder: {"ok": True, "folder": str(folder), "items": [{"name": "a.jpg", "album": "Urlaub"}]})
    monkeypatch.setattr(app_module.program_store, "scan", lambda: [{"id": "firefox", "name": "Firefox", "group": "browser", "new": False}])
    monkeypatch.setattr(app_module.local_apps, "music_status", lambda: {"running": False, "artist": "", "title": ""})
    monkeypatch.setattr(app_module.office, "list_files", lambda folder: [{"name": "Brief.docx", "type": "text", "modified": "2026-12-01T10:00:00"}])
    monkeypatch.setattr(app_module.web, "_get", lambda url, timeout=15.0: (url, "application/json", FORECAST))
    client.post("/osone/memories", json={"category": "people", "summary": "Mein Hund heißt Bello"})

    for spoken, key in [("Dein Tag", "tag"), ("kalender", "tag"), ("Reiter Gedächtnis", "gedaechtnis"), ("Deine Photos", "photos"), ("office", "office"), ("Post", "post")]:
        got = client.post("/osone/local/tab", json={"tab": spoken}).json()
        assert got["ok"] and got["tab"] == key, spoken
    assert {"type": "tab", "tab": "day"} in sent and {"type": "tab", "tab": "office"} in sent and {"type": "tab", "tab": ""} in sent
    assert app_module.hub.active_surface == "inbox_cascade"
    unknown = client.post("/osone/local/tab", json={"tab": "Keller"}).json()
    assert unknown["ok"] is False and "Dein Tag" in unknown["tabs"]

    wanted = {"tag": "Zahnarzt", "wetter": "leichter Regen", "post": "Anna", "gedaechtnis": "Bello", "schwarm": "Bello", "photos": "Urlaub", "apps": "Firefox", "office": "Brief.docx"}
    for key, needle in wanted.items():
        read = client.get("/osone/local/tab/read", params={"tab": key}).json()
        assert read["ok"] and needle in read["text"], (key, read)
    for key in app_module.TABS:  # no tab is out of reach
        assert client.get("/osone/local/tab/read", params={"tab": key}).json()["ok"], key
    assert set(app_module.TABS) == set(app_module.TAB_LABELS)

    monkeypatch.setattr(app_module.local_apps, "start_program", lambda ident: {"ok": True, "message": f"{ident} wird geöffnet."})
    # "Deine Messages" starts Whatsie when it is installed and says how to get it when it is not.
    missing = client.post("/osone/local/tab", json={"tab": "Deine Messages"}).json()
    assert missing["ok"] is False and missing["tab"] == "messages" and "snap install whatsie" in missing["message"]
    with_whatsie = [{"id": "whatsie_whatsie", "name": "WhatSie", "group": "tools", "new": False}]
    monkeypatch.setattr(app_module.program_store, "scan", lambda: with_whatsie)
    for spoken in ("Deine Messages", "whatsapp", "Reiter Whatsie"):
        opened = client.post("/osone/local/tab", json={"tab": spoken}).json()
        assert opened == {"ok": True, "message": "whatsie_whatsie wird geöffnet.", "tab": "messages", "label": "Deine Messages"}, spoken
    # "Spotify" opens the Spotify program and passes on what it said.
    asked = []
    monkeypatch.setattr(app_module.local_apps, "music", lambda action: asked.append(action) or {"ok": True, "message": "Spotify ist geöffnet.", "running": True})
    for spoken in ("Spotify", "Reiter Spotify", "spotify"):
        assert client.post("/osone/local/tab", json={"tab": spoken}).json() == {"ok": True, "message": "Spotify ist geöffnet.", "tab": "spotify", "label": "Spotify"}
    assert asked == ["open"] * 3
    monkeypatch.setattr(app_module.local_apps, "music", lambda action: {"ok": False, "message": "Spotify ist auf diesem Rechner nicht installiert."})
    assert client.post("/osone/local/tab", json={"tab": "spotify"}).json()["ok"] is False
    monkeypatch.setattr(app_module.local_apps, "music_status", lambda: {"running": True, "artist": "Nils Frahm", "title": "Says"})
    assert "Nils Frahm – Says" in client.get("/osone/local/tab/read", params={"tab": "spotify"}).json()["text"]
    # 4.0.0: the MMP-1 and MAIL-1 are pages of the window.
    for spoken, key, shown in (("Meine Musik", "musik", "music"), ("mail eins", "mail1", "mail1")):
        assert client.post("/osone/local/tab", json={"tab": spoken}).json()["tab"] == key and sent[-1] == {"type": "tab", "tab": shown}
    monkeypatch.setattr(app_module.program_store, "scan", lambda: [{"id": "firefox", "name": "Firefox", "group": "browser", "new": False}])
    assert client.post("/osone/local/programs/start-by-name", json={"tab": "firefox"}).json()["message"] == "firefox wird geöffnet."
    assert client.post("/osone/local/programs/start-by-name", json={"tab": "Photoshop"}).json()["ok"] is False
    # 1.0.2: letters inside a name are not a name ("Öffne es" started the first program with "es" in it)
    monkeypatch.setattr(app_module.program_store, "scan", lambda: [{"id": "files", "name": "Dateien", "group": "system", "new": False}])
    assert client.post("/osone/local/programs/start-by-name", json={"tab": "es"}).json()["ok"] is False


def test_memory_entries_are_added_changed_and_removed(client):
    made = client.post("/osone/memories", json={"category": "people", "summary": "Mein Hund heißt Bello", "source": "voice"}).json()
    assert client.patch(f"/osone/memories/{made['id']}", json={"summary": "Mein Hund heißt Rex"}).json()["memory"]["summary"] == "Mein Hund heißt Rex"
    assert [m["summary"] for m in client.get("/osone/memories").json()["items"]] == ["Mein Hund heißt Rex"]  # saved, not copied
    assert client.patch("/osone/memories/mem_gibtsnicht", json={"summary": "x"}).status_code == 404
    assert client.patch(f"/osone/memories/{made['id']}", json={"summary": "  "}).json()["memory"]["summary"] == "Mein Hund heißt Rex"

    part = client.post("/osone/memories/rewrite", json={"old": "rex", "new": "Bello"}).json()
    assert part["ok"] and part["before"] == "Mein Hund heißt Rex" and part["memory"]["summary"] == "Mein Hund heißt Bello"
    whole = client.post("/osone/memories/rewrite", json={"old": "Mein Hund heißt Bello.", "new": "Ich habe eine Katze"}).json()
    assert whole["memory"]["summary"] == "Ich habe eine Katze"
    assert client.post("/osone/memories/rewrite", json={"old": "Elefant", "new": "Maus"}).json()["ok"] is False
    client.post("/osone/memories", json={"category": "people", "summary": "Die Katze heißt Mia"})
    client.post("/osone/memories", json={"category": "people", "summary": "Ärztin ist Frau Öztürk"})
    assert client.get("/osone/memories", params={"query": "ärztin"}).json()["items"][0]["summary"] == "Ärztin ist Frau Öztürk"
    client.post("/osone/memories/forget", json={"query": "ärztin", "confirmed": True})
    # 1.0.2: whole words only. "Tom" is not found in "Tomaten", and changing Tom leaves the Tomaten alone.
    client.post("/osone/memories", json={"category": "things_you_love", "summary": "Lena mag Tomaten"})
    assert client.post("/osone/memories/rewrite", json={"old": "Tom", "new": "Tim"}).json()["ok"] is False
    client.post("/osone/memories", json={"category": "people", "summary": "Tom mag Tomaten"})
    tom = client.post("/osone/memories/rewrite", json={"old": "Tom", "new": "Tim"}).json()
    assert tom["ok"] and tom["memory"]["summary"] == "Tim mag Tomaten"
    assert len(client.post("/osone/memories/forget", json={"query": "Tomaten", "confirmed": True}).json()["deleted"]) == 2
    several = client.post("/osone/memories/rewrite", json={"old": "Katze", "new": "Kater"}).json()
    assert several["ok"] is False and len(several["matches"]) == 2  # never changes a guess

    gone = client.post("/osone/memories/forget", json={"memory_id": made["id"], "confirmed": True}).json()
    assert [m["id"] for m in gone["deleted"]] == [made["id"]]
    assert [m["summary"] for m in client.get("/osone/memories").json()["items"]] == ["Die Katze heißt Mia"]
    assert client.get("/osone/memories", params={"query": "mia"}).json()["items"][0]["summary"] == "Die Katze heißt Mia"


def test_lessons_are_kept_once_and_can_be_removed(client):
    assert client.get("/osone/local/lessons").json() == {"ok": True, "items": []}
    first = client.post("/osone/local/lessons", json={"text": "  Antworte   kürzer. "}).json()
    assert first["added"] and first["items"][0]["text"] == "Antworte kürzer."
    assert client.post("/osone/local/lessons", json={"text": "antworte kürzer"}).json()["added"] is False
    client.post("/osone/local/lessons", json={"text": "Ab jetzt nennst du mich Tom"})
    items = client.get("/osone/local/lessons").json()["items"]
    assert [i["text"] for i in items] == ["Ab jetzt nennst du mich Tom", "Antworte kürzer."]
    assert client.delete(f"/osone/local/lessons/{items[0]['id']}").json()["ok"]
    assert client.delete("/osone/local/lessons/les_nichts").json()["ok"] is False
    assert [i["text"] for i in client.get("/osone/local/lessons").json()["items"]] == ["Antworte kürzer."]


def test_the_running_line_is_told_what_one_does(app_module, client, monkeypatch):
    sent = []

    async def record(message=None):
        sent.append(message)

    monkeypatch.setattr(app_module.hub, "broadcast", record)
    assert client.post("/osone/local/activity", json={"text": "One  sucht im\nInternet: Wetter"}).json()["ok"]
    assert sent == [{"type": "activity", "text": "One sucht im Internet: Wetter"}]
    assert client.post("/osone/local/activity", json={"text": "x" * 200}).status_code == 422


def test_speech_output_is_on_until_switched_off(app_module, client, monkeypatch):
    # 0.9.9: One speaks again unless the user switches it off; off means she answers as text only.
    assert client.get("/osone/local/voice").json()["speak"] is True
    assert client.put("/osone/local/voice/output", json={"speak": False}).json() == {"ok": True, "speak": False}
    assert client.get("/osone/local/voice").json()["speak"] is False
    assert app_module.voice_quality.OutputStore(app_module.STATE_DIR).speak() is False  # kept on disk
    assert client.put("/osone/local/voice", json={"engine": "pocket"}).json()["speak"] is False  # choosing the voice leaves it
    assert client.put("/osone/local/voice/output", json={"speak": True}).json()["speak"] is True
    assert client.put("/osone/local/voice/output", json={"speak": "vielleicht"}).status_code == 422
    # Jürgen is the only voice (2.0.1), on this computer: no other voice can be chosen, sampled or reached.
    view = client.get("/osone/local/voice").json()
    assert [(v["engine"], v["id"], v["rate"]) for v in view["voices"]] == [("pocket", "juergen", 24000)]
    assert "openai" not in view and "local" not in view
    called = []
    monkeypatch.setattr(app_module.voice_quality, "pocket_call", lambda what, timeout=60: called.append(what) or True)
    assert client.put("/osone/local/voice", json={"engine": "pocket", "voice": "juergen"}).json()["chosen"]["engine"] == "pocket"
    assert client.put("/osone/local/voice", json={"engine": "pocket", "voice": "eva_k"}).status_code == 400
    assert client.put("/osone/local/voice", json={"engine": "standard"}).status_code == 400  # Ramona is gone
    assert client.get("/osone/local/voice").json()["chosen"] == {"engine": "pocket", "voice": "juergen"}
    assert called == ["warm"]  # his model is loaded; nothing lets it go for another voice
    for gone in ("standard", "hires", "openai", "local"):
        assert client.put("/osone/local/voice", json={"engine": gone, "voice": "eva_k"}).status_code == 400
        assert client.get("/osone/local/voice/sample", params={"voice": gone}).status_code == 503
    for path in ("/osone/local/openai", "/osone/local/local-voice"):
        assert client.get(path).status_code == 404
    for path in ("/osone/openai/v1/audio/speech", "/osone/localvoice/v1/audio/speech", "/osone/local/local-voice/speak"):
        assert client.post(path, json={"input": "Hallo.", "text": "Hallo."}).status_code == 404


def test_memory_backup_by_button_with_restore_and_reasons_in_words(app_module, client, tmp_path, monkeypatch):
    """1.0.1: back up the memory, restore it, switch the daily backup, choose the folder."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert TestClient(app_module.app).get("/osone/local/backup").status_code == 401  # never without the token
    assert TestClient(app_module.app).post("/osone/local/backup/x/restore").status_code == 401
    first = client.get("/osone/local/backup").json()
    assert first["backups"] == [] and first["last"] is None and first["auto"] is True and first["dir"] == "~/OSone-Sicherung"
    client.post("/osone/memories", json={"category": "people", "summary": "Anna ist meine Schwester"})
    made = client.post("/osone/local/backup").json()
    assert made["ok"] is True and made["backup"]["memories"] == 1 and made["last"]["id"] == made["backup"]["id"]
    assert (tmp_path / "home" / "OSone-Sicherung" / f"{made['backup']['id']}.json").exists()
    client.post("/osone/memories", json={"category": "places", "summary": "Köln am Rhein"})
    assert len(client.get("/osone/memories").json()["items"]) == 2
    done = client.post(f"/osone/local/backup/{made['backup']['id']}/restore").json()
    assert done["ok"] is True and done["before"]["kind"] == "before-restore" and done["before"]["memories"] == 2
    assert [m["summary"] for m in client.get("/osone/memories").json()["items"]] == ["Anna ist meine Schwester"]
    assert len(done["backups"]) == 2 and done["today"]["memories"] == 1
    # What cannot be done is said in words and changes nothing.
    missing = client.post("/osone/local/backup/gedaechtnis-2020-01-01_000000/restore").json()
    assert missing == {"ok": False, "message": "Diese Sicherung gibt es nicht."}
    assert client.post("/osone/local/backup/..%2F..%2Fmail/restore").json().get("ok") is not True
    refused = client.put("/osone/local/backup/settings", json={"dir": "/etc/osone"}).json()
    assert refused["ok"] is False and "persönlichen Ordner" in refused["message"]
    assert client.get("/osone/local/backup").json()["dir"] == "~/OSone-Sicherung"
    changed = client.put("/osone/local/backup/settings", json={"auto": False, "dir": "~/Stick/One"}).json()
    assert changed["ok"] is True and changed["auto"] is False and changed["dir"] == "~/Stick/One" and changed["backups"] == []
    # The daily backup: nothing while it is switched off, one when it is on and none was made today.
    import asyncio

    assert asyncio.run(app_module.daily_backup_now()) == {"ok": True, "made": False}
    client.put("/osone/local/backup/settings", json={"auto": True})
    monkeypatch.setattr(app_module.backup_store, "due", lambda: True)
    assert asyncio.run(app_module.daily_backup_now()) == {"ok": True, "made": True}
    assert client.get("/osone/local/backup").json()["last"]["kind_label"] == "automatisch"


# --- 1.1.0: Meine Presse-Nachrichten


def test_the_press_tab_its_sources_and_what_one_read_along(app_module, client, monkeypatch, tmp_path):
    from osone_orchestrator import press as P

    feed = "<rss><channel>" + "".join(f"<item><title>Meldung {n} zur Wahl</title><link>https://quelle.example/{n}</link></item>" for n in range(12)) + "</channel></rss>"
    monkeypatch.setattr(P.web, "_get", lambda url, timeout=15.0: (url, "application/rss+xml", feed))
    monkeypatch.setattr(P.web, "read_page", lambda url, limit=6000: {"ok": True, "text": "Artikeltext"})
    monkeypatch.setattr(app_module, "press_desk", P.Press(tmp_path))
    saved = client.put("/osone/local/press/sources", json={"sources": [{"name": "Quelle", "url": "quelle.example", "owner": "Jemand"}]}).json()
    assert saved["ok"] and saved["max"] == 10 and client.get("/osone/local/press/sources").json()["sources"][0]["name"] == "Quelle"
    assert client.put("/osone/local/press/sources", json={"sources": [{"url": "kein leerzeichen"}]}).json()["ok"] is False
    view = client.get("/osone/local/press").json()
    assert view["sources"][0]["total"] == 12 and len(view["sources"][0]["items"]) == 10 and view["refresh_minutes"] == 60 and view["keep_hours"] == 24
    assert len(client.get("/osone/local/press/source", params={"q": "Quelle"}).json()["items"]) == 12
    assert client.get("/osone/local/press/search", params={"q": "wahl 3"}).json()["items"][0]["title"] == "Meldung 3 zur Wahl"
    assert client.get("/osone/local/press/recall", params={"q": "Was gibt es zur Wahl?"}).json()["items"][0]["source"] == "Quelle"
    assert client.post("/osone/local/press/opened", json={"link": "https://quelle.example/3", "source": "Quelle"}).json() == {"ok": True, "excerpt_kept": True}
    assert client.post("/osone/local/press/check").json()["results"][0]["ok"] is True
    # The tab is one of the window's tabs, by every name people say, and One can read it.
    for spoken in ("Meine Presse-Nachrichten", "presse", "Reiter Presseschau"):
        assert client.post("/osone/local/tab", json={"tab": spoken}).json() == {"ok": True, "tab": "presse", "label": "Meine Presse-Nachrichten"}, spoken
    assert "Meldung 0 zur Wahl" in client.get("/osone/local/tab/read", params={"tab": "presse"}).json()["text"]
    # 1.4.0: Meine Lieferungen (Amazon first, or DHL) and Deine Spiele are tabs One can open; the delivery pages she
    # cannot read, and says so.
    for spoken, key, label in [
        ("Meine Lieferungen", "lieferungen", "Meine Lieferungen"), ("pakete", "lieferungen", "Meine Lieferungen"),
        ("Reiter Bestellungen", "lieferungen", "Meine Lieferungen"), ("DHL", "lieferungen-dhl", "Meine Lieferungen (DHL)"),
        ("Deine Spiele", "spiele", "Deine Spiele"), ("games", "spiele", "Deine Spiele"),
    ]:  # fmt: skip
        assert client.post("/osone/local/tab", json={"tab": spoken}).json() == {"ok": True, "tab": key, "label": label}, spoken
    assert "cannot read" in client.get("/osone/local/tab/read", params={"tab": "lieferungen"}).json()["text"]
    assert "pacmanonline.org" in client.get("/osone/local/tab/read", params={"tab": "spiele"}).json()["text"]
