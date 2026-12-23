"""thisismade MAIL-1 inside OSone (4.0.0): several mailboxes to read, answer, sort and send from.

MAIL-1 has no interface to the outside, so OSone talks to the mail servers itself, with the accounts MAIL-1 keeps:
the same ``~/.config/thisismade-mail-1/config.json`` and the same passwords in the desktop's keyring. "Post", the older
read-only mailbox of OSone, is something else and stays what it was.

What holds here: connections are encrypted (TLS or STARTTLS) and certificates are checked; deleting only moves to the
trash; a mail goes out only through ``send``, which only the button in the window calls; pictures from the internet are
not loaded unless the person wants them. Attachments and a copy of what was sent lie in ``Dokumente/OSone/Mail-1``.
"""

from __future__ import annotations

import base64
import contextlib
import email
import email.policy
import email.utils
import html
import imaplib
import json
import mimetypes
import os
import re
import shutil
import smtplib
import ssl
import subprocess
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from email.message import EmailMessage
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from . import local_apps as L
from . import web

NAME = "MAIL-1"
SERVICE = "thisismade-mail-1"
DESKTOP_ID = "io.github.thisismade.mail1"
COMMAND = "thisismade-mail-1"
FIELDS = ("name", "email", "user", "imap_host", "imap_port", "smtp_host", "smtp_port", "imap_security", "smtp_security", "signature")
SECURITY = ("Auto", "Tls", "StartTls")
EVERY = (2, 5, 15, 30, 60)
ROLES = ("inbox", "drafts", "sent", "archive", "junk", "trash")
ROLE_NAMES = {"inbox": "Eingang", "drafts": "Entwürfe", "sent": "Gesendet", "archive": "Archiv", "junk": "Werbung", "trash": "Papierkorb"}
ROLE_WORDS = {
    "sent": ("sent", "sent items", "sent messages", "sent mail", "gesendet", "gesendete objekte", "gesendete elemente"),
    "trash": ("trash", "deleted", "deleted items", "deleted messages", "papierkorb", "gelöscht", "gelöschte elemente", "gelöschte objekte", "bin"),
    "junk": ("junk", "spam", "junk e-mail", "junk-e-mail", "bulk mail"),
    "drafts": ("drafts", "entwürfe", "entwurf"),
    "archive": ("archive", "archiv", "archives"),
}
# imap host, port, smtp host, port, hint: the same providers MAIL-1 knows.
PRESETS: dict[str, tuple[str, int, str, int, str]] = {
    **dict.fromkeys(("gmail.com", "googlemail.com"), ("imap.gmail.com", 993, "smtp.gmail.com", 465, "Gmail braucht ein App-Passwort (Google-Konto, Sicherheit, App-Passwörter).")),
    **dict.fromkeys(("gmx.de", "gmx.net", "gmx.at", "gmx.ch"), ("imap.gmx.net", 993, "mail.gmx.net", 587, "Bei GMX muss „POP3/IMAP Abruf“ in den Einstellungen eingeschaltet sein.")),
    "web.de": ("imap.web.de", 993, "smtp.web.de", 587, "Bei WEB.DE muss „POP3/IMAP Abruf“ in den Einstellungen eingeschaltet sein."),
    **dict.fromkeys(("posteo.de", "posteo.net"), ("posteo.de", 993, "posteo.de", 465, "")),
    "mailbox.org": ("imap.mailbox.org", 993, "smtp.mailbox.org", 465, ""),
    **dict.fromkeys(("icloud.com", "me.com", "mac.com"), ("imap.mail.me.com", 993, "smtp.mail.me.com", 587, "iCloud braucht ein app-spezifisches Passwort (account.apple.com).")),
    **dict.fromkeys(("t-online.de", "magenta.de"), ("secureimap.t-online.de", 993, "securesmtp.t-online.de", 465, "Bitte das E-Mail-Passwort der Telekom verwenden, nicht das fürs Kundencenter.")),
    **dict.fromkeys(("yahoo.com", "yahoo.de"), ("imap.mail.yahoo.com", 993, "smtp.mail.yahoo.com", 465, "Yahoo braucht ein App-Passwort.")),
    **dict.fromkeys(("fastmail.com", "fastmail.fm"), ("imap.fastmail.com", 993, "smtp.fastmail.com", 465, "Fastmail braucht ein App-Passwort.")),
    **dict.fromkeys(("outlook.com", "outlook.de", "hotmail.com", "hotmail.de", "live.com", "live.de", "msn.com"), ("outlook.office365.com", 993, "smtp-mail.outlook.com", 587, "Microsoft erlaubt die Anmeldung mit Passwort oft nicht mehr.")),
    "freenet.de": ("mx.freenet.de", 993, "mx.freenet.de", 587, ""),
}  # fmt: skip


class MailError(Exception):
    """Something the person should read: the text is German and is shown as it is."""


def preset(address: str) -> dict[str, Any]:
    domain = address.rpartition("@")[2].strip().lower()
    imap, iport, smtp, sport, hint = PRESETS.get(domain) or (f"imap.{domain}", 993, f"smtp.{domain}", 587, "")
    if domain == "ionos.de":
        imap, smtp, sport = "imap.ionos.de", "smtp.ionos.de", 465
    return {"imap_host": imap if domain else "", "imap_port": iport, "smtp_host": smtp if domain else "", "smtp_port": sport, "hint": hint}


# ---------------------------------------------------------------- small helpers


def decode_utf7(name: str) -> str:
    """Folder names travel in IMAP's own UTF-7."""

    def one(m: re.Match[str]) -> str:
        if not m.group(1):
            return "&"
        raw = m.group(1).replace(",", "/")
        try:
            return base64.b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-16-be")
        except ValueError:
            return m.group(0)

    return re.sub(r"&([^-]*)-", one, name)


def encode_utf7(name: str) -> str:
    def one(m: re.Match[str]) -> str:
        return "&" + base64.b64encode(m.group(0).encode("utf-16-be")).decode().rstrip("=").replace("/", ",") + "-"

    return re.sub(r"[^\x20-\x7e]+", one, name.replace("&", "&-"))


def quoted(name: str) -> str:
    if re.search(r"[\r\n\x00]", name):
        raise MailError("Dieser Name geht nicht.")
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def clean(value: Any) -> str:
    """One header line: no line breaks, so nothing can be smuggled in behind it."""
    return " ".join(str(value or "").split())


