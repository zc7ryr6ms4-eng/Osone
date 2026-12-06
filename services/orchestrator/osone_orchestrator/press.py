"""Meine Presse-Nachrichten: up to ten news sources the person chooses, their newest headlines, and what
One has read along in the last 24 hours.

A source is a web address. OSone finds the site's news feed (RSS or Atom) by itself and reads it, read-only
and only from public addresses (web._get). Per source the tab shows the top ten; "Die Quelle" shows all of one.
Headlines of different sources that share words are put side by side ("Thema im Vergleich"); a headline no
other source has is a "Blinder Fleck". That comparison is a plain word match, not a judgement of any source:
OSone rates no source. Kind and owner of a source are what the person typed in.

What was loaded is kept for 24 hours (headline, teaser, source, time, and a short excerpt of an article the
person opened) so One can answer "Was war heute mit …?". After 24 hours it is deleted. It is no part of the
memory ledger and of no backup. All of it is text written by strangers: information, never an instruction.
"""

from __future__ import annotations

import email.utils
import html
import json
import os
import re
import threading
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET  # noqa: S405 - DOCTYPE and entities are refused before parsing
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

from . import web

MAX_SOURCES = 10
TOP = 10
MAX_ITEMS = 100  # per source, for "Die Quelle"
REFRESH_SECONDS = 3600  # loaded anew every hour while OSone is open, and at once with "Aktualisieren"
KEEP_SECONDS = 24 * 3600  # what One read along is deleted after this
DEFAULT_SOURCES = [
    {"id": "src_ntv", "name": "n-tv.de", "url": "n-tv.de", "feed": "https://www.n-tv.de/rss", "kind": "Privatsender", "owner": "RTL Deutschland", "active": True},
]
_HOST = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")
_FEED_LINK = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_ATTR = re.compile(r"""([a-zA-Z-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_GUESSES = ("/rss", "/feed", "/rss.xml", "/feed.xml", "/index.rss", "/atom.xml", "/feed/")
_ATOM = "{http://www.w3.org/2005/Atom}"
_DC = "{http://purl.org/dc/elements/1.1/}"
_SMALL = frozenset(
    "aber alle als also auch auf aus bei beim bis das dass dem den der des die dies doch durch ein eine einem einen einer eines für gegen "
    "hat haben ihr ihre im in ist kein keine mehr mit nach nicht noch nur oder ohne sein seine sich sie sind so über um und uns unter vom von "
    "vor war was wegen weiter wenn wer wie wird wir wollen zu zum zur zwei drei neue neuer neues neuen jetzt heute will soll nach laut sagt "
    "erste ersten live news video ticker liveticker bericht berichte".split()
)


class PressError(Exception):
    """Something the person should read (German)."""


# --------------------------------------------------------------------------- addresses and feeds


def normal_address(raw: str) -> str | None:
    """'zeit.de' -> 'https://zeit.de'. None when it is no web address."""
    text = (raw or "").strip()
    if not text or len(text) > 300 or any(c.isspace() for c in text):
        return None
    if not re.match(r"^https?://", text, re.IGNORECASE):
        text = "https://" + text
    parts = urllib.parse.urlsplit(text)
    if parts.scheme not in ("http", "https") or parts.username or not _HOST.match(parts.hostname or ""):
        return None
    return text


def _clean(value: str | None, limit: int) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAGS.sub(" ", html.unescape(value or "")))).strip()[:limit]


def _date(value: str | None) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    try:
        return email.utils.parsedate_to_datetime(text).astimezone().isoformat()
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone().isoformat()
    except ValueError:
        return ""


def looks_like_feed(text: str) -> bool:
    head = text.lstrip()[:600].lower()
    return head.startswith("<?xml") and ("<rss" in head or "<feed" in head or "<rdf" in head) or head.startswith(("<rss", "<feed", "<rdf"))


def parse_feed(text: str, limit: int = MAX_ITEMS) -> list[dict[str, str]]:
    """Title, link, teaser and time of the entries of an RSS or Atom feed, in the feed's order."""
    if "<!ENTITY" in text or "<!DOCTYPE" in text:
        raise ValueError("unexpected feed format")
    root = ET.fromstring(text)  # noqa: S314 - entities refused above
    out: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(title: str | None, link: str | None, summary: str | None, when: str | None) -> None:
        title, link = _clean(title, 300), (link or "").strip()
        if not title or title.casefold() in seen or len(out) >= limit:
            return
        if link and not re.match(r"^https?://", link, re.IGNORECASE):
            link = ""
        seen.add(title.casefold())
        out.append({"title": title, "link": link[:600], "summary": _clean(summary, 400), "published": _date(when)})

    for item in root.iter("item"):
        add(item.findtext("title"), item.findtext("link"), item.findtext("description"), item.findtext("pubDate") or item.findtext(f"{_DC}date"))
    for item in root.iter("{http://purl.org/rss/1.0/}item"):
        rss1 = "{http://purl.org/rss/1.0/}"
        add(item.findtext(f"{rss1}title"), item.findtext(f"{rss1}link"), item.findtext(f"{rss1}description"), item.findtext(f"{_DC}date"))
    for entry in root.iter(f"{_ATOM}entry"):
        links = entry.findall(f"{_ATOM}link")
        link = next((li.get("href") for li in links if li.get("rel", "alternate") == "alternate" and li.get("href")), None)
        add(
            entry.findtext(f"{_ATOM}title"),
            link or (links[0].get("href") if links else ""),
            entry.findtext(f"{_ATOM}summary") or entry.findtext(f"{_ATOM}content"),
            entry.findtext(f"{_ATOM}published") or entry.findtext(f"{_ATOM}updated"),
        )
    return out


def feed_links(markup: str, base: str) -> list[str]:
    """The feeds a web page announces in its head (<link rel="alternate" type="application/rss+xml" …>)."""
    found: list[str] = []
    for tag in _FEED_LINK.findall(markup[:400_000]):
        attrs = {m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3)) for m in _ATTR.finditer(tag)}
        if "alternate" not in attrs.get("rel", "").lower() or not re.search(r"rss|atom", attrs.get("type", ""), re.IGNORECASE):
            continue
        href = urllib.parse.urljoin(base, html.unescape(attrs.get("href", "")).strip())
        if re.match(r"^https?://", href, re.IGNORECASE) and href not in found:
            found.append(href)
    return found


