"""Apps on this computer: calendar files, news feed, player metadata, mail login storage, browser target."""

from __future__ import annotations

import importlib
import sqlite3
import stat
from datetime import datetime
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
    monkeypatch.setattr(V, "POCKET_URL", "http://127.0.0.1:9")  # nothing listens there: Jürgen is not set up
    # Nothing chosen means Ramona, read slowly.
    assert store.get() == {"engine": "standard", "voice": "", "pace": "slow"}
    assert store.set("standard", "", "normal") == {"engine": "standard", "voice": "", "pace": "normal"}
    assert V.VoiceStore(tmp_path).get() == {"engine": "standard", "voice": "", "pace": "normal"}
    assert store.set("standard")["pace"] == "normal"  # the pace stays when it is not named
    assert store.set("standard", "", "rasend")["pace"] == "normal"
    assert store.set("standard", "", "slow")["pace"] == "slow"
    for gone in ("hires", "own", "eleven", "openai", "local", "../x"):
        with pytest.raises(ValueError):
            store.set(gone, "eva_k")
    # A choice from an older version (a 48 kHz voice, the OpenAI voice, the local voice) counts as Ramona.
    for old in ("hires", "openai", "local"):
        (tmp_path / "voice.json").write_text('{"engine": "%s", "voice": "eva_k", "pace": "very_slow"}' % old)
        assert store.get() == {"engine": "standard", "voice": "", "pace": "very_slow"}
    (tmp_path / "voice.json").write_text("kaputt")
    assert store.get()["engine"] == "standard"  # unreadable counts as not chosen
    monkeypatch.delenv("OSONE_LOCAL_TTS_VOICE", raising=False)
    view = V.overview(store)
    assert view["available"] is False and view["standard"] == {"label": "Ramona", "rate": 16000}
    assert V.sample("eva_k") is None
    # Jürgen (1.2.0): listed, but not ready and without a sample while his service does not answer.
    assert view["voices"] == [{"engine": "pocket", "id": "juergen", "label": "Jürgen", "rate": 24000, "ready": False}]
    assert V.sample("pocket") is None and V.pocket_call("rest", 1) is False
    # He can be chosen and is kept; a name his service does not have is refused, a damaged one counts as Jürgen.
    assert store.set("pocket", "", "slow") == {"engine": "pocket", "voice": "juergen", "pace": "slow"}
    assert V.VoiceStore(tmp_path).get() == {"engine": "pocket", "voice": "juergen", "pace": "slow"}
    with pytest.raises(ValueError):
        store.set("pocket", "eva_k")
    (tmp_path / "voice.json").write_text('{"engine": "pocket", "voice": "../x", "pace": "normal"}')
    assert store.get() == {"engine": "pocket", "voice": "juergen", "pace": "normal"}
    assert store.set("standard") == {"engine": "standard", "voice": "", "pace": "normal"}
    # His service answers: ready, and the sample is a 24 kHz WAV made from its raw samples.
    asked = []

    def fake_post(url, body, timeout):
        asked.append((url, body))
        return b"\x01\x00" * 2400

    monkeypatch.setattr(V, "pocket_health", lambda timeout=1.5: {"ok": True})
    monkeypatch.setattr(V, "_post", fake_post)
    assert V.overview(store)["voices"][0]["ready"] is True
    wav = V.sample("pocket")
    import io
    import wave

    with wave.open(io.BytesIO(wav)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()) == (24000, 1, 2, 2400)
    assert asked[0][0] == "http://127.0.0.1:9/v1/audio/speech" and asked[0][1]["voice"] == "juergen" and asked[0][1]["response_format"] == "pcm"
    assert V.pocket_call("warm") is True and asked[-1] == ("http://127.0.0.1:9/warm", {})

    # Speech output is on unless it was switched off.
    out = V.OutputStore(tmp_path)
    assert out.speak() is True
    assert out.set(False) is False and V.OutputStore(tmp_path).speak() is False
    assert out.set(True) is True and out.speak() is True
    (tmp_path / "output.json").write_text("kaputt")
    assert out.speak() is True


# --- 1.0.2: moved and cancelled occurrences, "every first Tuesday", what counts as new, program names

