"""Spoken commands for the apps on this computer: mail, calendar, MMP-1, news, Spotify, browser.

Matched without a language model, so they work the same with the local model and with Claude.
The work itself is done by the orchestrator (``/osone/local/...``); here is only: what was asked,
whether it needs the internet, and what One is told so she can answer in her own words.

Rule from the user: OSone may go online, but has to ask every time. So anything that needs the
internet (mail, news, browser) is first asked back, and only a spoken yes lets it happen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class Intent:
    kind: str  # mail | news | browser | calendar | music | spotify | files
    arg: str = ""

    @property
    def online(self) -> bool:
        return self.kind in ("mail", "news", "browser")


_TRACK = r"(lied|song|titel|stück|track|musikstück)"
_MUSIC = r"(musik|lied|song|wiedergabe|mmp|player|titel|stück)"
_MAIL = r"(e-?mails?|mails?|posteingang|postfach)"
_SITE = r"((?:https?://)?(?:[\w-]+\.)+(?:de|com|org|net|eu|io|info|tv|at|ch)(?:/\S*)?)"

_RULES: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(
            r"\bzeig\w* mir deinen (computer|rechner)\b|\b(öffne|starte|zeig\w*)\b.*\b(dateimanager|dateien|nautilus|ordner)\b"
        ),
        "files",
        "",
    ),
    (re.compile(r"\b(öffne|starte)\b.*\bkalender\b|\bkalender\b.*\b(öffnen|starten|aufmachen)\b|\bmach\w*\b.*\bkalender\b.*\bauf\b"), "open_calendar", ""),
    (re.compile(rf"\b(öffne|starte|zeig\w*|mach\w*)\b.*\bspotify\b|\bspotify\b.*\b(öffnen|starten|auf)\b"), "spotify", ""),
    (re.compile(rf"\b(über)?nächste[srn]?\s+{_TRACK}\b|\b{_TRACK}\s+(weiter|vor)\b|\büberspring\w*\b"), "music", "next"),
    (re.compile(rf"\b(vorherige[srn]?|letzte[srn]?|voriges?)\s+{_TRACK}\b|\b{_TRACK}\s+zurück\b"), "music", "previous"),
    (re.compile(rf"\b(was|welche[srn]?)\s+({_TRACK}\s+)?(läuft|spielt|höre ich)\b(?!.*\bbei (dir|euch|ihm|ihr|uns)\b)"), "music", "now"),
    (
        re.compile(
            rf"\b{_MUSIC}\b.*\b(pause|pausier\w*|anhalten|stopp?\w*|aus|leise)\b"
            rf"|\b(pausier\w*|stopp\w*|halt\w*|beende\w*)\b.*\b{_MUSIC}\b"
        ),
        "music",
        "pause",
    ),
    (re.compile(r"\b(öffne|starte|zeig\w*)\b.*\b(mmp|musik ?player|musikspieler|musik-player)\b"), "music", "open"),
    (re.compile(rf"\b(spiel\w*|starte|mach\w*|leg\w*)\b.*\b{_MUSIC}\b|\bmusik\s+(an|ab|weiter|bitte)\b|\bweiter\s*spielen\b"), "music", "play"),
    (re.compile(rf"\b{_MAIL}\b"), "mail", ""),
    (re.compile(r"\b(nachrichten|news|schlagzeilen|neuigkeiten)\b|\bn-?tv\b|\bwas gibt es neues\b|\bwas gibt's neues\b"), "news", ""),
    (re.compile(r"\b(kalender|termine?n?)\b|\bwas steht\b.*\b(an|heute|morgen|woche)\b|\bwas habe ich\b.*\b(heute|morgen|vor)\b"), "calendar", ""),
]

_SEARCH = re.compile(
    r"\b(?:such\w*|google\w*|recherchier\w*|schau\w*|zeig\w*(?: mir)?)\b(?P<a>.*?)\b(?:im|in dem|aus dem) (?:internet|netz|web|browser)\b(?P<b>.*)"
    r"|\bgoogle\w*\b(?P<c>.+)"
)
_OPEN_SITE = re.compile(rf"\b(?:öffne|zeig\w*|geh\w* auf|ruf\w*)\b.*?{_SITE}")
_OPEN_BROWSER = re.compile(r"\b(öffne|starte|zeig\w*)\b.*\bbrowser\b")
_LEAD = re.compile(r"^(?:\s*(?:bitte|mal|doch|mir|nach|was|etwas|über|zu|zum|zur|an|für|ob|,|:)\b)+\s*|\s*(?:bitte|an|nach)?\s*[.?!]*$")

YES = re.compile(
    r"^\W*(ja+|jo|jep|jawohl|klar|sicher|gern\w*|okay|ok|o\.k\.|in ordnung|mach( das| ruhig| mal)?|tu das|bitte|"
    r"einverstanden|erlaubt|darfst du|leg los|los|yes|go ahead)\b"
)
NO = re.compile(r"^\W*(nein|nee+|nö+|lass( es| das)?|nicht|stopp?|abbrechen|auf keinen fall|no|lieber nicht|doch nicht)\b")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("’", "'")).strip()


def detect(text: str) -> Intent | None:
    said = norm(text)
    if not said or len(said) > 160:
        return None
    if m := _OPEN_SITE.search(said):
        return Intent("browser", m.group(1))
    if m := _SEARCH.search(said):
        words = " ".join(p for p in (m.group("a"), m.group("b"), m.group("c")) if p)
        prev = None
        while prev != words:
            prev, words = words, _LEAD.sub("", words)
        if words:
            return Intent("browser", words)
    if _OPEN_BROWSER.search(said):
        return Intent("browser", "")
    for pattern, kind, arg in _RULES:
        if pattern.search(said):
            if kind == "calendar":
                arg = "today" if "heute" in said else "tomorrow" if "morgen" in said and "übermorgen" not in said else "week"
            return Intent(kind, arg)
    return None


# --------------------------------------------------------------------------- saying dates

_DAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
_MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def spoken_day(when: datetime, today: datetime) -> str:
    delta = (when.date() - today.date()).days
    if delta == 0:
        return "heute"
    if delta == 1:
        return "morgen"
    if delta == -1:
        return "gestern"
    return f"{_DAYS[when.weekday()]}, {when.day}. {_MONTHS[when.month - 1]}"


def spoken_time(when: datetime) -> str:
    return f"{when.hour} Uhr" + (f" {when.minute}" if when.minute else "")


def _dt(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- the notes One gets

ASK = (
    "They asked for something that needs the internet: {what}. You have NOT done it yet and must not pretend you "
    "have. The rule is that you ask before every trip online. Ask them, in one short German sentence, whether you "
    "may go online to {where} for this."
)
DENIED = "They said no to going online. Nothing was fetched. Acknowledge that in a few friendly German words."
UNREACHABLE = "The part of you that does this on the computer did not answer. Say so honestly and briefly, in German."
TELL = " Say it in German, in your own words, naturally and briefly; no lists, no web addresses."


def describe(intent: Intent) -> tuple[str, str]:
    """(what, where) for the permission question."""
    if intent.kind == "mail":
        return "reading the newest e-mails in their inbox (read-only)", "their mail server"
    if intent.kind == "news":
        return "the current headlines", "n-tv.de"
    if intent.arg:
        return f'showing "{intent.arg}" in the browser', "the internet"
    return "opening the browser", "the internet"


def mail_note(data: dict[str, Any], now: datetime) -> str:
    if not data.get("ok"):
        return (
            f'Reading the inbox did not work: "{data.get("message", "")}". Tell them that plainly; if it is not '
            "set up yet, the e-mail login is entered once in the Apps tab." + TELL
        )
    items = data.get("items") or []
    if not items:
        return "You just looked into their inbox (read-only): it is empty." + TELL
    lines = []
    for m in items[:6]:
        when = _dt(m.get("date", ""))
        day = f", {spoken_day(when, now)}" if when else ""
        lines.append(f'- {"UNREAD " if m.get("unread") else ""}from {m.get("from")}{day}: {m.get("subject")}')
    return (
        f"You just looked into their inbox (read-only, nothing was changed); the list is now on screen in the Post "
        f"tab. Unread: {data.get('unread', 0)}. "
        "Newest first:\n" + "\n".join(lines) + "\nTell them how many are unread and who wrote about what, "
        "the most recent three or four." + TELL
    )


def news_note(data: dict[str, Any]) -> str:
    if not data.get("ok"):
        return f'Fetching the news did not work: "{data.get("message", "")}". Tell them that plainly.' + TELL
    lines = [f"- {n.get('title')}: {n.get('summary', '')[:220]}" for n in (data.get("items") or [])[:6]]
    if not lines:
        return "n-tv.de returned no headlines just now." + TELL
    return (
        "You just fetched the current headlines from n-tv.de:\n" + "\n".join(lines) + "\nRead them the news: say it is "
        "from n-tv, then the five most important items, one or two sentences each. Go on for as long as that takes." + TELL
    )


def calendar_note(data: dict[str, Any], span: str, now: datetime) -> str:
    if not data.get("available"):
        return (
            "You looked for their calendar, but the Ubuntu calendar (GNOME Kalender) has no calendars stored on this "
            "computer yet. Tell them, and that entries appear as soon as they use the Kalender app." + TELL
        )
    label = {"today": "today", "tomorrow": "tomorrow", "week": "the next seven days"}[span]
    wanted = []
    for ev in data.get("items") or []:
        start = _dt(ev.get("start", ""))
        if start is None:
            continue
        delta = (start.date() - now.date()).days
        end = _dt(ev.get("end", "")) or start
        if span == "today" and not (delta == 0 or (delta < 0 and end.date() >= now.date())):
            continue
        if span == "tomorrow" and delta != 1:
            continue
        at = "all day" if ev.get("all_day") else spoken_time(start)
        place = f" ({ev['location']})" if ev.get("location") else ""
        wanted.append(f"- {spoken_day(start, now)}, {at}: {ev.get('title')}{place}")
    if not wanted:
        return f"You just looked into their Ubuntu calendar: nothing is entered for {label}." + TELL
    return (
        f"You just looked into their Ubuntu calendar. Appointments for {label}:\n" + "\n".join(wanted[:10]) + "\nTell them."
        + TELL
    )


def music_note(action: str, data: dict[str, Any]) -> str:
    playing = " – ".join(p for p in (data.get("artist"), data.get("title")) if p)
    if action == "now":
        if not data.get("running"):
            return "Their music player (thisismade MMP-1 Rust, say just MMP-1) is not running, so nothing is playing." + TELL
        state = {"playing": "is playing", "paused": "is paused", "stopped": "is stopped"}.get(data.get("state", ""), "is open")
        return f"Their music player (thisismade MMP-1 Rust, say just MMP-1) {state}" + (f': "{playing}".' if playing else ", no title is shown.") + TELL
    if not data.get("ok"):
        return f'You tried that on their music player (thisismade MMP-1 Rust, say just MMP-1), but: "{data.get("message", "")}". Tell them.' + TELL
    did = {"open": "opened MMP-1", "play": "started the music in MMP-1", "pause": "paused the music", "next": "skipped to the next track",
           "previous": "went back to the previous track"}.get(action, "did that")  # fmt: skip
    return f"You just {did}" + (f'; now: "{playing}".' if playing and action != "pause" else ".") + " Confirm in a few words." + TELL


class Orch(Protocol):
    async def local(
        self, method: str, path: str, *, json: dict[str, Any] | None = None, params: dict[str, Any] | None = None
    ) -> dict[str, Any] | None: ...


class LocalApps:
    """One conversation's state: at most one question waiting for a yes or no."""

    def __init__(self, orch: Orch) -> None:
        self._orch = orch
        self.pending: Intent | None = None

    async def handle(self, text: str, now: datetime | None = None) -> str | None:
        """A note for the brain when the turn was one of ours, else None."""
        said = norm(text)
        if self.pending is not None:
            waiting, self.pending = self.pending, None
            if YES.search(said) and detect(text) is None:
                return await self._run(waiting, now)
            if NO.search(said):
                return DENIED
        intent = detect(text)
        if intent is None:
            return None
        if intent.online:
            self.pending = intent
            what, where = describe(intent)
            return ASK.format(what=what, where=where)
        return await self._run(intent, now)

    async def _run(self, intent: Intent, now: datetime | None) -> str:
        now = now or datetime.now().astimezone()
        match intent.kind:
            case "mail":
                data = await self._orch.local("GET", "mail/inbox", params={"limit": 12, "show": 1})
                return mail_note(data, now) if data is not None else UNREACHABLE
            case "news":
                data = await self._orch.local("GET", "news", params={"limit": 8})
                return news_note(data) if data is not None else UNREACHABLE
            case "browser":
                data = await self._orch.local("POST", "browser", json={"query": intent.arg or "https://duckduckgo.com"})
                if data is None:
                    return UNREACHABLE
                shown = f'"{intent.arg}"' if intent.arg else "the browser"
                return (
                    f"You just opened {shown} in the browser inside OSone; the page is on their screen now. You cannot "
                    "see the page yourself. Tell them it is on screen, in a few words." + TELL
                )
            case "calendar":
                data = await self._orch.local("GET", "calendar", params={"days": 2 if intent.arg != "week" else 7})
                return calendar_note(data, intent.arg, now) if data is not None else UNREACHABLE
            case "files":
                data = await self._orch.local("POST", "files")
                if data is None:
                    return UNREACHABLE
                if data.get("ok"):
                    return "You just opened the file manager of their Ubuntu computer (Dateien). Confirm in a few words." + TELL
                return "You tried to open Ubuntu's file manager, but it was not found. Tell them." + TELL
            case "open_calendar":
                data = await self._orch.local("POST", "calendar/open")
                if data is None:
                    return UNREACHABLE
                if data.get("ok"):
                    return "You just opened the calendar app of their Ubuntu computer (Kalender). Confirm in a few words." + TELL
                return f'You tried to open Ubuntu\'s calendar app, but: "{data.get("message", "")}". Tell them.' + TELL
            case "spotify":
                data = await self._orch.local("POST", "spotify")
                if data is None:
                    return UNREACHABLE
                if data.get("ok"):
                    return "You just opened the Spotify app on their computer. Confirm in a few words." + TELL
                return "Spotify is not installed on this computer, so you could not open it. Tell them." + TELL
            case _:
                if intent.arg == "now":
                    data = await self._orch.local("GET", "music")
                else:
                    data = await self._orch.local("POST", "music", json={"action": intent.arg})
                return music_note(intent.arg, data) if data is not None else UNREACHABLE