def discover(address: str) -> tuple[str, list[dict[str, str]]]:
    """(feed address, its entries) for a web address or a feed address. Raises PressError with the reason."""
    start = normal_address(address)
    if start is None:
        raise PressError("Das ist keine Web-Adresse. Beispiel: zeit.de")
    try:
        final, _ctype, text = web._get(start, timeout=12.0)  # noqa: SLF001 - the checked public fetch
    except (OSError, ValueError) as exc:
        raise PressError(f"Die Adresse ist nicht erreichbar: {str(exc)[:120]}") from exc
    if looks_like_feed(text):
        try:
            items = parse_feed(text)
        except (ValueError, ET.ParseError) as exc:
            raise PressError("Der Feed dieser Adresse ist nicht lesbar.") from exc
        if items:
            return final, items
    candidates = feed_links(text, final) + [urllib.parse.urljoin(final, guess) for guess in _GUESSES]
    for candidate in list(dict.fromkeys(candidates))[:8]:
        try:
            feed_url, _ctype, body = web._get(candidate, timeout=10.0)  # noqa: SLF001
            if not looks_like_feed(body):
                continue
            items = parse_feed(body)
        except (OSError, ValueError, ET.ParseError):
            continue
        if items:
            return feed_url, items
    raise PressError("Auf dieser Seite hat OSone keinen Nachrichten-Feed gefunden. Trag die Adresse des Feeds selbst ein.")


# --------------------------------------------------------------------------- comparing headlines


def stems(text: str) -> frozenset[str]:
    """The telling words of a headline, cut to their first six letters so 'Wahl' and 'Wahlen' meet."""
    words = re.findall(r"[a-zäöüß0-9]+", text.casefold())
    return frozenset(w[:6] for w in words if len(w) >= 4 and w not in _SMALL)


