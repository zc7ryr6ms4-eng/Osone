"""Apps on this computer: calendar files, news feed, player metadata, mail login storage, browser target."""

from __future__ import annotations

import importlib
import sqlite3
import stat
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from osone_orchestrator import local_apps as L

TZ = ZoneInfo("Europe/Berlin")
ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:a
SUMMARY:Zahnarzt\\, Kontrolle
DTSTART;TZID=Europe/Berlin:20261203T093000
DTEND;TZID=Europe/Berlin:20261203T101500
LOCATION:Bergheim
BEGIN:VALARM
TRIGGER:-PT15M
END:VALARM
END:VEVENT
BEGIN:VEVENT
UID:b
SUMMARY:Team
DTSTART:20260105T090000Z
DTEND:20260105T093000Z
RRULE:FREQ=WEEKLY;BYDAY=MO,TH
EXDATE:20261207T090000Z
END:VEVENT
BEGIN:VEVENT
UID:c
SUMMARY:Geburtstag Anna
DTSTART;VALUE=DATE:20201204
RRULE:FREQ=YEARLY
END:VEVENT
BEGIN:VEVENT
UID:d
SUMMARY:Alt
DTSTART:20250101T100000Z
END:VEVENT
END:VCALENDAR
"""


def test_calendar_reads_local_and_cached_online_calendars(tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.setenv("TZ", "Europe/Berlin")
    local = tmp_path / ".local/share/evolution/calendar/system"
    local.mkdir(parents=True)
    (local / "calendar.ics").write_text(ICS)
    cache = tmp_path / ".cache/evolution/calendar/abc"
    cache.mkdir(parents=True)
    db = sqlite3.connect(cache / "cache.db")
    db.execute("create table ECacheObjects(ECacheUID text, ECacheOBJ text)")
    db.execute("insert into ECacheObjects values('x', 'BEGIN:VEVENT\r\nUID:x\r\nSUMMARY:Online-Termin\r\nDTSTART:20261204T140000Z\r\nEND:VEVENT')")
    db.commit()
    db.close()

    out = L.read_calendar(7, home=tmp_path, now=datetime(2026, 12, 2, 23, 0, tzinfo=TZ))
    assert out["available"] and out["sources"] == 2
    assert [(i["start"][:16], i["title"]) for i in out["items"]] == [
        ("2026-12-03T09:30", "Zahnarzt, Kontrolle"),
        ("2026-12-03T10:00", "Team"),  # weekly on Monday and Thursday; Monday the 7th is an exception
        ("2026-12-04T00:00", "Geburtstag Anna"),
        ("2026-12-04T15:00", "Online-Termin"),
    ]
    assert out["items"][0]["location"] == "Bergheim" and out["items"][2]["all_day"]


def test_no_calendar_yet(tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    assert L.read_calendar(7, home=tmp_path) == {"ok": True, "available": False, "sources": 0, "days": 7, "items": []}


def test_news_feed_is_parsed_and_entities_are_refused():
    feed = (
        "<rss><channel><item><title>A &amp; B</title><description>&lt;p&gt;Text hier&lt;/p&gt;</description>"
        "<link>https://www.n-tv.de/x</link><pubDate>Wed, 02 Dec 2026 21:00:00 +0100</pubDate></item></channel></rss>"
    )
    (item,) = L.parse_news(feed)
    assert item["title"] == "A & B" and item["summary"] == "Text hier" and item["link"] == "https://www.n-tv.de/x"
    with pytest.raises(ValueError):
        L.parse_news('<!DOCTYPE x [<!ENTITY a "b">]><rss/>')
    assert L.NEWS_URL.startswith("https://www.n-tv.de/")


def test_player_metadata():
    text = "(<{'mpris:trackid': <objectpath '/t/1'>, 'xesam:title': <\"It's Fine\">, 'xesam:artist': <['Die Band']>}>,)"
    assert L.parse_metadata(text) == {"title": "It's Fine", "artist": "Die Band", "album": ""}
    assert L.PLAYER_BUS == "org.mpris.MediaPlayer2.spotify" and L.music_status()["player"] == "Spotify"


def test_browser_target_allows_only_web_addresses():
    assert L.browser_target("wetter köln") == "https://duckduckgo.com/?q=wetter+k%C3%B6ln"
    assert L.browser_target("n-tv.de") == "https://n-tv.de"
    assert L.browser_target(url="https://www.n-tv.de/politik") == "https://www.n-tv.de/politik"
    assert L.browser_target(url="file:///etc/passwd") is None
    assert L.browser_target(url="javascript:alert(1)") is None
    assert L.browser_target() is None


def test_mail_store_is_private_and_the_password_is_never_shown(tmp_path):
    store = L.MailStore(tmp_path)
    assert L.mail_public(store.read()) == {"configured": False, "host": "imap.ionos.de", "port": 993, "user": ""}
    store.write(user="ich@example.de", password="geheim")
    assert stat.S_IMODE((tmp_path / "mail.json").stat().st_mode) == 0o600
    assert "password" not in L.mail_public(store.read()) and L.mail_public(store.read())["configured"]
    store.clear()
    assert not L.mail_public(store.read())["configured"]


class FakeImap:
    """Stands in for the mail server and records what was asked of it."""

    log: list[tuple] = []

    def __init__(self, host, port, timeout=None):
        FakeImap.log.append(("connect", host, port))

    def login(self, user, password):
        if password != "richtig":
            raise L.imaplib.IMAP4.error("LOGIN failed")

    def select(self, box, readonly=False):
        FakeImap.log.append(("select", box, readonly))
        return "OK", [b"2"]

    def search(self, _charset, what):
        return "OK", [b"2" if what == "UNSEEN" else b"1 2"]

    def fetch(self, ids, what):
        FakeImap.log.append(("fetch", what))
        return "OK", [
            (b"1 (BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {80}", b"From: Anna <anna@example.de>\r\nSubject: Hallo\r\nDate: Tue, 01 Dec 2026 10:00:00 +0100\r\n\r\n"),
            b")",
            (b"2 (BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {90}", b"From: =?utf-8?q?J=C3=BCrgen?= <j@example.de>\r\nSubject: =?utf-8?q?Gr=C3=BC=C3=9Fe?=\r\nDate: Wed, 02 Dec 2026 10:00:00 +0100\r\n\r\n"),
            b")",
        ]

    def logout(self):
        FakeImap.log.append(("logout",))


def test_inbox_is_read_without_changing_anything(monkeypatch):
    FakeImap.log = []
    monkeypatch.setattr(L.imaplib, "IMAP4_SSL", FakeImap)
    out = L.fetch_inbox({"host": "imap.ionos.de", "port": 993, "user": "ich@example.de", "password": "richtig"})
    assert out["ok"] and out["unread"] == 1
    assert [(m["from"], m["subject"], m["unread"]) for m in out["items"]] == [("Jürgen", "Grüße", True), ("Anna", "Hallo", False)]
    assert ("select", "INBOX", True) in FakeImap.log  # opened read-only
    assert all("PEEK" in entry[1] for entry in FakeImap.log if entry[0] == "fetch")  # nothing is marked as read
    assert not L.check_mail({"host": "imap.ionos.de", "port": 993, "user": "ich@example.de", "password": "falsch"})["ok"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    monkeypatch.setenv("JEV_TRANSPORT", "mock")
    monkeypatch.setenv("HERMES_API_URL", "")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    return TestClient(app_module.app, headers={"Authorization": "Bearer test-token"}), tmp_path


def test_endpoints(client, monkeypatch):
    c, tmp = client
    assert c.get("/osone/local/status", headers={"Authorization": "Bearer wrong"}).status_code == 401
    status = c.get("/osone/local/status").json()
    assert set(status) == {"mail", "calendar", "music", "news", "spotify", "checks"} and status["news"] == {"source": "n-tv.de"}
    assert status["checks"]["mail_every_minutes"] == 30 and status["checks"]["calendar_every_hours"] == 4

    monkeypatch.setattr(L.imaplib, "IMAP4_SSL", FakeImap)
    bad = c.put("/osone/local/mail", json={"user": "ich@example.de", "password": "falsch"}).json()
    assert not bad["ok"] and not bad["mail"]["configured"] and not (tmp / "mail.json").exists()
    good = c.put("/osone/local/mail", json={"user": "ich@example.de", "password": "richtig"}).json()
    assert good["ok"] and good["mail"] == {"configured": True, "host": "imap.ionos.de", "port": 993, "user": "ich@example.de"}
    assert "richtig" not in c.get("/osone/local/status").text
    assert c.get("/osone/local/mail/inbox").json()["unread"] == 1
    assert not c.delete("/osone/local/mail").json()["mail"]["configured"]

    assert c.post("/osone/local/browser", json={"query": "wetter"}).json()["url"].startswith("https://duckduckgo.com/?q=")
    assert c.post("/osone/local/browser", json={"url": "file:///etc/passwd"}).status_code == 400
    assert c.post("/osone/local/music", json={"action": "tanzen"}).json()["ok"] is False


def test_the_post_screen_shows_the_imap_inbox_and_stays_read_only(client, monkeypatch):
    c, _ = client
    monkeypatch.setattr(L.imaplib, "IMAP4_SSL", FakeImap)
    c.put("/osone/local/mail", json={"user": "ich@example.de", "password": "richtig"})
    assert c.get("/osone/local/mail/inbox").json()["ok"]
    assert c.get("/osone/state").json()["inbox"] == []  # reading aloud alone does not fill the screen

    out = c.post("/osone/actions", json={"phrase": "Zeig mir meinen Posteingang"}).json()
    assert "2 Nachrichten, 1 ungelesen" in out["reply"]
    state = c.get("/osone/state").json()
    assert state["activeSurface"] == "inbox_cascade"
    assert [(m["number"], m["sender"], m["subject"], m["category"]) for m in state["inbox"]] == [
        (1, "Jürgen", "Grüße", "ungelesen"),
        (2, "Anna", "Hallo", "gelesen"),
    ]
    FakeImap.log = []
    refused = c.post("/osone/actions", json={"target": "inbox", "action": "trash", "payload": {"number": 1}}).json()
    assert "nur zum Lesen" in refused["reply"] and FakeImap.log == []
    assert len(c.get("/osone/state").json()["inbox"]) == 2


def test_show_me_your_computer_opens_the_file_manager(client, monkeypatch):
    c, _ = client
    started = []
    monkeypatch.setattr(L, "launch_app", lambda desktop_id, command=None: started.append((desktop_id, command)) or True)
    out = c.post("/osone/actions", json={"phrase": "Zeig mir deinen Computer"}).json()
    assert out["matched"] and out["reply"] == "Der Dateimanager wird geöffnet."
    assert started and started[0][1] == "nautilus"
    assert c.post("/osone/local/files").json()["ok"]


def test_photo_library_lists_serves_and_stays_inside_the_folder(client, tmp_path_factory):
    c, _ = client
    folder = tmp_path_factory.mktemp("bilder 2026")
    (folder / "urlaub").mkdir()
    (folder / "a.jpg").write_bytes(b"jpeg-a")
    (folder / "urlaub" / "b.PNG").write_bytes(b"png-b")
    (folder / "notiz.txt").write_text("kein Bild")
    (folder / ".versteckt.jpg").write_bytes(b"x")
    outside = folder.parent / "geheim.jpg"
    outside.write_bytes(b"secret")

    assert L.DEFAULT_PHOTO_FOLDER == "/run/media/tuxlux/Volume/bilder 2026"
    assert c.put("/osone/local/photos/folder", json={"folder": str(folder / "gibt es nicht")}).status_code == 400
    out = c.put("/osone/local/photos/folder", json={"folder": str(folder)}).json()
    assert out["ok"] and sorted(i["path"] for i in out["items"]) == ["a.jpg", "urlaub/b.PNG"]
    assert {i["path"]: i["album"] for i in out["items"]} == {"a.jpg": "", "urlaub/b.PNG": "urlaub"}
    assert c.get("/osone/local/photos").json()["folder"] == str(folder)

    assert c.get("/osone/local/photos/file", params={"path": "urlaub/b.PNG"}).content == b"png-b"
    assert c.get("/osone/local/photos/thumb", params={"path": "a.jpg"}).status_code == 200  # not a real picture: the file itself
    for bad in ("../geheim.jpg", str(outside), "notiz.txt", "fehlt.jpg"):
        assert c.get("/osone/local/photos/file", params={"path": bad}).status_code == 404
        assert c.get("/osone/local/photos/thumb", params={"path": bad}).status_code == 404
    assert c.get("/osone/local/photos/file", params={"path": "a.jpg"}, headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_missing_photo_drive_is_reported(tmp_path):
    out = L.list_photos(tmp_path / "nicht eingehängt")
    assert not out["ok"] and "eingehängt" in out["message"] and out["items"] == []


def test_calendar_app_is_opened_or_its_absence_is_said(client, monkeypatch):
    c, _ = client
    started = []
    monkeypatch.setattr(L, "launch_app", lambda desktop_id, command=None: started.append(command) or True)
    assert c.post("/osone/local/calendar/open").json() == {"ok": True, "message": "Der Kalender wird geöffnet."}
    assert started == ["gnome-calendar"]
    monkeypatch.setattr(L, "launch_app", lambda desktop_id, command=None: False)
    out = c.post("/osone/local/calendar/open").json()
    assert not out["ok"] and "gnome-calendar" in out["message"]
    assert "app_installed" in c.get("/osone/local/status").json()["calendar"]


def test_regular_mail_check_reports_only_what_is_new(client, monkeypatch):
    import asyncio

    import osone_orchestrator.app as app_module

    c, _ = client
    monkeypatch.setattr(L.imaplib, "IMAP4_SSL", FakeImap)
    assert asyncio.run(app_module.check_mail_now()) == {"ok": False, "new": 0}  # no mailbox set up: nothing goes online
    c.put("/osone/local/mail", json={"user": "ich@example.de", "password": "richtig"})
    sent = []

    async def record(event=None):
        if event and event.get("type") == "notice":
            sent.append(event)

    monkeypatch.setattr(app_module.hub, "broadcast", record)
    assert asyncio.run(app_module.check_mail_now()) == {"ok": True, "new": 0}  # first check: nothing counts as new
    assert sent == [] and len(c.get("/osone/state").json()["inbox"]) == 2
    app_module._checks["mail_known"] = {"Anna|Hallo|2026-12-01T10:00:00+01:00"}
    assert asyncio.run(app_module.check_mail_now())["new"] == 1
    assert sent == [{"type": "notice", "text": "Neue E-Mail von Jürgen: Grüße"}]
    assert c.get("/osone/local/status").json()["checks"]["mail_last"] is not None


def test_calendar_notice_at_start_and_on_changes():
    now = datetime(2026, 12, 3, 8, 0, tzinfo=TZ)
    items = [
        {"title": "Zahnarzt", "start": "2026-12-03T09:30:00+01:00", "all_day": False},
        {"title": "Geburtstag Anna", "start": "2026-12-04T00:00:00+01:00", "all_day": True},
    ]
    text, known = L.calendar_notice(items, None, now)
    assert text == "Heute im Kalender: Zahnarzt (09:30 Uhr)" and len(known) == 2
    assert L.calendar_notice(items, known, now)[0] == ""
    more = [*items, {"title": "Kino", "start": "2026-12-05T20:00:00+01:00", "all_day": False}]
    assert L.calendar_notice(more, known, now)[0] == "Neu im Kalender: Kino (05.12.)"
    assert L.new_unread(None, [{"unread": True}]) == []


def test_the_window_is_told_while_osone_is_online(client, monkeypatch):
    import osone_orchestrator.app as app_module

    c, _ = client
    sent = []

    async def record(event=None):
        if event and event.get("type") == "online":
            sent.append(event["active"])

    monkeypatch.setattr(app_module.hub, "broadcast", record)
    monkeypatch.setattr(L, "fetch_news", lambda limit: {"ok": True, "items": []})
    c.get("/osone/local/news")
    assert sent == [True, False]
    c.post("/osone/local/online", json={"active": True})
    c.post("/osone/local/online", json={"active": False})
    assert sent == [True, False, True, False]


def _desktop(folder, ident, body):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{ident}.desktop").write_text("[Desktop Entry]\nType=Application\n" + body, encoding="utf-8")


def test_installed_programs_are_listed_by_group_and_new_ones_marked(tmp_path, monkeypatch):
    apps = tmp_path / "apps"
    own = tmp_path / "own"
    monkeypatch.setattr(L, "_app_dirs", lambda: [own, apps])
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    _desktop(apps, "firefox", "Name=Firefox\nExec=firefox %u\nCategories=Network;WebBrowser;\n")
    _desktop(apps, "thunderbird", "Name=Thunderbird Mail\nName[de]=Thunderbird\nExec=thunderbird\nCategories=Network;Email;\n")
    _desktop(apps, "writer", "Name=Writer\nExec=soffice --writer\nCategories=Office;WordProcessor;\n[Desktop Action New]\nName=Neu\nExec=x\n")
    _desktop(apps, "hidden", "Name=Versteckt\nExec=x\nNoDisplay=true\n")
    _desktop(apps, "kde-only", "Name=Nur KDE\nExec=x\nOnlyShowIn=KDE;\n")
    _desktop(apps, "calc", "Name=Rechner\nExec=calc\nCategories=Utility;\n")
    _desktop(own, "calc", "Name=Rechner\nExec=calc\nHidden=true\n")  # the user removed it from the menu
    _desktop(apps, "osone", "Name=OSone\nExec=osone\n")

    items = L.installed_programs()
    assert [(a["id"], a["name"], a["group"]) for a in items] == [
        ("thunderbird", "Thunderbird", "mail"),
        ("firefox", "Firefox", "browser"),
        ("writer", "Writer", "office"),
    ]

    store = L.ProgramStore(tmp_path / "state")
    assert not any(a["new"] for a in store.scan())  # first start: nothing is new

    _desktop(apps, "gimp", "Name=GIMP\nExec=gimp\nCategories=Graphics;\n")
    assert [a["id"] for a in store.scan()] == ["thunderbird", "firefox", "writer", "gimp"]  # seen at once
    again = L.ProgramStore(tmp_path / "state")  # the next start
    _desktop(apps, "vlc", "Name=VLC\nExec=vlc\nCategories=AudioVideo;Player;\n")
    assert {a["id"] for a in again.scan() if a["new"]} == {"gimp", "vlc"}
    assert {a["id"] for a in again.scan() if a["new"]} == {"gimp", "vlc"}  # stays marked until the next start


def test_only_listed_programs_can_be_started(tmp_path, monkeypatch):
    apps = tmp_path / "apps"
    monkeypatch.setattr(L, "_app_dirs", lambda: [apps])
    _desktop(apps, "firefox", "Name=Firefox\nExec=firefox\nCategories=WebBrowser;\n")
    started = []
    monkeypatch.setattr(L, "launch_app", lambda ident, command=None: started.append(ident) or True)
    assert L.start_program("firefox")["ok"] is True
    assert L.start_program("../../bin/sh")["ok"] is False
    assert L.start_program("nicht-da")["ok"] is False
    assert started == ["firefox"]


def test_voice_choice_is_stored_and_only_known_voices_are_taken(tmp_path, monkeypatch):
    from osone_orchestrator import voice_quality as V

    store = V.VoiceStore(tmp_path)
    # Nothing chosen yet: the standard voice (Eva from Piper since 0.9.3), read slowly.
    assert store.get() == {"engine": "standard", "voice": "", "pace": "slow"}
    monkeypatch.delenv("OSONE_LOCAL_TTS_VOICE", raising=False)
    monkeypatch.setattr(V, "hires_available", lambda: True)
    assert V.overview(store)["chosen"]["engine"] == "standard" and V.overview(store)["standard"]["label"] == "Eva"
    assert V.standard_label("thorsten_emotional") == "Thorsten Emotional"
    store.set("hires", "eva_k")
    monkeypatch.setattr(V, "hires_available", lambda: False)
    assert V.overview(store)["chosen"] == {"engine": "standard", "voice": "", "pace": "slow"}  # its server is down: the standard voice speaks
    monkeypatch.setattr(V, "hires_available", lambda: True)
    assert V.overview(store)["chosen"]["voice"] == "eva_k"
    assert store.set("standard", "") == {"engine": "standard", "voice": "", "pace": "slow"}
    assert store.get()["engine"] == "standard"  # an explicit choice is kept
    assert store.set("hires", "eva_k") == {"engine": "hires", "voice": "eva_k", "pace": "slow"}
    assert V.VoiceStore(tmp_path).get() == {"engine": "hires", "voice": "eva_k", "pace": "slow"}
    assert store.set("hires", "eva_k", "normal")["pace"] == "normal"
    assert store.set("hires", "karlsson")["pace"] == "normal"  # the pace stays when only the voice changes
    assert store.set("hires", "eva_k", "rasend")["pace"] == "normal"
    with pytest.raises(ValueError):
        store.set("hires", "../x")
    with pytest.raises(ValueError):
        store.set("anders", "")
    assert store.set("standard", "", "slow") == {"engine": "standard", "voice": "", "pace": "slow"}
    (tmp_path / "voice.json").write_text("kaputt")
    assert store.get()["engine"] == "standard"  # unreadable counts as not chosen

    monkeypatch.setattr(V, "hires_available", lambda: False)
    view = V.overview(store)
    assert view["available"] is False and [v["id"] for v in view["voices"]][0] == "eva_k"
    assert all(v["rate"] == 48000 for v in view["voices"])
    assert V.sample("unbekannt") is None


def test_own_voice_is_a_choice_and_only_a_real_recording_is_taken(tmp_path, monkeypatch):
    from osone_orchestrator import own_voice as O
    from osone_orchestrator import voice_quality as V

    store = V.VoiceStore(tmp_path)
    assert store.set("own", "") == {"engine": "own", "voice": "", "pace": "slow"}
    assert V.VoiceStore(tmp_path).get()["engine"] == "own"

    monkeypatch.setattr(O, "health", lambda timeout=1.5: {})
    voice = O.OwnVoice(tmp_path)
    assert voice.status() == {"ok": True, "made": False, "ready": False, "name": "OSone Voice Lumen", "rate": 24000, "busy": "", "message": "", "default_name": "OSone Voice Lumen"}
    assert O.recording_error("") and O.recording_error("stimme.mp3") and O.recording_error(str(tmp_path / "fehlt.mp3"))
    (tmp_path / "text.txt").write_text("kein ton")
    assert "MP3" in O.recording_error(str(tmp_path / "text.txt"))
    (tmp_path / "stimme.MP3").write_bytes(b"ton")
    assert O.recording_error(str(tmp_path / "stimme.MP3")) == ""
    refused = voice.setup(str(tmp_path / "text.txt"), "Lumen")
    assert refused["ok"] is False and "MP3" in refused["message"] and refused["busy"] == ""

    # Making it: the engine's environment, the voice, then its service. Each step may stop it with a plain sentence.
    steps = []
    monkeypatch.setattr(voice, "_prepare", lambda: steps.append("prepare") or "")
    monkeypatch.setattr(voice, "_make", lambda recording, name: steps.append(("make", Path(recording).name, name)) or "")
    monkeypatch.setattr(voice, "_start", lambda: steps.append("start") or "")
    voice._run(str(tmp_path / "stimme.MP3"), "Lumen")
    assert steps == ["prepare", ("make", "stimme.MP3", "Lumen"), "start"] and "bereit" in voice.message and voice.busy == ""
    monkeypatch.setattr(voice, "_make", lambda recording, name: "Bedingungen bestätigen")
    steps.clear()
    voice._run(str(tmp_path / "stimme.MP3"), "Lumen")
    assert steps == ["prepare"] and voice.message == "Bedingungen bestätigen"

    (tmp_path / "ownvoice").mkdir()
    (tmp_path / "ownvoice" / "voice.safetensors").write_bytes(b"v")
    (tmp_path / "ownvoice" / "meta.json").write_text('{"name": "Lumen"}')
    monkeypatch.setattr(O, "health", lambda timeout=1.5: {"ok": True, "loaded": True, "rate": 24000})
    assert voice.status()["ready"] and voice.status()["name"] == "Lumen"
    assert "Environment=OSONE_OWNVOICE_DIR=" in voice._unit_text() and "--host 127.0.0.1 --port 8002" in voice._unit_text()
    monkeypatch.setattr(O.subprocess, "run", lambda *a, **k: None)
    voice.remove()
    assert not (tmp_path / "ownvoice" / "voice.safetensors").exists() and voice.status()["made"] is False
