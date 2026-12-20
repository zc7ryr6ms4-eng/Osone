"""One's own way to look things up: a web search and reading one page, as plain text.

Since 0.9.1 nothing here asks first: the user ordered that OSone may always go online.
What stays: only http(s) to public hosts (never this computer or the local network, also not
after a redirect), read-only GET requests, no cookies, no credentials, nothing is uploaded.
The connection goes to the very address that was checked: a name that answers "public" for the
check and "this computer" a moment later (DNS rebinding) gets nowhere.
"""

from __future__ import annotations

import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any

MAX_BYTES = 2_000_000
PAGE_CHARS = 6000
AGENT = "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"
DDG_URL = "https://html.duckduckgo.com/html/?kl=de-de&q="
WIKI_URL = "https://de.wikipedia.org/w/api.php?action=query&list=search&format=json&utf8=1&srlimit={n}&srsearch={q}"


def public_url_error(url: str) -> str | None:
    """None when `url` is http(s) to a public host; otherwise the reason it is refused."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "Nur http- und https-Adressen sind möglich."
    if parts.username or parts.password:
        return "Adressen mit Zugangsdaten sind nicht erlaubt."
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
    except OSError:
        return f"Den Rechner {parts.hostname} gibt es nicht."
    if not infos or not all(is_public(info[4][0]) for info in infos):
        return "Adressen auf diesem Rechner oder im eigenen Netz sind nicht erlaubt."
    return None


def is_public(ip: str) -> bool:
    """True for an address in the public internet; an IPv4 address wrapped in IPv6 is judged as IPv4."""
    try:
        addr = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    mapped = getattr(addr, "ipv4_mapped", None)
    return (mapped or addr).is_global


def _public_connection(address, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None, **_kw):  # noqa: ANN001, ANN003, SLF001
    """Like socket.create_connection, but it resolves once, refuses unless every address is public, and
    connects to exactly those addresses."""
    host, port = address
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips = [info[4][0] for info in infos]
    if not ips or not all(is_public(ip) for ip in ips):
        raise OSError("Adressen auf diesem Rechner oder im eigenen Netz sind nicht erlaubt.")
    last: OSError | None = None
    for ip in ips:
        try:
            return socket.create_connection((ip, port), timeout, source_address)
        except OSError as exc:
            last = exc
    raise last or OSError(f"{host} ist nicht erreichbar.")


class _PublicHTTP(http.client.HTTPConnection):
    def __init__(self, *args, **kwargs):  # noqa: ANN002, ANN003
        super().__init__(*args, **kwargs)
        self._create_connection = _public_connection


class _PublicHTTPS(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):  # noqa: ANN002, ANN003
        super().__init__(*args, **kwargs)
        self._create_connection = _public_connection


class _PublicHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):  # noqa: ANN001
        return self.do_open(_PublicHTTP, req)


class _PublicHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):  # noqa: ANN001
        return self.do_open(_PublicHTTPS, req, context=ssl.create_default_context())


def _opener() -> urllib.request.OpenerDirector:
    """Checked redirects always. Without a proxy, connections that go only to the checked public address;
    behind a proxy the proxy resolves the name, so there the check before the request is what holds."""
    if urllib.request.getproxies():
        return urllib.request.build_opener(_CheckedRedirects)
    return urllib.request.build_opener(_CheckedRedirects, _PublicHTTPHandler, _PublicHTTPSHandler)


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        newurl = ascii_url(newurl)
        if err := public_url_error(newurl):
            raise urllib.error.URLError(f"redirect refused: {err}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def ascii_url(url: str) -> str:
    """The same address with umlauts and other non-ASCII characters encoded, as a request needs it."""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        pass
    netloc = host + (f":{parts.port}" if parts.port else "")
    if parts.username:
        netloc = f"{parts.username}:{parts.password or ''}@{netloc}"
    safe = "/%:@!$&'()*+,;=~-._"
    return urllib.parse.urlunsplit(
        (parts.scheme, netloc, urllib.parse.quote(parts.path, safe=safe), urllib.parse.quote(parts.query, safe=safe + "?"), "")
    )


def _get(url: str, timeout: float = 15.0) -> tuple[str, str, str]:
    """(final address, content type, text). Raises OSError/ValueError when it cannot be read."""
    url = ascii_url(url)
    if err := public_url_error(url):
        raise ValueError(err)
    opener = _opener()
    req = urllib.request.Request(  # noqa: S310 - checked above
        url, headers={"User-Agent": AGENT, "Accept": "text/html,application/json,text/plain,*/*", "Accept-Language": "de,en;q=0.7"}
    )
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read(MAX_BYTES + 1)
        ctype = resp.headers.get_content_type()
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.geturl(), ctype, raw[:MAX_BYTES].decode(charset, errors="replace")


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "nav", "footer", "form", "aside"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data.strip()
        elif not self._skip and data.strip():
            self.parts.append(data.strip() + " ")


def page_text(markup: str) -> tuple[str, str]:
    """(title, readable text) of an HTML page."""
    parser = _Text()
    parser.feed(markup)
    text = re.sub(r"[ \t]+", " ", "".join(parser.parts))
    text = re.sub(r" ?\n[ \n]*", "\n", text).strip()
    return parser.title, text


def read_page(url: str, limit: int = PAGE_CHARS) -> dict[str, Any]:
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    try:
        final, ctype, text = _get(url)
    except urllib.error.HTTPError as exc:
        return {"ok": False, "url": url, "message": f"Die Seite antwortet mit HTTP {exc.code}."}
    except (OSError, ValueError) as exc:
        return {"ok": False, "url": url, "message": str(exc)[:200] or "Die Seite ist nicht erreichbar."}
    title = ""
    if "html" in ctype:
        title, text = page_text(text)
    elif not (ctype.startswith("text/") or ctype in ("application/json", "application/xml")):
        return {"ok": False, "url": final, "message": f"Das ist keine lesbare Textseite ({ctype})."}
    return {"ok": True, "url": final, "title": title, "text": text[:limit], "truncated": len(text) > limit}


def _clean(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def _ddg_target(href: str) -> str:
    """DuckDuckGo wraps every result in a redirect; the real address is in `uddg`."""
    href = html.unescape(href)
    if href.startswith("//"):
        href = "https:" + href
    parts = urllib.parse.urlsplit(href)
    if parts.hostname and parts.hostname.endswith("duckduckgo.com") and parts.path.startswith("/l/"):
        target = urllib.parse.parse_qs(parts.query).get("uddg", [""])[0]
        return target or href
    return href


_DDG_TITLE = re.compile(r'<a[^>]*class="[^"]*\bresult__a\b[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_DDG_TITLE_ALT = re.compile(r'<a[^>]*href="([^"]+)"[^>]*class="[^"]*\bresult__a\b[^"]*"[^>]*>(.*?)</a>', re.S)
_DDG_SNIPPET = re.compile(r'class="[^"]*\bresult__snippet\b[^"]*"[^>]*>(.*?)</(?:a|div|td)>', re.S)


def parse_ddg(markup: str, limit: int = 5) -> list[dict[str, str]]:
    """Titles, addresses and snippets out of DuckDuckGo's plain result page (advertisements left out)."""
    titles = list(_DDG_TITLE.finditer(markup)) or list(_DDG_TITLE_ALT.finditer(markup))
    items: list[dict[str, str]] = []
    for i, m in enumerate(titles):
        end = titles[i + 1].start() if i + 1 < len(titles) else len(markup)
        url = _ddg_target(m.group(1))
        host = urllib.parse.urlsplit(url).hostname or ""
        if not url.startswith("http") or host.endswith("duckduckgo.com"):
            continue  # an advertisement or an internal link
        snippet = _DDG_SNIPPET.search(markup, m.end(), end)
        items.append({"title": _clean(m.group(2)), "url": url, "snippet": _clean(snippet.group(1)) if snippet else ""})
        if len(items) >= limit:
            break
    return items


