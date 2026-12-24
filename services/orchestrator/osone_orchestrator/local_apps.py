"""Apps on this computer that One can use: mail (read-only IMAP), the Ubuntu calendar, Spotify as the
music player, news from n-tv.de and the Spotify app.

Everything here runs on the user's computer. Only two functions reach the internet, and only when
the user asked for it (a tap in the Apps screen, or a spoken yes to One's question):
``fetch_inbox`` (the user's own mail server) and ``fetch_news`` (n-tv.de).

Mail is read-only by construction: the mailbox is opened with ``readonly=True`` and messages are
fetched with ``BODY.PEEK``, so nothing is marked as read, moved or deleted.
"""

from __future__ import annotations

import email.header
import email.utils
import html
import imaplib
import json
import os
import re
import shutil
import sqlite3
import ssl
import subprocess
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from . import caldav
from .linecheck import tls_context
from .vault import Vault, VaultLocked, write_private

# --------------------------------------------------------------------------- mail (IMAP, read-only)

DEFAULT_IMAP_PORT = 993  # 4.1.0: no provider is set in advance; the server is found from the address or entered


class MailStore:
    """The login of "Post", as in a mail program. Since 4.1.0 it lies in the vault (vault.py), encrypted. A login that
    an earlier version kept in mail.json goes on working and is moved: the old file goes only when the vault has been
    read back and holds exactly the same."""

    def __init__(self, state_dir: Path, vault: Vault | None = None) -> None:
        self.path = Path(state_dir) / "mail.json"
        self.vault = vault or Vault(Path(state_dir))

    def _old(self) -> dict[str, Any] | None:
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and data.get("user") and data.get("password") else None

    def read(self) -> dict[str, Any]:
        locked = ""
        data = self._old()
        if data is None:
            try:
                data = self.vault.get("mail") or {}
            except VaultLocked as exc:
                data, locked = {}, str(exc)
        out = {
            "host": str(data.get("host") or ""),
            "port": int(data.get("port") or DEFAULT_IMAP_PORT),
            "user": str(data.get("user") or ""),
            "password": str(data.get("password") or ""),
        }
        return {**out, "locked": locked} if locked else out

    def write(self, *, user: str, password: str, host: str = "", port: int = 0) -> dict[str, Any]:
        """Raises VaultLocked when it cannot be kept; what was kept before then stays."""
        cfg = {"host": host.strip(), "port": int(port or DEFAULT_IMAP_PORT), "user": user.strip(), "password": password}
        self.vault.put("mail", cfg)
        self.path.unlink(missing_ok=True)
        return cfg

    def move_in(self) -> bool:
        """Take over the login of an earlier version (0.9 to 4.0.0). True when something was moved."""
        old = self._old()
        if old is None:
            return False
        # Until 4.0.0 an empty server meant IONOS; this login keeps meaning that.
        self.write(user=str(old["user"]), password=str(old["password"]), host=str(old.get("host") or "imap.ionos.de"), port=int(old.get("port") or 0))
        return True

    def clear(self) -> None:
        self.vault.put("mail", None)
        self.path.unlink(missing_ok=True)


def mail_public(cfg: dict[str, Any]) -> dict[str, Any]:
    """What the interface may see: never the password."""
    out = {
        "configured": bool((cfg.get("user") and cfg.get("password")) or cfg.get("locked")),
        "host": cfg.get("host") or "",
        "port": int(cfg.get("port") or DEFAULT_IMAP_PORT),
        "user": cfg.get("user") or "",
    }
    return {**out, "locked": cfg["locked"]} if cfg.get("locked") else out


class CalendarStore:
    """Where the appointments come from: Ubuntu's calendar (as always), or a calendar server of one's own (4.1.0).
    The login lies in the vault; the appointments that were fetched lie beside it, encrypted with the same key."""

    def __init__(self, state_dir: Path, vault: Vault) -> None:
        self.path = Path(state_dir) / "calendar.json"
        self.vault = vault

    def source(self) -> str:
        try:
            return "server" if json.loads(self.path.read_text()).get("source") == "server" else "ubuntu"
        except (OSError, ValueError, AttributeError):
            return "ubuntu"

    def choose(self, source: str) -> None:
        write_private(self.path, json.dumps({"source": "server" if source == "server" else "ubuntu"}).encode())

    def login(self) -> dict[str, Any]:
        return self.vault.get("calendar") or {}

    def public(self) -> dict[str, Any]:
        out: dict[str, Any] = {"source": self.source(), "url": "", "user": "", "kept": False, "calendars": []}
        try:
            cfg = self.login()
        except VaultLocked as exc:
            return {**out, "locked": str(exc)}
        return {**out, "url": cfg.get("url", ""), "user": cfg.get("user", ""), "kept": bool(cfg.get("password")),
                "calendars": [c["name"] for c in cfg.get("calendars") or []]}  # fmt: skip

    def connect(self, url: str, user: str, password: str) -> dict[str, Any]:
        """Try the login, find the calendars, fetch once; kept only when all of it worked. Raises CalendarError."""
        server = caldav.Server(url, user, password)
        found = server.calendars()
        text = server.events(found)
        self.vault.put("calendar", {"url": server.url, "user": user, "password": password, "calendars": found})
        self.vault.put_text("kalender", text)
        self.choose("server")
        return self.public()

    def fetch(self) -> None:
        """Fetch the appointments anew. If that fails, those of the last time stay."""
        cfg = self.login()
        if self.source() == "server" and cfg.get("password"):
            server = caldav.Server(cfg["url"], cfg["user"], cfg["password"])
            self.vault.put_text("kalender", server.events(cfg.get("calendars") or []))

    def text(self) -> str | None:
        """What stands in for Ubuntu's calendar, or None when Ubuntu's calendar is the source."""
        return self.vault.get_text("kalender") if self.source() == "server" else None

    def forget(self) -> None:
        self.vault.put("calendar", None)
        self.vault.drop_text("kalender")
        self.choose("ubuntu")


