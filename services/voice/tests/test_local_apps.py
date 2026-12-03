"""Spoken commands for mail, calendar, music (Spotify), news and the browser."""

from __future__ import annotations

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from osone_voice.local_apps import DENIED, Intent, LocalApps, calendar_note, detect, spoken_day, spoken_time

NOW = datetime(2026, 12, 2, 23, 0, tzinfo=ZoneInfo("Europe/Berlin"))


@pytest.mark.parametrize(
    ("said", "intent"),
    [
        ("Lies mir meine E-Mails vor", Intent("mail")),
        ("Habe ich neue Mails?", Intent("mail")),
        ("Lies mir die Nachrichten vor", Intent("news")),
        ("Was steht heute an?", Intent("calendar", "today")),
        ("Welche Termine habe ich morgen?", Intent("calendar", "tomorrow")),
        ("Zeig mir meinen Kalender", Intent("calendar", "week")),
        ("Spiel Musik", Intent("music", "play")),
        ("Mach die Musik aus", Intent("music", "pause")),
        ("Nächstes Lied bitte", Intent("music", "next")),
        ("Vorheriger Titel", Intent("music", "previous")),
        ("Was läuft gerade?", Intent("music", "now")),
        ("Öffne Spotify", Intent("music", "open")),
        ("Öffne den Kalender", Intent("open_calendar")),
        ("Öffne Office", Intent("office")),
        ("Zeig mir meine Dokumente", Intent("office")),
        ("Mach bitte den Kalender auf", Intent("open_calendar")),
        ("Zeig mir deinen Computer", Intent("files")),
        ("Öffne den Dateimanager", Intent("files")),
        ("Such im Internet nach Wetter in Köln", Intent("browser", "wetter in köln")),
        ("Google mal Ubuntu 26.04", Intent("browser", "ubuntu 26.04")),
        ("Öffne n-tv.de", Intent("browser", "n-tv.de")),
        ("Öffne den Browser", Intent("browser", "")),
    ],
)
def test_commands_are_recognised(said, intent):
    assert detect(said) == intent


@pytest.mark.parametrize("said", ["Wie geht es dir?", "Ich liebe Musik", "Was läuft bei dir so?", "Ja", "Mach das", ""])
def test_ordinary_talk_is_left_alone(said):
    assert detect(said) is None


class FakeOrch:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def local(self, method, path, *, json=None, params=None):
        self.calls.append((method, path))
        if path == "news":
            return {"ok": True, "items": [{"title": "Schnee im Rheinland", "summary": "Es schneit."}]}
        if path == "mail/inbox":
            return {"ok": True, "unread": 1, "items": [{"from": "Anna", "subject": "Hallo", "date": "", "unread": True}]}
        if path == "music":
            return {"ok": True, "running": True, "state": "playing", "title": "Lied", "artist": "Band"}
        return {"ok": True, "url": "https://duckduckgo.com/?q=x"}


def run(coro):
    return asyncio.run(coro)


def test_internet_needs_a_spoken_yes_every_time():
    orch = FakeOrch()
    apps = LocalApps(orch)
    note = run(apps.handle("Lies mir die Nachrichten vor", NOW))
    assert "NOT done it yet" in note and "n-tv.de" in note
    assert orch.calls == []  # nothing went online before the yes
    note = run(apps.handle("Ja, mach das", NOW))
    assert orch.calls == [("GET", "news")] and "Schnee im Rheinland" in note
    # The next request asks again.
    run(apps.handle("Lies mir die Nachrichten vor", NOW))
    assert orch.calls == [("GET", "news")]


def test_a_no_fetches_nothing():
    orch = FakeOrch()
    apps = LocalApps(orch)
    run(apps.handle("Habe ich neue Mails?", NOW))
    assert run(apps.handle("Nein, lass es", NOW)) == DENIED
    assert orch.calls == []
    assert run(apps.handle("Ja", NOW)) is None  # a later yes belongs to nothing


def test_something_else_cancels_the_question():
    orch = FakeOrch()
    apps = LocalApps(orch)
    run(apps.handle("Such im Internet nach Wetter", NOW))
    assert run(apps.handle("Wie geht es dir eigentlich?", NOW)) is None
    assert apps.pending is None and orch.calls == []


def test_music_needs_no_internet_and_runs_at_once():
    orch = FakeOrch()
    note = run(LocalApps(orch).handle("Spiel Musik", NOW))
    assert orch.calls == [("POST", "music")] and "Band – Lied" in note


def test_calendar_is_told_in_spoken_german():
    data = {
        "available": True,
        "items": [
            {"title": "Zahnarzt", "start": "2026-12-03T09:30:00+01:00", "end": "2026-12-03T10:00:00+01:00", "all_day": False, "location": "Bergheim"},
            {"title": "Geburtstag Anna", "start": "2026-12-04T00:00:00+01:00", "end": "2026-12-05T00:00:00+01:00", "all_day": True, "location": ""},
        ],
    }
    note = calendar_note(data, "tomorrow", NOW)
    assert "morgen, 9 Uhr 30: Zahnarzt (Bergheim)" in note and "Anna" not in note
    assert "Freitag, 4. Dezember, all day: Geburtstag Anna" in calendar_note(data, "week", NOW)
    assert "nothing is entered" in calendar_note(data, "today", NOW)
    assert "no calendars stored" in calendar_note({"available": False, "items": []}, "week", NOW)


def test_spoken_dates():
    assert spoken_day(NOW, NOW) == "heute"
    assert spoken_time(datetime(2026, 12, 3, 14, 0)) == "14 Uhr"


def test_mail_also_goes_to_the_post_screen():
    seen = {}

    class Orch(FakeOrch):
        async def local(self, method, path, *, json=None, params=None):
            seen[path] = params
            return await super().local(method, path, json=json, params=params)

    apps = LocalApps(Orch())
    run(apps.handle("Zeig mir meinen Posteingang", NOW))
    note = run(apps.handle("Ja", NOW))
    assert seen["mail/inbox"]["show"] == 1 and "Post" in note and "Anna" in note
