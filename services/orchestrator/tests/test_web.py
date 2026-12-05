"""One's web search and page reader: parsing, the fallback, and what is never fetched."""

from __future__ import annotations

import json

import pytest

from osone_orchestrator import web as W

DDG = """
<div class="result results_links results_links_deep result--ad"><h2 class="result__title">
<a rel="nofollow" class="result__a" href="https://duckduckgo.com/y.js?ad_domain=shop.example">Werbung</a></h2></div>
<div class="result results_links results_links_deep web-result"><h2 class="result__title">
<a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.dwd.de%2Fwetter%2Fkoeln&amp;rut=abc">Wetter <b>K&ouml;ln</b> - DWD</a></h2>
<a class="result__snippet" href="//duckduckgo.com/l/?uddg=x">Heute <b>Regen</b> bei 7 Grad.</a></div>
<div class="result results_links web-result"><h2 class="result__title">
<a class="result__a" rel="nofollow" href="https://de.wikipedia.org/wiki/K%C3%B6ln">Köln – Wikipedia</a></h2>
<a class="result__snippet">Köln ist eine Stadt am Rhein.</a></div>
"""


def test_search_results_are_read_and_advertisements_left_out():
    assert W.parse_ddg(DDG) == [
        {"title": "Wetter Köln - DWD", "url": "https://www.dwd.de/wetter/koeln", "snippet": "Heute Regen bei 7 Grad."},
        {"title": "Köln – Wikipedia", "url": "https://de.wikipedia.org/wiki/K%C3%B6ln", "snippet": "Köln ist eine Stadt am Rhein."},
    ]
    assert W.parse_ddg("<html>Unusual traffic</html>") == []


def test_wikipedia_answers_when_the_search_engine_does_not(monkeypatch):
    asked = []

    def fake_get(url, timeout=15.0):
        asked.append(url)
        if "duckduckgo" in url:
            raise OSError("blocked")
        return url, "application/json", json.dumps({"query": {"search": [{"title": "Kölner Dom", "snippet": "Der <span>Dom</span> ist eine Kirche."}]}})

    monkeypatch.setattr(W, "_get", fake_get)
    found = W.search("Kölner Dom Höhe")
    assert found["ok"] and found["source"] == "Wikipedia"
    assert found["items"] == [{"title": "Kölner Dom", "url": "https://de.wikipedia.org/wiki/K%C3%B6lner_Dom", "snippet": "Der Dom ist eine Kirche."}]
    assert "K%C3%B6lner+Dom" in asked[0] and len(asked) == 2

    monkeypatch.setattr(W, "_get", lambda url, timeout=15.0: (_ for _ in ()).throw(OSError("offline")))
    nothing = W.search("x")
    assert nothing["ok"] is False and nothing["items"] == [] and "offline" in nothing["message"]
    assert W.search("  ")["ok"] is False


def test_a_page_is_read_as_plain_text(monkeypatch):
    page = "<html><head><title>Titel</title><style>p{}</style></head><body><nav>Menü</nav><h1>Kopf</h1><p>Erster Satz.</p><script>x()</script><p>Zweiter Satz.</p></body></html>"
    monkeypatch.setattr(W, "_get", lambda url, timeout=15.0: (url, "text/html", page))
    got = W.read_page("example.org/a")
    assert got == {"ok": True, "url": "https://example.org/a", "title": "Titel", "text": "Kopf\nErster Satz.\nZweiter Satz.", "truncated": False}
    monkeypatch.setattr(W, "_get", lambda url, timeout=15.0: (url, "application/pdf", "%PDF"))
    assert W.read_page("https://example.org/a.pdf")["ok"] is False


@pytest.mark.parametrize("url", ["http://127.0.0.1:8787/osone/state", "http://intranet.test/", "file:///etc/passwd", "https://user:pw@example.org/"])
def test_this_computer_and_the_local_network_are_never_fetched(url, monkeypatch):
    def fake_getaddrinfo(host, port, *a, **k):
        ip = {"example.org": "93.184.216.34", "intranet.test": "192.168.1.5"}.get(host, host)
        return [(2, 1, 6, "", (ip, port))]

    monkeypatch.setattr(W.socket, "getaddrinfo", fake_getaddrinfo)
    assert W.public_url_error(url)
    with pytest.raises(ValueError):
        W._get(url)
    assert W.public_url_error("https://example.org/a") is None


def test_addresses_with_umlauts_are_encoded_before_the_request():
    assert W.ascii_url("https://de.wikipedia.org/wiki/Kölner_Dom") == "https://de.wikipedia.org/wiki/K%C3%B6lner_Dom"
    assert W.ascii_url("https://de.wikipedia.org/wiki/K%C3%B6lner_Dom?a=1&b=ü#x") == "https://de.wikipedia.org/wiki/K%C3%B6lner_Dom?a=1&b=%C3%BC"
    assert W.ascii_url("https://müller.example/weg") == "https://xn--mller-kva.example/weg"
    assert W.ascii_url("http://example.org:8080/a b") == "http://example.org:8080/a%20b"


def test_the_connection_goes_only_to_the_address_that_was_checked(monkeypatch):
    """DNS rebinding: a name that is public for the check and this computer for the connection gets nowhere."""
    answers = iter(["93.184.216.34", "127.0.0.1"])
    monkeypatch.setattr(W.socket, "getaddrinfo", lambda host, port, *a, **k: [(2, 1, 6, "", (next(answers), port))])
    monkeypatch.setattr(W.urllib.request, "getproxies", lambda: {})
    reached = []
    monkeypatch.setattr(W.socket, "create_connection", lambda addr, *a, **k: reached.append(addr) or (_ for _ in ()).throw(OSError("no network in tests")))
    with pytest.raises(OSError):
        W._get("http://rebind.example/")
    assert reached == []  # the second answer (this computer) was refused before any connection
    # A name that stays public is connected by its checked number, never by a new lookup of the name.
    monkeypatch.setattr(W.socket, "getaddrinfo", lambda host, port, *a, **k: [(2, 1, 6, "", ("93.184.216.34", port))])
    with pytest.raises(OSError):
        W._get("http://example.org/")
    assert reached == [("93.184.216.34", 80)]


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.7", "192.168.1.5", "169.254.169.254", "::1", "fe80::1%eth0", "::ffff:127.0.0.1", "::ffff:192.168.1.5", "0.0.0.0", "kein-ip"])
def test_addresses_of_this_computer_and_the_local_network_are_not_public(ip):
    assert W.is_public(ip) is False
    assert W.is_public("93.184.216.34") is True and W.is_public("2606:4700:4700::1111") is True
