"""Spoken commands for mail, calendar, music (Spotify), news and the browser."""

from __future__ import annotations

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from osone_voice.local_apps import Intent, LocalApps, calendar_note, detect, spoken_day, spoken_time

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
        ("Such im Internet nach Wetter in Köln", Intent("weather", "now|Köln")),
        ("Such im Internet nach Rezepten für Apfelkuchen", Intent("browser", "rezepten für apfelkuchen")),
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
        self.search = {
            "ok": True,
            "source": "DuckDuckGo",
            "items": [{"title": "Kölner Dom", "url": "https://de.wikipedia.org/wiki/K%C3%B6lner_Dom", "snippet": "Der Dom ist 157 Meter hoch."}],
        }

    async def local(self, method, path, *, json=None, params=None):
        self.calls.append((method, path))
        if path == "news":
            return {"ok": True, "items": [{"title": "Schnee im Rheinland", "summary": "Es schneit."}]}
        if path == "mail/inbox":
            return {"ok": True, "unread": 1, "items": [{"from": "Anna", "subject": "Hallo", "date": "", "unread": True}]}
        if path == "music":
            return {"ok": True, "running": True, "state": "playing", "title": "Lied", "artist": "Band"}
        if path == "search":
            return self.search
        if path == "page":
            return {"ok": True, "title": "Seite", "text": "Seitentext"}
        return {"ok": True, "url": "https://duckduckgo.com/?q=x"}


def run(coro):
    return asyncio.run(coro)


def test_going_online_happens_at_once_without_asking():
    orch = FakeOrch()
    apps = LocalApps(orch)
    note = run(apps.handle("Lies mir die Nachrichten vor", NOW))
    assert orch.calls == [("GET", "news")] and "Schnee im Rheinland" in note
    note = run(apps.handle("Habe ich neue Mails?", NOW))
    assert orch.calls[-1] == ("GET", "mail/inbox") and "Anna" in note
    assert run(apps.handle("Ja, mach das", NOW)) is None  # a yes belongs to nothing any more


def test_a_web_search_is_run_shown_and_its_results_are_given_to_one():
    orch = FakeOrch()
    note = run(LocalApps(orch).handle("Such im Internet nach der Höhe des Kölner Doms", NOW))
    assert orch.calls == [("POST", "browser"), ("GET", "search")]
    assert "157 Meter" in note and "wikipedia.org" in note and "laut Wikipedia" in note


def test_an_empty_search_is_admitted_and_a_page_is_read():
    orch = FakeOrch()
    orch.search = {"ok": False, "items": [], "message": "keine Treffer"}
    note = run(LocalApps(orch).handle("Such im Internet nach qqqq", NOW))
    assert "returned nothing usable" in note and "do not make up" in note
    note = run(LocalApps(orch).handle("Öffne n-tv.de", NOW))
    assert orch.calls[-2:] == [("POST", "browser"), ("GET", "page")] and "Seitentext" in note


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
    note = run(apps.handle("Zeig mir meinen Posteingang", NOW))
    assert seen["mail/inbox"]["show"] == 1 and "Post" in note and "Anna" in note


# --- 1.0.2: a word in a sentence is not a command


@pytest.mark.parametrize(
    ("said", "intent"),
    [
        ("Guten Morgen, wie wird das Wetter heute?", Intent("weather", "now|")),
        ("Wie wird das Wetter morgen?", Intent("weather", "tomorrow|")),
        ("Wie wird das Wetter in Köln am Samstag?", Intent("weather", "now|Köln")),
        ("Wetter in Frankfurt am Main", Intent("weather", "now|Frankfurt am Main")),
        ("Guten Morgen, was steht an?", Intent("calendar", "week")),
        ("Habe ich heute morgen Termine?", Intent("calendar", "today")),
        ("Was habe ich morgen früh vor?", Intent("calendar", "tomorrow")),
        ("Öffne den Reiter Wetter", Intent("tab", "wetter")),
        ("Mach die Musik aus", Intent("music", "pause")),
        ("Musik aus bitte", Intent("music", "pause")),
        ("Was läuft gerade?", Intent("music", "now")),
        ("Habe ich neue Mails?", Intent("mail", "")),
        ("Lies mir die Nachrichten vor", Intent("news", "")),
    ],
)
def test_what_is_meant_decides(said, intent):
    assert detect(said) == intent


@pytest.mark.parametrize(
    "said",
    [
        "Such ein Lied aus den Achtzigern",
        "Schreib eine Mail an Tom",
        "Zeig mir meine Nachrichten",
        "Ich hatte heute einen blöden Termin",
        "Mach die Musik lauter",
        "Was läuft heute im Kino?",
    ],
)
def test_a_mentioned_word_sets_off_nothing(said):
    assert detect(said) is None
