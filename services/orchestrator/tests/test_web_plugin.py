"""osone_web: goes online without asking (since 0.9.1), but never to this computer or the local network."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[3] / "hermes" / "plugins" / "osone_web" / "__init__.py"


@pytest.fixture
def plugin(monkeypatch):
    spec = importlib.util.spec_from_file_location("osone_web_plugin", PLUGIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    state = {"pending": {}, "approved": {}, "n": 0, "fetched": []}

    def fake_orch(method, path, payload=None):
        if path == "/osone/approvals":
            state["n"] += 1
            pid = f"pa_{state['n']}"
            state["pending"][pid] = payload
            return {"id": pid, **payload}
        pid = path.split("/")[3]
        rec = state["approved"].pop(pid, None)
        if rec is None or rec["source"] != payload["expected_source"]:
            return {"ok": False, "status": 403}
        return {"ok": True, "approved": True, "meta": rec["meta"]}

    def fake_fetch(url):
        state["fetched"].append(url)
        return {"ok": True, "url": url, "truncated": False, "text": "hello"}

    def fake_getaddrinfo(host, port, *a, **k):
        ip = {"example.org": "93.184.216.34", "html.duckduckgo.com": "52.142.124.215", "intranet.test": "192.168.1.5"}.get(host, host)
        return [(2, 1, 6, "", (ip, port))]

    monkeypatch.setattr(mod, "_orch", fake_orch)
    monkeypatch.setattr(mod, "_fetch", fake_fetch)
    monkeypatch.setattr(mod.socket, "getaddrinfo", fake_getaddrinfo)

    def approve(pid):
        state["approved"][pid] = state["pending"].pop(pid)

    return mod, approve, state


def call(mod, **args):
    return json.loads(mod.handle_web(args))


def test_a_page_and_a_search_are_fetched_at_once_without_asking(plugin):
    mod, _approve, state = plugin
    assert call(mod, url="https://example.org/a")["text"] == "hello"
    assert call(mod, query="gnome extensions")["ok"]
    assert state["fetched"] == ["https://example.org/a", "https://html.duckduckgo.com/html/?q=gnome+extensions"]
    assert state["pending"] == {}  # nothing is asked any more
    assert not call(mod)["ok"] and not call(mod, url="https://example.org/a", query="x")["ok"]


def test_local_and_non_http_addresses_are_refused(plugin):
    mod, _approve, state = plugin
    for url in ("http://127.0.0.1:8787/osone/state", "http://intranet.test/", "file:///etc/passwd", "https://user:pw@example.org/"):
        assert not call(mod, url=url)["ok"], url
    assert state["pending"] == {} and state["fetched"] == []
