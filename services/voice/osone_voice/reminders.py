"""Erinnerungen und Timer by voice (5.0.0): "Erinnere mich morgen um neun an den Zahnarzt", "Timer auf zehn Minuten".

Recognised without the language model. One always repeats the day and the hour she understood, so a misheard time is
noticed at once. What she says when the time has come is put together by the orchestrator (reminders.py there).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

ASK_SECONDS = 60  # how long an answer to "Wann?" counts
DONE_SECONDS = 180  # how long "Erledigt" and "Später" mean what she has just said

_UNITS = {"null": 0, "ein": 1, "eine": 1, "einer": 1, "einem": 1, "einen": 1, "eins": 1, "zwei": 2, "zwo": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6,
          "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12, "dreizehn": 13, "vierzehn": 14, "fünfzehn": 15, "sechzehn": 16,
          "siebzehn": 17, "achtzehn": 18, "neunzehn": 19}  # fmt: skip
_TENS = {"zwanzig": 20, "dreißig": 30, "vierzig": 40, "fünfzig": 50, "sechzig": 60, "siebzig": 70, "achtzig": 80, "neunzig": 90}
_WORDS = {**_UNITS, **_TENS, **{f"{'ein' if u == 'eins' else u}und{t}": n + m for u, n in _UNITS.items() if 1 <= n <= 9 and u not in ("eine", "einer", "einem", "einen", "zwo") for t, m in _TENS.items()}}
_N = r"(?:\d{1,4}|" + "|".join(sorted(_WORDS, key=len, reverse=True)) + r")"
_DAYS = ["montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"]
_MONTHS = ["januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november", "dezember"]


def _num(word: str) -> int:
    return int(word) if word.isdigit() else _WORDS[word.lower()]


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# ------------------------------------------------------------------ spans of time

_SPAN = [
    (_rx(r"\b(?:einer? |ne )?dreiviertel ?stunde\b"), lambda m: 2700),
    (_rx(r"\b(?:einer? |ne )?viertel ?stunde\b"), lambda m: 900),
    (_rx(r"\b(?:einer? |ne )?halben? stunde\b"), lambda m: 1800),
    (_rx(r"\b(?:anderthalb|eineinhalb) stunden\b"), lambda m: 5400),
    (_rx(r"\b(?:anderthalb|eineinhalb) minuten\b"), lambda m: 90),
    (_rx(r"\b(zwei|drei|vier|fünf)einhalb (stunden|minuten)\b"), lambda m: (_WORDS[m[1].lower()] + 0.5) * (3600 if m[2].lower() == "stunden" else 60)),
    (_rx(r"\b(\d+)[,.](\d) ?(?:stunden|std\.?|h)(?!\w)"), lambda m: float(f"{m[1]}.{m[2]}") * 3600),
    (_rx(rf"\b({_N})[ -]?(?:stunden?|std\.?|h)(?!\w)"), lambda m: _num(m[1]) * 3600),
    (_rx(rf"\b({_N})[ -]?(?:minuten?|min\.?)(?!\w)"), lambda m: _num(m[1]) * 60),
    (_rx(rf"\b({_N})[ -]?(?:sekunden?|sek\.?)(?!\w)"), lambda m: _num(m[1])),
]


def take_span(text: str) -> tuple[float, str]:
    """(seconds, the text without them); 0 when no span is named."""
    total = 0.0
    for pattern, seconds in _SPAN:
        m = pattern.search(text)
        if m:
            total += seconds(m)
            text = f"{text[: m.start()]} \x00 {text[m.end() :]}"
    text = re.sub(r"\x00(?:\s+und)?\s+\x00", "\x00", text)
    text = re.sub(r"\b(?:in|nach|auf|für|von|über)\s+(?:etwa |ungefähr |genau )?\x00", " ", text, flags=re.IGNORECASE).replace("\x00", " ")
    return total, " ".join(text.split())


# ------------------------------------------------------------------ day and hour

_PART = [
    (_rx(r"\b(?:in der |heute )?(?:früh|morgens|vormittags?)\b|\bam (?:morgen|vormittag)\b"), "am"),
    (_rx(r"\b(?:am |heute )?(?:nachmittags?|abends?)\b"), "pm"),
    (_rx(r"\b(?:am )?(?:mittags?)\b"), "noon"),
    (_rx(r"\b(?:in der )?(?:nachts?)\b"), "night"),
]
_HOUR = [
    (_rx(rf"\b(?:um |gegen )?halb ({_N})\b(?: uhr)?"), lambda m: (_num(m[1]) - 1, 30)),
    (_rx(rf"\b(?:um |gegen )?viertel nach ({_N})\b(?: uhr)?"), lambda m: (_num(m[1]), 15)),
    (_rx(rf"\b(?:um |gegen )?(?:viertel vor|dreiviertel) ({_N})\b(?: uhr)?"), lambda m: (_num(m[1]) - 1, 45)),
    (_rx(rf"\b(?:um |gegen )?({_N}) (?:minuten )?nach ({_N})\b(?: uhr)?"), lambda m: (_num(m[2]), _num(m[1]))),
    (_rx(rf"\b(?:um |gegen )?({_N}) (?:minuten )?vor ({_N})\b(?: uhr)?"), lambda m: (_num(m[2]) - 1, 60 - _num(m[1]))),
    (_rx(r"\b(?:um |gegen )?(\d{1,2}):(\d{2})(?: uhr)?\b"), lambda m: (int(m[1]), int(m[2]))),
    (_rx(r"\b(?:um |gegen )?(\d{1,2})\.(\d{2}) uhr\b"), lambda m: (int(m[1]), int(m[2]))),
    (_rx(rf"\b(?:um |gegen )?({_N}) uhr ({_N})\b"), lambda m: (_num(m[1]), _num(m[2]))),
    (_rx(rf"\b(?:um |gegen )?({_N}) uhr\b"), lambda m: (_num(m[1]), 0)),
    (_rx(rf"\b(?:um|gegen) ({_N})\b"), lambda m: (_num(m[1]), 0)),
]


@dataclass
class When:
    day: date | None = None
    clock: tuple[int, int] | None = None
    part: str = ""

    def due(self, now: datetime) -> datetime | None:
        """The moment meant; None while the hour is missing or makes no sense."""
        if self.clock is None:
            return None
        h, m = self.clock
        h %= 24
        if not 0 <= m < 60:
            return None
        if self.part in ("pm", "noon") and 1 <= h < 12 and not (self.part == "noon" and h == 11):
            h += 12
        sure = bool(self.part) or h > 12 or h == 0
        if self.day is None or self.day == now.date():
            at = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if at <= now and not sure and h < 12:
                at += timedelta(hours=12)  # "um drei", said in the morning
            return at + timedelta(days=1) if at <= now and self.day is None else at
        if not sure and 1 <= h <= 5:
            h += 12  # "morgen um drei" means the afternoon; One repeats it
        return datetime(self.day.year, self.day.month, self.day.day, h, m)


def take_when(text: str, now: datetime) -> tuple[When, str]:
    """Day and hour out of a sentence, and the sentence without them."""
    when = When()
    today = now.date()

    def cut(m: re.Match[str]) -> None:
        nonlocal text
        text = f"{text[: m.start()]} {text[m.end() :]}"

    # The date first: "am 3. Januar" holds a number that is no hour.
    if m := _rx(rf"\b(?:am |den )?(\d{{1,2}}|{_N}(?:te[nr]?|ste[nr]?))\.? ?({'|'.join(_MONTHS)})(?: (\d{{4}}))?\b").search(text):
        raw = m[1] if m[1].isdigit() else re.sub(r"(?:ste|te)[nr]?$", "", m[1].lower())
        number = _num(raw) if raw.isdigit() or raw in _WORDS else {"ers": 1, "drit": 3, "sieb": 7, "ach": 8}.get(raw, 0)
        when.day = _future(today, number, _MONTHS.index(m[2].lower()) + 1, int(m[3]) if m[3] else 0)
        cut(m)
    elif m := _rx(r"\b(?:am |den )?(\d{1,2})\. ?(\d{1,2})\.(?: ?(\d{4}))?(?!\d)(?! ?uhr)").search(text):
        when.day = _future(today, int(m[1]), int(m[2]), int(m[3]) if m[3] else 0)
        cut(m)
    elif m := _rx(rf"\bin ({_N}) (tag(?:en)?|wochen?)\b").search(text):
        when.day = today + timedelta(days=_num(m[1]) * (7 if m[2].lower().startswith("w") else 1))
        cut(m)
    elif m := _rx(r"\bübermorgen\b").search(text):
        when.day = today + timedelta(days=2)
        cut(m)
    elif m := _rx(rf"\b(?:am |an diesem |diesen |nächsten |kommenden |am nächsten |am kommenden )?({'|'.join(_DAYS)}|sonnabend)(morgen|vormittag|mittag|nachmittag|abend)?\b").search(text):
        name = "samstag" if m[1].lower() == "sonnabend" else m[1].lower()
        when.day = today + timedelta(days=(_DAYS.index(name) - today.weekday() - 1) % 7 + 1)
        when.part = {"morgen": "am", "vormittag": "am", "mittag": "noon", "nachmittag": "pm", "abend": "pm"}.get((m[2] or "").lower(), "")
        cut(m)
    elif m := _rx(r"\bheute (?:früh|morgen)\b").search(text):
        when.day, when.part = today, "am"
        cut(m)
    elif m := _rx(r"(?<!\bam )\bmorgen\b").search(text):
        when.day = today + timedelta(days=1)
        cut(m)
    elif m := _rx(r"\bheute\b").search(text):
        when.day = today
        cut(m)
    if m := _rx(r"\b(?:um |gegen )?mitternacht\b").search(text):
        when.clock, when.part = (0, 0), "night"
        if when.day is not None:
            when.day += timedelta(days=1)  # "heute um Mitternacht" is the end of today
        cut(m)
    for pattern, clock in _HOUR:
        if when.clock is None and (m := pattern.search(text)):
            when.clock = clock(m)
            cut(m)
    for pattern, part in _PART:
        if not when.part and (when.clock is not None or when.day is not None) and (m := pattern.search(text)):
            when.part = part
            cut(m)
    return when, " ".join(text.split())


def _future(today: date, day: int, month: int, year: int) -> date | None:
    for y in (year,) if year else (today.year, today.year + 1):
        try:
            d = date(y, month, day)
        except ValueError:
            continue
        if d >= today:
            return d
    return None


# ------------------------------------------------------------------ what is asked for

_ONE = r"^\W*(?:(?:hey|hallo) )?(?:one\b[,!. ]*)?(?:bitte[, ]+)?"
_REMIND = _rx(r"\berinner(?:e|st|n|)\b")
_NOT_REMIND = _rx(r"\bich (?:kann |konnte |könnte )?(?:mich )?(?:\w+ )?erinner|\berinnere? ich\b|\berinner(?:st|n)? du dich\b|\bkannst du dich\b|\berinnerst dich\b|\bwir\b.*\berinner")
_WAKE = _rx(_ONE + r"(?:(?:kannst|könntest|würdest) du mich\b(?P<a>.*)\bwecken|weck\w* mich\b(?P<b>.*))[.!?]*$")
_TIMER = _rx(r"\b(?:\w+-)?(?:timer|eieruhr|kurzzeitwecker|stoppuhr)\b|\bminutentimer\b")
_AGAIN = _rx(r"\b(?:jeden|jede|jedes|täglich|wöchentlich|monatlich|immer)\b")
_LIST = _rx(r"\b(?:welche|was für|lies|zeig|sag|nenn)\w*\b.{0,30}\berinnerungen\b|\b(?:habe|hab) ich\b.{0,20}\berinnerung(?:en)?\b|\bworan\b.{0,40}\berinnern\b")
_DROP = _rx(r"\b(?:lösch|streich|entfern|vergiss|stopp?|stoppe|beende|brich|abbrech|schalt|mach|nimm)\w*\b")
_LEFT = _rx(r"\bwie (?:lange|viel)\b|\bwann\b|\bläuft\b.{0,30}\b(?:noch|timer)\b|\bwelche\b")


def _clean(text: str) -> str:
    """What to be reminded of, as it stands after "erinnern:"."""
    t = " ".join(text.split()).strip(" ,.!?")
    t = _rx(r"^(?:bitte|mal|doch|dann|und|auch)\b[, ]*").sub("", t)
    t = _rx(r"\b(?:bitte|mal)$").sub("", t).strip(" ,")
    t = _rx(r"^(?:daran|dran)\b[, ]*").sub("", t)
    if m := _rx(r"^dass ich (.+?) (?:muss|soll|sollte|will|wollte|möchte)$").match(t):
        return m[1].strip(" ,")
    t = _rx(r"^dass ich\b").sub("dass du", t)
    t = _rx(r"^an(?:s|m)?\b (?:(?:den|die|das|dem|der) )?(?=\S)").sub("", t)
    return t.strip(" ,")


@dataclass
class Wish:
    """kind: add, ask (the time is missing), again (repeating is not possible), list, drop, left."""

    kind: str
    text: str = ""
    timer: bool = False
    seconds: float = 0
    due: datetime | None = None
    when: When | None = None


def parse(said: str, now: datetime) -> Wish | None:
    """What a sentence wants with reminders and timers; None when it wants something else."""
    said = " ".join(said.split())
    if not said or len(said) > 240:
        return None
    if _TIMER.search(said):
        return _parse_timer(said)
    if _LIST.search(said):
        return Wish("list")
    if m := _rx(_ONE + r"(?:lösch|streich|entfern|vergiss)\w*(?: bitte| mal)*(?: die| meine)? erinnerung(?: (?:an|für|mit|zu))?(?: (?:den|die|das|dem|der))? (?P<w>.+?)[.!?]*$").match(said):
        return Wish("drop", m["w"])
    wake = _WAKE.match(said)
    if wake:
        rest = wake["a"] or wake["b"] or ""
    else:
        if not _REMIND.search(said) or not _rx(r"\bmich\b").search(said) or _NOT_REMIND.search(said):
            return None
        rest = _rx(_ONE).sub("", said)
        rest = _rx(r"^(?:kannst|könntest|würdest|kanntest|sollst) du\b").sub("", rest)
        rest = _rx(r"^(?:du )?(?:sollst|musst|kannst) mich\b|^ich (?:möchte|will),? dass du mich\b").sub("", rest)
        rest = _rx(r"\bmich\b").sub(" ", _REMIND.sub(" ", rest, count=1), count=1)
        rest = _rx(r"^\s*du\b").sub(" ", rest)
    if _AGAIN.search(rest):
        return Wish("again")
    span, left = take_span(rest)
    if span:
        return Wish("add", "aufstehen" if wake else _clean(left), seconds=span)
    when, left = take_when(rest, now)
    text = "aufstehen" if wake else _clean(left)
    due = when.due(now)
    return Wish("add" if due else "ask", text, due=due, when=when)


def _parse_timer(said: str) -> Wish | None:
    span, left = take_span(said)
    name = ""
    if m := _rx(r"\b(?:für|namens) (?:den |die |das |meine[nr]? |mein )?(.+?)(?: (?:stellen|starten|an|ein|bitte|auf))?[.!?]*$").search(left):
        name = m[1].strip(" ,.")
    if _LEFT.search(said) and not (span and _rx(r"\bstell").search(said)):
        return Wish("left", timer=True)
    if span:
        return Wish("add", name, timer=True, seconds=span)
    if _DROP.search(said) or _rx(r"\btimer (?:aus|stopp?|abbrechen|löschen|beenden)\b").search(said):
        word = _rx(r"\b(?:den|der|die|das|mein\w*)? ?([\wäöüß]+)-timer\b").search(said)
        return Wish("drop", name or (word[1] if word else ""), timer=True)
    if _rx(r"\b(?:stell|start|setz|mach)\w*\b|^\W*timer\W*$").search(said):
        return Wish("ask", name, timer=True)
    return None


def answered(wish: Wish, said: str, now: datetime) -> Wish | None:
    """What the answer to One's question adds to the wish; None when it is no answer to it."""
    if len(said.split()) > 12:
        return None
    span, left = take_span(said)
    if wish.timer:
        if not span:  # "Zehn" is enough for "Auf wie viele Minuten?"
            m = _rx(rf"\W*({_N})\W*").fullmatch(said)
            span = _num(m[1]) * 60 if m else 0
        return Wish("add", wish.text, timer=True, seconds=span) if span else None
    when, rest = (None, left) if span else take_when(said, now)
    text = wish.text if len(wish.text) >= 2 else _clean(rest)
    if span:
        return Wish("add", text, seconds=span)
    assert when is not None
    if when.clock is None and (m := _rx(rf"\W*(?:um )?({_N})\W*").fullmatch(said)):
        when.clock = (_num(m[1]), 0)
    if when.clock is None and when.day is None and not (len(wish.text) < 2 and text):
        return None
    if wish.when is not None:
        when = When(when.day or wish.when.day, when.clock or wish.when.clock, when.part or wish.when.part)
    due = when.due(now)
    return Wish("add" if due else "ask", text, due=due, when=when)


