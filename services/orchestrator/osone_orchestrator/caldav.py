"""A calendar server of one's own (CalDAV, 4.1.0), read-only: find the calendars, fetch their appointments.

Only PROPFIND and REPORT are ever sent, so nothing on the server can change. The login goes only over a checked TLS
line, and only to the server that was entered or to another name of the same provider that this server points to.
"""

from __future__ import annotations

import base64
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urljoin, urlsplit

from .linecheck import tls_context

D, C = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}"
MAX_BYTES = 20_000_000
MAX_CALENDARS = 30
AHEAD_DAYS = 70
_FIND = (
    '<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>'
    "<d:resourcetype/><d:displayname/><d:current-user-principal/><c:calendar-home-set/>"
    "<c:supported-calendar-component-set/></d:prop></d:propfind>"
)
_LOCAL = {"localhost", "127.0.0.1", "::1"}


class CalendarError(Exception):
    """The text is German and is shown as it is."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: Any, **_kw: Any) -> None:
        return None


def clean_url(url: str) -> str:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    if parts.username or parts.password or not parts.hostname:
        raise CalendarError("Diese Adresse stimmt so nicht. Sie sieht zum Beispiel so aus: https://kalender.anbieter.de")
    if parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in _LOCAL):
        raise CalendarError("Die Adresse muss mit https beginnen, sonst ginge dein Passwort unverschlüsselt hinaus.")
    return url


def same_provider(a: str, b: str) -> bool:
    """p12-caldav.icloud.com belongs to caldav.icloud.com; example.co.uk does not belong to other.co.uk."""
    a, b = a.lower(), b.lower()
    if a == b:
        return True
    x, y = a.split("."), b.split(".")
    need = 3 if len(x) > 2 and len(x[-2]) <= 3 and len(x[-1]) == 2 else 2
    return len(x) >= need and len(y) >= need and not a.replace(".", "").isdigit() and x[-need:] == y[-need:]


class Server:
    def __init__(self, url: str, user: str, password: str, *, cafile: str | None = None) -> None:
        self.url = clean_url(url)
        self._auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
        self._open = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=tls_context(cafile))).open

    def _next(self, base: str, href: str) -> str:
        url = clean_url(urljoin(base, href))
        if not same_provider(urlsplit(self.url).hostname or "", urlsplit(url).hostname or ""):
            raise CalendarError("Der Server verweist auf einen fremden Anbieter. Dorthin schickt OSone dein Passwort nicht.")
        return url

    def ask(self, method: str, url: str, body: str, depth: str) -> tuple[str, ET.Element]:
        for _ in range(6):
            req = urllib.request.Request(url, data=body.encode(), method=method)  # noqa: S310 - https only, see clean_url
            for k, v in (("Authorization", self._auth), ("Depth", depth), ("Content-Type", "application/xml; charset=utf-8"), ("User-Agent", "OSone")):
                req.add_header(k, v)
            try:
                with self._open(req, timeout=20) as resp:
                    raw = resp.read(MAX_BYTES + 1)
            except urllib.error.HTTPError as exc:
                if exc.code in (301, 302, 303, 307, 308) and exc.headers.get("Location"):
                    url = self._next(url, exc.headers["Location"])
                    continue
                if exc.code in (401, 403):
                    raise CalendarError(
                        "Anmeldung abgelehnt. Bitte Benutzername und Passwort prüfen; manche Anbieter, zum Beispiel iCloud, verlangen ein App-Passwort."
                    ) from exc
                raise LookupError(exc.code) from exc
            except (OSError, ValueError) as exc:
                if "CERTIFICATE" in str(exc).upper():
                    raise CalendarError("Das Zertifikat des Servers stimmt nicht. OSone hat ihm kein Passwort geschickt.") from exc
                raise CalendarError(f"Keine Verbindung zu {urlsplit(url).hostname}.") from exc
            if len(raw) > MAX_BYTES:
                raise CalendarError("Dieser Kalender ist zu groß.")
            if b"<!DOCTYPE" in raw[:2000] or b"<!ENTITY" in raw:
                raise LookupError(0)
            try:
                return url, ET.fromstring(raw)  # noqa: S314 - entities are refused above
            except ET.ParseError as exc:
                raise LookupError(0) from exc
        raise CalendarError("Der Server leitet immer weiter.")

    def _look(self, url: str, depth: str) -> list[dict[str, Any]]:
        base, root = self.ask("PROPFIND", url, _FIND, depth)
        out = []
        for r in root.iter(f"{D}response"):
            href = (r.findtext(f"{D}href") or "").strip()
            kinds = {e.tag for rt in r.iter(f"{D}resourcetype") for e in rt}
            parts = {str(e.get("name")).upper() for e in r.iter(f"{C}comp")}
            out.append({
                "url": self._next(base, href) if href else base,
                "name": (next((e.text for e in r.iter(f"{D}displayname")), "") or "").strip(),
                "calendar": f"{C}calendar" in kinds and (not parts or "VEVENT" in parts),
                "home": next((e.text for h in r.iter(f"{C}calendar-home-set") for e in h.iter(f"{D}href")), None),
                "me": next((e.text for h in r.iter(f"{D}current-user-principal") for e in h.iter(f"{D}href")), None),
                "base": base,
            })  # fmt: skip
        return out

    def calendars(self) -> list[dict[str, str]]:
        """[{name, url}] of every calendar with appointments. Raises CalendarError."""
        root = urljoin(self.url, "/.well-known/caldav")
        for start in dict.fromkeys((self.url, root)):
            try:
                here = self._look(start, "0")
                home = next((x for x in here if x["home"]), None)
                me = next((x for x in here if x["me"]), None)
                if any(x["calendar"] for x in here):
                    found = here
                else:
                    if home is None and me is not None:
                        home = next((x for x in self._look(self._next(me["base"], me["me"]), "0") if x["home"]), None)
                    found = self._look(self._next(home["base"], home["home"]) if home else start, "1")
            except LookupError:
                continue
            got = [{"name": x["name"] or "Kalender", "url": x["url"]} for x in found if x["calendar"]]
            if got:
                return got[:MAX_CALENDARS]
        raise CalendarError("Unter dieser Adresse habe ich keinen Kalender gefunden. Die CalDAV-Adresse steht in der Hilfe deines Anbieters.")

    def events(self, calendars: list[dict[str, str]], now: datetime | None = None) -> str:
        """The appointments from yesterday until ten weeks ahead, as one iCalendar text."""
        now = now or datetime.now(UTC)
        lo, hi = ((now + timedelta(days=d)).astimezone(UTC).strftime("%Y%m%dT000000Z") for d in (-1, AHEAD_DAYS))
        body = (
            '<?xml version="1.0" encoding="utf-8"?><c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
            '<d:prop><c:calendar-data/></d:prop><c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">'
            f'<c:time-range start="{lo}" end="{hi}"/></c:comp-filter></c:comp-filter></c:filter></c:calendar-query>'
        )
        out: list[str] = []
        failed = 0
        for cal in calendars:
            try:
                _url, root = self.ask("REPORT", self._next(self.url, cal["url"]), body, "1")
            except LookupError:
                failed += 1
                continue
            out += [e.text for e in root.iter(f"{C}calendar-data") if e.text]
        if failed and failed == len(calendars):
            raise CalendarError("Der Server gibt die Termine nicht heraus.")
        return "\n".join(out)