def person(name: str, address: str) -> str:
    """Name and address in readable letters (the standard library would encode an umlaut right away)."""
    name = clean(name)
    if not name or name == address:
        return address
    return f"{name} <{address}>" if re.fullmatch(r"[\w .'-]+", name) else '"' + name.replace("\\", "").replace('"', "'") + f'" <{address}>'


def addresses(value: Any) -> list[str]:
    return [person(n, a) for n, a in email.utils.getaddresses([str(value or "")]) if a]


class _Text(HTMLParser):
    BREAKS = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "blockquote"}
    SKIP = {"script", "style", "head", "title", "noscript", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BREAKS:
            self.out.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BREAKS and tag != "br":
            self.out.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.out.append(re.sub(r"\s+", " ", data))


def html_to_text(markup: str) -> str:
    p = _Text()
    with contextlib.suppress(Exception):  # odd markup: what was read so far is enough
        p.feed(markup)
        p.close()
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", "\n".join(line.strip() for line in "".join(p.out).splitlines())).strip()


class _Clean(HTMLParser):
    """Rebuilds a mail's HTML from a list of harmless elements. No scripts, forms, frames or meta; a link keeps its
    address only as `data-href`, so nothing opens by itself; pictures are `data:` or left out (and counted)."""

    KEEP = {"a", "abbr", "address", "article", "b", "bdo", "big", "blockquote", "br", "caption", "center", "code", "col", "colgroup", "dd", "del",
            "div", "dl", "dt", "em", "figcaption", "figure", "font", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "i", "img", "ins",
            "li", "main", "mark", "ol", "p", "pre", "q", "s", "section", "small", "span", "strike", "strong", "sub", "sup", "table", "tbody", "td",
            "tfoot", "th", "thead", "tr", "tt", "u", "ul", "wbr"}  # fmt: skip
    VOID = {"br", "hr", "img", "col", "wbr"}
    DROP = {"script", "title", "noscript", "template", "iframe", "object", "svg", "math", "select", "textarea", "button", "audio", "video"}
    ATTRS = {"align", "valign", "width", "height", "bgcolor", "color", "face", "size", "border", "cellpadding", "cellspacing", "colspan", "rowspan",
             "dir", "alt", "title", "class", "id", "start", "type"}  # fmt: skip

    def __init__(self, picture: Callable[[str], str | None]) -> None:
        super().__init__(convert_charrefs=True)
        self.picture, self.out, self.drop, self.css, self.blocked = picture, [], 0, False, 0

    def style(self, css: str) -> str:
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        if "\\" in css:  # escapes could hide an address; such a style is dropped whole
            return ""

        def url(m: re.Match[str]) -> str:
            got = self.picture(m.group(1).strip(" '\""))
            if got is None:
                self.blocked += 1
            return f'url("{got}")' if got else "none"

        css = re.sub(r"@(import|font-face)\b[^;{]*(;|\{[^}]*\})?", "", css, flags=re.I)
        css = re.sub(r"url\s*\(([^)]*)\)", url, css, flags=re.I)
        return re.sub(r"expression\s*\(|javascript:|behavior\s*:|-moz-binding|image-set\s*\(|position\s*:\s*(fixed|sticky)", "", css, flags=re.I).replace("<", "")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.DROP:
            self.drop += 1
            return
        if self.drop:
            return
        if tag == "style":
            self.css = True
            self.out.append("<style>")
            return
        have = {k: v or "" for k, v in attrs}
        if tag == "body":
            tag = "div"
        elif tag not in self.KEEP:
            return
        parts = [tag]
        for key, value in have.items():
            if key in self.ATTRS:
                parts.append(f'{key}="{html.escape(value)}"')
            elif key == "style" and (css := self.style(value)):
                parts.append(f'style="{html.escape(css)}"')
            elif key == "background" and (got := self.picture(value)):
                parts.append(f'background="{html.escape(got)}"')
        if tag == "a" and re.match(r"(https?|mailto):", have.get("href", "").strip(), re.I):
            parts.append(f'data-href="{html.escape(have["href"].strip())}" tabindex="0" role="link"')
        if tag == "img":
            got = self.picture(have.get("src", "").strip())
            if got is None:
                self.blocked += 1
                return
            if not got:
                return
            parts.append(f'src="{html.escape(got)}"')
        self.out.append(f"<{' '.join(parts)}>")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.DROP:
            self.drop = max(0, self.drop - 1)
        elif self.drop:
            return
        elif tag == "style":
            self.css = False
            self.out.append("</style>")
        elif tag == "body":
            self.out.append("</div>")
        elif tag in self.KEEP and tag not in self.VOID:
            self.out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self.drop:
            self.out.append(self.style(data) if self.css else html.escape(data))


def picture_from_web(url: str, limit: int = 4_000_000) -> str:
    """A mail's picture as a data: address. Only from the public internet, only pictures. "" when it does not work."""
    url = web.ascii_url(html.unescape(url))
    if web.public_url_error(url):
        return ""
    try:
        req = web.urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})  # noqa: S310
        with web._opener().open(req, timeout=8) as r:  # noqa: SLF001
            kind, data = r.headers.get_content_type(), r.read(limit + 1)
    except Exception:  # noqa: BLE001 - a missing picture is not worth an error
        return ""
    if len(data) > limit or not re.fullmatch(r"image/(png|jpe?g|gif|webp|bmp)", kind):
        return ""
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


def parts_of(msg: EmailMessage) -> tuple[str, str, list[EmailMessage], dict[str, EmailMessage]]:
    """(plain text, HTML, attachments, pictures inside the text by their Content-ID)."""
    text, markup, files, inline = "", "", [], {}
    for part in msg.walk():
        if part.is_multipart() and part.get_content_type() != "message/rfc822":
            continue
        kind, cid = part.get_content_type(), clean(part.get("Content-ID")).strip("<>")
        if part.get_content_disposition() != "attachment" and not part.get_filename():
            if kind == "text/plain" and not text:
                text = _content(part)
                continue
            if kind == "text/html" and not markup:
                markup = _content(part)
                continue
        if cid and kind.startswith("image/"):
            inline[cid] = part
        if kind != "message/rfc822" or part.get_content_disposition() == "attachment":
            files.append(part)
    if markup:
        files = [f for f in files if clean(f.get("Content-ID")).strip("<>") not in inline or f"cid:{clean(f.get('Content-ID')).strip('<>')}" not in markup]
    return text, markup, files, inline


