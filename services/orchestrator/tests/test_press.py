"""Meine Presse-Nachrichten: sources, feeds, the top ten, comparing headlines, and what is kept for 24 hours."""

from __future__ import annotations

import json
import time

import pytest

from osone_orchestrator import press as P


def rss(titles: list[str], host: str = "a.example") -> str:
    items = "".join(
        f"<item><title>{t}</title><link>https://{host}/{i}</link><description>&lt;p&gt;Anreißer {i}&lt;/p&gt;</description>"
        f"<pubDate>Sun, 06 Dec 2026 12:{i:02d}:00 +0100</pubDate></item>"
        for i, t in enumerate(titles)
    )
    return f"<?xml version='1.0' encoding='UTF-8'?><rss version='2.0'><channel><title>x</title>{items}</channel></rss>"


ATOM = (
    "<?xml version='1.0'?><feed xmlns='http://www.w3.org/2005/Atom'>"
    "<entry><title>Bundestag beschließt Haushalt 2027</title><link rel='alternate' href='https://b.example/1'/><summary>Kurz</summary><updated>2026-12-06T11:00:00Z</updated></entry>"
    "<entry><title>Nur hier: Zoo eröffnet Gehege</title><link href='https://b.example/2'/></entry></feed>"
)
A_TITLES = ["Haushalt 2027: Bundestag stimmt zu", "Sturm über Norddeutschland", "Dritte Meldung", *[f"Meldung {n}" for n in range(12)]]
PAGES = {
    "https://a.example": "<html><head><link rel='alternate' type='application/rss+xml' href='/feed.xml'></head></html>",
    "https://a.example/feed.xml": rss(A_TITLES),
    "https://b.example": ATOM,
    "https://c.example": "<html>nichts</html>",
}


@pytest.fixture
def desk(tmp_path, monkeypatch):
    asked: list[str] = []

    def fake_get(url, timeout=15.0):
        asked.append(url)
        if url not in PAGES:
            raise OSError("HTTP 404")
        return url, "text/html", PAGES[url]

    monkeypatch.setattr(P.web, "_get", fake_get)
    monkeypatch.setattr(P.web, "read_page", lambda url, limit=6000: {"ok": True, "text": "Der Artikel beginnt so. " * 4})
    d = P.Press(tmp_path)
    d.asked = asked
    return d


def test_feeds_are_read_rss_and_atom_and_entities_are_refused():
    items = P.parse_feed(rss(["Eins &amp; Zwei", "Eins &amp; Zwei", "Drei"]))
    assert [i["title"] for i in items] == ["Eins & Zwei", "Drei"]  # the same headline once
    assert items[0]["link"] == "https://a.example/0" and items[0]["summary"] == "Anreißer 0" and items[0]["published"].startswith("2026-12-06T")
    atom = P.parse_feed(ATOM)
    assert [(i["title"], i["link"]) for i in atom] == [("Bundestag beschließt Haushalt 2027", "https://b.example/1"), ("Nur hier: Zoo eröffnet Gehege", "https://b.example/2")]
    with pytest.raises(ValueError):
        P.parse_feed("<!DOCTYPE x [<!ENTITY a 'b'>]><rss/>")
    assert P.parse_feed("<rss><channel><item><title>T</title><link>javascript:alert(1)</link></item></channel></rss>")[0]["link"] == ""


@pytest.mark.parametrize(("typed", "address"), [("zeit.de", "https://zeit.de"), ("https://www.n-tv.de/rss", "https://www.n-tv.de/rss")])
def test_an_address_is_a_public_web_address(typed, address):
    assert P.normal_address(typed) == address


@pytest.mark.parametrize("typed", ["", "kein leerzeichen", "ftp://x.de", "localhost", "https://user:pw@x.de", "file:///etc/passwd", "x" * 400])
def test_anything_else_is_no_address(typed):
    assert P.normal_address(typed) is None


def test_the_feed_of_a_site_is_found_by_itself(desk):
    feed, items = P.discover("a.example")
    assert feed == "https://a.example/feed.xml" and len(items) == 15
    assert P.discover("b.example")[0] == "https://b.example"  # the address is the feed itself
    with pytest.raises(P.PressError, match="keinen Nachrichten-Feed"):
        P.discover("c.example")
    with pytest.raises(P.PressError, match="nicht erreichbar"):
        P.discover("gibtsnicht.example")