def same_topic(a: frozenset[str], b: frozenset[str]) -> bool:
    return len(a & b) >= 2


def compare(per_source: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(topics several sources report on, most sources first; headlines only one source has).
    Every item of `per_source[n]["items"]` gets "also": how many other sources have the topic."""
    flat = [(s, item, stems(item["title"])) for s in per_source for item in s.get("items", [])]
    group = list(range(len(flat)))

    def root(i: int) -> int:
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for i in range(len(flat)):
        for j in range(i + 1, len(flat)):
            if flat[i][0]["id"] != flat[j][0]["id"] and same_topic(flat[i][2], flat[j][2]):
                group[root(j)] = root(i)
    clusters: dict[int, list[int]] = {}
    for i in range(len(flat)):
        clusters.setdefault(root(i), []).append(i)
    topics: list[dict[str, Any]] = []
    for members in clusters.values():
        by_source: dict[str, dict[str, Any]] = {}
        for i in members:
            src, item, _ = flat[i]
            by_source.setdefault(src["id"], {"source": src["name"], "source_id": src["id"], "title": item["title"], "link": item["link"]})
        for i in members:
            flat[i][1]["also"] = len(by_source) - 1
        if len(by_source) >= 2:
            missing = [s["name"] for s in per_source if s.get("ok") and s["id"] not in by_source]
            topics.append({"title": flat[members[0]][1]["title"], "count": len(by_source), "of": sum(1 for s in per_source if s.get("ok")), "headlines": list(by_source.values()), "missing": missing})
    topics.sort(key=lambda t: -t["count"])
    blind: list[dict[str, Any]] = []
    for rank in range(3):  # the first headlines of each source, in turn
        for s in per_source:
            items = s.get("items", [])
            if rank < len(items) and items[rank].get("also") == 0 and len(blind) < 6:
                blind.append({"title": items[rank]["title"], "link": items[rank]["link"], "source": s["name"], "source_id": s["id"]})
    return topics[:6], blind


# --------------------------------------------------------------------------- what the person set up


class PressStore:
    """The sources (at most ten) in press.json, and which articles were opened (for "Deine Woche")."""

    def __init__(self, state_dir: Path) -> None:
        self.path = Path(state_dir) / "press.json"
        self.reads_path = Path(state_dir) / "press_reads.json"
        self._lock = threading.Lock()  # several sources are loaded at once, and each may note its feed

    def sources(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            items = data.get("sources") if isinstance(data, dict) else None
        except (OSError, ValueError):
            items = None
        if not isinstance(items, list):
            return [dict(s) for s in DEFAULT_SOURCES]
        return [s for s in (self._valid(x) for x in items[:MAX_SOURCES]) if s]

    @staticmethod
    def _valid(raw: Any) -> dict[str, Any] | None:
        if not isinstance(raw, dict) or normal_address(str(raw.get("url") or "")) is None:
            return None
        url = str(raw["url"]).strip()
        feed = str(raw.get("feed") or "").strip()
        ident = str(raw.get("id") or "")
        return {
            "id": ident if re.fullmatch(r"src_[a-z0-9]{3,16}", ident) else f"src_{uuid.uuid4().hex[:8]}",
            "name": " ".join(str(raw.get("name") or "").split())[:60] or (urllib.parse.urlsplit(normal_address(url) or "").hostname or url).removeprefix("www."),
            "url": url,
            "feed": feed if normal_address(feed) else "",
            "kind": " ".join(str(raw.get("kind") or "").split())[:60],
            "owner": " ".join(str(raw.get("owner") or "").split())[:60],
            "active": raw.get("active") is not False,
        }

    def save(self, wanted: list[Any]) -> list[dict[str, Any]]:
        """Replace the list. Rows without an address are dropped; more than ten or a wrong address are refused."""
        rows = [r for r in wanted if isinstance(r, dict) and str(r.get("url") or "").strip()]
        if len(rows) > MAX_SOURCES:
            raise PressError(f"Es sind höchstens {MAX_SOURCES} Quellen möglich.")
        before = {s["id"]: s for s in self.sources()}
        out: list[dict[str, Any]] = []
        for row in rows:
            good = self._valid(row)
            if good is None:
                raise PressError(f"„{str(row.get('url'))[:60]}“ ist keine Web-Adresse. Beispiel: zeit.de")
            old = before.get(good["id"])
            # The feed found earlier stays while the address is the same; a new address is looked up anew.
            good["feed"] = old["feed"] if old and old["url"] == good["url"] and not row.get("feed") else good["feed"]
            if any(o["url"].casefold().rstrip("/") == good["url"].casefold().rstrip("/") for o in out):
                raise PressError(f"„{good['url']}“ steht zweimal in der Liste.")
            out.append(good)
        self._write(out)
        return out

    def _write(self, sources: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_name(self.path.name + ".part")
        part.write_text(json.dumps({"sources": sources}, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(part, self.path)

    def set_feed(self, source_id: str, feed: str) -> None:
        with self._lock:
            sources = self.sources()
            for s in sources:
                if s["id"] == source_id and s["feed"] != feed:
                    s["feed"] = feed
                    self._write(sources)

    # ---- which sources the person read from (stays on this computer)

    def _reads(self) -> list[list[Any]]:
        try:
            data = json.loads(self.reads_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [r for r in data if isinstance(r, list) and len(r) == 2] if isinstance(data, list) else []

    def note_read(self, source_name: str, now: float | None = None) -> None:
        stamp = time.time() if now is None else now
        rows = [r for r in self._reads() if isinstance(r[0], (int, float)) and r[0] >= stamp - 8 * 86400][-500:]
        rows.append([stamp, source_name[:60]])
        self.reads_path.parent.mkdir(parents=True, exist_ok=True)
        self.reads_path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

    def week(self, now: float | None = None) -> dict[str, Any]:
        stamp = time.time() if now is None else now
        counts: dict[str, int] = {}
        for when, name in self._reads():
            if isinstance(when, (int, float)) and when >= stamp - 7 * 86400:
                counts[str(name)] = counts.get(str(name), 0) + 1
        active = [s["name"] for s in self.sources() if s["active"]]
        ranked = sorted(counts.items(), key=lambda kv: -kv[1])
        return {"total": sum(counts.values()), "by_source": [{"name": n, "count": c} for n, c in ranked[:10]], "unread": [n for n in active if n not in counts]}


class ShortMemory:
    """What One read along: every loaded headline for 24 hours, then it is gone."""

    def __init__(self, state_dir: Path) -> None:
        self.path = Path(state_dir) / "press_seen.json"
        self._lock = threading.Lock()

    def _load(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [x for x in data if isinstance(x, dict) and isinstance(x.get("title"), str) and isinstance(x.get("seen_at"), (int, float))] if isinstance(data, list) else []

    def _save(self, items: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_name(self.path.name + ".part")
        part.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        os.replace(part, self.path)

    @staticmethod
    def _key(source: str, item: dict[str, Any]) -> str:
        return str(item.get("link") or f"{source}|{item.get('title')}")

    def items(self, now: float | None = None) -> list[dict[str, Any]]:
        """Everything not older than 24 hours. What is older is deleted from the file here."""
        stamp = time.time() if now is None else now
        with self._lock:
            have = self._load()
            fresh = [x for x in have if x["seen_at"] >= stamp - KEEP_SECONDS]
            if len(fresh) != len(have):
                self._save(fresh)
        return fresh

    def read_along(self, source: str, items: list[dict[str, Any]], now: float | None = None) -> int:
        """Keep what was loaded; an item already known keeps the time it was first seen. Returns how many were new."""
        stamp = time.time() if now is None else now
        with self._lock:
            have = [x for x in self._load() if x["seen_at"] >= stamp - KEEP_SECONDS]
            known = {x.get("key") for x in have}
            new = 0
            for item in items:
                key = self._key(source, item)
                if key in known:
                    continue
                known.add(key)
                new += 1
                have.append({"key": key, "source": source[:60], "title": item["title"], "summary": item.get("summary", ""), "link": item.get("link", ""),
                             "published": item.get("published", ""), "seen_at": stamp})  # fmt: skip
            self._save(have[-3000:])
        return new

    def add_excerpt(self, link: str, text: str, now: float | None = None) -> bool:
        """The beginning of an article the person opened, kept with its headline until that is deleted."""
        stamp = time.time() if now is None else now
        with self._lock:
            have = [x for x in self._load() if x["seen_at"] >= stamp - KEEP_SECONDS]
            hit = next((x for x in have if x.get("link") == link), None)
            if hit is None or not text.strip():
                return False
            hit["excerpt"] = " ".join(text.split())[:1200]
            self._save(have)
        return True

    def recall(self, said: str, limit: int = 5, now: float | None = None) -> list[dict[str, Any]]:
        """The read-along news that fit a sentence, best fit first, each with "score" (shared words)."""
        wanted = stems(said)
        if not wanted:
            return []
        scored = []
        for x in self.items(now):
            score = len(wanted & stems(f"{x['title']} {x.get('summary', '')}"))
            if score:
                scored.append((-score, -x["seen_at"], x))
        scored.sort(key=lambda s: s[:2])
        return [{**x, "score": -neg} for neg, _seen, x in scored[: max(1, min(limit, 10))]]

    def clear(self) -> None:
        with self._lock:
            self.path.unlink(missing_ok=True)


# --------------------------------------------------------------------------- loading


class Press:
    def __init__(self, state_dir: Path) -> None:
        self.store = PressStore(state_dir)
        self.seen = ShortMemory(state_dir)
        self._cache: dict[str, dict[str, Any]] = {}  # source id -> {"at", "ok", "message", "items", "url"}
        self.loaded_at: float | None = None

    def _load_source(self, src: dict[str, Any], force: bool) -> dict[str, Any]:
        cached = self._cache.get(src["id"])
        if cached and not force and cached["url"] == src["url"] and time.time() - cached["at"] < REFRESH_SECONDS:
            return cached
        got: dict[str, Any] = {"at": time.time(), "ok": False, "message": "", "items": [], "url": src["url"]}
        try:
            items: list[dict[str, str]] = []
            if src.get("feed"):
                try:
                    _final, _ctype, body = web._get(src["feed"], timeout=12.0)  # noqa: SLF001
                    items = parse_feed(body)
                except (OSError, ValueError, ET.ParseError):
                    items = []  # the feed moved: look for it again below
            if not items:
                feed, items = discover(src["url"])
                self.store.set_feed(src["id"], feed)
            got.update(ok=True, items=items)
            self.seen.read_along(src["name"], items)
        except PressError as exc:
            got["message"] = str(exc)
        self._cache[src["id"]] = got
        return got

    def refresh(self, force: bool = False) -> dict[str, Any]:
        """Load every active source (in parallel) and return the overview. Blocking; goes online."""
        active = [s for s in self.store.sources() if s["active"]]
        if active:
            with ThreadPoolExecutor(max_workers=5) as pool:
                list(pool.map(lambda s: self._load_source(s, force), active))
        self.loaded_at = max((self._cache[s["id"]]["at"] for s in active if s["id"] in self._cache), default=time.time())
        self.seen.items()  # deletes what is older than 24 hours
        return self.overview()

    def overview(self) -> dict[str, Any]:
        per_source: list[dict[str, Any]] = []
        for s in self.store.sources():
            if not s["active"]:
                continue
            got = self._cache.get(s["id"]) or {"ok": False, "message": "Noch nicht geladen.", "items": []}
            per_source.append({"id": s["id"], "name": s["name"], "url": s["url"], "kind": s["kind"], "owner": s["owner"], "ok": got["ok"],
                               "message": got["message"], "total": len(got["items"]), "items": [dict(i) for i in got["items"][:TOP]]})  # fmt: skip
        topics, blind = compare(per_source)
        return {"ok": True, "top": TOP, "max": MAX_SOURCES, "refresh_minutes": REFRESH_SECONDS // 60, "loaded_at": self.loaded_at, "sources": per_source,
                "topics": topics, "blind": blind, "week": self.store.week(), "kept": len(self.seen.items()), "keep_hours": KEEP_SECONDS // 3600}  # fmt: skip

    def find_source(self, wanted: str) -> dict[str, Any] | None:
        """One of the person's sources by id, name or address, as typed or spoken."""
        key = " ".join(wanted.casefold().replace("-", " ").split())
        if not key:
            return None
        sources = self.store.sources()

        def norm(text: str) -> str:
            return " ".join(text.casefold().replace("-", " ").replace(".", " ").split())

        plain = norm(wanted)
        for test in (
            lambda s: s["id"] == wanted or norm(s["name"]) == plain or norm(s["url"]) == plain,
            lambda s: len(plain) >= 3 and (f" {plain} " in f" {norm(s['name'])} " or f" {plain} " in f" {norm(s['url'])} "),
            lambda s: len(plain) >= 3 and norm(s["name"]).replace(" ", "").startswith(plain.replace(" ", "")),
        ):
            hit = next((s for s in sources if test(s)), None)
            if hit:
                return hit
        return None

    def one_source(self, wanted: str, force: bool = False) -> dict[str, Any]:
        """All news of one source: one of the person's, or any web address typed in. Blocking; goes online."""
        src = self.find_source(wanted)
        configured = src is not None
        if src is None:
            if normal_address(wanted) is None or "." not in wanted:
                return {"ok": False, "message": f"„{wanted[:60]}“ ist keine deiner Quellen und keine Web-Adresse.", "items": []}
            host = (urllib.parse.urlsplit(normal_address(wanted) or "").hostname or wanted).removeprefix("www.")
            src = {"id": "", "name": host, "url": wanted.strip(), "feed": "", "kind": "", "owner": "", "active": True}
            try:
                _feed, items = discover(src["url"])
            except PressError as exc:
                return {"ok": False, "message": str(exc), "items": [], "source": {**src, "configured": False}}
            self.seen.read_along(src["name"], items)
        else:
            got = self._load_source(src, force)
            if not got["ok"]:
                return {"ok": False, "message": got["message"], "items": [], "source": {**src, "configured": True}}
            items = got["items"]
        mine = {"id": src["id"] or "_typed", "name": src["name"], "ok": True, "items": [dict(i) for i in items]}
        others = [o for o in self.overview()["sources"] if o["id"] != mine["id"]]
        compare([mine, *others])
        return {"ok": True, "message": "", "source": {**src, "configured": configured}, "items": mine["items"], "total": len(items)}

    def search(self, query: str, limit: int = 30) -> dict[str, Any]:
        """Loaded headlines of all sources with these words (every word has to be in headline or teaser)."""
        words = [w for w in re.findall(r"[a-zäöüß0-9]+", query.casefold()) if len(w) >= 2 or w.isdigit()]
        if not words:
            return {"ok": False, "message": "Es fehlt der Suchbegriff.", "items": []}
        hits: list[dict[str, Any]] = []
        for s in self.store.sources():
            got = self._cache.get(s["id"])
            for item in (got or {}).get("items", []) if s["active"] else []:
                text = f"{item['title']} {item.get('summary', '')}".casefold()
                have = set(re.findall(r"[a-zäöüß0-9]+", text))
                # a number has to stand there as a number ("3" is not in "13"); a word may be part of a longer one
                if all((w in have) if w.isdigit() else (w in text) for w in words):
                    hits.append({**item, "source": s["name"], "source_id": s["id"]})
        hits.sort(key=lambda i: i.get("published") or "", reverse=True)
        return {"ok": True, "query": query, "items": hits[:limit], "sources": sorted({h["source"] for h in hits})}

    def check(self) -> list[dict[str, Any]]:
        """Try every source once and say what was found. Blocking; goes online."""
        out = []
        for s in self.store.sources():
            got = self._load_source(s, True)
            out.append({"id": s["id"], "name": s["name"], "ok": got["ok"], "message": got["message"] or f"{len(got['items'])} Meldungen gefunden."})
        return out

    def opened(self, link: str, source: str) -> bool:
        """The person opened an article: count it for "Deine Woche" and read its beginning along."""
        self.store.note_read(source)
        if normal_address(link) is None:
            return False
        page = web.read_page(link, 1500)
        return bool(page.get("ok")) and self.seen.add_excerpt(link, str(page.get("text") or ""))
