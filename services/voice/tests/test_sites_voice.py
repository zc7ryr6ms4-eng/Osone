"""2.8.0: any website they say goes into the browser inside OSone at once — by address or by name."""

from __future__ import annotations

import asyncio

import pytest

from osone_voice.local_apps import Intent, LocalApps, detect, site_name, spoken_address


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("Öffne spiegel punkt de", Intent("browser", "spiegel.de")),
        ("Geh auf wetter.com", Intent("browser", "wetter.com")),
        ("Gehe zu heise.de/newsticker", Intent("browser", "heise.de/newsticker")),
        ("Öffne n bindestrich tv punkt de", Intent("browser", "n-tv.de")),
        ("Geh auf w w w punkt wikipedia punkt org", Intent("browser", "www.wikipedia.org")),
        ("Besuch lemonde.fr", Intent("browser", "lemonde.fr")),
        ("Geh auf Spiegel", Intent("site", "spiegel")),
        ("Gehe zu n-tv", Intent("site", "n-tv")),
        ("Besuch Wikipedia", Intent("site", "wikipedia")),
        ("Öffne die Seite von Wikipedia", Intent("site", "wikipedia")),
        ("Ruf die Webseite der Tagesschau auf", Intent("site", "tagesschau")),
        ("One, öffne Spiegel", Intent("program", "spiegel")),  # a program of that name first, then the website
        ("Öffne n-tv", Intent("program", "n-tv")),
    ],
)
def test_sites_are_recognised_by_address_and_by_name(said, want):
    assert detect(said) == want


@pytest.mark.parametrize(
    "said",
    ["Geh zu Bett", "Besuch mich mal", "Ich gehe auf die 50 zu", "Das ist der Punkt, den ich meine", "Geh zurück", "Lies mir die Nachrichten vor"],
)
def test_ordinary_sentences_open_no_site(said):
    got = detect(said)
    assert got is None or got.kind not in ("site", "browser"), said


def test_tabs_and_programs_keep_their_commands():
    assert detect("Geh zu Dein Tag") == Intent("tab", "tag") and detect("Geh auf die Seite Post") == Intent("tab", "post")
    assert detect("Öffne den Browser") == Intent("browser", "") and detect("Öffne Spotify").kind == "music"
    assert detect("Lies mir die Nachrichten vor") == Intent("news")


def test_spoken_addresses_and_names():
    assert spoken_address("öffne spiegel punkt de") == "öffne spiegel.de"
    assert spoken_address("das ist der punkt den ich meine") == "das ist der punkt den ich meine"
    assert site_name("spiegel") == "spiegel" and site_name("das fenster") is None and site_name("den computer neu") is None
    assert site_name("eins zwei drei vier fünf") is None


class Orch:
    def __init__(self, site: dict | None, program_ok: bool = False) -> None:
        self.site, self.program_ok = site, program_ok
        self.calls: list[tuple[str, str, dict | None]] = []

    async def local(self, method, path, *, json=None, params=None):
        self.calls.append((method, path, json))
        if path == "programs/start-by-name":
            return {"ok": self.program_ok, "message": "Spiegel ist gestartet."}
        if path == "site":
            return self.site
        return {"ok": True}


def test_a_name_opens_the_site_at_once_without_a_question():
    orch = Orch({"ok": True, "url": "https://www.spiegel.de/", "host": "www.spiegel.de", "how": "site"})
    note = run(LocalApps(orch).handle("Geh auf Spiegel"))
    assert orch.calls == [("POST", "site", {"name": "spiegel"})]
    assert "opened www.spiegel.de in the browser inside OSone" in note


def test_oeffne_starts_a_program_of_that_name_and_else_opens_the_website():
    with_program = Orch(None, program_ok=True)
    note = run(LocalApps(with_program).handle("Öffne Spiegel"))
    assert [c[1] for c in with_program.calls] == ["programs/start-by-name"] and "started the program" in note
    without = Orch({"ok": True, "url": "https://www.spiegel.de/", "host": "www.spiegel.de", "how": "site"})
    note = run(LocalApps(without).handle("One, öffne Spiegel"))
    assert [c[1] for c in without.calls] == ["programs/start-by-name", "site"] and "www.spiegel.de" in note
    # words that are plainly no site stay an ordinary sentence
    plain = Orch({"ok": True, "how": "site", "host": "x"})
    assert run(LocalApps(plain).handle("Öffne das Fenster")) is None and [c[1] for c in plain.calls] == ["programs/start-by-name"]


def test_what_was_found_is_said_honestly():
    first = Orch({"ok": True, "url": "https://example.org/x", "host": "example.org", "how": "result"})
    assert "opened the first result, example.org" in run(LocalApps(first).handle("Besuch Kleingartenverein Musterstadt"))
    search = Orch({"ok": True, "url": "https://duckduckgo.com/?q=x", "host": "duckduckgo.com", "how": "search"})
    assert "found no website" in run(LocalApps(search).handle("Geh auf Quatschmitsosse"))
    assert "did not answer" in run(LocalApps(Orch(None)).handle("Geh auf Spiegel"))


@pytest.mark.parametrize(
    "said",
    ["Öffne Dein Chat", "Öffne den Chat", "Zeig meinen Chat", "Öffne unseren Chat", "Öffne Deine Karten", "Zeig die Karten"],
)
def test_the_conversation_tab_opens_by_its_new_and_its_old_name(said):
    # 2.8.2: "Deine Karten" is now called "Dein Chat".
    assert detect(said) == Intent("tab", "karten")