def test_at_most_ten_sources_and_only_addresses(desk):
    assert [s["name"] for s in desk.store.sources()] == ["n-tv.de"]  # what a new installation starts with
    saved = desk.store.save([{"name": "A", "url": "a.example", "kind": "Verlag", "owner": "Jemand"}, {"url": "b.example"}, {"name": "leer", "url": ""}])
    assert [(s["name"], s["url"], s["active"]) for s in saved] == [("A", "a.example", True), ("b.example", "b.example", True)]
    assert desk.store.sources() == saved
    with pytest.raises(P.PressError, match="höchstens 10"):
        desk.store.save([{"url": f"s{i}.example"} for i in range(11)])
    with pytest.raises(P.PressError, match="keine Web-Adresse"):
        desk.store.save([{"url": "kein leerzeichen"}])
    with pytest.raises(P.PressError, match="zweimal"):
        desk.store.save([{"url": "a.example"}, {"url": "A.example/"}])
    assert desk.store.sources() == saved  # a refused list changes nothing
    assert desk.store.save([]) == [] and desk.store.sources() == []


def test_the_top_ten_of_each_source_topics_and_blind_spots(desk):
    desk.store.save([{"name": "A", "url": "a.example"}, {"name": "B", "url": "b.example"}, {"name": "C", "url": "c.example"}, {"name": "Aus", "url": "a.example/x", "active": False}])
    view = desk.refresh()
    a, b, c = view["sources"]  # the switched-off source is not loaded and not shown
    assert (a["ok"], a["total"], len(a["items"])) == (True, 15, 10) and (b["ok"], b["total"]) == (True, 2)
    assert c["ok"] is False and "keinen Nachrichten-Feed" in c["message"]
    assert view["topics"][0]["title"] == "Haushalt 2027: Bundestag stimmt zu" and view["topics"][0]["count"] == 2 and view["topics"][0]["of"] == 2
    assert {h["source"] for h in view["topics"][0]["headlines"]} == {"A", "B"}
    assert a["items"][0]["also"] == 1 and a["items"][1]["also"] == 0
    assert ("Sturm über Norddeutschland", "A") in [(x["title"], x["source"]) for x in view["blind"]]
    assert [s["feed"] for s in desk.store.sources()][:2] == ["https://a.example/feed.xml", "https://b.example"]  # found once, kept
    # Within the hour nothing is fetched again; "Aktualisieren" fetches at once.
    before = len(desk.asked)
    desk.refresh()
    assert len(desk.asked) == before
    desk.refresh(force=True)
    assert desk.asked.count("https://a.example/feed.xml") == 2


def test_all_news_of_one_source_also_of_a_typed_address(desk):
    desk.store.save([{"name": "Die Zeit", "url": "a.example"}, {"name": "B", "url": "b.example"}])
    desk.refresh()
    for wanted in ("Die Zeit", "zeit", "die zeit", "a.example"):
        one = desk.one_source(wanted)
        assert one["ok"] and one["total"] == 15 and len(one["items"]) == 15 and one["source"]["configured"] is True, wanted
    assert one["items"][0]["also"] == 1
    typed = desk.one_source("b.example")
    assert typed["ok"] and typed["source"]["name"] == "B"
    assert desk.one_source("quatsch")["ok"] is False and "keinen Nachrichten-Feed" in desk.one_source("c.example")["message"]
    assert desk.search("haushalt")["sources"] == ["B", "Die Zeit"] and desk.search("gibtsnicht")["items"] == []


def test_what_was_read_along_is_gone_after_24_hours(desk, tmp_path):
    desk.store.save([{"name": "A", "url": "a.example"}, {"name": "B", "url": "b.example"}])
    desk.refresh()
    now = time.time()
    assert len(desk.seen.items(now)) == 17
    hits = desk.seen.recall("Was war heute mit dem Haushalt im Bundestag?", now=now)
    assert {h["source"] for h in hits} == {"A", "B"} and hits[0]["score"] == 2
    assert desk.seen.recall("Wie geht es dir?", now=now) == []
    # An opened article: counted for the week, and its beginning is kept with the headline.
    assert desk.opened("https://a.example/0", "A") is True
    kept = next(x for x in desk.seen.items(now) if x["link"] == "https://a.example/0")
    assert kept["excerpt"].startswith("Der Artikel beginnt so.") and desk.store.week()["by_source"] == [{"name": "A", "count": 1}]
    assert desk.store.week()["unread"] == ["B"]
    # Loading again does not make old news young: the first time counts.
    desk.seen.read_along("A", [{"title": "Haushalt 2027: Bundestag stimmt zu", "link": "https://a.example/0"}], now=now + 23 * 3600)
    assert len(desk.seen.items(now + 23 * 3600)) == 17
    assert desk.seen.items(now + 25 * 3600) == []
    assert json.loads((tmp_path / "press_seen.json").read_text()) == []  # deleted from the file, not only hidden