def _content(part: EmailMessage) -> str:
    try:
        return str(part.get_content())
    except Exception:  # noqa: BLE001 - unknown charset: show it anyway
        return (part.get_payload(decode=True) or b"").decode("latin-1", "replace")


def _bytes(part: EmailMessage) -> bytes:
    if part.get_content_type() == "message/rfc822":
        return part.get_payload(0).as_bytes()
    return part.get_payload(decode=True) or b""


def plain_name(name: str) -> str:
    """Only the last part of a path, so a sender cannot choose the folder."""
    return re.sub(r"[\x00-\x1f]+", "_", re.split(r"[/\\]", name)[-1]).strip(". ")[-140:]


def file_name(part: EmailMessage, n: int) -> str:
    name = plain_name(clean(part.get_filename()))
    return name or f"Anhang {n}{mimetypes.guess_extension(part.get_content_type()) or ''}"


def when(value: Any) -> str:
    try:
        return email.utils.parsedate_to_datetime(str(value)).astimezone().isoformat()
    except (TypeError, ValueError, OverflowError):
        return ""


# ---------------------------------------------------------------- accounts


def _keyring(*args: str, secret: str | None = None) -> tuple[bool, str]:
    if not shutil.which("secret-tool"):
        return False, ""
    try:
        r = subprocess.run(["secret-tool", *args], input=secret, capture_output=True, text=True, timeout=25, check=False)  # noqa: S603
    except (OSError, subprocess.SubprocessError):
        return False, ""
    return r.returncode == 0, r.stdout


