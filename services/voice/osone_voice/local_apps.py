"""Spoken commands for the apps on this computer: mail, calendar, music (Spotify), news, browser.

Matched without a language model, so they work the same with the local model and with Claude.
The work itself is done by the orchestrator (``/osone/local/...``); here is only: what was asked,
whether it needs the internet, and what One is told so she can answer in her own words.

Rule from the user since 0.9.1: OSone and One may always go online, without asking. So mail, news,
a web search or a web page are fetched at once, and One is told what came back.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class Intent:
    kind: str  # mail | news | browser | calendar | music | files | office | weather | tab | program
    arg: str = ""

    @property
    def online(self) -> bool:
        return self.kind in ("mail", "news", "browser")


_TRACK = r"(lied|song|titel|stück|track|musikstück)"
_MUSIC = r"(musik|lied|song|wiedergabe|spotify|player|titel|stück)"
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
    (re.compile(r"\b(öffne|starte|zeig\w*)\b.*\b(office|euro-?office|dokumente|textverarbeitung|tabellenkalkulation)\b"), "office", ""),
    (re.compile(r"\b(öffne|starte)\b.*\bkalender\b|\bkalender\b.*\b(öffnen|starten|aufmachen)\b|\bmach\w*\b.*\bkalender\b.*\bauf\b"), "open_calendar", ""),
    (re.compile(r"\b(öffne|starte|zeig\w*|mach\w*)\b.*\bspotify\b|\bspotify\b.*\b(öffnen|starten|auf)\b"), "music", "open"),
    (re.compile(rf"\b(über)?nächste[srn]?\s+{_TRACK}\b|\b{_TRACK}\s+(weiter|vor)\b|\büberspring\w*\b"), "music", "next"),
    (re.compile(rf"\b(vorherige[srn]?|letzte[srn]?|voriges?)\s+{_TRACK}\b|\b{_TRACK}\s+zurück\b"), "music", "previous"),
    (re.compile(rf"\b(was|welche[srn]?)\s+({_TRACK}\s+)?(läuft|spielt|höre ich)\b(?!.*\b(?:bei (?:dir|euch|ihm|ihr|uns)|kino|fernseh\w*|tv|radio|netflix|theater|programm)\b)"), "music", "now"),
    (
        re.compile(
            # "aus" only as the last word ("Musik aus", "mach die Musik aus"), not "ein Lied aus den Achtzigern"
            rf"\b{_MUSIC}\b.*\b(pause|pausier\w*|anhalten|stopp?\w*)\b|\b{_MUSIC}\b.*\baus(?:machen|schalten)?(?:\s+bitte)?\W*$"
            rf"|\b(pausier\w*|stopp\w*|halt\w*|beende\w*)\b.*\b{_MUSIC}\b"
        ),
        "music",
        "pause",
    ),
    (re.compile(r"\b(öffne|starte|zeig\w*)\b.*\b(musik ?player|musikspieler|musik-player)\b"), "music", "open"),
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

def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("’", "'")).strip()


_WEATHER = re.compile(
    r"\bwetter\b|\bwie (warm|kalt|heiß) (ist|wird)\b|\b(regnet|schneit|stürmt) es\b|\bwird es (regnen|schneien|warm|kalt)\b"
    r"|\bbrauch\w* ich\b.*\b(regenschirm|schirm|jacke|mütze)\b|\bwie ?viel grad\b|\btemperatur\b.*\b(draußen|heute|morgen|aktuell|jetzt)\b"
)
# Sentences that only mention a word are not commands: writing a mail is not reading the inbox, "meine
# Nachrichten" are messages and not the news, louder and quieter is not play and pause, and an appointment
# someone talks about is not a question about the calendar.
_NOT_READING_MAIL = re.compile(r"\b(schreib\w*|schick\w*|send\w*|antwort\w*|beantwort\w*|verfass\w*|weiterleit\w*|leite\w*|lösch\w*)\b")
_OWN_MESSAGES = re.compile(r"\b(meine[nr]?|deine[nr]?|neue[nr]?)\s+nachrichten\b|\bnachrichten?\s+(von|an|auf|bei|in)\b|\bwhatsapp\b")
_VOLUME = re.compile(r"\b(lauter|leiser|leise|laut|lautstärke)\b")
_ASKS = re.compile(r"\b(was|welche\w*|wann|wie viele|hab\w* ich|gibt es|gibt's|zeig\w*|lies|lese|sag\w*|nenn\w*|steh\w*|schau\w*|sieh\w*|prüf\w*|check\w*)\b|\?\s*$")
_CALENDAR_WORD = re.compile(r"\b(kalender|termine?n?)\b")
_NOT_TOMORROW = re.compile(r"\bguten morgen\b|\bheute (?:morgen|früh)\b|\bmorgens\b|\bam morgen\b")
_TIME_WORDS = {"montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonnabend", "sonntag", "wochenende", "morgen", "vormittag",
               "mittag", "nachmittag", "abend", "heute", "übermorgen", "januar", "februar", "märz", "april", "mai", "juni", "juli", "august",
               "september", "oktober", "november", "dezember"}  # fmt: skip


def asked_day(said: str) -> str:
    """'tomorrow' | 'dayafter' | '' out of a normalised sentence. "Guten Morgen" and "heute Morgen" are not tomorrow."""
    said = _NOT_TOMORROW.sub(" ", said)
    if "übermorgen" in said:
        return "dayafter"
    return "tomorrow" if re.search(r"\bmorgen\b", said) else ""


def place_name(found: str) -> str:
    """The town out of what stood after "in": 'Köln am Samstag' -> 'Köln', 'Frankfurt am Main' stays."""
    words = found.split()
    if not words or words[0] in _NOT_A_PLACE or words[0].lower() in _TIME_WORDS:
        return ""
    if words[-1].lower() in _TIME_WORDS:
        return words[0]
    return found


_WEATHER_PLACE = re.compile(r"\b(?:in|für|bei)\s+([A-ZÄÖÜ][\wäöüß.-]+(?:\s+(?:am|an der|im|ob der)\s+[A-ZÄÖÜ][\wäöüß-]+|\s+[A-ZÄÖÜ][\wäöüß-]+)?)")
_NOT_A_PLACE = {"Internet", "Netz", "Web", "Browser", "Deutschland", "Moment", "Zukunft", "Woche", "Nacht", "Reiter", "OSone", "One"}

# The tabs of the window by the names people say. Longer names first.
_TAB_NAMES: list[tuple[str, str]] = [
    (r"dein(?:en)? tag|meinen tag|tagesansicht|tages(?:plan|übersicht)", "tag"),
    (r"dein wetter|wetter(?:ansicht|seite|reiter)?", "wetter"),
    (r"schwarm", "schwarm"),
    (r"(?:deine |meine )?karten|chat(?:verlauf)?", "karten"),
    (r"(?:dein |mein )?gedächtnis", "gedaechtnis"),
    (r"(?:deine |meine )?(?:photos|fotos|bilder)", "photos"),
    (r"apps|programme|programmliste", "apps"),
    (r"startseite|start", "start"),
    (r"post", "post"),
    (r"(?:deine |meine )?messages|whatsapp|whatsie", "messages"),
    (r"(?:meine |deine )musik", "musik"),
]
_TAB = re.compile(
    r"\b(?:zeig\w*|öffne|geh\w*|wechs\w*|spring\w*|schalt\w*|bring\w*)\b(?:\s+\w+){0,4}?\s+(?:(?:den|zum|auf den|in den)\s+)?(?:reiter\s+|tab\s+)?("
    + "|".join(name for name, _ in _TAB_NAMES)
    + r")\b"
)
_PROGRAM = re.compile(r"^(?:one[, ]+)?(?:bitte )?(?:starte|öffne|start)\s+(?:mal |bitte |mir |das programm |die app |die anwendung )*(.{2,40}?)(?: bitte)?[.!]?$")


def detect(text: str) -> Intent | None:
    said = norm(text)
    if not said or len(said) > 160:
        return None
    if re.search(r"\b(reiter|tab)\b", said) and (m := _TAB.search(said)):
        # "Öffne den Reiter Wetter" asks for the tab, not for a weather report
        return Intent("tab", next(key for name, key in _TAB_NAMES if re.fullmatch(name, m.group(1))))
    if _WEATHER.search(said) and not _OPEN_SITE.search(said):
        place = _WEATHER_PLACE.search(text)
        name = place_name(place.group(1)) if place else ""
        return Intent("weather", f"{asked_day(said) or 'now'}|{name}")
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
            if kind == "mail" and _NOT_READING_MAIL.search(said):
                continue
            if kind == "news" and _OWN_MESSAGES.search(said):
                continue
            if kind == "music" and arg in ("play", "pause") and _VOLUME.search(said):
                continue
            if kind == "calendar":
                if _CALENDAR_WORD.search(said) and not _ASKS.search(said):
                    continue
                arg = "today" if re.search(r"\bheute\b", said) else "tomorrow" if asked_day(said) == "tomorrow" else "week"
            return Intent(kind, arg)
    if m := _TAB.search(said):
        return Intent("tab", next(key for name, key in _TAB_NAMES if re.fullmatch(name, m.group(1))))
    if m := _PROGRAM.match(said):
        return Intent("program", m.group(1).strip())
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

UNREACHABLE = "The part of you that does this on the computer did not answer. Say so honestly and briefly, in German."
TELL = " Say it in German, in your own words, naturally and briefly; no lists, no web addresses."


def search_note(query: str, data: dict[str, Any], shown: bool) -> str:
    on_screen = " The search is also on their screen in the browser inside OSone." if shown else ""
    if not data.get("ok") or not data.get("items"):
        return (
            f'You just searched the web for "{query}", but the search returned nothing usable '
            f'("{data.get("message", "")}").{on_screen} Say that honestly; do not make up an answer.' + TELL
        )
    lines = [f"- {r.get('title')} ({_host(r.get('url', ''))}): {r.get('snippet', '')[:300]}" for r in data["items"][:5]]
    return (
        f'You just searched the web for "{query}" (via {data.get("source", "a search engine")}). Results:\n'
        + "\n".join(lines)
        + f"\n{on_screen} Answer what they wanted to know from these results, in two to four sentences, and say "
        "where it comes from by name (for example \"laut Wikipedia\"). If the results do not answer it, say so." + TELL
    )


def page_note(address: str, data: dict[str, Any] | None) -> str:
    base = f'You just opened "{address}" in the browser inside OSone; the page is on their screen now.'
    if not data or not data.get("ok") or not data.get("text"):
        return base + " You could not read the page's text yourself. Tell them it is on screen, in a few words." + TELL
    return (
        f'{base} You have read it too. Title: "{data.get("title", "")}". Text of the page (beginning):\n'
        f'{data["text"][:2500]}\nTell them in one or two sentences what the page shows.' + TELL
    )


def weather_note(data: dict[str, Any], day: str) -> str:
    if not data.get("ok"):
        return f'You tried to get the weather, but: "{data.get("message", "")}". Say that honestly; do not guess the weather.' + TELL
    now, days, place = data.get("now") or {}, data.get("days") or [], (data.get("place") or {}).get("name", "")
    labels = ["today", "tomorrow", "the day after tomorrow", "in three days"]
    lines = [
        f"- {labels[i] if i < len(labels) else d.get('date')}: {d.get('word')}, {d.get('min')} to {d.get('max')} degrees, "
        f"chance of rain {d.get('rain_chance')} percent, wind up to {d.get('wind')} km/h"
        for i, d in enumerate(days)
    ]
    asked = {"now": "right now and today", "tomorrow": "tomorrow", "dayafter": "the day after tomorrow"}.get(day, "right now and today")
    return (
        f"You just got the weather for {place} from the weather service (Open-Meteo). Right now: {now.get('word')}, "
        f"{now.get('temperature')} degrees (feels like {now.get('feels')}), wind {now.get('wind')} km/h, humidity "
        f"{now.get('humidity')} percent.\n" + "\n".join(lines) + f"\nThey asked about {asked}. Tell them that, with the "
        "temperature and whether it rains, in two or three sentences; round the numbers the way one says them." + TELL
    )


def _host(url: str) -> str:
    m = re.match(r"https?://(?:www\.)?([^/]+)", url)
    return m.group(1) if m else url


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
            return "Spotify on their computer is not running, so nothing is playing." + TELL
        state = {"playing": "is playing", "paused": "is paused", "stopped": "is stopped"}.get(data.get("state", ""), "is open")
        return f"Spotify on their computer {state}" + (f': "{playing}".' if playing else ", no title is shown.") + TELL
    if not data.get("ok"):
        return f'You tried that on Spotify on their computer, but: "{data.get("message", "")}". Tell them.' + TELL
    did = {"open": "opened Spotify", "play": "started the music in Spotify", "pause": "paused the music", "next": "skipped to the next track",
           "previous": "went back to the previous track"}.get(action, "did that")  # fmt: skip
    return f"You just {did}" + (f'; now: "{playing}".' if playing and action != "pause" else ".") + " Confirm in a few words." + TELL


class Orch(Protocol):
    async def local(
        self, method: str, path: str, *, json: dict[str, Any] | None = None, params: dict[str, Any] | None = None
    ) -> dict[str, Any] | None: ...


class LocalApps:
    """Spoken commands for this conversation. Nothing waits for a yes any more: it is done at once."""

    def __init__(self, orch: Orch) -> None:
        self._orch = orch

    async def handle(self, text: str, now: datetime | None = None) -> str | None:
        """A note for the brain when the turn was one of ours, else None."""
        intent = detect(text)
        if intent is None:
            return None
        return await self._run(intent, now)

    async def _run(self, intent: Intent, now: datetime | None) -> str | None:
        now = now or datetime.now().astimezone()
        match intent.kind:
            case "mail":
                data = await self._orch.local("GET", "mail/inbox", params={"limit": 12, "show": 1})
                return mail_note(data, now) if data is not None else UNREACHABLE
            case "news":
                data = await self._orch.local("GET", "news", params={"limit": 6})  # six headlines: the local model's prompt has little room
                return news_note(data) if data is not None else UNREACHABLE
            case "browser":
                shown = await self._orch.local("POST", "browser", json={"query": intent.arg or "https://duckduckgo.com"})
                if shown is None:
                    return UNREACHABLE
                if not intent.arg:
                    return "You just opened the browser inside OSone; it is on their screen now. Say so in a few words." + TELL
                if re.fullmatch(_SITE, intent.arg):
                    return page_note(intent.arg, await self._orch.local("GET", "page", params={"url": intent.arg}))
                found = await self._orch.local("GET", "search", params={"q": intent.arg})
                return search_note(intent.arg, found or {"ok": False, "message": "no answer"}, shown=True)
            case "weather":
                day, _, place = intent.arg.partition("|")
                data = await self._orch.local("GET", "weather", params={"place": place})
                return weather_note(data, day) if data is not None else UNREACHABLE
            case "tab":
                opened = await self._orch.local("POST", "tab", json={"tab": intent.arg})
                if opened is None:
                    return UNREACHABLE
                if not opened.get("ok"):
                    return f'You tried to open a tab, but: "{opened.get("message", "")}". Tell them.' + TELL
                read = await self._orch.local("GET", "tab/read", params={"tab": intent.arg})
                seen = f" What it shows:\n{read['text'][:2500]}\n" if read and read.get("ok") and read.get("text") else ""
                return (
                    f'You just opened the tab "{opened.get("label")}" on their screen.{seen} Say that it is open and, if '
                    "it shows something worth saying, the most important of it in one or two sentences." + TELL
                )
            case "program":
                started = await self._orch.local("POST", "programs/start-by-name", json={"tab": intent.arg})
                if started is None or not started.get("ok"):
                    return None  # no such program: an ordinary sentence after all, One answers it herself
                return f'You just started the program on their computer: {started.get("message", intent.arg)} Confirm in a few words.' + TELL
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
            case "office":
                data = await self._orch.local("POST", "office/show")
                if data is None:
                    return UNREACHABLE
                return "You just opened the Office tab (Euro-Office, their documents) on screen. Confirm in a few words." + TELL
            case "open_calendar":
                data = await self._orch.local("POST", "calendar/open")
                if data is None:
                    return UNREACHABLE
                if data.get("ok"):
                    return "You just opened the calendar app of their Ubuntu computer (Kalender). Confirm in a few words." + TELL
                return f'You tried to open Ubuntu\'s calendar app, but: "{data.get("message", "")}". Tell them.' + TELL
            case _:
                if intent.arg == "now":
                    data = await self._orch.local("GET", "music")
                else:
                    data = await self._orch.local("POST", "music", json={"action": intent.arg})
                return music_note(intent.arg, data) if data is not None else UNREACHABLE

