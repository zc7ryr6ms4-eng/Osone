"""osone_web: no request leaves the machine without a matching, user-given approval."""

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


def test_first_call_only_asks(plugin):
    mod, _approve, state = plugin
    res = call(mod, url="https://example.org/a")
    assert res["requires_approval"] and res["approval_id"]
    assert state["fetched"] == []
    assert state["pending"][res["approval_id"]]["title"] == "Internet: example.org"


def test_fetches_once_after_approval(plugin):
    mod, approve, state = plugin
    pid = call(mod, url="https://example.org/a")["approval_id"]
    approve(pid)
    assert call(mod, url="https://example.org/a", approval_id=pid)["text"] == "hello"
    assert not call(mod, url="https://example.org/a", approval_id=pid)["ok"]
    assert state["fetched"] == ["https://example.org/a"]


def test_search_needs_approval_too(plugin):
    mod, approve, state = plugin
    pid = call(mod, query="gnome extensions")["approval_id"]
    assert state["fetched"] == []
    approve(pid)
    assert call(mod, query="gnome extensions", approval_id=pid)["ok"]
    assert state["fetched"] == ["https://html.duckduckgo.com/html/?q=gnome+extensions"]


def test_no_fetch_without_or_with_wrong_approval(plugin):
    mod, approve, state = plugin
    pid = call(mod, url="https://example.org/a")["approval_id"]
    assert not call(mod, url="https://example.org/a", approval_id=pid)["ok"]
    assert not call(mod, url="https://example.org/a", approval_id="pa_made_up")["ok"]
    pid = call(mod, url="https://example.org/a")["approval_id"]
    approve(pid)
    res = call(mod, url="https://example.org/other", approval_id=pid)
    assert not res["ok"] and "different address" in res["error"]
    assert state["fetched"] == []


def test_local_and_non_http_addresses_are_refused(plugin):
    mod, _approve, state = plugin
    for url in ("http://127.0.0.1:8787/osone/state", "http://intranet.test/", "file:///etc/passwd", "https://user:pw@example.org/"):
        assert not call(mod, url=url)["ok"], url
    assert state["pending"] == {} and state["fetched"] == []