class Accounts:
    """MAIL-1's own configuration. What OSone does not know in it is kept as it is."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / SERVICE / "config.json"

    def read(self) -> dict[str, Any]:
        try:
            got = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            got = {}
        got = got if isinstance(got, dict) else {}
        got["accounts"] = [a for a in got.get("accounts") or [] if isinstance(a, dict) and a.get("id")]
        return got

    def write(self, cfg: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_name("config.json.osone")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        tmp.replace(self.path)

    def all(self) -> list[dict[str, Any]]:
        return self.read()["accounts"]

    def get(self, ident: str) -> dict[str, Any]:
        acc = next((a for a in self.all() if a["id"] == ident), None)
        if acc is None:
            raise MailError("Dieses Konto gibt es nicht mehr.")
        return acc

    def password(self, acc: dict[str, Any]) -> str:
        if acc.get("plain_password"):
            return str(acc["plain_password"])
        ok, out = _keyring("lookup", "service", SERVICE, "username", acc["id"])
        if not ok or not out:
            raise MailError(f"Für das Konto {label(acc)} liegt kein Passwort im Schlüsselbund. Bitte trag es in den Einstellungen unter MAIL-1 ein.")
        return out.rstrip("\n")

    def keep_password(self, acc: dict[str, Any], password: str) -> None:
        ok, _ = _keyring("store", f"--label=keyring:{acc['id']}@{SERVICE}", "service", SERVICE, "username", acc["id"], "target", "default",
                         "application", "rust-keyring", secret=password)  # fmt: skip
        acc["plain_password"] = None if ok else password  # as MAIL-1 does it: in the file only this user can read


def label(acc: dict[str, Any]) -> str:
    return clean(acc.get("name")) or clean(acc.get("email"))


def public(acc: dict[str, Any]) -> dict[str, Any]:
    """An account as the window may see it: never the password."""
    out = {k: acc.get(k) or ("" if "port" not in k else 0) for k in FIELDS}
    for k in ("imap_security", "smtp_security"):
        out[k] = out[k] if out[k] in SECURITY else "Auto"
    return {**out, "id": acc["id"], "label": label(acc), "keyring": not acc.get("plain_password")}


def running() -> bool:
    try:
        return subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", rf"(^|/){COMMAND}( |$)"], capture_output=True, timeout=5, check=False).returncode == 0  # noqa: S603, S607
    except (OSError, subprocess.SubprocessError):
        return False


# ---------------------------------------------------------------- servers


def _tls(acc: dict[str, Any]) -> ssl.SSLContext:
    ctx = ssl.create_default_context(cafile=acc.get("_cafile"))  # `_cafile` exists only in the tests
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def imap_login(acc: dict[str, Any], password: str) -> imaplib.IMAP4:
    host, port = clean(acc.get("imap_host")), int(acc.get("imap_port") or 993)
    user = clean(acc.get("user")) or clean(acc.get("email"))
    start = acc.get("imap_security") == "StartTls" or (acc.get("imap_security") not in SECURITY[1:] and port == 143)
    try:
        if start:
            conn: imaplib.IMAP4 = imaplib.IMAP4(host, port, timeout=20)
            conn.starttls(_tls(acc))
        else:
            conn = imaplib.IMAP4_SSL(host, port, ssl_context=_tls(acc), timeout=20)
    except ssl.SSLCertVerificationError as exc:
        raise MailError(f"Das Zertifikat von {host} ist nicht gültig. OSone verbindet sich nicht.") from exc
    except (OSError, imaplib.IMAP4.error) as exc:
        raise MailError(f"Keine sichere Verbindung zu {host}: {exc}") from exc
    try:
        if user.isascii() and password.isascii():
            conn.login(user, password)
        else:
            conn.authenticate("PLAIN", lambda _c: f"\0{user}\0{password}".encode())
    except (imaplib.IMAP4.error, OSError) as exc:
        with contextlib.suppress(Exception):
            conn.shutdown()
        raise MailError(f"{host} hat die Anmeldung abgelehnt. Bitte Benutzername und Passwort prüfen.") from exc
    return conn


def smtp_login(acc: dict[str, Any], password: str) -> smtplib.SMTP:
    host, port = clean(acc.get("smtp_host")), int(acc.get("smtp_port") or 587)
    direct = acc.get("smtp_security") == "Tls" or (acc.get("smtp_security") not in SECURITY[1:] and port == 465)
    try:
        if direct:
            conn: smtplib.SMTP = smtplib.SMTP_SSL(host, port, context=_tls(acc), timeout=30)
        else:
            conn = smtplib.SMTP(host, port, timeout=30)
            conn.starttls(context=_tls(acc))  # refuses when the server has no STARTTLS: never without encryption
        conn.login(clean(acc.get("user")) or clean(acc.get("email")), password)
    except smtplib.SMTPAuthenticationError as exc:
        raise MailError(f"{host} hat die Anmeldung zum Senden abgelehnt.") from exc
    except ssl.SSLCertVerificationError as exc:
        raise MailError(f"Das Zertifikat von {host} ist nicht gültig. OSone sendet nicht.") from exc
    except (OSError, smtplib.SMTPException) as exc:
        raise MailError(f"Keine sichere Verbindung zum Senden über {host}: {exc}") from exc
    return conn


def role_of(name: str, attrs: str) -> str:
    if name.upper() == "INBOX":
        return "inbox"
    low = attrs.lower()
    for role, flag in (("sent", "\\sent"), ("trash", "\\trash"), ("junk", "\\junk"), ("drafts", "\\drafts"), ("archive", "\\archive")):
        if flag in low:
            return role
    last = re.split(r"[/.]", decode_utf7(name))[-1].casefold()
    return next((role for role, words in ROLE_WORDS.items() if last in words), "")


_LIST = re.compile(rb'\((?P<attrs>[^)]*)\) (?:"(?P<delim>(?:\\.|[^"])*)"|NIL) (?P<name>.+)$', re.S)


class Box:
    """One account's connection. It is kept open between two clicks and opened anew when the server let go."""

    KEEP = 240.0

    def __init__(self, acc: dict[str, Any], password: Callable[[], str]) -> None:
        self.acc, self._password = acc, password
        self.lock = threading.RLock()
        self.conn: imaplib.IMAP4 | None = None
        self.used = 0.0
        self.selected = ("", True)
        self._folders: tuple[float, list[dict[str, Any]]] = (0.0, [])

    def close(self) -> None:
        conn, self.conn = self.conn, None
        self.selected = ("", True)
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.logout()

    def run(self, job: Callable[[imaplib.IMAP4], Any], *, again: bool = True) -> Any:
        """`again` is off for whatever must not happen twice (moving, appending)."""
        with self.lock:
            if self.conn is not None and time.monotonic() - self.used > self.KEEP:
                self.close()
            fresh = self.conn is None
            if self.conn is None:
                self.conn = imap_login(self.acc, self._password())
            elif not again:
                try:
                    self.conn.noop()
                except (imaplib.IMAP4.abort, OSError):
                    self.close()
                    self.conn, fresh = imap_login(self.acc, self._password()), True
            try:
                out = job(self.conn)
                self.used = time.monotonic()
                return out
            except (imaplib.IMAP4.abort, OSError) as exc:
                self.close()
                if again and not fresh:
                    return self.run(job)
                raise MailError(f"Die Verbindung zu {clean(self.acc.get('imap_host'))} ist abgebrochen. Bitte versuch es noch einmal.") from exc
            except imaplib.IMAP4.error as exc:
                raise MailError(f"Der Mailserver meldet: {exc}") from exc

    def _ok(self, answer: tuple[str, list[Any]]) -> list[Any]:
        if answer[0] != "OK":
            said = answer[1][0].decode("utf-8", "replace") if answer[1] and isinstance(answer[1][0], bytes) else answer[0]
            raise MailError(f"Der Mailserver meldet: {said}")
        return answer[1]

    def select(self, c: imaplib.IMAP4, folder: str, readonly: bool = True) -> None:
        self._ok(c.select(quoted(folder), readonly=readonly))
        self.selected = (folder, readonly)

    def folders(self, fresh: bool = False) -> list[dict[str, Any]]:
        if self._folders[1] and not fresh and time.monotonic() - self._folders[0] < 600:
            return self._folders[1]

        def job(c: imaplib.IMAP4) -> list[dict[str, Any]]:
            out = []
            for line in self._ok(c.list()):
                if isinstance(line, tuple):  # a name sent as a literal
                    line = line[0].rsplit(b" ", 1)[0] + b" " + line[1]
                m = _LIST.match(line or b"")
                if not m or b"\\noselect" in m["attrs"].lower():
                    continue
                name = m["name"].decode("utf-8", "replace").strip()
                if name.startswith('"') and name.endswith('"'):
                    name = re.sub(r"\\(.)", r"\1", name[1:-1])
                role = role_of(name, m["attrs"].decode("ascii", "replace"))
                delim = (m["delim"] or b"/").decode("ascii", "replace")
                shown = decode_utf7(name)
                out.append({"id": name, "role": role, "delim": delim, "name": ROLE_NAMES.get(role) or shown.split(delim)[-1], "path": shown})
            seen: set[str] = set()
            for f in out:  # two folders for one purpose: the first keeps it
                if f["role"] in seen:
                    f["role"], f["name"] = "", f["path"].split(f["delim"])[-1]
                elif f["role"]:
                    seen.add(f["role"])
            return sorted(out, key=lambda f: (ROLES.index(f["role"]) if f["role"] else 9, f["path"].casefold()))

        found = self.run(job)
        self._folders = (time.monotonic(), found)
        return found

    def folder_for(self, role: str, *, create: str = "") -> str:
        hit = next((f["id"] for f in self.folders() if f["role"] == role), "")
        if hit or not create:
            return hit
        self.run(lambda c: self._ok(c.create(quoted(encode_utf7(create)))), again=False)
        self.folders(fresh=True)
        return encode_utf7(create)

    def list(self, folder: str, limit: int, kind: str, query: str) -> dict[str, Any]:
        def job(c: imaplib.IMAP4) -> dict[str, Any]:
            self.select(c, folder)
            find = lambda *what: (self._ok(c.uid("SEARCH", *what))[0] or b"").split()  # noqa: E731
            everything, unread = find("UNDELETED"), set(find("UNSEEN", "UNDELETED"))
            ids = everything
            if kind == "unread":
                ids = [u for u in ids if u in unread]
            elif kind == "flagged":
                ids = find("FLAGGED", "UNDELETED")
            if query:
                c.literal = query.encode()  # the words go as a literal, so umlauts and quotes are safe
                hits = set(find("CHARSET", "UTF-8", "TEXT"))
                ids = [u for u in ids if u in hits]
            wanted = sorted(ids, key=int)[-limit:]
            items = []
            if wanted:
                got = self._ok(c.uid("FETCH", b",".join(wanted).decode(), "(UID FLAGS INTERNALDATE BODY.PEEK[]<0.14000>)"))
                for n, part in enumerate(got):
                    if isinstance(part, tuple):
                        tail = got[n + 1] if n + 1 < len(got) and isinstance(got[n + 1], bytes) else b""
                        items.append(self._summary(part[0] + b" " + tail, part[1], folder))
            return {"items": [i for i in items if i], "total": len(everything), "unread": len(unread), "found": len(ids)}

        return self.run(job)

    def _summary(self, meta: bytes, raw: bytes, folder: str) -> dict[str, Any] | None:
        uid = re.search(rb"UID (\d+)", meta)
        if not uid:
            return None
        flags = (re.search(rb"FLAGS \(([^)]*)\)", meta) or [b"", b""])[1].lower()
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        head = headers(msg)
        try:
            text, markup, files, _ = parts_of(msg)
        except Exception:  # noqa: BLE001 - the beginning of a mail only, it may end anywhere
            text, markup, files = "", "", []
        arrived = re.search(rb'INTERNALDATE "([^"]+)"', meta)
        date = head["date"]
        if not date and arrived:
            with contextlib.suppress(ValueError):
                date = datetime.strptime(arrived[1].decode().strip(), "%d-%b-%Y %H:%M:%S %z").astimezone().isoformat()
        kind = msg.get_content_type()
        return {"account": self.acc["id"], "account_name": label(self.acc), "folder": folder, "uid": int(uid[1]), "from": head["from_name"],
                "address": head["from_address"], "to": ", ".join(head["to"]), "subject": head["subject"], "date": date,
                "preview": re.sub(r"\s+", " ", text.strip() or html_to_text(markup))[:220], "unread": b"\\seen" not in flags,
                "flagged": b"\\flagged" in flags, "answered": b"\\answered" in flags, "files": bool(files) or kind == "multipart/mixed"}  # fmt: skip

    def raw(self, folder: str, uid: int) -> bytes:
        def job(c: imaplib.IMAP4) -> bytes:
            self.select(c, folder)
            size = self._ok(c.uid("FETCH", str(uid), "(RFC822.SIZE)"))
            m = re.search(rb"RFC822.SIZE (\d+)", size[0] if size and isinstance(size[0], bytes) else b"")
            if m is None:
                raise MailError("Diese Nachricht gibt es hier nicht mehr.")
            if int(m[1]) > 60_000_000:
                raise MailError("Diese Nachricht ist größer als 60 MB. Bitte öffne sie in MAIL-1.")
            got = next((p for p in self._ok(c.uid("FETCH", str(uid), "(BODY.PEEK[])")) if isinstance(p, tuple)), None)
            if got is None:
                raise MailError("Diese Nachricht gibt es hier nicht mehr.")
            return got[1]

        return self.run(job)

    def flag(self, folder: str, uid: int, flag: str, on: bool) -> None:
        def job(c: imaplib.IMAP4) -> None:
            self.select(c, folder, readonly=False)
            self._ok(c.uid("STORE", str(uid), "+FLAGS.SILENT" if on else "-FLAGS.SILENT", f"({flag})"))

        self.run(job)

    def move(self, folder: str, uid: int, target: str) -> None:
        def job(c: imaplib.IMAP4) -> None:
            self.select(c, folder, readonly=False)
            if "MOVE" in c.capabilities:
                self._ok(c.uid("MOVE", str(uid), quoted(target)))
                return
            self._ok(c.uid("COPY", str(uid), quoted(target)))
            self._ok(c.uid("STORE", str(uid), "+FLAGS.SILENT", "(\\Deleted)"))
            if "UIDPLUS" in c.capabilities:  # without it, EXPUNGE would also remove what others marked
                self._ok(c.uid("EXPUNGE", str(uid)))

        self.run(job, again=False)

    def append(self, folder: str, data: bytes, flags: str = "(\\Seen)") -> None:
        self.run(lambda c: self._ok(c.append(quoted(folder), flags, imaplib.Time2Internaldate(time.time()), data)), again=False)