def later(said: str) -> float:
    """Right after a reminder: "Später", "Noch mal in zehn Minuten". Seconds, 0 when it is not meant."""
    if len(said.split()) > 9 or not _rx(r"\b(?:später|schlummer\w*|noch ?mal|nochmal|wieder)\b").search(said):
        return 0
    return take_span(said)[0] or 600


def done(said: str) -> bool:
    """Right after a reminder: "Erledigt", "Danke", "Okay, mach ich"."""
    words = re.findall(r"[a-zäöüß]+", said.lower())
    known = {"erledigt", "danke", "okay", "ok", "gut", "alles", "klar", "mach", "mache", "ich", "ist", "das", "schon", "gemacht", "habe", "hab", "one", "dir", "ja", "stopp", "stop", "aus", "super", "prima"}
    return 0 < len(words) <= 6 and all(w in known for w in words) and bool({"erledigt", "danke", "okay", "ok", "gemacht", "mach", "mache", "klar", "gut", "stopp", "stop", "aus", "super", "prima"} & set(words))


# ------------------------------------------------------------------ what One says

UNREACHABLE_SAY = "Erinnerungen kann ich gerade nicht erreichen. Der Teil von mir, der das am Rechner macht, antwortet nicht."
AGAIN_SAY = "Wiederkehrende Erinnerungen kann ich noch nicht. Sag mir einen einzelnen Zeitpunkt, dann mache ich es."
OPEN_NOTE = " Dafür muss OSone dann offen sein."


