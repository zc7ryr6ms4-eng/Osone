"""2.8.0: the address that belongs to a spoken site name."""

from __future__ import annotations

from osone_orchestrator import web

HITS = [
    {"title": "Spiegel – Wikipedia", "url": "https://de.wikipedia.org/wiki/Spiegel", "snippet": ""},
    {"title": "DER SPIEGEL | Online-Nachrichten", "url": "https://www.spiegel.de/politik/artikel-1.html", "snippet": ""},
]


def test_the_site_that_carries_the_name_wins_and_its_front_page_is_opened():
    assert web.pick_site("Spiegel", HITS) == ("https://www.spiegel.de/", True)
    assert web.pick_site("n-tv", [{"url": "https://www.n-tv.de/mediathek/"}]) == ("https://www.n-tv.de/", True)
    assert web.pick_site("Süddeutsche", [{"url": "https://www.sueddeutsche.de/muenchen"}]) == ("https://www.sueddeutsche.de/", True)


def test_without_such_a_site_the_first_result_is_opened_as_it_is():
    assert web.pick_site("Kleingartenverein Musterstadt", HITS) == ("https://de.wikipedia.org/wiki/Spiegel", False)
    assert web.pick_site("x", [{"url": "ftp://example.org/a"}, {"url": ""}]) == ("", False)
    # two letters are too little to find a site by its host
    assert web.pick_site("de", HITS) == ("https://de.wikipedia.org/wiki/Spiegel", False)


def test_find_site_uses_the_search_and_says_when_it_found_nothing(monkeypatch):
    monkeypatch.setattr(web, "search", lambda q, limit=5: {"ok": True, "items": HITS})
    assert web.find_site("  Spiegel ") == {"ok": True, "url": "https://www.spiegel.de/", "host": "www.spiegel.de", "own": True}
    monkeypatch.setattr(web, "search", lambda q, limit=5: {"ok": False, "items": [], "message": "Die Suche hat nichts ergeben."})
    assert web.find_site("Spiegel") == {"ok": False, "message": "Die Suche hat nichts ergeben."}
    assert web.find_site("   ")["ok"] is False


def test_the_endpoint_opens_addresses_names_and_falls_back_to_the_search(tmp_path, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    asked: list[str] = []

    def find(name):
        asked.append(name)
        return {"ok": True, "url": "https://www.spiegel.de/", "host": "www.spiegel.de", "own": True} if name == "Spiegel" else {"ok": False, "message": "nichts"}

    monkeypatch.setattr(app_module.web, "find_site", find)
    c = TestClient(app_module.app, headers={"Authorization": "Bearer test-token"})
    assert c.post("/osone/local/site", json={"name": "x"}, headers={"Authorization": "Bearer wrong"}).status_code == 401
    # an address is opened as it is, without a search
    got = c.post("/osone/local/site", json={"name": "wetter.com"}).json()
    assert got == {"ok": True, "url": "https://wetter.com", "host": "wetter.com", "how": "address"} and asked == []
    got = c.post("/osone/local/site", json={"name": "Spiegel"}).json()
    assert got["url"] == "https://www.spiegel.de/" and got["how"] == "site" and asked == ["Spiegel"]
    got = c.post("/osone/local/site", json={"name": "Quatschmitsosse"}).json()
    assert got["how"] == "search" and "Quatschmitsosse" in got["url"]
    assert c.post("/osone/local/site", json={"name": "   "}).status_code == 400
