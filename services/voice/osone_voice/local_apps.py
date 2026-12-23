"""Spoken commands for the apps on this computer: mail, calendar, music (Spotify), news, browser.

Matched without a language model, so they are carried out exactly, whatever the model would make of them.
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
    kind: str  # mail | news | browser | calendar | music | files | office | weather | tab | program | press…
    arg: str = ""

    @property
    def online(self) -> bool:
        return self.kind in ("mail", "news", "browser", "press", "press_source", "press_topic", "press_open")


_TRACK = r"(lied|song|titel|stück|track|musikstück)"
_MUSIC = r"(musik|lied|song|wiedergabe|spotify|player|titel|stück)"
_MAIL = r"(e-?mails?|mails?|posteingang|postfach)"
_TLD = r"(?:de|com|org|net|eu|io|info|tv|at|ch|fr|nl|it|es|uk|us|be|dk|se|pl|app|dev|shop|online|me|ai|blog|berlin|koeln|nrw|gov|edu)"
_SITE = rf"((?:https?://)?(?:[\w-]+\.)+{_TLD}(?:/\S*)?)"

_RULES: list[tuple[re.Pattern[str], str, str]] = [
    # 4.0.0: MAIL-1 and the MMP-1 are pages of their own; "Öffne meine Mails" stays the older Post.
    (re.compile(r"\bmail[- ]?(?:1|eins)\b"), "tab", "mail1"),
    (re.compile(r"\b(?:öffne|starte|zeig\w*|geh\w*)\b.*\bmmp(?:[- ]?(?:1|eins))?\b"), "tab", "musik"),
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
    (re.compile(r"\b(öffne|starte|zeig\w*)\b.*\b(musik ?player|musikspieler|musik-player)\b"), "tab", "musik"),
    (re.compile(rf"\b(spiel\w*|starte|mach\w*|leg\w*)\b.*\b{_MUSIC}\b|\bmusik\s+(an|ab|weiter|bitte)\b|\bweiter\s*spielen\b"), "music", "play"),
    (re.compile(rf"\b{_MAIL}\b"), "mail", ""),
    (re.compile(r"\b(nachrichten|news|schlagzeilen|neuigkeiten)\b|\bn-?tv\b|\bwas gibt es neues\b|\bwas gibt's neues\b"), "news", ""),
    (re.compile(r"\b(kalender|termine?n?)\b|\bwas steht\b.*\b(an|heute|morgen|woche)\b|\bwas habe ich\b.*\b(heute|morgen|vor)\b"), "calendar", ""),
]

# Meine Presse-Nachrichten: read the sources aloud, ask what one source writes, which sources report on a
# topic, and open one news item in the browser ("Öffne die erste Nachricht von n-tv", "Öffne die dritte").
_LEAD_ARTICLE = re.compile(r"^(?:der|die|das|den|dem|des|ein|eine|einen)\s+")
_ORDINALS = {"erste": 1, "zweite": 2, "dritte": 3, "vierte": 4, "fünfte": 5, "sechste": 6, "siebte": 7, "achte": 8, "neunte": 9, "zehnte": 10, "letzte": -1}
_ORD = r"(erste|zweite|dritte|vierte|fünfte|sechste|siebte|achte|neunte|zehnte|letzte|\d{1,2})[nrs]?\.?"
_NEWS_ITEM = r"(?:nachricht|meldung|schlagzeile|artikel)"
_PRESS_READ = re.compile(r"\b(lies|lese|vorlesen|vorlies)\b.*\bpresse|\bpresse\w*\b.*\bvor(?:lesen)?\b|\bpresseschau\b.*\b(vor|bitte|hören)\b|\bwas steht in der presse\b")
_PRESS_SOURCE = re.compile(r"\bwas (?:schreibt|schreiben|berichtet|berichten|meldet|melden|bringt|bringen) (?:denn |heute |gerade )*(?:die |der |das )?(.{2,40}?)(?: denn| heute| gerade| aktuell| so)*\s*\??$")
_PRESS_TOPIC = re.compile(r"\b(?:welche|wer von den) (?:meiner |deiner )?(?:quellen|medien|zeitungen|sender)\w* (?:berichte\w*|schreib\w*|melde\w*) (?:über|von|zu|zum|zur) (.{2,60}?)\s*\??$|\bwer berichtet (?:über|von|zu) (.{2,60}?)\s*\??$")
_PRESS_OPEN_N = re.compile(rf"\b(?:öffne|zeig\w*)\b.*?\b{_ORD}\s+{_NEWS_ITEM}\b(?:\s+(?:von|bei|aus)\s+(?:der |dem |den )?(.{{2,40}}?))?(?:\s+im browser)?(?:\s+bitte)?[.!?]*$")
_PRESS_OPEN_SHORT = re.compile(rf"^(?:one[, ]+)?(?:bitte )?öffne (?:bitte |mir |mal )*(?:die |den )?{_ORD}(?: bitte)?(?: im browser)?[.!?]*$")
_PRESS_OPEN_TOPIC = re.compile(rf"\b(?:öffne|zeig\w*)\b.*?\b{_NEWS_ITEM}\s+(?:über|zu|zum|zur|mit|von)\s+(?:der |dem |den |die |das )?(.{{2,60}}?)(?:\s+im browser)?(?:\s+bitte)?[.!?]*$")


def _nth(word: str) -> int:
    return _ORDINALS[word] if word in _ORDINALS else int(word)


def press_intent(said: str) -> Intent | None:
    """A sentence about the press sources, or None. `said` is normalised (lower case)."""
    if m := _PRESS_OPEN_N.search(said):
        return Intent("press_open", f"{_nth(m.group(1))}|{(m.group(2) or '').strip()}|")
    if m := _PRESS_OPEN_SHORT.match(said):
        return Intent("press_open", f"{_nth(m.group(1))}||last")
    if m := _PRESS_OPEN_TOPIC.search(said):
        return Intent("press_open", f"0||{m.group(1).strip()}")
    if m := _PRESS_TOPIC.search(said):
        return Intent("press_topic", (m.group(1) or m.group(2)).strip())
    if _PRESS_READ.search(said):
        return Intent("press", "")
    if m := _PRESS_SOURCE.search(said):
        return Intent("press_source", m.group(1).strip())
    return None


_SEARCH = re.compile(
    r"\b(?:such\w*|google\w*|recherchier\w*|schau\w*|zeig\w*(?: mir)?)\b(?P<a>.*?)\b(?:im|in dem|aus dem) (?:internet|netz|web|browser)\b(?P<b>.*)"
    r"|\bgoogle\w*\b(?P<c>.+)"
)
_OPEN_SITE = re.compile(rf"\b(?:öffne|zeig\w*|geh\w* (?:auf|zu)|ruf\w*|besuch\w*|lade|surf\w* (?:auf|zu))\b.*?{_SITE}")
# 2.8.0: a site by its name, without an address ("Geh auf Spiegel", "Öffne die Seite von Wikipedia"). The name is
# looked up on the web and the site is put into the browser at once.
_PAGE_WORD = r"(?:(?:web|internet)?seite|website|homepage|internetauftritt)"
_SITE_NAME = re.compile(
    rf"^(?:one[, ]+)?(?:bitte )?(?:(?:geh\w*|surf\w*) (?:mal |bitte )*(?:auf|zu|zur|zum)|öffne|zeig\w*(?: mir)?|ruf\w*|lade|besuch\w*) (?:mal |bitte |mir )*"
    rf"(?:die |der |den |das )?{_PAGE_WORD} (?:von |vom |der |des |für )?(?P<a>.{{2,60}}?)(?: auf| an)?(?: bitte)?[.!?]*$"
    r"|^(?:one[, ]+)?(?:bitte )?(?:(?:geh\w*|surf\w*) (?:mal |bitte )*(?:auf|zu)|besuch\w*) (?:mal |bitte )*(?P<b>.{2,40}?)(?: bitte)?[.!?]*$"
)
_GO_TO = re.compile(r"^(?:one[, ]+)?(?:bitte )?(?:öffne|(?:geh\w*|surf\w*) (?:mal |bitte )*(?:auf|zu)|besuch\w*) ")
_NOT_A_SITE = re.compile(r"^(?:der|die|das|den|dem|des|ein|eine|einen|einem|mein|meine|meinen|meinem|dein|deine|deinen|alle|allen|alles|mich|mir|uns|dich|euch|ihn|sie|es|mal|bitte|hier|da|dort)\b|\b(?:fenster|tür|datei|dateien|ordner|dokument|dokumente|programm|app|reiter|tab|bett)\b")
_SPOKEN_DOT = re.compile(rf"(?<=[\w-]) ?(?:punkt|dot) ?(?=(?:[\w-]+ ?(?:punkt|dot) ?)*{_TLD}\b)")
_SPOKEN_DASH = re.compile(r"(?<=\w) (?:bindestrich|minus) (?=\w)")
_SPOKEN_WWW = re.compile(r"\bw ?w ?w(?=\.)")


def spoken_address(said: str) -> str:
    """An address as it is said and heard, written as an address: "spiegel punkt de" is "spiegel.de",
    "n bindestrich tv punkt de" is "n-tv.de", "w w w punkt wikipedia punkt org" is "www.wikipedia.org"."""
    if not re.search(r"\b(?:punkt|dot)\b", said):
        return said
    out = _SPOKEN_DOT.sub(".", _SPOKEN_DASH.sub("-", said))
    return _SPOKEN_WWW.sub("www", out)


def site_name(name: str) -> str | None:
    """The name of a site as it was said, or None when the words are plainly not a site ("das Fenster")."""
    name = name.strip(" .,!?\"'„“")
    if len(name) < 2 or len(name.split()) > 4 or _NOT_A_SITE.search(name):
        return None
    return name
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
    (r"(?:dein |mein |das )?tagebuch", "tagebuch"),
    (r"(?:deine |meine |die )?notizen|(?:die |meine )?(?:notiz)?zettel", "notizen"),
    (r"dein(?:en)? tag|meinen tag|tagesansicht|tages(?:plan|übersicht)", "tag"),
    (r"dein wetter|wetter(?:ansicht|seite|reiter)?", "wetter"),
    (r"schwarm", "schwarm"),
    (r"(?:deine |meine )?karten|(?:(?:dein|mein)(?:en)? |unser(?:en)? )?chat(?:verlauf)?", "karten"),
    (r"(?:dein |mein )?gedächtnis", "gedaechtnis"),
    (r"(?:deine |meine )?(?:photos|fotos|bilder)", "photos"),
    (r"apps|programme|programmliste", "apps"),
    (r"startseite|start", "start"),
    (r"post", "post"),
    (r"(?:meine |deine )?presse(?:-| )?nachrichten|presseschau|presse", "presse"),
    # 1.4.0. "spiele" alone is also a verb ("spiele Musik"), and "Amazon" or "DHL" alone may mean anything:
    # the tabs are opened by what they hold.
    (r"(?:meine |deine )?(?:dhl[- ]?(?:sendungen|lieferungen|pakete)|(?:sendungen|lieferungen|pakete) (?:bei|von) dhl)|meine sendungen", "lieferungen-dhl"),
    (r"(?:meine |deine )?(?:amazon[- ]?)?(?:lieferungen|pakete|bestellungen)(?: (?:bei|von) amazon)?", "lieferungen"),
    (r"(?:deine|meine) spiele|spiele(?:reiter|seite)", "spiele"),
    (r"(?:deine |meine )?messages|whatsapp|whatsie", "messages"),
    (r"mail[- ]?(?:1|eins)", "mail1"),
    (r"spotify", "spotify"),
    (r"(?:meine |deine )?musik", "musik"),
]
_TAB = re.compile(
    r"\b(?:zeig\w*|öffne|geh\w*|wechs\w*|spring\w*|schalt\w*|bring\w*)\b(?:\s+\w+){0,4}?\s+(?:(?:den|zum|auf den|in den)\s+)?(?:reiter\s+|tab\s+)?("
    + "|".join(name for name, _ in _TAB_NAMES)
    + r")\b"
)
_PROGRAM = re.compile(r"^(?:one[, ]+)?(?:bitte )?(?:starte|öffne|start)\s+(?:mal |bitte |mir |das programm |die app |die anwendung )*(.{2,40}?)(?: bitte)?[.!]?$")


def detect(text: str) -> Intent | None:
    said = spoken_address(norm(text))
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
    if press := press_intent(said):
        return press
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
            if (kind == "mail" or arg == "mail1") and _NOT_READING_MAIL.search(said):
                continue
            if kind == "news" and (_OWN_MESSAGES.search(said) or "presse" in said):
                continue  # "Öffne meine Presse-Nachrichten" is the tab, not n-tv read aloud
            if kind == "news" and _GO_TO.match(said):
                continue  # 2.8.0: "Öffne n-tv", "Geh auf n-tv" is the website, not the news read aloud
            if kind == "music" and arg in ("play", "pause") and _VOLUME.search(said):
                continue
            if kind == "music" and arg not in ("open", "now") and "spotify" in said:
                arg += ":spotify"  # said by name: this player, whichever one is set
            if kind == "calendar":
                if _CALENDAR_WORD.search(said) and not _ASKS.search(said):
                    continue
                arg = "today" if re.search(r"\bheute\b", said) else "tomorrow" if asked_day(said) == "tomorrow" else "week"
            return Intent(kind, arg)
    if m := _TAB.search(said):
        return Intent("tab", next(key for name, key in _TAB_NAMES if re.fullmatch(name, m.group(1))))
    if (m := _SITE_NAME.match(said)) and (name := site_name(m.group("a") or m.group("b") or "")):
        return Intent("site", name)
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


_NEWS_CUE = re.compile(r"\b(nachricht\w*|news|presse\w*|schlagzeile\w*|meldung\w*|passiert|geschehen|neues|berichte\w*|gelesen|zeitung\w*|was war|was ist mit|was gibt es zu|was weißt du über)\b")


def read_along_note(said: str, items: list[dict[str, Any]]) -> str:
    """The news One read along in the last 24 hours that fit what was just said, as lines for her note; "" when
    nothing fits well enough. One shared word is enough when the sentence asks about news, else two are needed,
    so an everyday sentence does not drag headlines in."""
    need = 1 if _NEWS_CUE.search(norm(said)) else 2
    lines = []
    for x in items:
        if not isinstance(x, dict) or int(x.get("score") or 0) < need or not x.get("title"):
            continue
        when = _dt(str(x.get("published") or ""))
        at = f", {spoken_time(when)}" if when else ""
        more = str(x.get("excerpt") or x.get("summary") or "")[:300]
        lines.append(f"- {x.get('source')}{at}: {str(x['title'])[:140]}" + (f" — {more}" if more else "") + (f" ({x['link']})" if x.get("link") else ""))
    return "\n".join(lines[:4])


def press_note(data: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """(the note, the headlines in the order they are numbered in it) for "Lies mir die Presse vor"."""
    sources = [s for s in data.get("sources") or [] if s.get("ok") and s.get("items")]
    if not sources:
        why = "; ".join(f"{s.get('name')}: {s.get('message')}" for s in data.get("sources") or []) or "no source is set up"
        return f'You tried to read their press sources, but nothing could be loaded ("{why}"). Tell them plainly.' + TELL, []
    each = 3 if len(sources) <= 5 else 2  # the local model's prompt has little room
    lines: list[str] = []
    order: list[dict[str, Any]] = []
    for s in sources:
        for item in s["items"][:each]:
            order.append({**item, "source": s.get("name")})
            lines.append(f"{len(order)}. {s.get('name')}: {str(item.get('title'))[:110]}")
    return (
        "You just loaded the newest headlines of their press sources (Meine Presse-Nachrichten):\n" + "\n".join(lines)
        + "\nRead them out source by source: name the source, then its headlines, one sentence each. They can say "
        '"Öffne die dritte" to open one in the browser.' + TELL
    ), order


def press_source_note(data: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    name = (data.get("source") or {}).get("name", "")
    order = [{**i, "source": name} for i in (data.get("items") or [])[:6]]
    lines = [f"{n}. {str(i.get('title'))[:110]}" for n, i in enumerate(order, 1)]
    return (
        f"You just loaded the newest news of {name}, one of their press sources:\n" + "\n".join(lines)
        + f"\nTell them what {name} writes: these headlines, one sentence each. They can say \"Öffne die zweite\" to open one." + TELL
    ), order


def press_topic_note(topic: str, data: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    order = list((data.get("items") or [])[:6])
    if not order:
        return f'You looked through their press sources for "{topic}": none of the loaded headlines mentions it. Tell them.' + TELL, []
    lines = [f"{n}. {i.get('source')}: {str(i.get('title'))[:110]}" for n, i in enumerate(order, 1)]
    return (
        f'You looked through their press sources for "{topic}". These report on it:\n' + "\n".join(lines)
        + "\nSay which sources report on it and, in a sentence each, what they write." + TELL
    ), order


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
    player = data.get("player") or "Spotify"
    if action == "now":
        if not data.get("running"):
            return f"{player} on their computer is not running, so nothing is playing." + TELL
        state = {"playing": "is playing", "paused": "is paused", "stopped": "is stopped"}.get(data.get("state", ""), "is open")
        return f"{player} on their computer {state}" + (f': "{playing}".' if playing else ", no title is shown.") + TELL
    if not data.get("ok"):
        return f'You tried that on {player} on their computer, but: "{data.get("message", "")}". Tell them.' + TELL
    did = {"open": f"opened {player}", "play": f"started the music in {player}", "pause": "paused the music", "next": "skipped to the next track",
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
        # The headlines One last read out, in their order: "Öffne die dritte" means one of these.
        self._last_press: list[dict[str, Any]] = []

    async def handle(self, text: str, now: datetime | None = None) -> str | None:
        """A note for the brain when the turn was one of ours, else None."""
        intent = detect(text)
        if intent is None:
            return None
        return await self._run(intent, now)

    async def _open_press(self, arg: str) -> str | None:
        """Open one news item in the browser inside OSone: the nth of a source, the nth of what was just read
        out, or the newest one about a topic."""
        nth_text, source, topic = (arg.split("|") + ["", ""])[:3]
        nth = int(nth_text or 0)
        items: list[dict[str, Any]] = []
        if source:
            data = await self._orch.local("GET", "press/source", params={"q": source})
            if data is None or not data.get("ok"):
                return None  # not one of their sources: not a press command after all
            name = (data.get("source") or {}).get("name", source)
            items = [{**i, "source": name} for i in data.get("items") or []]
        elif topic == "last":
            if not self._last_press:
                return None  # nothing was read out: "Öffne die dritte" means something else
            items = self._last_press
        else:
            await self._orch.local("GET", "press")
            data = await self._orch.local("GET", "press/search", params={"q": topic})
            if data is None:
                return UNREACHABLE
            items, nth = list(data.get("items") or []), 1
            if not items:
                return f'You looked for a news item about "{topic}" in their press sources, but none of the loaded headlines mentions it. Tell them.' + TELL
        index = len(items) - 1 if nth == -1 else nth - 1
        if not 0 <= index < len(items):
            return f"They asked for news item number {nth}, but there are only {len(items)}. Tell them, and nothing was opened." + TELL
        item = items[index]
        if not item.get("link"):
            return f'The news item "{item.get("title")}" has no web address in its feed, so it could not be opened. Tell them.' + TELL
        shown = await self._orch.local("POST", "browser", json={"url": item["link"]})
        if shown is None:
            return UNREACHABLE
        await self._orch.local("POST", "press/opened", json={"link": item["link"], "source": str(item.get("source") or "")})
        return (
            f'You just opened this news item in the browser inside OSone; it is on their screen now: "{item.get("title")}" '
            f"({item.get('source')}). Say so in a few words." + TELL
        )

    async def _open_site(self, name: str) -> str:
        """"Öffne Spiegel": the site with that name goes into the browser inside OSone at once, without asking."""
        opened = await self._orch.local("POST", "site", json={"name": name})
        if opened is None:
            return UNREACHABLE
        if not opened.get("ok"):
            return f'You could not open a website called "{name}". Say so honestly, in German, and ask them to say the address.'
        host = str(opened.get("host") or name)
        match opened.get("how"):
            case "search":
                return f'You found no website called "{name}"; the browser inside OSone now shows the web search for it. Say that in a few words.' + TELL
            case "result":
                return (
                    f'You looked "{name}" up on the web and opened the first result, {host}, in the browser inside OSone; it is on their '
                    "screen now. Say that in a few words, and that they can say the address if they meant another page." + TELL
                )
            case _:
                return f"You just opened {host} in the browser inside OSone; the page is on their screen now. Say so in a few words." + TELL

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
            case "site":
                return await self._open_site(intent.arg)
            case "program":
                started = await self._orch.local("POST", "programs/start-by-name", json={"tab": intent.arg})
                if started is None or not started.get("ok"):
                    # 2.8.0: no such program. "Öffne Spiegel" then means the website of that name.
                    if started is not None and (name := site_name(intent.arg)):
                        return await self._open_site(name)
                    return None  # an ordinary sentence after all, One answers it herself
                return f'You just started the program on their computer: {started.get("message", intent.arg)} Confirm in a few words.' + TELL
            case "press":
                data = await self._orch.local("GET", "press")
                if data is None:
                    return UNREACHABLE
                note, self._last_press = press_note(data)
                return note
            case "press_source":
                data = await self._orch.local("GET", "press/source", params={"q": intent.arg})
                if data is None or not data.get("ok"):
                    return None  # no such source: an ordinary question after all, One answers it herself
                note, self._last_press = press_source_note(data)
                return note
            case "press_topic":
                await self._orch.local("GET", "press")  # makes sure the sources are loaded
                data = await self._orch.local("GET", "press/search", params={"q": _LEAD_ARTICLE.sub("", intent.arg)})
                if data is None:
                    return UNREACHABLE
                note, order = press_topic_note(intent.arg, data)
                self._last_press = order or self._last_press
                return note
            case "press_open":
                return await self._open_press(intent.arg)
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
                    action, _, player = intent.arg.partition(":")
                    data = await self._orch.local("POST", "music", json={"action": action, "player": "spotify" if action == "open" else player})
                return music_note(intent.arg.partition(":")[0], data) if data is not None else UNREACHABLE