def length(seconds: float) -> str:
    s = max(0, round(seconds))
    h, m, sec = s // 3600, s % 3600 // 60, s % 60
    parts = ["eine Stunde" if h == 1 else f"{h} Stunden"] if h else []
    if m:
        parts.append("eine Minute" if m == 1 else f"{m} Minuten")
    if sec and not h and m < 5:
        parts.append("eine Sekunde" if sec == 1 else f"{sec} Sekunden")
    return " und ".join(parts) or "0 Sekunden"


def moment(due: datetime, now: datetime) -> str:
    """ "heute um 15:30 Uhr", "morgen um 9:00 Uhr", "am Freitag, 1. Januar, um 9:00 Uhr"."""
    days = (due.date() - now.date()).days
    day = {0: "heute", 1: "morgen", 2: "übermorgen"}.get(days, f"am {_DAYS[due.weekday()].title()}, {due.day}. {_MONTHS[due.month - 1].title()},")
    return f"{day} um {due.hour}:{due.minute:02d} Uhr"


def added_say(wish: Wish, now: datetime) -> str:
    if wish.timer:
        return f"Der Timer{f' für {wish.text}' if wish.text else ''} läuft: {length(wish.seconds)}."
    if wish.seconds and wish.seconds < 12 * 3600:
        return f"Gut, ich erinnere dich in {_dative(length(wish.seconds))}: {wish.text}."
    due = wish.due or now + timedelta(seconds=wish.seconds)
    return f"Gut, ich erinnere dich {moment(due, now)}: {wish.text}." + (OPEN_NOTE if wish.text == "aufstehen" else "")


