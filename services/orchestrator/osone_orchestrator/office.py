"""Euro-Office inside OSone: the document server as a rootless container on this computer, and
a plain folder as the place where documents live.

How the pieces talk (checked on Ubuntu 26.04 with podman 5.7):

    OSone window ──▶ editor page (served here) ──▶ loads the editor from the document server
    document server ──▶ fetches the file from here, and posts the edited file back here

The document server runs in a container and is only published on 127.0.0.1. It reaches this
service through an address that the container's network maps to the host's loopback
(``pasta --map-host-loopback``). Every request between the two carries a signed token (HS256
with a secret that exists only on this computer).

Documents are ordinary files in ``Dokumente/OSone``; nothing is stored inside the container.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

IMAGE = os.environ.get("OSONE_OFFICE_IMAGE", "ghcr.io/euro-office/documentserver:latest")
CONTAINER = "osone-office"
PORT = int(os.environ.get("OSONE_OFFICE_PORT", "8090"))
# Inside the container this address is the host's loopback, where the orchestrator listens.
HOST_FROM_CONTAINER = "169.254.1.3"
NETWORK = f"pasta:--map-host-loopback,{HOST_FROM_CONTAINER}"
TEMPLATES_IN_IMAGE = "/var/www/euro-office/documentserver/document-templates/new"

# What the editors open. Saving always happens in the modern formats.
WORD = {"docx", "doc", "odt", "rtf", "txt", "docm", "dotx"}
CELL = {"xlsx", "xls", "ods", "csv", "xlsm"}
SLIDE = {"pptx", "ppt", "odp", "ppsx"}
PDF = {"pdf"}
KINDS = {"docx": "Text", "xlsx": "Tabelle", "pptx": "Präsentation"}


def document_type(ext: str) -> str | None:
    ext = ext.lower().lstrip(".")
    return "word" if ext in WORD else "cell" if ext in CELL else "slide" if ext in SLIDE else "pdf" if ext in PDF else None


# --------------------------------------------------------------------------- tokens (HS256, no extra library)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(payload: dict[str, Any], secret: str) -> str:
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{_b64(sig)}"


def verify(token: str, secret: str) -> dict[str, Any] | None:
    """The token's content when its signature is ours, else None."""
    try:
        head, body, sig = token.split(".")
        if json.loads(_unb64(head)).get("alg") != "HS256":
            return None
        want = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(want, _unb64(sig)):
            return None
        data = json.loads(_unb64(body))
    except (ValueError, TypeError):
        return None
    if isinstance(data, dict) and isinstance(data.get("exp"), (int, float)) and data["exp"] < time.time():
        return None
    return data if isinstance(data, dict) else None


# --------------------------------------------------------------------------- settings and the documents folder


def documents_dir() -> Path:
    """``Dokumente/OSone`` (the desktop's documents folder, whatever it is called)."""
    base = ""
    if shutil.which("xdg-user-dir"):
        try:
            base = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, text=True, timeout=3, check=False).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            base = ""
    home = Path.home()
    if not base or Path(base) == home:
        base = str(next((p for p in (home / "Dokumente", home / "Documents") if p.is_dir()), home / "Dokumente"))
    return Path(base) / "OSone"


class OfficeStore:
    """The shared secret and the folder, kept for this user only."""

    def __init__(self, state_dir: Path) -> None:
        self.path = Path(state_dir) / "office.json"
        self.templates = Path(state_dir) / "office-templates"

    def _read(self) -> dict[str, Any]:
        try:
            return dict(json.loads(self.path.read_text()))
        except (OSError, ValueError):
            return {}

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        os.chmod(self.path, 0o600)

    def secret(self) -> str:
        data = self._read()
        if not data.get("secret"):
            data["secret"] = secrets.token_urlsafe(48)
            self._write(data)
        return str(data["secret"])

    def folder(self, *, create: bool = True) -> Path:
        saved = str(self._read().get("folder") or os.environ.get("OSONE_OFFICE_FOLDER") or "")
        folder = Path(saved) if saved else documents_dir()
        if create:  # only once Office is actually used
            folder.mkdir(parents=True, exist_ok=True)
        return folder


# --------------------------------------------------------------------------- files

_NAME = re.compile(r"[^\w .,()äöüÄÖÜß+-]+")