# Set by the orchestrator: the appointments from a calendar server of one's own, or None for Ubuntu's calendar.
own_calendar: Callable[[], str | None] = lambda: None  # noqa: E731


def _decode(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(email.header.make_header(email.header.decode_header(value))).strip()
    except Exception:  # noqa: BLE001 - odd encodings: show it raw rather than nothing
        return value.strip()


def _sender(value: str | None) -> str:
    name, addr = email.utils.parseaddr(_decode(value))
    return name or addr


def _imap(cfg: dict[str, Any]) -> imaplib.IMAP4_SSL:
    # 4.1.0: with a context of our own. Without one, imaplib does not check the server's certificate at all.
    conn = imaplib.IMAP4_SSL(cfg["host"], int(cfg["port"]), timeout=15, ssl_context=tls_context())
    conn.login(cfg["user"], cfg["password"])
    return conn


def _no_line(cfg: dict[str, Any], exc: OSError) -> str:
    if isinstance(exc, ssl.SSLCertVerificationError):
        return f"Das Zertifikat von {cfg['host']} stimmt nicht. OSone hat ihm kein Passwort geschickt."
    return f"Keine Verbindung zu {cfg['host']}: {exc}"


def check_mail(cfg: dict[str, Any]) -> dict[str, Any]:
    """Try the login once. Blocking; call it from a thread."""
    if not cfg.get("host"):
        return {"ok": False, "message": "Der Posteingangsserver fehlt."}
    if not (cfg.get("user") and cfg.get("password")):
        return {"ok": False, "message": "E-Mail-Adresse und Passwort fehlen."}
    try:
        conn = _imap(cfg)
    except imaplib.IMAP4.error:
        return {"ok": False, "message": "Anmeldung abgelehnt. Bitte E-Mail-Adresse und Passwort prüfen."}
    except OSError as exc:
        return {"ok": False, "message": _no_line(cfg, exc)}
    try:
        conn.logout()
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "message": f"Anmeldung bei {cfg['host']} klappt. OSone liest nur, es ändert nichts."}