def _dative(span: str) -> str:
    return span.replace("eine ", "einer ")


def ask_say(wish: Wish) -> str:
    if wish.timer:
        return "Auf wie viele Minuten soll ich den Timer stellen?"
    if len(wish.text) < 2:
        return "Woran soll ich dich erinnern, und wann?"
    return "Um wie viel Uhr soll ich dich erinnern?" if wish.when is not None and wish.when.day is not None else "Wann soll ich dich erinnern?"


def _name(item: dict, now: datetime) -> str:
    due = datetime.fromtimestamp(float(item["due"]))
    if item["kind"] == "timer":
        rest = (due - now).total_seconds()
        name = f"der Timer{' für ' + item['text'] if item['text'] else ''}"
        return f"{name}, noch {length(rest)}" if rest > 0 else f"{name}, abgelaufen"
    return f"{moment(due, now) if due > now else 'schon fällig'}: {item['text']}"


def list_say(items: list[dict], now: datetime, timers_only: bool = False) -> str:
    items = [i for i in items if i["kind"] == "timer"] if timers_only else items
    if not items:
        return "Es läuft kein Timer." if timers_only else "Du hast keine Erinnerungen."
    said = "; ".join(_name(i, now) for i in items[:6])
    more = f" Und {len(items) - 6} weitere stehen auf der Seite Dein Tag." if len(items) > 6 else ""
    return f"{said[0].upper()}{said[1:]}.{more}"


def pick(items: list[dict], wish: Wish) -> list[dict]:
    """The ones a "Lösche …" can mean."""
    items = [i for i in items if (i["kind"] == "timer") == wish.timer]
    words = [w for w in re.findall(r"[a-zäöüß0-9]+", wish.text.lower()) if len(w) >= 3 and w not in ("den", "die", "das", "der", "dem", "uhr")]
    if not words:
        return items
    return [i for i in items if any(w in str(i["text"]).lower() for w in words)]


def dropped_say(item: dict) -> str:
    if item["kind"] == "timer":
        return f"Der Timer{' für ' + item['text'] if item['text'] else ''} ist gestoppt."
    return f"Die Erinnerung „{item['text']}“ ist gelöscht."


def which_say(found: list[dict], wish: Wish) -> str:
    if not found:
        return "Einen solchen Timer finde ich nicht." if wish.timer else "Dazu finde ich keine Erinnerung."
    names = " oder ".join(f"„{i['text'] or length(i['seconds'])}“" for i in found[:3])
    return f"Da gibt es mehrere: {names}. Welche meinst du?"
