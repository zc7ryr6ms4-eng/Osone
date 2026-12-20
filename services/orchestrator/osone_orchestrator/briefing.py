"""Der Tagesüberblick ("Was liegt an?"): today's appointments, the unread mail, the weather and the first
headlines, as the notes of the "Dein Tag" board and as the sentences One says.

The sentences are put together here, word for word, from what the calendar, the mailbox, the weather service
and the press sources returned. No language model takes part, so no appointment, number or sender can be
made up, and the board shows exactly what One says. Text from outside (mail subjects, headlines) stands on
the board only; of the mail One says the number, and the headlines she reads only when asked.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

MAIL_LINES = 3
PRESS_LINES = 3


def _dt(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _clock(when: datetime) -> str:
    return f"{when.hour}:{when.minute:02d} Uhr"


def greeting(now: datetime) -> str:
    if now.hour < 11:
        return "Guten Morgen."
    if now.hour < 18:
        return "Guten Tag."
    return "Guten Abend."


def todays_events(calendar: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    """What starts today or is still running today, each with `past` (it is over)."""
    today = now.date()
    out: list[dict[str, Any]] = []
    for ev in calendar.get("items") or []:
        start = _dt(ev.get("start"))
        if start is None:
            continue
        end = _dt(ev.get("end")) or start
        all_day = bool(ev.get("all_day"))
        # An all-day appointment ends at midnight of the next day: that day does not count any more.
        last_day = end.date() if not all_day or end.date() == start.date() else end.date().fromordinal(end.date().toordinal() - 1)
        if not (start.date() == today or (start.date() < today <= last_day)):
            continue
        over = (not all_day) and end.replace(tzinfo=None) <= now.replace(tzinfo=None)
        out.append(
            {
                "title": str(ev.get("title") or "(ohne Titel)")[:120],
                "start": str(ev.get("start")),
                "end": str(ev.get("end") or ev.get("start")),
                "all_day": all_day,
                "location": str(ev.get("location") or "")[:80],
                "past": over,
            }
        )
    return out


def _calendar_sentence(calendar: dict[str, Any] | None, events: list[dict[str, Any]], now: datetime) -> str:
    if calendar is None or not calendar.get("available"):
        return ""  # no calendar on this computer: nothing to say about it
    if not events:
        return "Heute steht nichts im Kalender."
    timed = [e for e in events if not e["all_day"]]
    ahead = [e for e in timed if not e["past"]]
    whole = [e for e in events if e["all_day"]]
    count = "einen Termin" if len(events) == 1 else f"{len(events)} Termine"
    if ahead:
        first = ahead[0]
        start = _dt(first["start"])
        running = start is not None and start.replace(tzinfo=None) <= now.replace(tzinfo=None)
        if running:
            text = f"Heute hast du {count}. Gerade läuft: {first['title']}."
        else:
            lead = "Er ist" if len(events) == 1 else "Als Nächstes"
            at = f" um {_clock(start)}" if start is not None else ""
            text = f"Heute hast du {count}. {lead}{at}: {first['title']}."
    elif timed:
        text = f"Heute hattest du {count}, es steht keiner mehr an." if len(events) > 1 else f"Dein Termin heute ist schon vorbei: {timed[0]['title']}."
    else:
        text = f"Heute hast du {count}."
    if whole:
        text += " Ganztägig: " + ", ".join(e["title"] for e in whole[:3]) + "."
    return text


def _mail_sentence(mail: dict[str, Any] | None) -> str:
    if mail is None:
        return ""
    if not mail.get("ok"):
        # Not set up is no news; a mailbox that did not answer is.
        return "" if "nicht eingerichtet" in str(mail.get("message") or "") else "Die Post konnte ich gerade nicht lesen."
    unread = int(mail.get("unread") or 0)
    if unread == 0:
        return "In der Post ist nichts Neues."
    if unread == 1:
        return "In der Post ist eine ungelesene Nachricht."
    return f"In der Post sind {unread} ungelesene Nachrichten."


def _degrees(value: Any) -> str | None:
    try:
        n = round(float(value))
    except (TypeError, ValueError):
        return None
    return f"minus {-n}" if n < 0 else str(n)


def weather_part(weather: dict[str, Any] | None) -> dict[str, Any]:
    """The little of the forecast the board and the sentence need."""
    if weather is None or not weather.get("ok"):
        return {"ok": False, "message": str((weather or {}).get("message") or "Der Wetterdienst hat nicht geantwortet.")[:160]}
    now, days = weather.get("now") or {}, weather.get("days") or []

    def day(i: int) -> dict[str, Any] | None:
        if i >= len(days):
            return None
        d = days[i]
        return {"word": str(d.get("word") or ""), "min": _degrees(d.get("min")), "max": _degrees(d.get("max")), "rain_chance": d.get("rain_chance")}

    return {
        "ok": True,
        "place": str((weather.get("place") or {}).get("name") or ""),
        "temperature": _degrees(now.get("temperature")),
        "word": str(now.get("word") or ""),
        "today": day(0),
        "tomorrow": day(1),
    }


def rain_words(chance: Any) -> str:
    try:
        c = float(chance)
    except (TypeError, ValueError):
        return ""
    if c >= 60:
        return "mit Regen ist zu rechnen"
    if c >= 30:
        return "es kann regnen"
    return "es bleibt wohl trocken"


def _weather_sentence(part: dict[str, Any]) -> str:
    if not part.get("ok"):
        return "Das Wetter konnte ich gerade nicht abrufen."
    if part.get("temperature") is None:
        return ""
    where = f"In {part['place']}" if part.get("place") else "Draußen"
    text = f"{where} sind es {part['temperature']} Grad, {part['word']}." if part.get("word") else f"{where} sind es {part['temperature']} Grad."
    today = part.get("today") or {}
    if today.get("max") is not None:
        rain = rain_words(today.get("rain_chance"))
        text += f" Heute werden es höchstens {today['max']} Grad" + (f", {rain}." if rain else ".")
    return text


def press_part(press: dict[str, Any] | None) -> dict[str, Any]:
    """The first headlines of the first source that has any."""
    for s in (press or {}).get("sources") or []:
        if s.get("ok") and s.get("items"):
            return {
                "ok": True,
                "source": str(s.get("name") or "")[:80],
                "items": [{"title": str(i.get("title") or "")[:160], "link": str(i.get("link") or "")[:600]} for i in s["items"][:PRESS_LINES]],
            }
    return {"ok": False, "source": "", "items": []}


def compose(
    *,
    now: datetime,
    calendar: dict[str, Any] | None,
    mail: dict[str, Any] | None,
    weather: dict[str, Any] | None,
    press: dict[str, Any] | None,
) -> dict[str, Any]:
    """Everything the board shows and the words One says. Each part may be None (it did not answer)."""
    events = todays_events(calendar or {}, now)
    weather_note = weather_part(weather)
    press_note = press_part(press)
    mail_ok = bool(mail and mail.get("ok"))
    mail_note = {
        "ok": mail_ok,
        "message": "" if mail_ok else str((mail or {}).get("message") or "Das Postfach hat nicht geantwortet.")[:160],
        "unread": int((mail or {}).get("unread") or 0) if mail_ok else 0,
        "items": [
            {"from": str(m.get("from") or "")[:60], "subject": str(m.get("subject") or "")[:120], "unread": bool(m.get("unread"))}
            for m in ((mail or {}).get("items") or [])[:MAIL_LINES]
        ]
        if mail_ok
        else [],
    }
    ask_press = bool(press_note["ok"])
    sentences = [
        greeting(now),
        _calendar_sentence(calendar, events, now),
        _mail_sentence(mail),
        _weather_sentence(weather_note),
        "Soll ich dir noch die Schlagzeilen vorlesen?" if ask_press else "",
    ]
    return {
        "ok": True,
        "at": now.isoformat(timespec="minutes"),
        "spoken": " ".join(s for s in sentences if s),
        "ask_press": ask_press,
        "calendar": {
            "available": bool((calendar or {}).get("available")),
            "today": events,
            "items": list((calendar or {}).get("items") or []),
        },
        "mail": mail_note,
        "weather": weather_note,
        "press": press_note,
    }