def _headers(conn: imaplib.IMAP4, ids: list[bytes], unread_ids: set[bytes]) -> list[dict[str, Any]]:
    """Sender, subject and date of these messages, oldest first. PEEK: nothing is marked as read."""
    items: list[dict[str, Any]] = []
    if ids:
        _, data = conn.fetch(b",".join(ids), "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
        for part in data:
            if not isinstance(part, tuple):
                continue
            msg_id = part[0].split()[0]
            headers = email.message_from_bytes(part[1])
            when = ""
            try:
                when = email.utils.parsedate_to_datetime(headers.get("Date", "")).astimezone().isoformat()
            except (TypeError, ValueError):
                pass
            items.append(
                {
                    "from": _sender(headers.get("From")),
                    "subject": _decode(headers.get("Subject")) or "(ohne Betreff)",
                    "date": when,
                    "unread": msg_id in unread_ids,
                }
            )
    return items


def fetch_inbox(cfg: dict[str, Any], limit: int = 8) -> dict[str, Any]:
    """The newest messages of the inbox: sender, subject, date, unread. Blocking; read-only."""
    if cfg.get("locked"):
        return {"ok": False, "message": cfg["locked"], "items": [], "unread": 0}
    if not (cfg.get("user") and cfg.get("password")):
        return {"ok": False, "message": "Das Postfach ist noch nicht eingerichtet.", "items": [], "unread": 0}
    try:
        conn = _imap(cfg)
    except imaplib.IMAP4.error:
        return {"ok": False, "message": "Anmeldung abgelehnt. Bitte die Zugangsdaten prüfen.", "items": [], "unread": 0}
    except OSError as exc:
        return {"ok": False, "message": _no_line(cfg, exc), "items": [], "unread": 0}
    try:
        conn.select("INBOX", readonly=True)
        _, unseen = conn.search(None, "UNSEEN")
        unread_ids = set((unseen[0] or b"").split())
        _, found = conn.search(None, "ALL")
        ids = (found[0] or b"").split()[-max(1, min(limit, 30)) :]
        items = _headers(conn, ids, unread_ids)
        items.reverse()  # newest first
        return {"ok": True, "message": "", "items": items, "unread": len(unread_ids)}
    except (imaplib.IMAP4.error, OSError) as exc:
        return {"ok": False, "message": f"Das Postfach konnte nicht gelesen werden: {exc}", "items": [], "unread": 0}
    finally:
        try:
            conn.logout()
        except Exception:  # noqa: BLE001
            pass


def search_inbox(cfg: dict[str, Any], words: list[str], limit: int = 20) -> dict[str, Any]:
    """Messages of the inbox whose sender or subject holds every word, newest first (4.1.0). Blocking; read-only."""
    if cfg.get("locked"):
        return {"ok": False, "message": cfg["locked"], "items": []}
    if not (cfg.get("user") and cfg.get("password")):
        return {"ok": False, "message": "Das Postfach ist noch nicht eingerichtet.", "items": []}
    try:
        conn = _imap(cfg)
    except imaplib.IMAP4.error:
        return {"ok": False, "message": "Die Anmeldung am Postfach wurde abgelehnt.", "items": []}
    except OSError as exc:
        return {"ok": False, "message": _no_line(cfg, exc), "items": []}
    try:
        conn.select("INBOX", readonly=True)
        ids: set[bytes] = set()
        for field in ("FROM", "SUBJECT"):
            word = words[0]
            if word.isascii():
                _, got = conn.search(None, field, '"' + re.sub(r'["\\\\\r\n]', "", word) + '"')
            else:
                conn.literal = word.encode()  # type: ignore[attr-defined]  # imaplib's way to send an umlaut
                _, got = conn.search("UTF-8", field)
            ids |= set((got[0] or b"").split())
        newest = sorted(ids, key=int)[-100:]
        items = _headers(conn, newest, set())
        hits = [m for m in reversed(items) if all(w in f"{m['from']} {m['subject']}".casefold() for w in words)]
        return {"ok": True, "message": "", "items": hits[:limit]}
    except (imaplib.IMAP4.error, OSError, ValueError):
        return {"ok": False, "message": "Das Postfach konnte nicht durchsucht werden.", "items": []}
    finally:
        try:
            conn.logout()
        except Exception:  # noqa: BLE001
            pass


IMAP_ID_PREFIX = "msg_imap_"


def inbox_tiles(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The fetched messages in the shape of the Post screen's tiles (unread ones stand out)."""
    return [
        {
            "id": f"{IMAP_ID_PREFIX}{n}",
            "number": n,
            "sender": m.get("from") or "",
            "subject": m.get("subject") or "",
            "snippet": "",
            "received_at": m.get("date") or "",
            "keeper_score": 0.8 if m.get("unread") else 0.5,
            "is_vip": False,
            "category": "ungelesen" if m.get("unread") else "gelesen",
        }
        for n, m in enumerate(items, start=1)
    ]


MAIL_CHECK_MINUTES = 30
CALENDAR_CHECK_HOURS = 4


def mail_key(m: dict[str, Any]) -> str:
    return f"{m.get('from')}|{m.get('subject')}|{m.get('date')}"


def new_unread(known: set[str] | None, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Unread messages that were not there at the previous check. Nothing counts as new on the first check."""
    if known is None:
        return []
    return [m for m in items if m.get("unread") and mail_key(m) not in known]


def mail_notice(fresh: list[dict[str, Any]]) -> str:
    if not fresh:
        return ""
    first = f"{fresh[0].get('from')}: {fresh[0].get('subject')}"
    return f"Neue E-Mail von {first}" if len(fresh) == 1 else f"{len(fresh)} neue E-Mails, zuletzt von {first}"


def calendar_notice(
    items: list[dict[str, Any]], known: set[str] | None, now: datetime, seen_until: str | None = None
) -> tuple[str, set[str]]:
    """(what to tell the user, what is known now). At the start: today's appointments; later: only what is new.
    `seen_until` is the end (ISO date and time) of the days the previous check looked at: an appointment after
    it was not added, it only came into view because a day has passed, so it is not announced as new."""
    keys = {f"{i['title']}|{i['start']}" for i in items}
    today = [i for i in items if i["start"][:10] == now.date().isoformat()]

    def say(ev: dict[str, Any]) -> str:
        at = "ganztägig" if ev.get("all_day") else f"{ev['start'][11:16]} Uhr"
        return f"{ev['title']} ({at})"

    if known is None:
        text = "Heute im Kalender: " + ", ".join(say(e) for e in today[:4]) if today else ""
        return text, keys
    def in_view_before(ev: dict[str, Any]) -> bool:
        if seen_until is None:
            return True
        try:
            return datetime.fromisoformat(ev["start"]) < datetime.fromisoformat(seen_until)
        except (TypeError, ValueError):
            return ev["start"] < seen_until

    added = [i for i in items if f"{i['title']}|{i['start']}" not in known and in_view_before(i)]
    text = "Neu im Kalender: " + ", ".join(f"{e['title']} ({e['start'][8:10]}.{e['start'][5:7]}.)" for e in added[:4]) if added else ""
    return text, keys


# --------------------------------------------------------------------------- calendar (what GNOME Calendar stored)


def calendar_sources(home: Path | None = None) -> list[Path]:
    """Files of Evolution Data Server, which GNOME Calendar uses: local calendars and the cached
    copies of online accounts. Read-only."""
    home = home or Path.home()
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share") / "evolution/calendar"
    cache = Path(os.environ.get("XDG_CACHE_HOME") or home / ".cache") / "evolution/calendar"
    return sorted(data.glob("*/calendar.ics")) + sorted(cache.glob("*/cache.db"))


def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _text(value: str) -> str:
    return value.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\").strip()


def _when(value: str, params: dict[str, str], local: ZoneInfo) -> tuple[datetime, bool] | None:
    """(start in local time, all_day)."""
    value = value.strip()
    try:
        if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", value):
            d = datetime.strptime(value[:8], "%Y%m%d")
            return d.replace(tzinfo=local), True
        naive = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    except ValueError:
        return None
    if value.endswith("Z"):
        return naive.replace(tzinfo=UTC).astimezone(local), False
    tz = local
    if tzid := params.get("TZID"):
        try:
            tz = ZoneInfo(tzid.strip('"'))
        except Exception:  # noqa: BLE001 - unknown zone name: treat as local time
            tz = local
    return naive.replace(tzinfo=tz).astimezone(local), False


def parse_events(ics: str, local: ZoneInfo) -> list[dict[str, Any]]:
    """The VEVENTs of an iCalendar text, as plain dictionaries."""
    events: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    depth = 0
    for line in _unfold(ics):
        if line == "BEGIN:VEVENT":
            cur, depth = {"exdates": []}, 0
            continue
        if cur is None:
            continue
        if line.startswith("BEGIN:"):
            depth += 1  # e.g. VALARM inside the event
            continue
        if line.startswith("END:") and line != "END:VEVENT":
            depth = max(0, depth - 1)
            continue
        if line == "END:VEVENT":
            # A cancelled single occurrence of a series is kept (marked), so its time in the series is known.
            if cur.get("start") and (cur.get("status") != "CANCELLED" or cur.get("override")):
                cur["cancelled"] = cur.get("status") == "CANCELLED"
                events.append(cur)
            cur = None
            continue
        if depth or ":" not in line:
            continue
        head, value = line.split(":", 1)
        name, *rest = head.split(";")
        params = dict(p.split("=", 1) for p in rest if "=" in p)
        match name.upper():
            case "SUMMARY":
                cur["title"] = _text(value)
            case "LOCATION":
                cur["location"] = _text(value)
            case "STATUS":
                cur["status"] = value.strip().upper()
            case "UID":
                cur["uid"] = value.strip()
            case "RECURRENCE-ID":
                cur["override"] = True
                if got := _when(value, params, local):
                    cur["replaces"] = got[0]  # the time this occurrence had in the series
            case "DTSTART":
                if got := _when(value, params, local):
                    cur["start"], cur["all_day"] = got
            case "DTEND":
                if got := _when(value, params, local):
                    cur["end"] = got[0]
            case "RRULE":
                cur["rrule"] = dict(p.split("=", 1) for p in value.strip().split(";") if "=" in p)
            case "EXDATE":
                for v in value.split(","):
                    if got := _when(v, params, local):
                        cur["exdates"].append(got[0])
    return events


_WEEKDAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def _add_months(d: datetime, months: int) -> datetime | None:
    y, m = divmod(d.month - 1 + months, 12)
    try:
        return d.replace(year=d.year + y, month=m + 1)
    except ValueError:  # e.g. the 31st in a shorter month: no occurrence
        return None


def _nth_weekday(first: datetime, weekday: int, nth: int) -> datetime | None:
    """The nth (1..5, or -1 for the last) given weekday of the month of `first` (which is the 1st), same clock time."""
    if nth > 0:
        at = first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (nth - 1))
        return at if at.month == first.month else None
    nxt = _add_months(first, 1)
    if nxt is None:
        return None
    last = nxt - timedelta(days=1)
    at = last - timedelta(days=(last.weekday() - weekday) % 7 + 7 * (-nth - 1))
    return at if at.month == first.month else None


def occurrences(event: dict[str, Any], lo: datetime, hi: datetime) -> list[datetime]:
    """Start times of the event inside [lo, hi). Covers the common repeat rules
    (daily, weekly with weekdays, monthly on the same day, yearly; interval, count, until)."""
    start: datetime = event["start"]
    length = (event.get("end") or start) - start
    rule = event.get("rrule")
    if not rule or event.get("override"):
        return [start] if start < hi and start + max(length, timedelta(seconds=1)) > lo else []
    freq = rule.get("FREQ", "").upper()
    interval = max(1, int(rule.get("INTERVAL", "1") or 1))
    count = int(rule["COUNT"]) if rule.get("COUNT", "").isdigit() else None
    until: datetime | None = None
    if rule.get("UNTIL"):
        got = _when(rule["UNTIL"], {}, start.tzinfo)  # type: ignore[arg-type]
        if got:
            until = got[0] + (timedelta(days=1) if got[1] else timedelta())
    days = [d[-2:] for d in rule.get("BYDAY", "").split(",") if d[-2:] in _WEEKDAYS] if freq == "WEEKLY" else []
    # Monthly "every first Tuesday" (BYDAY=1TU) or "last Friday" (BYDAY=-1FR, or BYDAY=FR with BYSETPOS=-1).
    nth_days: list[tuple[int, int]] = []
    if freq == "MONTHLY":
        for d in rule.get("BYDAY", "").split(","):
            m = re.fullmatch(r"([+-]?\d)?(MO|TU|WE|TH|FR|SA|SU)", d.strip().upper())
            pos = (m.group(1) if m else "") or rule.get("BYSETPOS", "")
            if m and re.fullmatch(r"[+-]?[1-5]", pos or ""):
                nth_days.append((_WEEKDAYS.index(m.group(2)), int(pos)))
    skip = {e.replace(second=0, microsecond=0) for e in event.get("exdates", [])}
    out: list[datetime] = []
    made = 0

    def take(at: datetime) -> bool:
        """False when the series is over."""
        nonlocal made
        if (until and at > until) or (count is not None and made >= count) or at >= hi:
            return False
        made += 1
        if at + max(length, timedelta(seconds=1)) > lo and at.replace(second=0, microsecond=0) not in skip:
            out.append(at)
        return True

    for step in range(6000):
        if freq == "DAILY":
            if not take(start + timedelta(days=step * interval)):
                break
        elif freq == "WEEKLY":
            week = start - timedelta(days=start.weekday()) + timedelta(weeks=step * interval)
            picks = sorted(_WEEKDAYS.index(d) for d in days) if days else [start.weekday()]
            alive = True
            for wd in picks:
                at = week + timedelta(days=wd)
                if at < start:
                    continue
                if not take(at):
                    alive = False
                    break
            if not alive:
                break
        elif freq == "MONTHLY" and nth_days:
            first = _add_months(start.replace(day=1), step * interval)
            if first is None or first >= hi:
                break
            alive = True
            for at in sorted(a for a in (_nth_weekday(first, wd, nth) for wd, nth in nth_days) if a is not None):
                if at < start:
                    continue
                if not take(at):
                    alive = False
                    break
            if not alive:
                break
        elif freq == "MONTHLY":
            at = _add_months(start, step * interval)
            if at is None:
                if _add_months(start.replace(day=1), step * interval) >= hi:  # type: ignore[operator]
                    break
                continue
            if not take(at):
                break
        elif freq == "YEARLY":
            at = _add_months(start, 12 * step * interval)
            if at is None:
                if start.year + step * interval > hi.year:
                    break
                continue
            if not take(at):
                break
        else:
            return [start] if lo <= start < hi else []
    return out


def _read_source(path: Path) -> str:
    if path.suffix == ".ics":
        return path.read_text(errors="replace")
    # The cache of an online calendar: one iCalendar component per row.
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1.0)
    try:
        rows = conn.execute("SELECT ECacheOBJ FROM ECacheObjects").fetchall()
    finally:
        conn.close()
    return "\n".join(str(r[0]) for r in rows if r and r[0])


def read_calendar(days: int = 7, *, home: Path | None = None, now: datetime | None = None) -> dict[str, Any]:
    """Appointments from now until `days` days ahead, from every calendar GNOME Calendar knows."""
    local = ZoneInfo(_local_zone())
    now = now or datetime.now(local)
    lo = now.replace(hour=0, minute=0, second=0, microsecond=0)
    hi = lo + timedelta(days=max(1, min(days, 60)))
    own = own_calendar() if home is None else None
    sources: list[Any] = [own] if own is not None else list(calendar_sources(home))
    items: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for src in sources:
        try:
            events = parse_events(src if isinstance(src, str) else _read_source(src), local)
        except (OSError, sqlite3.Error):
            continue
        # An occurrence that was moved or cancelled stands in the series at its original time ("replaces").
        overridden = {(e.get("uid"), e.get("replaces") or e["start"]) for e in events if e.get("override")}
        for ev in events:
            if ev.get("cancelled"):
                continue
            for at in occurrences(ev, lo, hi):
                if ev.get("rrule") and not ev.get("override") and (ev.get("uid"), at) in overridden:
                    continue
                key = (ev.get("title", ""), at.isoformat())
                if key in seen:
                    continue
                seen.add(key)
                length = (ev.get("end") or ev["start"]) - ev["start"]
                items.append(
                    {
                        "title": ev.get("title") or "(ohne Titel)",
                        "start": at.isoformat(),
                        "end": (at + length).isoformat(),
                        "all_day": bool(ev.get("all_day")),
                        "location": ev.get("location", ""),
                    }
                )
    items.sort(key=lambda i: i["start"])
    return {"ok": True, "available": bool(sources), "sources": len(sources), "days": days, "items": items[:60]}


def _local_zone() -> str:
    if tz := os.environ.get("TZ"):
        return tz.lstrip(":")
    try:
        return Path("/etc/timezone").read_text().strip() or "Europe/Berlin"
    except OSError:
        pass
    try:
        target = os.readlink("/etc/localtime")
        if "zoneinfo/" in target:
            return target.split("zoneinfo/", 1)[1]
    except OSError:
        pass
    return "Europe/Berlin"


# --------------------------------------------------------------------------- desktop apps (Spotify as the music player)

# Music is played by the Spotify app on this computer, steered through the desktop's media-player
# interface (MPRIS): play, pause, next, previous, and what is playing.
PLAYER_NAME = "Spotify"
PLAYER_COMMAND = "spotify"
PLAYER_BUS = "org.mpris.MediaPlayer2.spotify"
SPOTIFY_DESKTOP_IDS = ("spotify", "spotify_spotify", "com.spotify.Client", "spotify-client")
MUSIC_ACTIONS = {"play": "Play", "pause": "Pause", "toggle": "PlayPause", "next": "Next", "previous": "Previous", "stop": "Stop"}


def _app_dirs() -> list[Path]:
    home = Path.home()
    return [
        home / ".local/share/applications",
        home / ".local/share/flatpak/exports/share/applications",
        Path("/var/lib/flatpak/exports/share/applications"),
        Path("/var/lib/snapd/desktop/applications"),
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
    ]


def find_desktop_id(candidates: tuple[str, ...] | list[str]) -> str | None:
    for cand in candidates:
        for d in _app_dirs():
            if (d / f"{cand}.desktop").exists():
                return cand
    return None


# ---- Programs installed on this computer ----

PROGRAM_GROUPS = ("mail", "browser", "office", "media", "graphics", "dev", "system", "tools", "games")
# First match decides. The names are the categories of the freedesktop menu standard.
_GROUP_RULES: tuple[tuple[str, frozenset[str]], ...] = (
    ("mail", frozenset({"Email"})),
    ("browser", frozenset({"WebBrowser"})),
    ("games", frozenset({"Game"})),
    ("office", frozenset({"Office", "Calendar", "WordProcessor", "Spreadsheet", "Presentation", "Viewer", "ContactManagement"})),
    ("media", frozenset({"AudioVideo", "Audio", "Video", "Player", "Recorder", "Music", "TV"})),
    ("graphics", frozenset({"Graphics", "Photography", "2DGraphics", "RasterGraphics", "VectorGraphics", "Scanning"})),
    ("dev", frozenset({"Development", "IDE", "TerminalEmulator"})),
    ("system", frozenset({"System", "Settings", "FileManager", "PackageManager", "Monitor", "Security", "HardwareSettings"})),
)
_DESKTOP_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")


def program_group(categories: list[str]) -> str:
    have = set(categories)
    for group, names in _GROUP_RULES:
        if have & names:
            return group
    return "tools"


def parse_desktop_entry(text: str) -> dict[str, str]:
    """The [Desktop Entry] part of a .desktop file as a dict; a German name wins over the plain one."""
    entry: dict[str, str] = {}
    inside = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("["):
            inside = line == "[Desktop Entry]"
            continue
        if not inside or not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        entry[key.strip()] = value.strip()
    name = entry.get("Name[de]") or entry.get("Name[de_DE]") or entry.get("Name") or ""
    entry["_name"] = name
    return entry


def _shown_here(entry: dict[str, str]) -> bool:
    if entry.get("Type", "Application") != "Application" or not entry.get("_name") or not entry.get("Exec"):
        return False
    if entry.get("NoDisplay", "").lower() == "true" or entry.get("Hidden", "").lower() == "true":
        return False
    desktops = {d for d in os.environ.get("XDG_CURRENT_DESKTOP", "ubuntu:GNOME").split(":") if d}
    only = {d for d in entry.get("OnlyShowIn", "").split(";") if d}
    never = {d for d in entry.get("NotShowIn", "").split(";") if d}
    if only and not (only & desktops):
        return False
    return not (never & desktops)


def installed_programs() -> list[dict[str, str]]:
    """Every program the app menu would show, read fresh from the .desktop files each time it is called."""
    found: dict[str, dict[str, str]] = {}
    for d in _app_dirs():
        try:
            files = sorted(d.glob("*.desktop"))
        except OSError:
            continue
        for f in files:
            ident = f.name[: -len(".desktop")]
            if ident in found or not _DESKTOP_ID.match(ident):
                continue  # an earlier folder (the user's own) overrides a later one
            try:
                entry = parse_desktop_entry(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            if not _shown_here(entry):
                found[ident] = {}
                continue
            if ident.lower().startswith("osone"):
                found[ident] = {}
                continue
            cats = [c for c in entry.get("Categories", "").split(";") if c]
            found[ident] = {"id": ident, "name": entry["_name"], "group": program_group(cats)}
    items = [v for v in found.values() if v]
    items.sort(key=lambda a: (PROGRAM_GROUPS.index(a["group"]), a["name"].casefold()))
    return items


class ProgramStore:
    """Remembers which programs were there at the last start, so new ones can be pointed out."""

    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "programs.json"
        self.new: set[str] = set()
        self.scanned = False

    def scan(self) -> list[dict[str, Any]]:
        items = installed_programs()
        ids = {a["id"] for a in items}
        if not self.scanned:
            self.scanned = True
            try:
                known = set(json.loads(self.path.read_text(encoding="utf-8")).get("ids", []))
                self.new = ids - known
            except (OSError, ValueError, AttributeError):
                self.new = set()  # first start: nothing counts as new
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps({"ids": sorted(ids)}), encoding="utf-8")
            except OSError:
                pass
        return [{**a, "new": a["id"] in self.new} for a in items]


_NAME_FILLERS = frozenset("bitte mal doch mir den die das der dem ein eine einen programm app anwendung".split())


def program_by_name(programs: list[dict[str, Any]], said: str) -> dict[str, Any] | None:
    """The listed program someone means by a spoken name. The exact name wins; otherwise the said words must be
    whole words at the start of exactly the name ("firefox" -> "Firefox Web Browser"), or whole words in it.
    Parts of words never count: "es" is not a program, although many names contain those letters."""
    words = [w for w in re.findall(r"[\w.+-]+", said.casefold()) if w not in _NAME_FILLERS]
    wanted = " ".join(words)
    if len(wanted) < 2:
        return None
    names = [(a, " ".join(re.findall(r"[\w.+-]+", str(a.get("name", "")).casefold()))) for a in programs]
    for test in (
        lambda name: name == wanted,
        lambda name: name.startswith(wanted + " "),
        lambda name: len(wanted) >= 3 and f" {wanted} " in f" {name} ",
        lambda name: len(name) >= 3 and wanted.startswith(name + " "),  # "firefox im privaten modus"
    ):
        hits = [a for a, name in names if name and test(name)]
        if hits:
            return min(hits, key=lambda a: len(str(a.get("name", ""))))
    return None


def start_program(desktop_id: str) -> dict[str, Any]:
    """Start one of the listed programs the way the app menu does. Only ids from the list are accepted."""
    match = next((a for a in installed_programs() if a["id"] == desktop_id), None)
    if match is None:
        return {"ok": False, "message": "Dieses Programm steht nicht in der Liste."}
    if launch_app(desktop_id):
        return {"ok": True, "message": f"{match['name']} wird geöffnet."}
    return {"ok": False, "message": f"{match['name']} ließ sich nicht starten."}


def _desktop_env() -> dict[str, str]:
    """The service's environment plus the desktop session's, so started apps find the screen."""
    env = dict(os.environ)
    if not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")):
        try:
            out = subprocess.run(
                ["systemctl", "--user", "show-environment"], capture_output=True, text=True, timeout=3, check=False
            ).stdout
            for line in out.splitlines():
                key, _, value = line.partition("=")
                if key in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE"):
                    env.setdefault(key, value)
        except (OSError, subprocess.SubprocessError):
            pass
    share = [str(d.parent) for d in _app_dirs()]
    env["XDG_DATA_DIRS"] = ":".join(dict.fromkeys([*filter(None, env.get("XDG_DATA_DIRS", "").split(":")), *share]))
    return env


def launch_app(desktop_id: str | None, command: str | None = None) -> bool:
    """Start a desktop app the way the app menu does. Returns whether a launcher was started."""
    env = _desktop_env()
    argv: list[str] | None = None
    if desktop_id and shutil.which("gtk-launch"):
        argv = ["gtk-launch", desktop_id]
    elif command and shutil.which(command):
        argv = [command]
    if argv is None:
        return False
    try:
        subprocess.Popen(argv, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)  # noqa: S603
    except OSError:
        return False
    return True


def _gdbus(*args: str, timeout: float = 3.0) -> tuple[bool, str]:
    if not shutil.which("gdbus"):
        return False, ""
    try:
        r = subprocess.run(["gdbus", "call", "--session", *args], capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603
    except (OSError, subprocess.SubprocessError):
        return False, ""
    return r.returncode == 0, r.stdout.strip()


def _bus_running(name: str) -> bool:
    ok, out = _gdbus(
        "--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus",
        "--method", "org.freedesktop.DBus.NameHasOwner", name,
    )  # fmt: skip
    return ok and "true" in out


def _player(method: str) -> bool:
    ok, _ = _gdbus(
        "--dest", PLAYER_BUS, "--object-path", "/org/mpris/MediaPlayer2",
        "--method", f"org.mpris.MediaPlayer2.Player.{method}",
    )  # fmt: skip
    return ok


def _player_prop(prop: str) -> str:
    ok, out = _gdbus(
        "--dest", PLAYER_BUS, "--object-path", "/org/mpris/MediaPlayer2",
        "--method", "org.freedesktop.DBus.Properties.Get", "org.mpris.MediaPlayer2.Player", prop,
    )  # fmt: skip
    return out if ok else ""


def parse_metadata(text: str) -> dict[str, str]:
    """Title, artist and album out of gdbus's printed MPRIS metadata."""

    def grab(key: str) -> str:
        m = re.search(rf"'{re.escape(key)}': <(\[)?(['\"])((?:\\.|(?!\2).)*)\2", text)
        return re.sub(r"\\(.)", r"\1", m.group(3)) if m else ""

    return {"title": grab("xesam:title"), "artist": grab("xesam:artist"), "album": grab("xesam:album")}


def music_status() -> dict[str, Any]:
    installed = bool(find_desktop_id(SPOTIFY_DESKTOP_IDS) or shutil.which(PLAYER_COMMAND))
    running = _bus_running(PLAYER_BUS)
    state, meta = "", {"title": "", "artist": "", "album": ""}
    if running:
        m = re.search(r"'(\w+)'", _player_prop("PlaybackStatus"))
        state = {"Playing": "playing", "Paused": "paused", "Stopped": "stopped"}.get(m.group(1) if m else "", "")
        meta = parse_metadata(_player_prop("Metadata"))
    return {"player": PLAYER_NAME, "installed": installed, "running": running, "state": state, **meta}


def music(action: str) -> dict[str, Any]:
    """open | play | pause | toggle | next | previous | stop, on the Spotify app."""
    if action != "open" and action not in MUSIC_ACTIONS:
        return {"ok": False, "message": f"Unbekannte Aktion: {action}", **music_status()}
    running = _bus_running(PLAYER_BUS)
    if not running and action in ("pause", "stop"):
        return {"ok": True, "message": "Spotify läuft gerade nicht.", **music_status()}
    if not running:
        if not launch_app(find_desktop_id(SPOTIFY_DESKTOP_IDS), PLAYER_COMMAND):
            return {"ok": False, "message": "Spotify ist auf diesem Rechner nicht installiert.", **music_status()}
        for _ in range(50):  # Spotify takes a while to start; wait until it answers
            time.sleep(0.3)
            if _bus_running(PLAYER_BUS):
                break
        else:
            return {"ok": action == "open", "message": "Spotify wurde gestartet, antwortet aber noch nicht.", **music_status()}
        if action == "open":
            return {"ok": True, "message": "Spotify ist geöffnet.", **music_status()}
        time.sleep(0.6)
    elif action == "open":
        _gdbus("--dest", PLAYER_BUS, "--object-path", "/org/mpris/MediaPlayer2", "--method", "org.mpris.MediaPlayer2.Raise")
        return {"ok": True, "message": "Spotify ist geöffnet.", **music_status()}
    ok = _player(MUSIC_ACTIONS[action])
    time.sleep(0.25)
    words = {"play": "Musik läuft.", "pause": "Musik pausiert.", "toggle": "Umgeschaltet.", "next": "Nächstes Stück.",
             "previous": "Vorheriges Stück.", "stop": "Musik gestoppt."}  # fmt: skip
    return {"ok": ok, "message": words[action] if ok else "Spotify hat den Befehl nicht angenommen.", **music_status()}


def spotify_status() -> dict[str, Any]:
    return {"installed": bool(find_desktop_id(SPOTIFY_DESKTOP_IDS) or shutil.which("spotify"))}


def open_spotify() -> dict[str, Any]:
    desktop_id = find_desktop_id(SPOTIFY_DESKTOP_IDS)
    if launch_app(desktop_id, "spotify"):
        return {"ok": True, "message": "Spotify wird geöffnet."}
    return {
        "ok": False,
        "message": "Spotify ist auf diesem Rechner nicht installiert. Im App Center nach „Spotify“ suchen "
        "oder im Terminal: sudo snap install spotify",
    }


FILES_DESKTOP_IDS = ("org.gnome.Nautilus", "nautilus", "org.gnome.Files")


def open_files() -> dict[str, Any]:
    """Open Ubuntu's file manager (Dateien) in the user's home folder."""
    if launch_app(find_desktop_id(FILES_DESKTOP_IDS), "nautilus"):
        return {"ok": True, "message": "Der Dateimanager wird geöffnet."}
    if shutil.which("xdg-open"):
        try:
            subprocess.Popen(  # noqa: S603
                ["xdg-open", str(Path.home())], env=_desktop_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True,
            )  # fmt: skip
            return {"ok": True, "message": "Der Dateimanager wird geöffnet."}
        except OSError:
            pass
    return {"ok": False, "message": "Der Dateimanager von Ubuntu wurde nicht gefunden."}


CALENDAR_DESKTOP_IDS = ("org.gnome.Calendar", "gnome-calendar", "org.gnome.Calendar.Devel")


def open_calendar() -> dict[str, Any]:
    """Open Ubuntu's calendar app (Kalender)."""
    if launch_app(find_desktop_id(CALENDAR_DESKTOP_IDS), "gnome-calendar"):
        return {"ok": True, "message": "Der Kalender wird geöffnet."}
    return {
        "ok": False,
        "message": "Die Kalender-App von Ubuntu ist nicht installiert. Im Terminal: sudo apt install gnome-calendar",
    }


# --------------------------------------------------------------------------- photos (a folder shown as a library)

PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp"}
PHOTO_LIMIT = 3000


def _pictures_dir() -> str:
    """Ubuntu's own folder for pictures ("Bilder"), whatever it is called here."""
    try:
        text = (Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "user-dirs.dirs").read_text(encoding="utf-8")
    except OSError:
        text = ""
    m = re.search(r'^XDG_PICTURES_DIR="(?:\$HOME/)?([^"]+)"', text, re.MULTILINE)
    return m.group(1) if m else "Bilder"


class PhotoStore:
    """Which folder the Cloud tab shows. Only the folder's path is stored; pictures stay where they are."""

    def __init__(self, state_dir: Path) -> None:
        self.path = Path(state_dir) / "photos.json"

    def folder(self) -> Path:
        try:
            saved = str(json.loads(self.path.read_text()).get("folder") or "")
        except (OSError, ValueError):
            saved = ""
        if saved or os.environ.get("OSONE_PHOTO_FOLDER"):
            return Path(saved or os.environ["OSONE_PHOTO_FOLDER"])
        # Until 4.0.0 this folder was set in advance. Where it exists it goes on being used, and is written down now.
        before = Path("/run/media") / Path.home().name / "Volume" / "bilder 2026"
        if before.is_dir():
            return self.set_folder(str(before))
        return Path.home() / _pictures_dir()

    def set_folder(self, folder: str) -> Path:
        target = Path(folder.strip()).expanduser()
        if not target.is_absolute() or not target.is_dir():
            raise ValueError("Diesen Ordner gibt es nicht.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"folder": str(target)}, indent=2))
        return target


def list_photos(folder: Path) -> dict[str, Any]:
    """Pictures in the folder and its subfolders, newest first. Read-only."""
    if not folder.is_dir():
        return {
            "ok": False,
            "folder": str(folder),
            "items": [],
            "message": "Der Ordner ist nicht erreichbar. Ist das Laufwerk eingehängt?",
        }
    items: list[dict[str, Any]] = []
    truncated = False
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        if len(Path(root).relative_to(folder).parts) >= 5:
            dirs[:] = []
        for name in files:
            if name.startswith(".") or Path(name).suffix.lower() not in PHOTO_TYPES:
                continue
            full = Path(root) / name
            try:
                st = full.stat()
            except OSError:
                continue
            rel = full.relative_to(folder)
            items.append(
                {
                    "path": rel.as_posix(),
                    "name": name,
                    "album": rel.parent.as_posix() if rel.parent != Path(".") else "",
                    "modified": datetime.fromtimestamp(st.st_mtime, UTC).isoformat(),
                    "size": st.st_size,
                }
            )
            if len(items) >= PHOTO_LIMIT:
                truncated = True
                break
        if truncated:
            break
    items.sort(key=lambda i: i["modified"], reverse=True)
    return {"ok": True, "folder": str(folder), "items": items, "truncated": truncated, "message": ""}


def photo_file(folder: Path, rel: str) -> Path | None:
    """The picture `rel` inside `folder`, or None when it is not a picture in that folder."""
    try:
        base = folder.resolve()
        full = (base / rel).resolve()
        full.relative_to(base)
    except (OSError, ValueError):
        return None
    if full.suffix.lower() not in PHOTO_TYPES or not full.is_file():
        return None
    return full


def photo_thumb(source: Path, cache_dir: Path, size: int = 420) -> Path:
    """A small JPEG of the picture, made once with ffmpeg and kept in the cache. Falls back to the picture itself."""
    import hashlib

    st = source.stat()
    key = hashlib.sha1(f"{source}|{st.st_mtime_ns}|{st.st_size}|{size}".encode()).hexdigest()  # noqa: S324
    out = cache_dir / f"{key}.jpg"
    if out.exists() and out.stat().st_size > 0:
        return out
    if not shutil.which("ffmpeg"):
        return source
    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = cache_dir / f"{key}.{os.getpid()}.tmp.jpg"
    try:
        done = subprocess.run(  # noqa: S603
            ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-frames:v", "1", "-q:v", "5",
             "-vf", f"scale={size}:{size}:force_original_aspect_ratio=decrease", str(tmp)],
            capture_output=True, timeout=30, check=False,
        )  # fmt: skip
        if done.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
            tmp.replace(out)
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    tmp.unlink(missing_ok=True)
    return source


# --------------------------------------------------------------------------- news (n-tv.de)

NEWS_URL = "https://www.n-tv.de/rss"
NEWS_SOURCE = "n-tv.de"
_TAGS = re.compile(r"<[^>]+>")


def parse_news(xml_text: str, limit: int = 8) -> list[dict[str, str]]:
    if "<!ENTITY" in xml_text or "<!DOCTYPE" in xml_text:
        raise ValueError("unexpected feed format")
    root = ET.fromstring(xml_text)  # noqa: S314 - fixed trusted source, entities refused above
    items: list[dict[str, str]] = []
    for item in root.iter("item"):
        title = html.unescape((item.findtext("title") or "").strip())
        if not title:
            continue
        summary = html.unescape(_TAGS.sub(" ", item.findtext("description") or ""))
        published = ""
        try:
            published = email.utils.parsedate_to_datetime(item.findtext("pubDate") or "").astimezone().isoformat()
        except (TypeError, ValueError):
            pass
        items.append(
            {
                "title": title,
                "summary": re.sub(r"\s+", " ", summary).strip()[:400],
                "link": (item.findtext("link") or "").strip(),
                "published": published,
            }
        )
        if len(items) >= max(1, min(limit, 20)):
            break
    return items


def fetch_news(limit: int = 8) -> dict[str, Any]:
    """The current headlines from n-tv.de. Blocking; one GET to a fixed address."""
    req = urllib.request.Request(NEWS_URL, headers={"User-Agent": "OSone (Ubuntu; RSS reader)"})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310
            raw = resp.read(2_000_000)
        items = parse_news(raw.decode("utf-8", errors="replace"), limit)
    except (OSError, ValueError, ET.ParseError) as exc:
        return {"ok": False, "source": NEWS_SOURCE, "message": f"n-tv.de ist gerade nicht erreichbar: {exc}", "items": []}
    return {"ok": True, "source": NEWS_SOURCE, "message": "", "items": items}


# --------------------------------------------------------------------------- overview for the Apps screen


def overview(mail_cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "mail": mail_public(mail_cfg),
        "calendar": {
            "available": bool(calendar_sources()),
            "sources": len(calendar_sources()),
            "app_installed": bool(find_desktop_id(CALENDAR_DESKTOP_IDS) or shutil.which("gnome-calendar")),
        },
        "music": music_status(),
        "news": {"source": NEWS_SOURCE},
        "spotify": spotify_status(),
    }


# --------------------------------------------------------------------------- browser (show a page in the app)

SEARCH_URL = "https://duckduckgo.com/?q="


def browser_target(query: str = "", url: str = "") -> str | None:
    """The address the in-app browser should show: a web address as given, or a web search for the words.
    Only http and https are allowed."""
    from urllib.parse import quote_plus, urlsplit

    url, query = url.strip(), query.strip()
    if not url and re.fullmatch(r"(https?://)?[\w.-]+\.[a-zA-Z]{2,}(/\S*)?", query):
        url, query = query, ""
    if url:
        if re.search(r"\s", url):
            return None
        if "://" not in url:
            url = "https://" + url
        parts = urlsplit(url)
        try:
            parts.port  # raises on something like "javascript:alert(1)"
        except ValueError:
            return None
        named = re.fullmatch(r"[\w-]+(\.[\w-]+)+", parts.hostname or "")
        return url if parts.scheme in ("http", "https") and named else None
    return SEARCH_URL + quote_plus(query) if query else None