def safe_name(name: str) -> str:
    name = _NAME.sub(" ", name).strip(" .")
    return re.sub(r"\s{2,}", " ", name)[:120]


def resolve(folder: Path, rel: str) -> Path | None:
    """The document `rel` inside the folder, or None when it is not an office file in there."""
    try:
        base = folder.resolve()
        full = (base / rel).resolve()
        full.relative_to(base)
    except (OSError, ValueError):
        return None
    if document_type(full.suffix) is None or not full.is_file():
        return None
    return full


def list_files(folder: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        if len(Path(root).relative_to(folder).parts) >= 4:
            dirs[:] = []
        for name in files:
            kind = document_type(Path(name).suffix)
            if kind is None or name.startswith((".", "~$")):
                continue
            full = Path(root) / name
            try:
                st = full.stat()
            except OSError:
                continue
            rel = full.relative_to(folder)
            items.append(
                {
                    "path": rel.as_posix(),
                    "name": name,
                    "folder": rel.parent.as_posix() if rel.parent != Path(".") else "",
                    "type": kind,
                    "modified": datetime.fromtimestamp(st.st_mtime, UTC).isoformat(),
                    "size": st.st_size,
                }
            )
            if len(items) >= 1000:
                break
    items.sort(key=lambda i: i["modified"], reverse=True)
    return items


def _zip(parts: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name, '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + text)
    return buf.getvalue()


_PKG = "http://schemas.openxmlformats.org/package/2006"
_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def blank(kind: str) -> bytes | None:
    """A small empty text or table, for when the server's own templates are not at hand."""
    types = (
        f'<Types xmlns="{_PKG}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>{override}</Types>'
    )
    rels = f'<Relationships xmlns="{_PKG}/relationships"><Relationship Id="rId1" Type="{_DOC}/{{type}}" Target="{{target}}"/></Relationships>'
    if kind == "docx":
        return _zip(
            {
                "[Content_Types].xml": types.format(
                    override='<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                ),
                "_rels/.rels": rels.format(type="officeDocument", target="word/document.xml"),
                "word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p/>'
                '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1417" w:right="1417" w:bottom="1134" w:left="1417" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>'
                "</w:body></w:document>",
            }
        )
    if kind == "xlsx":
        return _zip(
            {
                "[Content_Types].xml": types.format(
                    override='<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                    '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                ),
                "_rels/.rels": rels.format(type="officeDocument", target="xl/workbook.xml"),
                "xl/workbook.xml": f'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="{_DOC}">'
                '<sheets><sheet name="Tabelle1" sheetId="1" r:id="rId1"/></sheets></workbook>',
                "xl/_rels/workbook.xml.rels": rels.format(type="worksheet", target="worksheets/sheet1.xml"),
                "xl/worksheets/sheet1.xml": '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>',
            }
        )
    return None


def create_file(folder: Path, templates: Path, kind: str, name: str = "") -> Path:
    """A new empty text, table or presentation in the folder. Never overwrites: a number is added."""
    if kind not in KINDS:
        raise ValueError("Unbekannte Art von Dokument.")
    stem = safe_name(Path(name).stem if name else "") or f"{KINDS[kind]} {datetime.now().strftime('%Y-%m-%d')}"
    template = next((t for t in (templates / "de-DE" / f"new.{kind}", templates / "en-US" / f"new.{kind}") if t.is_file()), None)
    data = template.read_bytes() if template else blank(kind)
    if data is None:
        raise ValueError("Die Vorlage für Präsentationen fehlt. Bitte Euro-Office einmal starten.")
    target = folder / f"{stem}.{kind}"
    n = 2
    while target.exists():
        target = folder / f"{stem} {n}.{kind}"
        n += 1
    target.write_bytes(data)
    return target


def document_key(path: Path) -> str:
    """Changes whenever the file changes: the document server keys its editing sessions on it."""
    st = path.stat()
    return hashlib.sha1(f"{path}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:20]  # noqa: S324


# --------------------------------------------------------------------------- editing sessions


class Sessions:
    """One entry per opened document: the unguessable handle the editor page and the server use."""

    def __init__(self) -> None:
        self._open: dict[str, dict[str, Any]] = {}

    def open(self, path: Path) -> str:
        for sid, s in self._open.items():
            if s["path"] == path and s["key"] == document_key(path):
                return sid  # the same unchanged file: the same editing session
        sid = secrets.token_urlsafe(24)
        self._open[sid] = {"path": path, "key": document_key(path), "opened": time.time()}
        for old in sorted(self._open, key=lambda k: self._open[k]["opened"])[:-40]:
            self._open.pop(old, None)
        return sid

    def get(self, sid: str) -> dict[str, Any] | None:
        return self._open.get(sid)


def editor_config(session_id: str, session: dict[str, Any], *, orchestrator_port: int, user_name: str, secret: str) -> dict[str, Any]:
    path: Path = session["path"]
    ext = path.suffix.lower().lstrip(".")
    back = f"http://{HOST_FROM_CONTAINER}:{orchestrator_port}/osone/office"
    config: dict[str, Any] = {
        "document": {
            "fileType": ext,
            "key": session["key"],
            "title": path.name,
            "url": f"{back}/file?s={session_id}",
            "permissions": {"edit": True, "download": True, "print": True},
        },
        "documentType": document_type(ext),
        "editorConfig": {
            "callbackUrl": f"{back}/callback?s={session_id}",
            "lang": "de",
            "region": "de-DE",
            "mode": "edit",
            "user": {"id": "osone", "name": user_name or "Ich"},
            "customization": {"forcesave": True, "autosave": True, "compactHeader": True, "feedback": False, "help": True},
        },
        "type": "desktop",
        "width": "100%",
        "height": "100%",
    }
    config["token"] = sign(config, secret)
    return config


def editor_page(config: dict[str, Any], server: str) -> str:
    """The page shown in the Office tab: it loads the editor from the document server."""
    blob = json.dumps(config).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><title>{json.dumps(config["document"]["title"])[1:-1]} – OSone Office</title>
<style>html,body{{margin:0;height:100%;background:#f4f4f4;font:15px system-ui,sans-serif;color:#333}}#editor,iframe{{height:100vh!important}}#note{{position:fixed;inset:0;display:grid;place-content:center;text-align:center;padding:24px}}</style>
</head><body><div id="editor"></div><div id="note">Euro-Office wird geladen …</div>
<script src="{server}/web-apps/apps/api/documents/api.js"></script>
<script>
  var note = document.getElementById("note");
  var config = {blob};
  config.events = {{
    onAppReady: function () {{ note.remove(); }},
    onDocumentReady: function () {{ document.body.dataset.ready = "1"; }},
    onError: function (e) {{ document.body.dataset.error = JSON.stringify(e && e.data); }}
  }};
  if (window.DocsAPI) {{ window.docEditor = new DocsAPI.DocEditor("editor", config); }}
  else {{ note.textContent = "Euro-Office antwortet nicht. Läuft der Dienst? (Reiter Office → Starten)"; }}
</script></body></html>"""


def save_from_callback(body: dict[str, Any], session: dict[str, Any], secret: str, *, fetch: Any = None) -> dict[str, Any]:
    """The document server reports on an editing session; on "ready to save" the file is written back.
    Returns what the server expects: {"error": 0} when all is well."""
    token = str(body.get("token") or "")
    claims = verify(token, secret)
    if claims is None:
        return {"error": 1, "message": "bad token"}
    data = claims.get("payload") if isinstance(claims.get("payload"), dict) else claims
    status = int(data.get("status") or 0)
    if status not in (2, 6):  # 1 editing, 4 closed unchanged, 3/7 errors: nothing to write
        return {"error": 0}
    url = str(data.get("url") or "")
    if not re.match(rf"^http://(127\.0\.0\.1|localhost):{PORT}/", url):
        return {"error": 1, "message": "unexpected download address"}
    path: Path = session["path"]
    saved_type = str(data.get("filetype") or path.suffix.lstrip(".")).lower()
    target = path if saved_type == path.suffix.lower().lstrip(".") else path.with_suffix(f".{saved_type}")
    try:
        content = (fetch or _download)(url)
    except OSError as exc:
        return {"error": 1, "message": f"download failed: {exc}"}
    tmp = target.with_name(f".{target.name}.osone-tmp")
    tmp.write_bytes(content)
    tmp.replace(target)
    if status == 2:  # the session is over; the next opening gets a new key
        session["key"] = document_key(target)
    return {"error": 0, "saved": target.name}


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as resp:  # noqa: S310 - only the local document server (checked above)
        return resp.read(200_000_000)


# --------------------------------------------------------------------------- the container


def _podman(*args: str, timeout: float = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["podman", *args], capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603, S607


class Runtime:
    """Download, start and stop of the document server. One per orchestrator."""

    def __init__(self, store: OfficeStore) -> None:
        self.store = store
        self.busy = ""  # "" | "download" | "start"
        self.message = ""
        self._lock = threading.Lock()

    def healthy(self) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/healthcheck", timeout=2) as resp:  # noqa: S310
                return resp.read(16).strip() == b"true"
        except OSError:
            return False

    def status(self) -> dict[str, Any]:
        podman = bool(shutil.which("podman"))
        image = podman and _podman("image", "exists", IMAGE).returncode == 0
        running = podman and bool(_podman("ps", "-q", "--filter", f"name=^{CONTAINER}$").stdout.strip())
        return {
            "podman": podman,
            "image": bool(image),
            "running": bool(running),
            "ready": bool(running) and self.healthy(),
            "busy": self.busy,
            "message": self.message,
            "server": f"http://127.0.0.1:{PORT}",
            "folder": str(self.store.folder(create=False)),
        }

    def start(self) -> dict[str, Any]:
        """Start the container (the image must be there). Returns quickly; `ready` follows within a minute."""
        if not shutil.which("podman"):
            self.message = "Podman fehlt. Im Terminal: sudo apt install podman"
            return self.status()
        with self._lock:
            if _podman("ps", "-q", "--filter", f"name=^{CONTAINER}$").stdout.strip():
                return self.status()
            _podman("rm", "-f", CONTAINER)
            run = _podman(
                "run", "-d", "--rm", "--name", CONTAINER, f"--network={NETWORK}", "-p", f"127.0.0.1:{PORT}:80",
                "-e", "JWT_ENABLED=true", "-e", f"JWT_SECRET={self.store.secret()}", "-e", "ALLOW_PRIVATE_IP_ADDRESS=true",
                IMAGE, timeout=120,
            )  # fmt: skip
            self.message = "" if run.returncode == 0 else f"Start fehlgeschlagen: {run.stderr.strip()[-300:]}"
        if run.returncode == 0:
            threading.Thread(target=self._after_start, daemon=True).start()
        return self.status()

    def _after_start(self) -> None:
        self.busy = "start"
        try:
            for _ in range(100):
                if self.healthy():
                    break
                time.sleep(3)
            # The server's own empty documents, so "Neu" creates files exactly as the editor expects them.
            if not (self.store.templates / "de-DE" / "new.pptx").is_file():
                self.store.templates.mkdir(parents=True, exist_ok=True)
                for lang in ("de-DE", "en-US"):
                    _podman("cp", f"{CONTAINER}:{TEMPLATES_IN_IMAGE}/{lang}", str(self.store.templates), timeout=60)
        finally:
            self.busy = ""

    def stop(self) -> None:
        if shutil.which("podman"):
            _podman("stop", "-t", "10", CONTAINER, timeout=40)

    def setup(self) -> dict[str, Any]:
        """Download the image (about 3 GB) in the background, then start."""
        if not shutil.which("podman"):
            self.message = "Podman fehlt. Im Terminal: sudo apt install podman"
            return self.status()
        if self.busy:
            return self.status()
        self.busy, self.message = "download", "Euro-Office wird geladen (rund 3 GB) …"
        threading.Thread(target=self._download_then_start, daemon=True).start()
        return self.status()

    def _download_then_start(self) -> None:
        try:
            pull = _podman("pull", "-q", IMAGE, timeout=3600)
            if pull.returncode != 0:
                self.message = f"Download fehlgeschlagen: {pull.stderr.strip()[-300:]}"
                return
            self.message = ""
        except (OSError, subprocess.SubprocessError) as exc:
            self.message = f"Download fehlgeschlagen: {exc}"
            return
        finally:
            self.busy = ""
        self.start()

    def remove(self) -> None:
        """Take the document server off this computer again. Documents stay."""
        if shutil.which("podman"):
            _podman("rm", "-f", CONTAINER)
            _podman("rmi", IMAGE, timeout=120)