def headers(msg: EmailMessage) -> dict[str, Any]:
    def line(key: str) -> str:
        try:
            return clean(msg.get(key))
        except Exception:  # noqa: BLE001 - a header the parser cannot read
            return ""

    name, address = email.utils.parseaddr(line("From"))
    return {"from_name": clean(name) or address or "(unbekannt)", "from_address": address, "to": addresses(line("To")), "cc": addresses(line("Cc")),
            "reply_to": addresses(line("Reply-To")), "subject": line("Subject") or "(ohne Betreff)", "date": when(line("Date")),
            "message_id": line("Message-ID"), "references": line("References")}  # fmt: skip


# ---------------------------------------------------------------- everything together


class Mail1:
    def __init__(self, state_dir: Path, folder: Callable[[], Path], accounts: Accounts | None = None) -> None:
        self.accounts = accounts or Accounts()
        self.prefs_file = Path(state_dir) / "mail1.json"
        self.folder = folder
        self._boxes: dict[str, tuple[str, Box]] = {}
        self._lock = threading.Lock()
        self._raw: tuple[tuple[str, str, int], bytes] | None = None
        self._sent: dict[str, float] = {}

    # ---- preferences of OSone
    def prefs(self) -> dict[str, Any]:
        out: dict[str, Any] = {"every": 15, "notify": True, "read_aloud": True, "mini": True}
        try:
            got = json.loads(self.prefs_file.read_text())
            out.update({k: got[k] for k in out if k in got})
        except (OSError, ValueError, AttributeError):
            pass
        return out

    def save_prefs(self, changes: dict[str, Any]) -> dict[str, Any]:
        now = self.prefs()
        if changes.get("every") in EVERY:
            now["every"] = changes["every"]
        now.update({k: bool(changes[k]) for k in ("notify", "read_aloud", "mini") if changes.get(k) is not None})
        self.prefs_file.parent.mkdir(parents=True, exist_ok=True)
        self.prefs_file.write_text(json.dumps(now))
        return now

    def configured(self) -> bool:
        return bool(self.accounts.all())

    def settings(self) -> dict[str, Any]:
        cfg = self.accounts.read()
        return {"ok": True, "accounts": [public(a) for a in cfg["accounts"]], "remote_images": bool(cfg.get("load_remote_images")),
                "prefs": self.prefs(), "every": list(EVERY), "running": running(), "folder": str(self.folder()),
                "installed": bool(L.find_desktop_id((DESKTOP_ID, COMMAND)) or shutil.which(COMMAND))}  # fmt: skip

    def _box(self, ident: str) -> Box:
        acc = self.accounts.get(ident)
        mark = json.dumps(acc, sort_keys=True)
        with self._lock:
            have = self._boxes.get(ident)
            if have and have[0] == mark:
                return have[1]
            box = Box(acc, lambda: self.accounts.password(acc))
            self._boxes[ident] = (mark, box)
        if have:
            have[1].close()
        return box

    def _not_while_running(self) -> None:
        if running():
            raise MailError("MAIL-1 ist gerade offen und würde die Änderung wieder überschreiben. Bitte schließ MAIL-1 und speichere noch einmal.")

    @staticmethod
    def _checked(data: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
        acc = {**old, **{k: data[k] for k in FIELDS if k in data}}
        for k in ("name", "email", "user", "imap_host", "smtp_host"):
            acc[k] = clean(acc.get(k))
        for k in ("imap_port", "smtp_port"):
            acc[k] = int(acc.get(k) or 0)
            if not 0 < acc[k] < 65536:
                raise MailError("Der Port muss zwischen 1 und 65535 liegen.")
        for k in ("imap_security", "smtp_security"):
            acc[k] = acc.get(k) if acc.get(k) in SECURITY else "Auto"
        acc["signature"] = str(acc.get("signature") or "").replace("\r\n", "\n").rstrip()[:4000]
        if not re.fullmatch(r"[^@\s]+@[^@\s]+", acc["email"]):
            raise MailError("Diese E-Mail-Adresse stimmt so nicht.")
        if not acc["imap_host"] or not acc["smtp_host"]:
            raise MailError("Bitte beide Server eintragen.")
        return acc

    def test(self, data: dict[str, Any], password: str = "") -> dict[str, Any]:
        old = next((a for a in self.accounts.all() if a["id"] == data.get("id")), {})
        acc = self._checked(data, old)
        password = password or self.accounts.password(old or {"id": "", "email": acc["email"]})
        conn = imap_login(acc, password)
        with contextlib.suppress(Exception):
            conn.logout()
        with contextlib.suppress(smtplib.SMTPException, OSError):
            smtp_login(acc, password).quit()
        return {"ok": True, "message": "Empfang und Versand klappen."}

    def save_account(self, data: dict[str, Any], password: str = "") -> dict[str, Any]:
        """Tried first (receiving and sending); stored only when both work."""
        self._not_while_running()
        cfg = self.accounts.read()
        old = next((a for a in cfg["accounts"] if a["id"] == data.get("id")), None)
        if old is None and not password:
            raise MailError("Bitte das Passwort eingeben.")
        self.test(data, password)
        acc = self._checked(data, old or {"id": f"acc-{time.time_ns():x}", "insecure": False, "plain_password": None})
        if password:
            self.accounts.keep_password(acc, password)
        cfg["accounts"] = [acc if a["id"] == acc["id"] else a for a in cfg["accounts"]] + ([] if old else [acc])
        self.accounts.write(cfg)
        note = "Gespeichert. Empfang und Versand klappen."
        if acc.get("plain_password"):
            note += " Der Schlüsselbund war nicht erreichbar; das Passwort liegt in einer Datei, die nur du lesen kannst."
        return {**self.settings(), "message": note}

    def remove_account(self, ident: str) -> dict[str, Any]:
        self._not_while_running()
        cfg = self.accounts.read()
        self.accounts.get(ident)
        cfg["accounts"] = [a for a in cfg["accounts"] if a["id"] != ident]
        self.accounts.write(cfg)
        _keyring("clear", "service", SERVICE, "username", ident)
        with self._lock:
            have = self._boxes.pop(ident, None)
        if have:
            have[1].close()
        return {**self.settings(), "message": "Das Konto ist aus OSone und MAIL-1 entfernt. Deine Mails beim Anbieter bleiben."}

    def remote_images(self, on: bool) -> dict[str, Any]:
        self._not_while_running()
        self.accounts.write({**self.accounts.read(), "load_remote_images": bool(on)})
        return self.settings()

    # ---- reading
    def folders(self) -> dict[str, Any]:
        out = []
        for acc in self.accounts.all():
            entry: dict[str, Any] = {"id": acc["id"], "label": label(acc), "email": clean(acc.get("email")), "folders": [], "error": ""}
            try:
                entry["folders"] = self._box(acc["id"]).folders()
            except MailError as exc:
                entry["error"] = str(exc)
            out.append(entry)
        return {"ok": True, "accounts": out, "prefs": self.prefs()}

    def list(self, account: str = "", folder: str = "", limit: int = 50, kind: str = "all", query: str = "") -> dict[str, Any]:
        """The newest mails of a folder; without an account the inboxes of all of them together."""
        limit = max(1, min(int(limit), 300))
        idents = [account] if account else [a["id"] for a in self.accounts.all()]
        items: list[dict[str, Any]] = []
        total = unread = found = 0
        errors = []
        for ident in idents:
            try:
                got = self._box(ident).list(folder or "INBOX", limit, kind, clean(query)[:200])
            except MailError as exc:
                if account:
                    raise
                errors.append(str(exc))
                continue
            items += got["items"]
            total, unread, found = total + got["total"], unread + got["unread"], found + got["found"]
        items.sort(key=lambda m: _moment(m["date"]), reverse=True)
        return {"ok": not errors or bool(items) or len(errors) < len(idents), "message": " ".join(errors), "items": items[:limit], "total": total,
                "unread": unread, "more": found > min(len(items), limit), "checked": datetime.now().astimezone().isoformat()}  # fmt: skip

    def _message(self, account: str, folder: str, uid: int) -> EmailMessage:
        key = (account, folder, uid)
        if self._raw is None or self._raw[0] != key:
            self._raw = (key, self._box(account).raw(folder, uid))
        return email.message_from_bytes(self._raw[1], policy=email.policy.default)  # type: ignore[return-value]

    def read(self, account: str, folder: str, uid: int, images: bool = False, mark: bool = True) -> dict[str, Any]:
        msg = self._message(account, folder, uid)
        text, markup, files, inline = parts_of(msg)
        images = images or bool(self.accounts.read().get("load_remote_images"))
        budget = [40]

        def picture(src: str) -> str | None:
            if src.lower().startswith("cid:"):
                part = inline.get(src[4:].strip("<>"))
                kind = part.get_content_type() if part is not None else ""
                return f"data:{kind};base64,{base64.b64encode(_bytes(part)).decode()}" if part is not None and kind != "image/svg+xml" else ""
            if re.match(r"data:image/(png|jpe?g|gif|webp|bmp);base64,", src, re.I):
                return src
            if not re.match(r"https?://", src, re.I):
                return ""
            if not images:
                return None
            budget[0] -= 1
            return picture_from_web(src) if budget[0] >= 0 else None

        shown, blocked = "", 0
        if markup:
            cleaner = _Clean(picture)
            cleaner.feed(markup)
            cleaner.close()
            shown, blocked = "".join(cleaner.out), cleaner.blocked
        if mark:
            with contextlib.suppress(MailError):
                self._box(account).flag(folder, uid, "\\Seen", True)
        return {"ok": True, **headers(msg), "account": account, "folder": folder, "uid": uid, "text": text.strip() or html_to_text(markup), "html": shown,
                "blocked": blocked, "files": [{"n": n, "name": file_name(p, n + 1), "size": len(_bytes(p)), "type": p.get_content_type()} for n, p in enumerate(files)]}  # fmt: skip

    # ---- sorting
    def act(self, action: str, account: str, folder: str, uid: int, on: bool = True, target: str = "") -> dict[str, Any]:
        box = self._box(account)
        if action in ("seen", "flagged"):
            box.flag(folder, uid, "\\Seen" if action == "seen" else "\\Flagged", on)
            return {"ok": True, "message": ""}
        if action in ("archive", "trash"):
            goal = box.folder_for(action, create="Archiv" if action == "archive" else "Papierkorb")
            if goal == folder:
                raise MailError("Diese Mail liegt schon dort." if action == "archive" else "Diese Mail liegt schon im Papierkorb. Endgültig löschen geht nur in MAIL-1.")
        elif action == "move":
            goal = next((f["id"] for f in box.folders() if f["id"] == target), "")
            if not goal or goal == folder:
                raise MailError("Diesen Ordner gibt es nicht, oder die Mail liegt schon dort.")
        else:
            raise MailError("Das kann OSone nicht.")
        box.move(folder, uid, goal)
        name = next((f["name"] for f in box.folders() if f["id"] == goal), decode_utf7(goal))
        return {"ok": True, "message": f"Verschoben nach „{name}“."}

    def save_file(self, account: str, folder: str, uid: int, n: int) -> dict[str, Any]:
        files = parts_of(self._message(account, folder, uid))[2]
        if not 0 <= n < len(files):
            raise MailError("Diesen Anhang gibt es nicht.")
        path = self._store("Anhänge", file_name(files[n], n + 1), _bytes(files[n]))
        return {"ok": True, "message": f"Gespeichert in {path.parent.parent.name}/{path.parent.name}: {path.name}", "path": str(path)}

    def _store(self, sub: str, name: str, data: bytes) -> Path:
        base = self.folder() / sub
        base.mkdir(parents=True, exist_ok=True)
        stem, ext = os.path.splitext(name)
        for i in range(1, 1000):
            path = base / (name if i == 1 else f"{stem} ({i}){ext}")
            try:
                with open(path, "xb") as f:  # never over an existing file
                    f.write(data)
                return path
            except FileExistsError:
                continue
        raise MailError("In diesem Ordner liegen schon zu viele Dateien mit diesem Namen.")

    # ---- writing
    def draft(self, mode: str, account: str, folder: str = "", uid: int = 0) -> dict[str, Any]:
        """What the writing window starts with: to whom, subject and the quoted mail."""
        accounts = self.accounts.all()
        if not accounts:
            raise MailError("Es ist noch kein Konto eingerichtet.")
        acc = self.accounts.get(account) if account else accounts[0]
        out: dict[str, Any] = {"ok": True, "account": acc["id"], "to": "", "cc": "", "subject": "", "text": "", "quote": "", "mode": mode, "files": [], "folder": folder, "uid": uid,
                               "signature": acc.get("signature") or ""}  # fmt: skip
        if mode == "new":
            return out
        msg = self._message(account, folder, uid)
        head = headers(msg)
        text, markup, files, _ = parts_of(msg)
        body = text.strip() or html_to_text(markup)
        day = datetime.fromisoformat(head["date"]).strftime("%d.%m.%Y um %H:%M") if head["date"] else "unbekannt"
        plain = re.sub(r"^((re|aw|fwd?|wg)\s*:\s*)+", "", head["subject"], flags=re.I)
        sender = person(head["from_name"], head["from_address"])
        if mode == "forward":
            quote = "\n".join(["---------- Weitergeleitete Nachricht ----------", f"Von: {sender}", f"Datum: {day}", f"Betreff: {head['subject']}", f"An: {', '.join(head['to'])}", "", body])
            return {**out, "subject": f"WG: {plain}", "quote": quote, "files": [file_name(p, n + 1) for n, p in enumerate(files)]}
        own = {clean(a.get("email")).lower() for a in accounts}
        mine = head["from_address"].lower() in own
        to = head["to"] if mine else head["reply_to"] or [sender]
        cc: list[str] = []
        if mode == "all":
            taken = own | {email.utils.parseaddr(a)[1].lower() for a in to}
            for a in [*([] if mine else head["to"]), *head["cc"]]:
                low = email.utils.parseaddr(a)[1].lower()
                if low not in taken:
                    taken.add(low)
                    cc.append(a)
        quote = f"Am {day} schrieb {sender}:\n" + "\n".join(("> " if not line.startswith(">") else ">") + line for line in body.splitlines())
        return {**out, "to": ", ".join(to), "cc": ", ".join(cc), "subject": f"Re: {plain}", "quote": quote}

    def build(self, data: dict[str, Any]) -> tuple[dict[str, Any], EmailMessage, list[str]]:
        acc = self.accounts.get(str(data.get("account") or ""))
        said = {k: re.sub(r"\s+", " ", str(data.get(k) or "").replace(";", ",")).strip(" ,") for k in ("to", "cc", "bcc")}
        lists = {k: email.utils.getaddresses([v]) if v else [] for k, v in said.items()}
        everyone: list[str] = []
        for pairs in lists.values():
            for _name, address in pairs:
                if not re.fullmatch(r"[^@\s,<>\"]+@[^@\s,<>\"]+\.[^@\s,<>\"]+", address):
                    raise MailError(f"Die Adresse „{address or _name or "…"}“ stimmt so nicht.")
                if address.lower() not in (a.lower() for a in everyone):
                    everyone.append(address)
        if not everyone:
            raise MailError("Bitte trag ein, an wen die Mail geht.")
        msg = EmailMessage(policy=email.policy.SMTP)
        msg["From"] = clean(acc["email"])
        for key in ("to", "cc"):
            if lists[key]:
                msg[key.capitalize()] = ", ".join(person(n, a) for n, a in lists[key])
        msg["Subject"] = clean(data.get("subject"))
        msg["Date"] = email.utils.localtime()
        msg["Message-ID"] = f"<{uuid.uuid4()}@{clean(acc['email']).rpartition('@')[2]}>"
        old, mode = None, data.get("mode")
        if data.get("uid") and mode in ("reply", "all", "forward"):
            old = self._message(acc["id"] if not data.get("source") else str(data["source"]), str(data.get("folder")), int(data["uid"]))
        if old is not None and mode != "forward":
            head = headers(old)
            if head["message_id"]:
                msg["In-Reply-To"] = head["message_id"]
                msg["References"] = clean(f"{head['references']} {head['message_id']}")
        body, sign, quote = (str(data.get(k) or "").replace("\r\n", "\n").rstrip() for k in ("text", "signature", "quote"))
        if not body and not quote:
            raise MailError("Die Mail ist noch leer.")
        msg.set_content("\n\n".join(p for p in (body, f"-- \n{sign}" if sign and not quote else sign, quote) if p) + "\n")
        size = 0
        extra = [(file_name(p, n + 1), p.get_content_type(), _bytes(p)) for n, p in enumerate(parts_of(old)[2])] if old is not None and mode == "forward" and data.get("with_files", True) else []
        for f in data.get("attachments") or []:
            try:
                blob = base64.b64decode(str(f.get("data") or ""), validate=True)
            except ValueError as exc:
                raise MailError("Ein Anhang ließ sich nicht lesen.") from exc
            name = plain_name(clean(f.get("name"))) or "Anhang"
            extra.append((name, mimetypes.guess_type(name)[0] or "application/octet-stream", blob))
        for name, kind, blob in extra:
            size += len(blob)
            if size > 25_000_000:
                raise MailError("Die Anhänge sind zusammen größer als 25 MB.")
            main, _, sub = (kind if not kind.startswith(("message/", "multipart/")) else "application/octet-stream").partition("/")
            msg.add_attachment(blob, maintype=main, subtype=sub, filename=name)
        return acc, msg, everyone

    def send(self, data: dict[str, Any]) -> dict[str, Any]:
        """Send one mail. `ticket` belongs to one writing window: a second click with the same one sends nothing."""
        ticket = str(data.get("ticket") or "")
        acc, msg, everyone = self.build(data)
        raw = msg.as_bytes()
        with self._lock:
            self._sent = {t: at for t, at in self._sent.items() if time.monotonic() - at < 3600}
            if ticket and ticket in self._sent:
                raise MailError("Diese Mail ist schon unterwegs oder gesendet.")
            if ticket:
                self._sent[ticket] = time.monotonic()
        try:
            conn = smtp_login(acc, self.accounts.password(acc))
            try:
                refused = conn.sendmail(clean(acc["email"]), everyone, raw)
            finally:
                with contextlib.suppress(Exception):
                    conn.quit()
        except MailError:
            self._sent.pop(ticket, None)
            raise
        except smtplib.SMTPResponseException as exc:
            self._sent.pop(ticket, None)
            raise MailError(f"Der Server hat die Mail nicht angenommen: {exc.smtp_error!s}") from exc
        except smtplib.SMTPRecipientsRefused as exc:
            self._sent.pop(ticket, None)
            raise MailError("Der Server hat keinen der Empfänger angenommen.") from exc
        except (OSError, smtplib.SMTPException) as exc:
            # It may have gone out. The ticket stays used, so nobody sends it twice by accident.
            raise MailError("Die Verbindung ist beim Senden abgebrochen. Schau in „Gesendet“ nach, bevor du die Mail noch einmal schreibst.") from exc
        notes = []
        if refused:
            notes.append(f"Nicht angenommen: {', '.join(refused)}.")
        if "gmail" not in clean(acc.get("smtp_host")):  # Gmail files it by itself
            try:
                box = self._box(acc["id"])
                box.append(box.folder_for("sent", create="Gesendet"), raw)
            except MailError:
                notes.append("Die Kopie im Ordner „Gesendet“ hat nicht geklappt.")
        try:
            name = re.sub(r"[^\w .-]+", "_", clean(msg["Subject"]) or "ohne Betreff")[:80].strip()
            self._store("Gesendet", f"{datetime.now():%Y-%m-%d %H-%M} {name}.eml", raw)
        except (OSError, MailError):
            notes.append("Die Kopie in Dokumente/OSone/Mail-1 hat nicht geklappt.")
        if data.get("uid") and data.get("mode") in ("reply", "all"):
            with contextlib.suppress(MailError):
                self._box(acc["id"] if not data.get("source") else str(data["source"])).flag(str(data.get("folder")), int(data["uid"]), "\\Answered", True)
        return {"ok": True, "message": " ".join(["Die Mail ist gesendet.", *notes])}

    def open(self) -> dict[str, Any]:
        if L.launch_app(L.find_desktop_id((DESKTOP_ID, COMMAND)), COMMAND):
            return {"ok": True, "message": "MAIL-1 wird geöffnet."}
        return {"ok": False, "message": "MAIL-1 ist auf diesem Rechner nicht installiert. Es gibt ihn auf GitHub: zc7ryr6ms4-eng/thisismade-MAIL-1."}


def _moment(iso: str) -> datetime:
    try:
        return datetime.fromisoformat(iso)
    except ValueError:
        return datetime.fromtimestamp(0, UTC)


@contextlib.contextmanager
def readable() -> Iterator[None]:
    """Turns what the libraries throw into a MailError, so the window always gets a sentence."""
    try:
        yield
    except MailError:
        raise
    except (OSError, imaplib.IMAP4.error, smtplib.SMTPException, ValueError, LookupError) as exc:
        raise MailError(f"Das hat nicht geklappt: {exc}") from exc