def parse_wikipedia(body: str, limit: int = 5) -> list[dict[str, str]]:
    found = (json.loads(body).get("query") or {}).get("search") or []
    return [
        {
            "title": str(hit.get("title", "")),
            "url": "https://de.wikipedia.org/wiki/" + urllib.parse.quote(str(hit.get("title", "")).replace(" ", "_")),
            "snippet": _clean(str(hit.get("snippet", ""))),
        }
        for hit in found[:limit]
    ]


def search(query: str, limit: int = 5) -> dict[str, Any]:
    """Search the web; when the search engine does not answer, at least Wikipedia."""
    query = query.strip()[:300]
    if not query:
        return {"ok": False, "query": query, "items": [], "message": "Es fehlt der Suchbegriff."}
    problems: list[str] = []
    for source, url, parse in (
        ("DuckDuckGo", DDG_URL + urllib.parse.quote_plus(query), parse_ddg),
        ("Wikipedia", WIKI_URL.format(n=limit, q=urllib.parse.quote_plus(query)), parse_wikipedia),
    ):
        try:
            _final, _ctype, body = _get(url, timeout=12.0)
            items = parse(body, limit)
        except (OSError, ValueError) as exc:
            problems.append(f"{source}: {str(exc)[:120]}")
            continue
        if items:
            return {"ok": True, "query": query, "source": source, "items": items}
        problems.append(f"{source}: keine Treffer")
    return {"ok": False, "query": query, "items": [], "message": "Die Suche hat nichts ergeben. " + "; ".join(problems)}


# ---- "One, öffne Spiegel" (2.8.0): the address that belongs to a spoken site name

_NAME_WORD = re.compile(r"[^a-z0-9äöüß]+")
_SOFT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def _key(text: str) -> str:
    """A name or a host as one run of letters and digits: "n-tv" and "N TV" are "ntv", "Süddeutsche" "sueddeutsche"."""
    return _NAME_WORD.sub("", text.lower()).translate(_SOFT)


def pick_site(name: str, items: list[dict[str, str]]) -> tuple[str, bool]:
    """Out of search results the address to open for a site name, and whether it is the site's own front page.

    A result whose host carries the name ("spiegel" in www.spiegel.de) is the site itself: its front page is
    opened. Otherwise the first result is opened as it is. ("", False) when there is no usable result."""
    wanted = _key(name)
    first = ""
    for item in items:
        url = str(item.get("url") or "")
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower()
        if parts.scheme not in ("http", "https") or not host:
            continue
        first = first or url
        own = host[4:] if host.startswith("www.") else host
        if wanted and len(wanted) >= 3 and wanted in _key(own.rsplit(".", 1)[0]):
            return f"https://{host}/", True
    return first, False


def find_site(name: str) -> dict[str, Any]:
    """The address for a spoken site name, by a web search. {ok, url, host, own} or {ok: False, message}."""
    name = " ".join(name.split())[:120]
    if not name:
        return {"ok": False, "message": "Es fehlt der Name der Seite."}
    found = search(name, 8)
    if not found.get("ok"):
        return {"ok": False, "message": str(found.get("message") or "Die Suche hat nichts ergeben.")}
    url, own = pick_site(name, found.get("items") or [])
    if not url:
        return {"ok": False, "message": "Die Suche hat keine Seite ergeben."}
    return {"ok": True, "url": url, "host": urllib.parse.urlsplit(url).hostname or "", "own": own}