SERIES = """BEGIN:VEVENT
UID:x
SUMMARY:Standup
DTSTART;TZID=Europe/Berlin:20261201T090000
DTEND;TZID=Europe/Berlin:20261201T093000
RRULE:FREQ=DAILY
END:VEVENT
BEGIN:VEVENT
UID:x
SUMMARY:Standup
RECURRENCE-ID;TZID=Europe/Berlin:20261207T090000
DTSTART;TZID=Europe/Berlin:20261207T140000
DTEND;TZID=Europe/Berlin:20261207T143000
END:VEVENT
BEGIN:VEVENT
UID:x
SUMMARY:Standup
STATUS:CANCELLED
RECURRENCE-ID;TZID=Europe/Berlin:20261208T090000
DTSTART;TZID=Europe/Berlin:20261208T090000
END:VEVENT
"""


def test_a_moved_occurrence_shows_once_and_a_cancelled_one_not_at_all(tmp_path, monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Berlin")
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    folder = tmp_path / ".local/share/evolution/calendar/system"
    folder.mkdir(parents=True)
    (folder / "calendar.ics").write_text(SERIES)
    got = L.read_calendar(4, home=tmp_path, now=datetime(2026, 12, 6, 12, tzinfo=TZ))
    assert [i["start"][5:16] for i in got["items"]] == ["12-06T09:00", "12-07T14:00", "12-09T09:00"]


def test_monthly_on_a_weekday_falls_on_that_weekday():
    def series(rule: str, start: str) -> dict:
        return L.parse_events(f"BEGIN:VEVENT\nUID:m\nSUMMARY:M\nDTSTART;TZID=Europe/Berlin:{start}\nRRULE:{rule}\nEND:VEVENT\n", TZ)[0]

    lo, hi = datetime(2026, 12, 1, tzinfo=TZ), datetime(2027, 3, 1, tzinfo=TZ)
    days = lambda ev: [at.strftime("%d.%m.") for at in L.occurrences(ev, lo, hi)]  # noqa: E731
    assert days(series("FREQ=MONTHLY;BYDAY=1TU", "20261103T190000")) == ["01.12.", "05.01.", "02.02."]
    assert days(series("FREQ=MONTHLY;BYDAY=-1FR", "20261030T100000")) == ["25.12.", "29.01.", "26.02."]
    assert days(series("FREQ=MONTHLY;BYDAY=FR;BYSETPOS=-1", "20261030T100000")) == ["25.12.", "29.01.", "26.02."]
    assert days(series("FREQ=MONTHLY", "20260105T080000")) == ["05.12.", "05.01.", "05.02."]  # same day of the month, as before
    assert days(series("FREQ=MONTHLY;BYDAY=2MO;COUNT=2", "20261109T080000")) == ["14.12."]


def test_an_appointment_that_only_came_into_view_is_not_new():
    first = [{"title": "A", "start": "2026-12-07T10:00:00+01:00"}]
    _text, known = L.calendar_notice(first, None, datetime(2026, 12, 6, 9, tzinfo=TZ))
    later = [*first, {"title": "Zahnarzt", "start": "2026-12-13T10:00:00+01:00"}, {"title": "Neu", "start": "2026-12-09T10:00:00+01:00"}]
    text, _known = L.calendar_notice(later, known, datetime(2026, 12, 7, 9, tzinfo=TZ), "2026-12-13T00:00:00+01:00")
    assert text == "Neu im Kalender: Neu (09.12.)"
    assert "Zahnarzt" in L.calendar_notice(later, known, datetime(2026, 12, 7, 9, tzinfo=TZ))[0]  # without the limit: as before


def test_a_program_is_found_by_whole_words_only():
    progs = [
        {"id": "firefox", "name": "Firefox Web Browser"}, {"id": "files", "name": "Dateien"}, {"id": "settings", "name": "Einstellungen"},
        {"id": "calc", "name": "Taschenrechner"}, {"id": "writer", "name": "LibreOffice Writer"}, {"id": "office", "name": "LibreOffice"},
    ]  # fmt: skip
    find = lambda said: (L.program_by_name(progs, said) or {}).get("id")  # noqa: E731
    assert find("firefox") == "firefox" and find("die Einstellungen") == "settings" and find("libreoffice") == "office" and find("writer") == "writer"
    for said in ("es", "sie", "das", "ein fenster", "den rechner neu", "ein", ""):
        assert find(said) is None
