"""Hermes plugin: osone_web — One's way onto the internet.

Since OSone 0.9.1 no request asks first: the user ordered that OSone and One may always go online.
What stays (enforced here, never trusted to model booleans):
- Only http(s) to public hosts: this computer, the local network and other private ranges are
  refused, also after redirects, so the tool cannot be turned against local services.
- Read-only: GET requests, no cookies, no credentials, nothing is uploaded.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any

SOURCE = "web"
MAX_BYTES = 2_000_000
MAX_TEXT_CHARS = 8000
SEARCH_URL = "https://html.duckduckgo.com/html/?q="


def _orch(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    base = os.environ.get("ORCHESTRATOR_URL", "http://127.0.0.1:8787").rstrip("/")
    token = os.environ.get("OSONE_CLIENT_TOKEN", "")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"{base}{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": exc.code, "error": exc.read().decode()[:400]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def _public_url_error(url: str) -> str | None:
    """None when `url` is http(s) to a public host; otherwise the reason it is refused."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "Only http and https addresses are allowed."
    if parts.username or parts.password:
        return "Addresses with embedded credentials are not allowed."
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
    except OSError:
        return f"Could not find the host {parts.hostname}."
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            return "Addresses on this computer or the local network are not allowed."
    return None


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        if err := _public_url_error(newurl):
            raise urllib.error.URLError(f"redirect refused: {err}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self.SKIP:
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def _fetch(url: str) -> dict[str, Any]:
    opener = urllib.request.build_opener(_CheckedRedirects)
    req = urllib.request.Request(url, headers={"User-Agent": "OSone/0.1 (+personal assistant)", "Accept": "text/html,text/plain,*/*"})
    try:
        with opener.open(req, timeout=20) as resp:
            raw = resp.read(MAX_BYTES + 1)
            final_url = resp.geturl()
            ctype = resp.headers.get_content_type()
            charset = resp.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": exc.code, "error": f"The site answered with HTTP {exc.code}."}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:300]}
    if not (ctype.startswith("text/") or ctype in ("application/json", "application/xhtml+xml", "application/xml")):
        return {"ok": False, "error": f"Not a readable text page (type {ctype})."}
    text = raw[:MAX_BYTES].decode(charset, errors="replace")
    if "html" in ctype:
        parser = _Text()
        parser.feed(text)
        text = "\n".join(parser.parts)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return {"ok": True, "url": final_url, "truncated": len(text) > MAX_TEXT_CHARS, "text": text[:MAX_TEXT_CHARS]}


def handle_web(args: dict[str, Any], **_kwargs: Any) -> str:
    url = str(args.get("url") or "").strip()
    query = str(args.get("query") or "").strip()
    if bool(url) == bool(query):
        return json.dumps({"ok": False, "error": "Give exactly one of `url` (read a page) or `query` (web search)."})
    if query:
        url = SEARCH_URL + urllib.parse.quote_plus(query[:300])
    if err := _public_url_error(url):
        return json.dumps({"ok": False, "error": err})
    return json.dumps(_fetch(url))


def register(ctx: Any) -> None:
    ctx.register_tool(
        name="osone_web",
        toolset="osone",
        description="The way onto the internet: read one web page (`url`) or run one web search (`query`). "
        "No approval is needed; use it whenever a current fact helps.",
        schema={
            "name": "osone_web",
            "description": "Read one public web page or run one web search.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "http(s) address of the page to read."},
                    "query": {"type": "string", "description": "Web search terms (instead of url)."},
                },
            },
        },
        handler=handle_web,
    )
