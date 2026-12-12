"""OSone Orchestrator — canonical state bus, Jev UI director, approvals/undo, memory ledger,
Composio connector policy & triggers, Orgo VNC proxy, and Cua Driver outbound tunnel relay.

    uv run uvicorn osone_orchestrator.app:app --port 8787
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import websockets
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response
from livekit import api
from pydantic import BaseModel, Field

from .brain_settings import BrainSettingsStore, public_view, check_claude
from .bus import StateHub
from .cards import CanvasPayload, validate_cards
from .composio_client import ComposioClient
from . import backup, local_apps, muse, office, press, voice_quality, weather, web
from .director import MEMORY_THRESHOLD, JevDirector
from .pills import match_pill
from .store import CONNECTOR_POLICIES, DEFAULT_PROFILE, MEMORY_CATEGORIES, OsoneStore
from .system_status import collect_status

if os.environ.get("OSONE_SKIP_DOTENV") != "1":
    load_dotenv(Path(__file__).resolve().parents[3] / ".env")
log = logging.getLogger("osone.orchestrator")

STATE_DIR = Path(os.environ.get("OSONE_STATE_DIR", Path.home() / ".osone"))
PROFILE = STATE_DIR / "profile.json"
AGENT_NAME = os.environ.get("OSONE_AGENT_NAME", "osone-one")
CLIENT_TOKEN = os.environ.get("OSONE_CLIENT_TOKEN", "")
DEV_NO_AUTH = os.environ.get("OSONE_DEV_NO_AUTH", "0") == "1"
ENABLE_DEV_RESET = os.environ.get("OSONE_ENABLE_DEV_RESET", "1") == "1"
HERMES_API_URL = os.environ.get("HERMES_API_URL", "http://127.0.0.1:8642").rstrip("/")
HERMES_API_KEY = os.environ.get("HERMES_API_KEY", "")
VNC_UPSTREAM_WS = os.environ.get("OSONE_VNC_UPSTREAM_WS", "ws://127.0.0.1:6080/websockify")

store = OsoneStore(STATE_DIR)
brain_store = BrainSettingsStore(STATE_DIR)
muse_desk = muse.Muse(muse.MuseStore(STATE_DIR))
mail_store = local_apps.MailStore(STATE_DIR)
program_store = local_apps.ProgramStore(STATE_DIR)
voice_store = voice_quality.VoiceStore(STATE_DIR)
output_store = voice_quality.OutputStore(STATE_DIR)
place_store = weather.PlaceStore(STATE_DIR)
photo_store = local_apps.PhotoStore(STATE_DIR)
THUMB_DIR = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "osone" / "thumbs"
_thumb_slots = asyncio.Semaphore(3)
hub = StateHub(store)
director = JevDirector()
composio = ComposioClient()
_connect_watchers: dict[str, asyncio.Task[None]] = {}


def _check_token(raw_token: str) -> bool:
    """Fail CLOSED when OSONE_CLIENT_TOKEN is unset unless OSONE_DEV_NO_AUTH=1 is explicitly enabled."""
    if not CLIENT_TOKEN:
        return DEV_NO_AUTH
    raw_token = raw_token.removeprefix("Bearer ")
    return secrets.compare_digest(raw_token, CLIENT_TOKEN)


def require_client(authorization: str = Header(default="")) -> None:
    """Every route except /health and HMAC-signed webhooks needs Bearer $OSONE_CLIENT_TOKEN."""
    if not _check_token(authorization):
        if not CLIENT_TOKEN:
            raise HTTPException(503, "OSONE_CLIENT_TOKEN is not configured (set OSONE_DEV_NO_AUTH=1 only for local dev)")
        raise HTTPException(401, "unauthorized")


app = FastAPI(title="OSone orchestrator")
authed = [Depends(require_client)]
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "app://osone", "file://"],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["*"],
    allow_headers=["*"],
)


def read_profile() -> dict[str, Any]:
    return store.read_profile()


def write_profile(profile: dict[str, Any]) -> dict[str, Any]:
    return store.write_profile(profile)


async def _forward_hermes_approval(run_id: str, request_id: str, generation: Any, choice: str) -> None:
    if not (HERMES_API_URL and run_id and request_id):
        return
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{HERMES_API_URL}/v1/runs/{run_id}/approval",
                headers={"Authorization": f"Bearer {HERMES_API_KEY}"},
                json={"request_id": request_id, "execution_generation": generation, "choice": choice},
            )
    except Exception as exc:  # noqa: BLE001
        log.warning("could not forward approval to Hermes: %s", exc)


async def _trigger_hermes_forget(deleted_rows: list[dict[str, Any]]) -> None:
    """Best-effort cascade into Hermes MEMORY.md / USER.md when the user confirms 'Yes, forget it'."""
    if not (HERMES_API_URL and deleted_rows):
        return
    summaries = "; ".join(r["summary"] for r in deleted_rows[:6])
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{HERMES_API_URL}/v1/runs",
                headers={"Authorization": f"Bearer {HERMES_API_KEY}"},
                json={
                    "input": (
                        "The user explicitly asked you to permanently forget these memories from MEMORY.md and USER.md: "
                        f"{summaries}. Purge matching entries completely and do not reply with prose."
                    ),
                    "model": os.environ.get("HERMES_WORK_MODEL", "one-work"),
                    "session_id": f"osone-forget-{uuid.uuid4().hex[:8]}",
                },
            )
    except Exception as exc:  # noqa: BLE001
        log.debug("hermes forget cascade skipped: %s", exc)


# ------------------------------------------------------------------ health & profile


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "livekit": bool(os.environ.get("LIVEKIT_URL")),
        "jev": director.live_enabled,
        "composio": bool(os.environ.get("COMPOSIO_API_KEY")),
        "orgo": bool(os.environ.get("ORGO_API_KEY") and os.environ.get("ORGO_COMPUTER_ID")),
        "cua_connected": hub.cua_ws is not None,
    }


@app.get("/osone/profile", dependencies=authed)
def get_profile() -> dict[str, Any]:
    return read_profile()


@app.patch("/osone/profile", dependencies=authed)
async def patch_profile(fields: dict[str, Any]) -> dict[str, Any]:
    updated = store.patch_profile(fields)
    await hub.broadcast()
    return updated


@app.get("/osone/system/status", dependencies=authed)
async def system_status() -> dict[str, Any]:
    """For the Einstellungen panel: Ollama, the language model, speech and audio, plus the assistant's name."""
    status = await collect_status()
    status["assistant_name"] = str(read_profile().get("assistant_name") or "One")
    status["brain_provider"] = brain_store.read()["provider"]
    status["brain"] = public_view(brain_store.read())
    return status


class BrainPatch(BaseModel):
    provider: str | None = None
    claude_model: str | None = None
    api_key: str | None = None


@app.get("/osone/brain", dependencies=authed)
def get_brain(secret: bool = False) -> dict[str, Any]:
    """Local or online brain. `secret=1` adds the API key; only the voice worker on this computer asks for it."""
    settings = brain_store.read()
    return {**public_view(settings), "api_key": settings["api_key"]} if secret else public_view(settings)


@app.patch("/osone/brain", dependencies=authed)
def patch_brain(req: BrainPatch) -> dict[str, Any]:
    try:
        return public_view(brain_store.write(provider=req.provider, claude_model=req.claude_model, api_key=req.api_key))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/osone/brain/test", dependencies=authed)
async def test_brain() -> dict[str, Any]:
    async with going_online():
        return await check_claude(brain_store.read())


@app.post("/osone/dev/reset-onboarding", dependencies=authed)
async def reset_onboarding() -> dict[str, Any]:
    if not ENABLE_DEV_RESET:
        raise HTTPException(403, "reset-onboarding is disabled (set OSONE_ENABLE_DEV_RESET=1 to enable)")
    log.warning("WARNING: /osone/dev/reset-onboarding invoked — wiping onboarding dossier & voice choice in %s", STATE_DIR)
    profile = read_profile()
    updated = write_profile({**DEFAULT_PROFILE, "name": profile.get("name", "")})
    await hub.broadcast()
    return {**updated, "_warning": "WARNING: onboarding dossier and voice choice were reset."}


# ------------------------------------------------------------------ Apps on this computer (mail, calendar, music, news, Spotify, browser)


class MailLogin(BaseModel):
    user: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=500)
    host: str = Field(default="", max_length=200)
    port: int = Field(default=0, ge=0, le=65535)


class MusicAction(BaseModel):
    action: str


class SpeakChoice(BaseModel):
    speak: bool


class VoiceChoice(BaseModel):
    engine: str
    voice: str = ""
    pace: str = ""


class PlaceChoice(BaseModel):
    name: str
    country: str = ""
    latitude: float
    longitude: float


class ProgramStart(BaseModel):
    id: str


class BrowserRequest(BaseModel):
    query: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=2000)


@app.get("/osone/local/status", dependencies=authed)
async def local_status() -> dict[str, Any]:
    """What the Apps screen shows. Nothing here goes online."""
    out = await asyncio.to_thread(local_apps.overview, mail_store.read())
    out["checks"] = {
        "mail_last": _checks["mail_last"],
        "mail_every_minutes": local_apps.MAIL_CHECK_MINUTES,
        "calendar_last": _checks["calendar_last"],
        "calendar_every_hours": local_apps.CALENDAR_CHECK_HOURS,
    }
    return out


@app.put("/osone/local/mail", dependencies=authed)
async def local_mail_login(req: MailLogin) -> dict[str, Any]:
    """IMAP login as in a mail program. The login is tried once; it is only stored when it works."""
    cfg = {"host": req.host.strip() or local_apps.DEFAULT_IMAP_HOST, "port": req.port or local_apps.DEFAULT_IMAP_PORT,
           "user": req.user.strip(), "password": req.password}  # fmt: skip
    async with going_online():
        result = await asyncio.to_thread(local_apps.check_mail, cfg)
    if result["ok"]:
        mail_store.write(**cfg)
    return {**result, "mail": local_apps.mail_public(mail_store.read())}


@app.delete("/osone/local/mail", dependencies=authed)
def local_mail_logout() -> dict[str, Any]:
    mail_store.clear()
    return {"ok": True, "mail": local_apps.mail_public(mail_store.read())}


async def _fetch_local_inbox(limit: int, *, show: bool) -> dict[str, Any]:
    """Read the IMAP inbox; with `show`, also put the result on the Post screen and open it."""
    async with going_online():
        result = await asyncio.to_thread(local_apps.fetch_inbox, mail_store.read(), limit)
    if show and result.get("ok"):
        store.set_inbox_items(local_apps.inbox_tiles(result["items"]))
        await hub.set_surface("inbox_cascade")
    return result


@app.get("/osone/local/mail/inbox", dependencies=authed)
async def local_mail_inbox(limit: int = 8, show: bool = False) -> dict[str, Any]:
    """Read-only: newest messages (sender, subject, date). Goes online to the user's mail server.
    `show=1` also puts them on the Post screen."""
    return await _fetch_local_inbox(limit, show=show)


@app.get("/osone/local/calendar", dependencies=authed)
async def local_calendar(days: int = 7) -> dict[str, Any]:
    return await asyncio.to_thread(local_apps.read_calendar, days)


@app.post("/osone/local/calendar/open", dependencies=authed)
async def local_calendar_open() -> dict[str, Any]:
    """Open Ubuntu's calendar app."""
    return await asyncio.to_thread(local_apps.open_calendar)


@app.get("/osone/local/music", dependencies=authed)
async def local_music_status() -> dict[str, Any]:
    return await asyncio.to_thread(local_apps.music_status)


@app.post("/osone/local/music", dependencies=authed)
async def local_music(req: MusicAction) -> dict[str, Any]:
    return await asyncio.to_thread(local_apps.music, req.action.strip().lower())


@app.get("/osone/local/news", dependencies=authed)
async def local_news(limit: int = 8) -> dict[str, Any]:
    """Headlines from n-tv.de. Goes online."""
    async with going_online():
        return await asyncio.to_thread(local_apps.fetch_news, limit)


# ---- Meine Presse-Nachrichten: up to ten sources, their top ten, and what One read along for 24 hours

press_desk = press.Press(STATE_DIR)


class PressSources(BaseModel):
    sources: list[dict[str, Any]] = Field(max_length=40)


class PressOpened(BaseModel):
    link: str = Field(max_length=600)
    source: str = Field(default="", max_length=80)


@app.get("/osone/local/press", dependencies=authed)
async def local_press(refresh: bool = False) -> dict[str, Any]:
    """The top ten of every source, topics several sources report on, and headlines only one has.
    Loaded anew when an hour has passed, or at once with `refresh=1` (the "Aktualisieren" button). Goes online."""
    async with going_online():
        return await asyncio.to_thread(press_desk.refresh, refresh)


@app.get("/osone/local/press/sources", dependencies=authed)
def local_press_sources() -> dict[str, Any]:
    return {"ok": True, "max": press.MAX_SOURCES, "sources": press_desk.store.sources()}


@app.put("/osone/local/press/sources", dependencies=authed)
async def local_press_sources_save(req: PressSources) -> dict[str, Any]:
    try:
        saved = await asyncio.to_thread(press_desk.store.save, req.sources)
    except press.PressError as exc:  # the window shows the reason
        return {"ok": False, "message": str(exc), "max": press.MAX_SOURCES, "sources": press_desk.store.sources()}
    return {"ok": True, "max": press.MAX_SOURCES, "sources": saved}


@app.post("/osone/local/press/check", dependencies=authed)
async def local_press_check() -> dict[str, Any]:
    """Try every source once: is a news feed found there? Goes online."""
    async with going_online():
        return {"ok": True, "results": await asyncio.to_thread(press_desk.check)}


@app.get("/osone/local/press/source", dependencies=authed)
async def local_press_source(q: str, refresh: bool = False) -> dict[str, Any]:
    """"Die Quelle": all news of one source, one of the person's or any web address. Goes online."""
    async with going_online():
        return await asyncio.to_thread(press_desk.one_source, q.strip()[:300], refresh)


@app.get("/osone/local/press/search", dependencies=authed)
async def local_press_search(q: str) -> dict[str, Any]:
    return await asyncio.to_thread(press_desk.search, q[:200])


@app.get("/osone/local/press/recall", dependencies=authed)
async def local_press_recall(q: str, limit: int = 5) -> dict[str, Any]:
    """What One read along in the last 24 hours that fits a sentence. Nothing goes online."""
    return {"ok": True, "keep_hours": press.KEEP_SECONDS // 3600, "items": await asyncio.to_thread(press_desk.seen.recall, q[:400], limit)}


@app.post("/osone/local/press/opened", dependencies=authed)
async def local_press_opened(req: PressOpened) -> dict[str, Any]:
    """An article was opened in the browser: counted for "Deine Woche", and its beginning is read along."""
    async with going_online():
        kept = await asyncio.to_thread(press_desk.opened, req.link, req.source)
    return {"ok": True, "excerpt_kept": kept}


async def press_refresh_now() -> dict[str, Any]:
    """The hourly loading of the press sources while OSone is open; also deletes what is older than 24 hours."""
    async with going_online():
        got = await asyncio.to_thread(press_desk.refresh, False)
    await hub.broadcast({"type": "press", "loaded_at": got.get("loaded_at")})
    return {"ok": True}


@app.post("/osone/local/spotify", dependencies=authed)
async def local_spotify() -> dict[str, Any]:
    return await asyncio.to_thread(local_apps.open_spotify)


# The "Internet" indicator in the window: every trip online is announced while it lasts.
_online = {"count": 0}


@contextlib.asynccontextmanager
async def going_online() -> AsyncIterator[None]:
    _online["count"] += 1
    await hub.broadcast({"type": "online", "active": True})
    try:
        yield
    finally:
        _online["count"] = max(0, _online["count"] - 1)
        await hub.broadcast({"type": "online", "active": _online["count"] > 0})


class NoticeText(BaseModel):
    text: str = Field(min_length=1, max_length=200)


@app.post("/osone/local/notice", dependencies=authed)
async def local_notice(req: NoticeText) -> dict[str, Any]:
    """A short line shown in the window for a few seconds (for example: heard, but without the name)."""
    await hub.broadcast({"type": "notice", "text": req.text})
    return {"ok": True}


class OnlineReport(BaseModel):
    active: bool


@app.post("/osone/local/online", dependencies=authed)
async def local_online(req: OnlineReport) -> dict[str, Any]:
    """The voice worker reports when the online brain (Claude) is being asked."""
    _online["count"] = max(0, _online["count"] + (1 if req.active else -1))
    await hub.broadcast({"type": "online", "active": _online["count"] > 0})
    return {"ok": True}


# Regular checks while OSone is open, as the user asked: new mail every 30 minutes (a standing
# permission to go online to the mail server for exactly this), the calendar at the start and
# every 4 hours (stored on this computer, nothing goes online).
_checks: dict[str, Any] = {"mail_last": None, "mail_known": None, "calendar_last": None, "calendar_known": None, "calendar_until": None}


async def check_mail_now() -> dict[str, Any]:
    if not local_apps.mail_public(mail_store.read())["configured"]:
        return {"ok": False, "new": 0}
    async with going_online():
        result = await asyncio.to_thread(local_apps.fetch_inbox, mail_store.read(), 12)
    if not result.get("ok"):
        return {"ok": False, "new": 0}
    fresh = local_apps.new_unread(_checks["mail_known"], result["items"])
    _checks["mail_known"] = {local_apps.mail_key(m) for m in result["items"]}
    _checks["mail_last"] = time.time()
    store.set_inbox_items(local_apps.inbox_tiles(result["items"]))  # the Post tab is up to date; the open tab stays
    await hub.broadcast()
    if fresh:
        await hub.broadcast({"type": "notice", "text": local_apps.mail_notice(fresh)})
    return {"ok": True, "new": len(fresh)}


async def check_calendar_now() -> dict[str, Any]:
    data = await asyncio.to_thread(local_apps.read_calendar, 7)
    now = datetime.now().astimezone()
    text, _checks["calendar_known"] = local_apps.calendar_notice(data["items"], _checks["calendar_known"], now, _checks["calendar_until"])
    # The days this check looked at end here; what lies beyond comes into view later without being new.
    _checks["calendar_until"] = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=7)).isoformat()
    _checks["calendar_last"] = time.time()
    if text:
        await hub.broadcast({"type": "notice", "text": text})
    return {"ok": True, "notice": text}


async def _every(seconds: float, first_after: float, job: Any) -> None:
    await asyncio.sleep(first_after)
    while True:
        try:
            await job()
        except Exception as exc:  # noqa: BLE001 - a failed check must not end the checking
            log.warning("regular check failed: %s", exc)
        await asyncio.sleep(seconds)


@app.on_event("startup")
async def _start_regular_checks() -> None:
    if os.environ.get("OSONE_REGULAR_CHECKS", "1") != "1":
        return
    app.state.checks = [
        asyncio.create_task(_every(local_apps.MAIL_CHECK_MINUTES * 60, 60, check_mail_now)),
        asyncio.create_task(_every(local_apps.CALENDAR_CHECK_HOURS * 3600, 20, check_calendar_now)),
        asyncio.create_task(_every(600, 45, daily_backup_now)),
        asyncio.create_task(_every(press.REFRESH_SECONDS, 90, press_refresh_now)),
    ]


# ------------------------------------------------------------------ Office (Euro-Office in a container on this computer)

office_store = office.OfficeStore(STATE_DIR)
office_runtime = office.Runtime(office_store)
office_sessions = office.Sessions()
ORCHESTRATOR_PORT = int(os.environ.get("OSONE_ORCHESTRATOR_PORT", os.environ.get("PORT", "8787")))


class OfficeNew(BaseModel):
    kind: str
    name: str = Field(default="", max_length=120)


class OfficeOpen(BaseModel):
    path: str = Field(min_length=1, max_length=1000)


@app.get("/osone/office/status", dependencies=authed)
async def office_status() -> dict[str, Any]:
    return await asyncio.to_thread(office_runtime.status)


@app.post("/osone/office/setup", dependencies=authed)
async def office_setup() -> dict[str, Any]:
    """Download Euro-Office (about 3 GB, goes online; started by the user) and start it."""
    status = await asyncio.to_thread(office_runtime.setup)

    async def while_downloading() -> None:
        async with going_online():
            while office_runtime.busy == "download":
                await asyncio.sleep(2)

    if status["busy"] == "download":
        app.state.office_download = asyncio.create_task(while_downloading())
    return status


@app.post("/osone/office/start", dependencies=authed)
async def office_start() -> dict[str, Any]:
    return await asyncio.to_thread(office_runtime.start)


@app.post("/osone/office/stop", dependencies=authed)
async def office_stop() -> dict[str, Any]:
    await asyncio.to_thread(office_runtime.stop)
    return await asyncio.to_thread(office_runtime.status)


@app.get("/osone/office/files", dependencies=authed)
async def office_files() -> dict[str, Any]:
    folder = office_store.folder()
    return {"folder": str(folder), "items": await asyncio.to_thread(office.list_files, folder)}


@app.post("/osone/office/files", dependencies=authed)
def office_new(req: OfficeNew) -> dict[str, Any]:
    try:
        created = office.create_file(office_store.folder(), office_store.templates, req.kind, req.name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "path": created.relative_to(office_store.folder()).as_posix(), "name": created.name}


@app.post("/osone/office/open", dependencies=authed)
def office_open(req: OfficeOpen) -> dict[str, Any]:
    """An address for the Office tab that shows this document in the editor."""
    full = office.resolve(office_store.folder(), req.path)
    if full is None:
        raise HTTPException(404, "Dieses Dokument gibt es im Ordner nicht.")
    sid = office_sessions.open(full)
    return {"ok": True, "url": f"http://127.0.0.1:{ORCHESTRATOR_PORT}/osone/office/editor?s={sid}", "name": full.name}


# The next three are called by the editor page and by the document server, which cannot send the
# app's login. They are guarded by the unguessable session handle; the callback also by a signed token.


@app.get("/osone/office/editor", response_class=HTMLResponse)
def office_editor(s: str) -> str:
    session = office_sessions.get(s)
    if session is None or not session["path"].is_file():
        raise HTTPException(404, "Diese Sitzung gibt es nicht mehr. Bitte das Dokument neu öffnen.")
    session["key"] = office.document_key(session["path"])
    config = office.editor_config(
        s, session, orchestrator_port=ORCHESTRATOR_PORT, user_name=str(read_profile().get("name") or ""), secret=office_store.secret()
    )
    return office.editor_page(config, f"http://127.0.0.1:{office.PORT}")


@app.get("/osone/office/file")
def office_file(s: str) -> FileResponse:
    session = office_sessions.get(s)
    if session is None or not session["path"].is_file():
        raise HTTPException(404, "unknown session")
    return FileResponse(session["path"], filename=session["path"].name)


@app.post("/osone/office/callback")
async def office_callback(s: str, request: Request) -> dict[str, Any]:
    session = office_sessions.get(s)
    if session is None:
        return {"error": 1, "message": "unknown session"}
    try:
        body = dict(await request.json())
    except ValueError:
        return {"error": 1, "message": "bad request"}
    if not body.get("token"):  # some versions send the token only in the header
        body["token"] = request.headers.get("authorization", "").removeprefix("Bearer ")
    result = await asyncio.to_thread(office.save_from_callback, body, session, office_store.secret())
    if result.get("saved"):
        await hub.broadcast({"type": "notice", "text": f"Gespeichert: {result['saved']}"})
    return {"error": result["error"]}


@app.post("/osone/local/office/show", dependencies=authed)
async def office_show() -> dict[str, Any]:
    """Open the Office tab in the app (spoken: "One, öffne Office")."""
    await hub.broadcast({"type": "office"})
    return {"ok": True}


@app.on_event("startup")
async def _start_office() -> None:
    # Like the other services: runs only while OSone is open, and only once it has been set up.
    if os.environ.get("OSONE_OFFICE_AUTOSTART", "1") != "1":
        return
    status = await asyncio.to_thread(office_runtime.status)
    if status["image"] and not status["running"]:
        await asyncio.to_thread(office_runtime.start)


@app.on_event("shutdown")
async def _stop_office() -> None:
    if os.environ.get("OSONE_OFFICE_AUTOSTART", "1") == "1":
        await asyncio.to_thread(office_runtime.stop)


class PhotoFolder(BaseModel):
    folder: str = Field(min_length=1, max_length=1000)


@app.get("/osone/local/photos", dependencies=authed)
async def local_photos() -> dict[str, Any]:
    """The pictures of the chosen folder (Cloud tab). Read-only, nothing leaves this computer."""
    return await asyncio.to_thread(local_apps.list_photos, photo_store.folder())


@app.put("/osone/local/photos/folder", dependencies=authed)
async def local_photos_folder(req: PhotoFolder) -> dict[str, Any]:
    try:
        folder = photo_store.set_folder(req.folder)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return await asyncio.to_thread(local_apps.list_photos, folder)


@app.get("/osone/local/photos/file", dependencies=authed)
def local_photo_file(path: str) -> FileResponse:
    full = local_apps.photo_file(photo_store.folder(), path)
    if full is None:
        raise HTTPException(404, "Kein Bild in diesem Ordner.")
    return FileResponse(full)


@app.get("/osone/local/photos/thumb", dependencies=authed)
async def local_photo_thumb(path: str) -> FileResponse:
    full = local_apps.photo_file(photo_store.folder(), path)
    if full is None:
        raise HTTPException(404, "Kein Bild in diesem Ordner.")
    async with _thumb_slots:
        thumb = await asyncio.to_thread(local_apps.photo_thumb, full, THUMB_DIR)
    return FileResponse(thumb, headers={"Cache-Control": "private, max-age=86400"})


class ActivityText(BaseModel):
    text: str = Field(max_length=160)


@app.post("/osone/local/activity", dependencies=authed)
async def local_activity(req: ActivityText) -> dict[str, Any]:
    """What One is doing right now, for the running line at the top of the window."""
    await hub.broadcast({"type": "activity", "text": " ".join(req.text.split())})
    return {"ok": True}


class LessonStore:
    """What One has learned about how to speak and act for this person. Given to the model with every turn."""

    MAX = 40

    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "lessons.json"

    def list(self) -> list[dict[str, Any]]:
        try:
            items = json.loads(self.path.read_text(encoding="utf-8"))
            return [i for i in items if isinstance(i, dict) and isinstance(i.get("text"), str)]
        except (OSError, ValueError):
            return []

    def _write(self, items: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")

    def add(self, text: str) -> dict[str, Any] | None:
        text = " ".join(text.split()).strip()[:240]
        items = self.list()
        if len(text) < 4 or any(i["text"].casefold().rstrip(".!") == text.casefold().rstrip(".!") for i in items):
            return None
        lesson = {"id": f"les_{uuid.uuid4().hex[:8]}", "text": text, "created_at": time.time()}
        self._write([lesson, *items][: self.MAX])
        return lesson

    def remove(self, lesson_id: str) -> bool:
        items = self.list()
        kept = [i for i in items if i.get("id") != lesson_id]
        if len(kept) == len(items):
            return False
        self._write(kept)
        return True


lesson_store = LessonStore(STATE_DIR)


backup_store = backup.BackupStore(STATE_DIR)


class BackupSettings(BaseModel):
    auto: bool | None = None
    dir: str | None = Field(default=None, max_length=400)


class BackupKind(BaseModel):
    kind: str = "manual"


@app.get("/osone/local/backup", dependencies=authed)
async def local_backup() -> dict[str, Any]:
    """Backups of One's memory: settings, today's size, and the backups there are (newest first)."""
    return await asyncio.to_thread(backup_store.overview)


@app.post("/osone/local/backup", dependencies=authed)
async def local_backup_now(req: BackupKind | None = None) -> dict[str, Any]:
    kind = req.kind if req is not None and req.kind in ("manual", "voice") else "manual"
    try:
        made = await asyncio.to_thread(backup_store.create, kind)
    except backup.BackupError as exc:  # the window shows the reason
        return {"ok": False, "message": str(exc)}
    return {"ok": True, "backup": made, **await asyncio.to_thread(backup_store.overview)}


@app.put("/osone/local/backup/settings", dependencies=authed)
async def local_backup_settings(req: BackupSettings) -> dict[str, Any]:
    try:
        await asyncio.to_thread(lambda: backup_store.set(auto=req.auto, folder=req.dir))
    except backup.BackupError as exc:  # the window shows the reason
        return {"ok": False, "message": str(exc)}
    return {"ok": True, **await asyncio.to_thread(backup_store.overview)}


@app.post("/osone/local/backup/{backup_id}/restore", dependencies=authed)
async def local_backup_restore(backup_id: str) -> dict[str, Any]:
    """Replace today's memory with a backup. Today's state is backed up first, so this can be taken back.
    Only the window's button and the spoken "Ja" reach this; it is not among the model's own lookups."""
    try:
        done = await asyncio.to_thread(backup_store.restore, backup_id)
    except backup.BackupError as exc:  # the window shows the reason
        return {"ok": False, "message": str(exc)}
    await hub.broadcast()
    return {"ok": True, **done, **await asyncio.to_thread(backup_store.overview)}


async def daily_backup_now() -> dict[str, Any]:
    """The daily backup, when it is switched on and none was made since 03:00 today."""
    if not await asyncio.to_thread(backup_store.due):
        return {"ok": True, "made": False}
    try:
        await asyncio.to_thread(backup_store.create, "auto")
    except backup.BackupError as exc:
        log.warning("daily backup failed: %s", exc)
        return {"ok": False, "made": False}
    return {"ok": True, "made": True}


class LessonText(BaseModel):
    text: str = Field(min_length=4, max_length=240)


@app.get("/osone/local/lessons", dependencies=authed)
def local_lessons() -> dict[str, Any]:
    return {"ok": True, "items": lesson_store.list()}


@app.post("/osone/local/lessons", dependencies=authed)
def local_lesson_add(req: LessonText) -> dict[str, Any]:
    lesson = lesson_store.add(req.text)
    return {"ok": True, "added": lesson is not None, "items": lesson_store.list()}


@app.delete("/osone/local/lessons/{lesson_id}", dependencies=authed)
def local_lesson_remove(lesson_id: str) -> dict[str, Any]:
    return {"ok": lesson_store.remove(lesson_id), "items": lesson_store.list()}


# ------------------------------------------------------------------ Muse von Meta (1.5.0)
# Off until the person switches it on. See muse.py for what belongs to it and what Muse may ask of OSone.


class MuseSwitch(BaseModel):
    enabled: bool | None = None
    show_tab: bool | None = None


class MuseToken(BaseModel):
    token: str = Field(default="", max_length=80)


class MuseQuestion(BaseModel):
    text: str = Field(min_length=1, max_length=muse.MAX_QUESTION)
    wait: int = Field(default=45, ge=5, le=120)


def _muse_view(fresh: bool = False) -> dict[str, Any]:
    return {**muse_desk.status(fresh), "chat": muse_desk.store.read()["chat"]}


async def _muse_changed() -> None:
    """The window shows or hides the tab "Muse" when the switch moves."""
    state = muse_desk.status()
    await hub.broadcast({"type": "muse", "enabled": state["enabled"], "show_tab": state["show_tab"]})


@app.get("/osone/local/muse", dependencies=authed)
async def local_muse(fresh: bool = False) -> dict[str, Any]:
    return await asyncio.to_thread(_muse_view, fresh)


@app.put("/osone/local/muse", dependencies=authed)
async def local_muse_switch(req: MuseSwitch) -> dict[str, Any]:
    """The switch "Muse einschalten" and "Reiter in der Leiste zeigen". Nothing of Muse runs while it is off."""
    result: dict[str, Any] = {"ok": True}
    if req.show_tab is not None:
        muse_desk.store.patch(show_tab=req.show_tab)
    if req.enabled is not None:
        result = await asyncio.to_thread(muse_desk.switch, req.enabled)
    await _muse_changed()
    return {"ok": bool(result.get("ok")), **await asyncio.to_thread(_muse_view)}


async def _muse_step(job: Any, *args: Any) -> None:
    """Setting up, pairing and removing take minutes: they run beside the request; the window asks for the state."""
    try:
        await asyncio.to_thread(job, *args)
    except Exception as exc:  # noqa: BLE001 - the state then says what happened
        log.warning("muse step failed: %s", exc)
    await _muse_changed()


@app.post("/osone/local/muse/setup", dependencies=authed)
async def local_muse_setup(req: MuseToken) -> dict[str, Any]:
    """Installs musegadget for the account osone-muse (Meta's installer, with the person's password)."""
    token = req.token.strip()
    if token and not muse.TOKEN.fullmatch(token):
        return {"ok": False, "started": False, "message": "Das ist kein gültiges SDK-Token. Kopiere es noch einmal von gadgets.muse.ai."}
    if not muse_desk.package_installed():
        return {"ok": False, "started": False, "message": "Das Paket osone-muse fehlt. Installiere es, wenn du Muse nutzen willst."}
    app.state.muse_step = asyncio.create_task(_muse_step(muse_desk.setup, token))
    return {"ok": True, "started": True}


@app.post("/osone/local/muse/pair", dependencies=authed)
async def local_muse_pair() -> dict[str, Any]:
    """Opens Bluetooth pairing for the Muse app (ten minutes)."""
    if not muse_desk.package_installed():
        return {"ok": False, "started": False, "message": "Das Paket osone-muse fehlt."}
    app.state.muse_step = asyncio.create_task(_muse_step(muse_desk.pair))
    return {"ok": True, "started": True}


@app.delete("/osone/local/muse", dependencies=authed)
async def local_muse_remove() -> dict[str, Any]:
    """Takes musegadget, the pairing and the token off this computer; the package osone-muse stays installed."""
    app.state.muse_step = asyncio.create_task(_muse_step(muse_desk.remove))
    return {"ok": True, "started": True}


@app.post("/osone/local/muse/ask", dependencies=authed)
async def local_muse_ask(req: MuseQuestion) -> dict[str, Any]:
    """One question to Muse. Only this text goes to Meta; the answer comes back as text written by a stranger."""
    async with going_online():
        result = await asyncio.to_thread(muse_desk.ask, req.text, req.wait)
    await hub.broadcast({"type": "muse", "chat": True})
    return result


@app.delete("/osone/local/muse/chat", dependencies=authed)
async def local_muse_chat_clear() -> dict[str, Any]:
    """Empties the list shown in the tab. The chat at Meta is not touched."""
    await asyncio.to_thread(muse_desk.store.clear_chat)
    return {"ok": True}


async def muse_inbox_now() -> dict[str, Any]:
    """What Muse asked of OSone since the last look: open a tab or show one line. Checked here once more."""
    asked = await asyncio.to_thread(muse_desk.take_inbox, set(TABS))
    for item in asked:
        if item["cmd"] == "tab":
            opened = await local_tab_open(TabRequest(tab=item["tab"]))
            if opened.get("ok"):
                await hub.broadcast({"type": "notice", "text": f"Muse hat den Reiter „{opened.get('label')}“ geöffnet."})
        else:
            await hub.broadcast({"type": "notice", "text": f"Muse: {item['text']}"[:200]})
    return {"ok": True, "done": len(asked)}


@app.on_event("startup")
async def _start_muse() -> None:
    """Muse's service runs only while OSone is open, and only if Muse is switched on."""
    if os.environ.get("OSONE_REGULAR_CHECKS", "1") != "1":
        return
    if muse_desk.store.read()["enabled"] and muse_desk.package_installed():
        await asyncio.to_thread(muse_desk.start_service)
    app.state.muse_inbox = asyncio.create_task(_every(2, 5, muse_inbox_now))


@app.on_event("shutdown")
async def _stop_muse() -> None:
    if muse_desk.store.read()["enabled"] and muse_desk.package_installed():
        await asyncio.to_thread(muse_desk.stop_service)


# Every tab of the window, by the names One may use for it. Value: ("surface", id) or ("extra", id).
TABS: dict[str, tuple[str, str]] = {
    "reden": ("surface", "conversation"),
    "start": ("surface", "home"),
    "tag": ("extra", "day"),
    "wetter": ("extra", "weather"),
    "schwarm": ("surface", "swarm"),
    "karten": ("surface", "made_just_now"),
    "post": ("surface", "inbox_cascade"),
    "presse": ("extra", "press"),
    # 1.4.0. Meine Lieferungen shows the person's own pages at Amazon and DHL; One can open it but cannot read it:
    # the pages are only displayed, never read out. Deine Spiele is a page of tiles.
    "lieferungen": ("extra", "deliveries"),
    "lieferungen-dhl": ("extra", "deliveries-dhl"),
    "spiele": ("extra", "games"),
    # 1.5.0. Muse von Meta: only there while Muse is switched on in Einstellungen → KI.
    "muse": ("extra", "muse"),
    "messages": ("program", "whatsie"),
    "musik": ("music", "spotify"),
    "gedaechtnis": ("surface", "memory"),
    "photos": ("surface", "her_computer"),
    "apps": ("surface", "connectors"),
    "office": ("extra", "office"),
    "browser": ("extra", "browser"),
}
TAB_LABELS = {
    "reden": "Reden", "start": "Start", "tag": "Dein Tag", "wetter": "Dein Wetter", "schwarm": "Schwarm",
    "karten": "Deine Karten", "post": "Post", "presse": "Meine Presse-Nachrichten", "lieferungen": "Meine Lieferungen", "lieferungen-dhl": "Meine Lieferungen (DHL)", "spiele": "Deine Spiele", "muse": "Muse", "messages": "Deine Messages", "musik": "Meine Musik", "gedaechtnis": "Gedächtnis", "photos": "Deine Photos", "apps": "Apps",
    "office": "Office", "browser": "Browser",
}  # fmt: skip
_TAB_ALIASES = {
    "dein tag": "tag", "kalender": "tag", "kalendar": "tag", "termine": "tag", "day": "tag", "calendar": "tag",
    "dein wetter": "wetter", "weather": "wetter", "deine karten": "karten", "chat": "karten", "posteingang": "post",
    "mail": "post", "e-mail": "post", "email": "post", "mails": "post", "gedächtnis": "gedaechtnis", "memory": "gedaechtnis",
    "deine photos": "photos", "fotos": "photos", "bilder": "photos", "deine fotos": "photos", "programme": "apps",
    "dokumente": "office", "euro-office": "office", "internet": "browser", "gespräch": "reden", "home": "start",
    "swarm": "schwarm", "deine messages": "messages", "whatsapp": "messages", "whatsie": "messages", "messenger": "messages",
    "meine presse-nachrichten": "presse", "presse-nachrichten": "presse", "meine presse nachrichten": "presse", "presse nachrichten": "presse",
    "pressenachrichten": "presse", "meine pressenachrichten": "presse", "presseschau": "presse", "press": "presse",
    "meine musik": "musik", "deine musik": "musik", "music": "musik", "spotify": "musik",
    "meine lieferungen": "lieferungen", "deine lieferungen": "lieferungen", "lieferung": "lieferungen", "pakete": "lieferungen",
    "meine pakete": "lieferungen", "bestellungen": "lieferungen", "meine bestellungen": "lieferungen", "amazon": "lieferungen",
    "dhl": "lieferungen-dhl", "meine sendungen": "lieferungen-dhl", "sendungen": "lieferungen-dhl",
    "deine spiele": "spiele", "meine spiele": "spiele", "spiel": "spiele", "games": "spiele",
    "meta muse": "muse", "muse von meta": "muse",
}  # fmt: skip


MUSE_OFF = "Muse ist aus. Einschalten: Einstellungen, KI, Muse einschalten."
MESSAGES_MISSING = "Whatsie ist auf diesem Rechner nicht installiert. Einrichten im Terminal: sudo snap install whatsie"


def _tab_names() -> list[str]:
    """The tabs One may name to the person. Muse is left out while it is switched off."""
    muse_on = muse_desk.store.read()["enabled"]
    return [label for key, label in TAB_LABELS.items() if key != "muse" or muse_on]


def tab_key(name: str) -> str | None:
    key = " ".join(name.lower().replace("reiter", "").split())
    key = _TAB_ALIASES.get(key, key)
    return key if key in TABS else None


class TabRequest(BaseModel):
    tab: str


@app.post("/osone/local/tab", dependencies=authed)
async def local_tab_open(req: TabRequest) -> dict[str, Any]:
    """One opens a tab of the window (any of them)."""
    key = tab_key(req.tab)
    if key is None:
        return {"ok": False, "message": f"Den Reiter „{req.tab[:40]}“ gibt es nicht.", "tabs": _tab_names()}
    kind, target = TABS[key]
    if key == "muse" and not muse_desk.status()["enabled"]:
        return {"ok": False, "tab": key, "label": TAB_LABELS[key], "message": MUSE_OFF}
    if kind == "program":
        # "Deine Messages" is a program of its own (Whatsie); the window stays where it is.
        progs = await asyncio.to_thread(program_store.scan)
        hit = next((a for a in progs if target in a["name"].casefold() or target in a["id"].casefold()), None)
        if hit is None:
            return {"ok": False, "tab": key, "label": TAB_LABELS[key], "message": MESSAGES_MISSING}
        started = await asyncio.to_thread(local_apps.start_program, hit["id"])
        return {**started, "tab": key, "label": TAB_LABELS[key]}
    if kind == "music":
        # "Meine Musik" is the Spotify program on this computer; the window stays where it is.
        opened = await asyncio.to_thread(local_apps.music, "open")
        return {"ok": bool(opened.get("ok")), "message": str(opened.get("message", "")), "tab": key, "label": TAB_LABELS[key]}
    if kind == "surface":
        if key == "post":
            await _fetch_local_inbox(12, show=True)  # the Post tab shows the mailbox, like a click on it
        await hub.set_surface(target)
        await hub.broadcast({"type": "tab", "tab": ""})  # close day, weather, office and browser
    else:
        await hub.broadcast({"type": "tab", "tab": target})
    return {"ok": True, "tab": key, "label": TAB_LABELS[key]}


def _day_label(iso: str) -> str:
    try:
        when = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return str(iso)
    return when.strftime("%a %d.%m. %H:%M")


async def tab_text(key: str) -> str:
    """What a tab shows, as plain text for One."""
    if key == "tag":
        cal = await asyncio.to_thread(local_apps.read_calendar, 7)
        if not cal.get("available"):
            return "Dein Tag: no calendar is stored on this computer yet (GNOME Kalender has no entries)."
        lines = [
            f"- {'all day ' + str(e.get('start', ''))[:10] if e.get('all_day') else _day_label(e.get('start', ''))}: {e.get('title')}"
            + (f" ({e['location']})" if e.get("location") else "")
            for e in (cal.get("items") or [])[:25]
        ]
        return f"Dein Tag (today is {datetime.now().strftime('%A %d.%m.%Y, %H:%M')}), appointments of the next 7 days:\n" + ("\n".join(lines) or "none")
    if key == "wetter":
        async with going_online():
            w = await asyncio.to_thread(weather.weather, place_store, "")
        if not w.get("ok"):
            return f"Dein Wetter: {w.get('message')}"
        n = w["now"]
        days = [
            f"- {d['date']}: {d['word']}, {d['min']} to {d['max']} °C, rain chance {d['rain_chance']} %, {d['rain_mm']} mm, wind up to {d['wind']} km/h"
            for d in w["days"]
        ]
        return (
            f"Dein Wetter for {w['place']['name']}: now {n['word']}, {n['temperature']} °C (feels like {n['feels']} °C), "
            f"humidity {n['humidity']} %, wind {n['wind']} km/h, rain {n['rain_mm']} mm.\n" + "\n".join(days)
        )
    if key == "post":
        box = await _fetch_local_inbox(12, show=False)
        if not box.get("ok"):
            return f"Post: {box.get('message', 'the mailbox could not be read')}"
        lines = [f"- {'UNREAD ' if m.get('unread') else ''}{_day_label(m.get('date', ''))} from {m.get('from')}: {m.get('subject')}" for m in box.get("items") or []]
        return f"Post (read-only), unread: {box.get('unread', 0)}. Newest first:\n" + ("\n".join(lines) or "empty")
    if key == "presse":
        async with going_online():
            view = await asyncio.to_thread(press_desk.refresh, False)
        lines = []
        for s in view["sources"]:
            if not s["ok"]:
                lines.append(f"- {s['name']}: could not be loaded ({s['message']})")
                continue
            lines.append(f"- {s['name']}: " + " | ".join(i["title"][:110] for i in s["items"][:4]))
        return "Meine Presse-Nachrichten, the newest headlines of their sources:\n" + ("\n".join(lines) or "no source is set up yet (Einstellungen in the tab)")
    if key in ("gedaechtnis", "schwarm"):
        items = store.list_memories()
        lines = [f"- [{m.get('category')}] {m.get('summary')}" for m in items[:60]]
        return f"Gedächtnis ({len(items)} entries; Schwarm shows the same entries as a graph):\n" + ("\n".join(lines) or "empty")
    if key == "photos":
        ph = await asyncio.to_thread(local_apps.list_photos, photo_store.folder())
        if not ph.get("ok"):
            return f"Deine Photos: {ph.get('message')} (folder {ph.get('folder')})"
        items = ph.get("items") or []
        albums = sorted({i.get("album") or "(top folder)" for i in items})
        newest = ", ".join(i.get("name", "") for i in items[:8])
        return f"Deine Photos: {len(items)} pictures in {ph.get('folder')}. Albums: {', '.join(albums[:20])}. Newest: {newest}"
    if key == "apps":
        progs = await asyncio.to_thread(program_store.scan)
        by_group: dict[str, list[str]] = {}
        for a in progs:
            by_group.setdefault(a["group"], []).append(a["name"])
        lines = [f"- {g}: {', '.join(names)}" for g, names in by_group.items()]
        return "Apps: e-mail, calendar, news (n-tv), Spotify, browser, and the programs on this computer:\n" + "\n".join(lines)
    if key == "office":
        docs = await asyncio.to_thread(office.list_files, office_store.folder())
        lines = [f"- {d.get('name')} ({d.get('type')}, changed {str(d.get('modified', ''))[:10]})" for d in docs[:40]]
        return f"Office, documents in {office_store.folder()}:\n" + ("\n".join(lines) or "none yet")
    if key == "karten":
        return "Deine Karten shows this very conversation as text."
    if key == "browser":
        return "Browser: you cannot see the page that is open there; use read_page with an address to read a page."
    if key == "musik":
        now = await asyncio.to_thread(local_apps.music_status)
        playing = " – ".join(str(now.get(k)) for k in ("artist", "title") if now.get(k))
        return "Meine Musik opens the Spotify program on this computer. " + (f"Right now: {playing}." if playing else "Nothing is playing right now.")
    if key == "messages":
        return "Deine Messages opens the program Whatsie (WhatsApp) in its own window. You cannot read or send messages there."
    if key in ("lieferungen", "lieferungen-dhl"):
        return (
            "Meine Lieferungen shows the person's own pages at Amazon (Meine Bestellungen) and DHL (Meine Sendungen). "
            "You cannot read these pages: OSone only displays them. Say so and offer to open the tab."
        )
    if key == "muse":
        if not muse_desk.status()["enabled"]:
            return "Muse (Meta's assistant) is switched off in OSone. It is switched on in Einstellungen, KI. Say so."
        return (
            "The tab Muse shows the questions the person sent to Muse, Meta's assistant, and its answers. Muse is a "
            'different assistant that runs at Meta, not you. They ask it by saying "Frag Muse:" and the question.'
        )
    if key == "spiele":
        return "Deine Spiele holds one tile: Pac-Man online (pacmanonline.org), which opens in the browser of OSone."
    return f"{TAB_LABELS[key]} shows nothing you need to read."


@app.get("/osone/local/tab/read", dependencies=authed)
async def local_tab_read(tab: str) -> dict[str, Any]:
    """One reads what a tab holds (any of them)."""
    key = tab_key(tab)
    if key is None:
        return {"ok": False, "message": f"Den Reiter „{tab[:40]}“ gibt es nicht.", "tabs": _tab_names()}
    return {"ok": True, "tab": key, "label": TAB_LABELS[key], "text": (await tab_text(key))[:6000]}


@app.post("/osone/local/programs/start-by-name", dependencies=authed)
async def local_program_start_by_name(req: TabRequest) -> dict[str, Any]:
    """Start a listed program by its name, as One hears it."""
    progs = await asyncio.to_thread(program_store.scan)
    hit = local_apps.program_by_name(progs, req.tab)
    if hit is None:
        return {"ok": False, "message": f"Ein Programm namens „{req.tab[:40]}“ steht nicht in der Liste."}
    return await asyncio.to_thread(local_apps.start_program, hit["id"])


@app.get("/osone/local/weather", dependencies=authed)
async def local_weather(place: str = "") -> dict[str, Any]:
    """The weather now and for the next days, for the place of the settings or a named place."""
    async with going_online():
        return await asyncio.to_thread(weather.weather, place_store, place)


@app.put("/osone/local/weather/place", dependencies=authed)
async def local_weather_place(req: PlaceChoice) -> dict[str, Any]:
    """The window tells which place is chosen in the settings, so One answers for the same place."""
    try:
        return {"ok": True, "place": place_store.set(req.name, req.country, req.latitude, req.longitude)}
    except ValueError:
        raise HTTPException(400, "Das ist kein Ort.") from None


@app.get("/osone/local/search", dependencies=authed)
async def local_search(q: str, limit: int = 5) -> dict[str, Any]:
    """A web search for One. Goes online without asking (the user's order since 0.9.1)."""
    async with going_online():
        return await asyncio.to_thread(web.search, q, max(1, min(limit, 8)))


@app.get("/osone/local/page", dependencies=authed)
async def local_page(url: str) -> dict[str, Any]:
    """The readable text of one public web page, for One."""
    async with going_online():
        return await asyncio.to_thread(web.read_page, url.strip()[:2000])


@app.get("/osone/local/voice", dependencies=authed)
async def local_voice() -> dict[str, Any]:
    """The voices One can speak with on this computer and which one is chosen."""
    return {**await asyncio.to_thread(voice_quality.overview, voice_store), "speak": output_store.speak()}


@app.put("/osone/local/voice/output", dependencies=authed)
async def local_voice_output(req: SpeakChoice) -> dict[str, Any]:
    """Speech output on or off. Off: One listens and answers as text in the window. Counts from the next conversation."""
    return {"ok": True, "speak": output_store.set(req.speak)}


@app.put("/osone/local/voice", dependencies=authed)
async def local_voice_choose(req: VoiceChoice) -> dict[str, Any]:
    try:
        chosen = voice_store.set(req.engine.strip(), req.voice.strip(), req.pace.strip())
    except ValueError:
        raise HTTPException(400, "Diese Stimme gibt es nicht.") from None
    # Jürgen's model takes about 1.15 GB of memory: loaded while he is the voice, let go while Ramona is.
    await asyncio.to_thread(voice_quality.pocket_call, "warm" if chosen["engine"] == "pocket" else "rest", 60 if chosen["engine"] == "pocket" else 5)
    return {**await asyncio.to_thread(voice_quality.overview, voice_store), "speak": output_store.speak()}


@app.get("/osone/local/voice/sample", dependencies=authed)
async def local_voice_sample(voice: str = "standard") -> Response:
    speed = voice_quality.PACES[voice_store.get()["pace"]]
    data = await asyncio.to_thread(voice_quality.sample, voice, speed)
    if data is None:
        raise HTTPException(503, "Diese Stimme ist gerade nicht bereit.")
    return Response(data, media_type="audio/wav")


@app.get("/osone/local/programs", dependencies=authed)
async def local_programs() -> dict[str, Any]:
    """The programs installed on this computer, read fresh; new ones since the last start are marked."""
    items = await asyncio.to_thread(program_store.scan)
    return {"ok": True, "items": items}


@app.post("/osone/local/programs/start", dependencies=authed)
async def local_program_start(req: ProgramStart) -> dict[str, Any]:
    return await asyncio.to_thread(local_apps.start_program, req.id.strip())


@app.post("/osone/local/files", dependencies=authed)
async def local_files() -> dict[str, Any]:
    """Open Ubuntu's file manager."""
    return await asyncio.to_thread(local_apps.open_files)


@app.post("/osone/local/browser", dependencies=authed)
async def local_browser(req: BrowserRequest) -> dict[str, Any]:
    """Show a page or a web search in the app's browser. The app loads the page; nothing is fetched here."""
    target = local_apps.browser_target(req.query, req.url)
    if target is None:
        raise HTTPException(400, "Nur Web-Adressen (http/https) oder Suchbegriffe.")
    await hub.broadcast({"type": "browser", "url": target})
    return {"ok": True, "url": target}


# ------------------------------------------------------------------ LiveKit / Fish tokens


class TokenRequest(BaseModel):
    name: str | None = None


def _fish_session(profile: dict[str, Any]) -> dict[str, Any]:
    agent_id, key = os.environ.get("FISH_AGENT_ID", ""), os.environ.get("FISH_API_KEY", "")
    if not (agent_id and key):
        raise HTTPException(503, "live3 needs FISH_AGENT_ID and FISH_API_KEY (run scripts/fish_live3_agent.py)")
    body = {
        "agent_id": agent_id,
        "llm_extra_body": {
            "first_meeting": bool(profile.get("first_meeting_pending")),
            "name": profile.get("name", ""),
        },
    }
    req = urllib.request.Request(
        "https://api.fish.audio/v1/agent/sessions",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            session = json.load(resp)
    except urllib.error.HTTPError as exc:
        raise HTTPException(502, f"Fish session failed: {exc.code} {exc.read().decode()[:300]}") from exc
    if session.get("transport") != "livekit":
        raise HTTPException(502, f"unsupported Fish transport: {session.get('transport')}")
    if profile.get("first_meeting_pending"):
        write_profile({**profile, "first_meeting_pending": False})
    return {
        "engine": "live3",
        "url": session["livekit_url"],
        "token": session["token"],
        "room": session["session_id"],
        "session_id": session["session_id"],
        "brain_url": os.environ.get("BRAIN_PUBLIC_URL", "").rstrip("/"),
    }


@app.post("/osone/token", dependencies=authed)
def token(req: TokenRequest) -> dict[str, Any]:
    url, key, secret = (os.environ.get(k, "") for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"))
    if not (url and key and secret):
        raise HTTPException(503, "LiveKit is not configured (LIVEKIT_URL / LIVEKIT_API_KEY / LIVEKIT_API_SECRET)")
    if req.name and req.name.strip():
        store.patch_profile({"name": req.name.strip()})
    profile = read_profile()
    if os.environ.get("OSONE_VOICE_ENGINE", "drama3") == "live3" and profile.get("onboarded"):
        return _fish_session(profile)
    room = f"osone-{uuid.uuid4().hex[:8]}"
    jwt = (
        api.AccessToken(key, secret)
        .with_identity("user")
        .with_name(read_profile()["name"] or "user")
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .with_room_config(api.RoomConfiguration(agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME)]))
        .to_jwt()
    )
    return {"engine": "drama3", "url": url, "token": jwt, "room": room}


# ------------------------------------------------------------------ Realtime State Bus (WS + HTTP)


@app.get("/osone/state", dependencies=authed)
def get_state() -> dict[str, Any]:
    return hub.snapshot()


@app.websocket("/osone/events")
async def ws_events(websocket: WebSocket, token: str = "") -> None:
    auth = token or websocket.headers.get("authorization", "")
    if not _check_token(auth):
        await websocket.close(code=4401)
        return
    await websocket.accept()
    hub.clients.add(websocket)
    try:
        await websocket.send_text(json.dumps(hub.snapshot()))
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        pass
    finally:
        hub.clients.discard(websocket)


# ------------------------------------------------------------------ Unified Actions & Zero-LLM Pill Matcher


class ActionRequest(BaseModel):
    phrase: str = ""
    target: str | None = None
    action: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    source: str = "tap"  # "voice" | "tap"


async def _apply_voice_tweak(action: str) -> dict[str, Any]:
    prof = read_profile()
    prev = {
        "voice_key": prof["voice_key"],
        "voice_speed": prof["voice_speed"],
        "voice_temperature": prof["voice_temperature"],
        "voice_style_note": prof["voice_style_note"],
    }
    updates: dict[str, Any] = {}
    label = "Voice updated"
    if action == "warmer":
        updates = {"voice_temperature": min(0.95, round(prof["voice_temperature"] + 0.08, 2)), "voice_style_note": "Speak a little warmer and softer."}
        label = "Voice made warmer"
    elif action == "slower":
        updates = {"voice_speed": max(0.82, round(prof["voice_speed"] - 0.06, 2)), "voice_style_note": "Speak unhurriedly."}
        label = "Voice slowed down"
    elif action == "faster":
        updates = {"voice_speed": min(1.18, round(prof["voice_speed"] + 0.06, 2)), "voice_style_note": "Keep a brisk pace."}
        label = "Voice sped up"
    elif action in ("voice_1_warm", "voice_2_bright", "voice_male"):
        updates = {"voice_key": action}
        label = f"Switched to {action.replace('_', ' ')}"
    if updates:
        store.patch_profile(updates)
        store.push_undo(label=label, action_type="voice_tweak", payload=prev)
        await hub.broadcast()
    return {"ok": True, "label": label, "voice": read_profile()}


async def _sync_composio_statuses() -> dict[str, dict[str, Any]]:
    active = await composio.list_active_toolkits()
    for slug, info in active.items():
        store.upsert_connector(slug, connected=True, account_label=info.get("account_label") or "Connected")
    return active


async def _refresh_live_gmail(*, open_surface: bool = True) -> dict[str, Any]:
    res = await composio.fetch_gmail_inbox(limit=12)
    if not res.get("ok"):
        return res
    scored = await director.score_inbox_items(res["items"])
    saved = store.set_inbox_items(scored)
    store.add_activity(source="her_computer", title=f"{len(saved)} E-Mails gelesen", detail="Für den Posteingang bewertet", status="done")
    if open_surface:
        hub.active_surface = "inbox_cascade"
    await hub.broadcast()
    return {"ok": True, "count": len(saved), "items": saved}


async def _watch_connect_completion(slug: str) -> None:
    """Poll Composio until OAuth finishes; for Gmail, auto-fetch & open the Paper Spatial Inbox cards!"""
    for _ in range(72):  # ~3 minutes
        await asyncio.sleep(2.5)
        active = await _sync_composio_statuses()
        if slug in active:
            store.add_activity(source="composio", title=f"{slug} verbunden", detail="Anmeldung abgeschlossen", status="done")
            if slug == "gmail":
                await _refresh_live_gmail(open_surface=True)
            else:
                hub.active_surface = "connectors"
                await hub.broadcast()
            return


async def _start_connector_flow(slug: str) -> dict[str, Any]:
    slug_norm = slug.lower().strip()
    active = await _sync_composio_statuses()
    if slug_norm in active:
        if slug_norm == "gmail":
            refreshed = await _refresh_live_gmail(open_surface=True)
            return {
                "ok": True,
                "already_connected": True,
                "count": refreshed.get("count", 0),
                "reply": f"Gmail ist schon verbunden. Ich habe dir gerade {refreshed.get('count', 0)} E-Mails geholt.",
            }
        await hub.set_surface("connectors")
        return {"ok": True, "already_connected": True, "reply": f"{slug_norm} ist schon verbunden."}

    link = await composio.create_connect_link(slug_norm)
    if not link.get("ok") or not link.get("redirect_url"):
        await hub.set_surface("connectors")
        return {**link, "reply": f"Ich konnte den Link für {slug_norm} noch nicht öffnen. Schau bei den Verbindungen nach."}

    url = str(link["redirect_url"])
    label = (store.get_connector(slug_norm) or {}).get("label", slug_norm.title())
    # Show a calm Generative UI card while the browser OAuth tab opens automatically.
    await hub.set_canvas(
        f"Connect {label}",
        "Sign in in your browser — your cards appear automatically once you finish.",
        validate_cards(
            [
                {
                    "kind": "QuickDecisionCard",
                    "id": f"connect_{slug_norm}",
                    "eyebrow": "Composio · OAuth Connect Link",
                    "title": f"Ich öffne die Anmeldung für {label} in deinem Browser",
                    "body": (
                        "Once you approve access, I'll immediately scan your inbox with Jev and lay out your numbered "
                        "Spatial Inbox cards right here."
                        if slug_norm == "gmail"
                        else f"Once you approve {label}, One can use it under your Connectors policy."
                    ),
                    "actions": [
                        {"label": "Verbindungen öffnen", "speakablePhrase": "Zeig die Verbindungen", "tone": "secondary"},
                        {"label": "Zurück zum Gespräch", "speakablePhrase": "Zurück zum Gespräch", "tone": "primary"},
                    ],
                }
            ]
        ),
        show_now=True,
    )
    # Ask Electron desktop client to open the verified Composio Connect Link immediately.
    await hub.broadcast({"type": "open_url", "url": url, "slug": slug_norm})

    prev = _connect_watchers.get(slug_norm)
    if prev and not prev.done():
        prev.cancel()
    _connect_watchers[slug_norm] = asyncio.create_task(_watch_connect_completion(slug_norm))
    return {
        **link,
        "reply": f"Ich habe die Anmeldung für {label} in deinem Browser geöffnet. Sobald du zustimmst, hole ich deine E-Mails.",
    }


async def _execute_inbox_action(action: str, payload: dict[str, Any]) -> dict[str, Any]:
    if action in ("open_inbox", "refresh"):
        # The mailbox set up under Apps (IMAP, read-only) fills the Post screen.
        if local_apps.mail_public(mail_store.read())["configured"]:
            res = await _fetch_local_inbox(12, show=True)
            if res.get("ok"):
                return {"ok": True, "reply": f"Hier ist dein Posteingang: {len(res['items'])} Nachrichten, {res['unread']} ungelesen."}
            await hub.set_surface("inbox_cascade")
            return {"ok": False, "reply": str(res.get("message") or "Das Postfach konnte nicht gelesen werden.")}
        if composio.configured:
            active = await _sync_composio_statuses()
            if "gmail" in active:
                res = await _refresh_live_gmail(open_surface=True)
                if res.get("ok"):
                    return {"ok": True, "reply": f"Hier ist dein Posteingang: {res.get('count', 0)} Nachrichten."}
            elif action == "open_inbox" and not store.list_inbox():
                return await _start_connector_flow("gmail")
        await hub.set_surface("inbox_cascade")
        return {"ok": True, "reply": "Ich öffne deinen Posteingang."}

    if action == "trash_newsletters":
        newsletters = [m for m in store.list_inbox() if m["keeper_score"] < 0.35 or m["category"] == "newsletter"]
        if not newsletters:
            return {"ok": True, "reply": "In deinem Posteingang sind keine Newsletter mehr."}
        nums = [m["number"] for m in newsletters]
        gmail_ids = [m["id"] for m in newsletters if not str(m["id"]).startswith("msg_")]
        pa = await hub.create_pending_action(
            source="inbox",
            title=f"{len(nums)} Newsletter in den Papierkorb?",
            summary_lines=[f"#{m['number']} · {m['sender']} — {m['subject']}" for m in newsletters[:4]],
            stakes="shared",
            options=[
                {"phrase": "Ja, in den Papierkorb", "choice": "confirm_trash"},
                {"phrase": "Behalten", "choice": "cancel"},
            ],
            meta={"numbers": nums, "gmail_ids": gmail_ids},
        )
        return {"ok": True, "pending_action": pa.to_dict(), "reply": f"Ich habe {len(nums)} Newsletter gefunden. Sag »Ja, in den Papierkorb«, dann verschiebe ich sie."}

    num = payload.get("number")
    if isinstance(num, int):
        if action in ("archive", "trash", "delete") and any(
            m["number"] == num and str(m["id"]).startswith(local_apps.IMAP_ID_PREFIX) for m in store.list_inbox()
        ):
            return {"ok": False, "reply": "Dein Postfach ist nur zum Lesen eingerichtet. Ich ändere dort nichts."}
        if action in ("archive", "trash", "delete"):
            status = "trashed" if action in ("trash", "delete") else "archived"
            rows = store.update_inbox_status([num], status)
            if rows:
                gmail_ids = [r["id"] for r in rows if not str(r["id"]).startswith("msg_")]
                if status == "trashed" and gmail_ids and composio.configured:
                    asyncio.ensure_future(composio.trash_gmail(gmail_ids))
                store.push_undo(
                    label=f"Nr. {num} ({rows[0]['sender']}) {'gelöscht' if status == 'trashed' else 'archiviert'}",
                    action_type="inbox_restore",
                    payload={"numbers": [num], "gmail_ids": gmail_ids if status == "trashed" else []},
                )
                await hub.broadcast()
                return {"ok": True, "reply": f"Nummer {num} {'gelöscht' if status == 'trashed' else 'archiviert'}."}
        elif action in ("open", "read"):
            items = [m for m in store.list_inbox() if m["number"] == num]
            if items:
                m = items[0]
                await hub.set_canvas(
                    f"Message #{num}",
                    f"From {m['sender']}",
                    validate_cards(
                        [
                            {
                                "kind": "DraftPreviewCard",
                                "id": f"inbox_{num}",
                                "recipient": m["sender"],
                                "subject": m["subject"],
                                "body": m["snippet"] or "(No preview text)",
                                "actions": [
                                    {"label": "Archivieren", "speakablePhrase": f"Archiviere Nummer {num}", "actionId": f"archive:{num}"},
                                    {"label": "Zurück zum Posteingang", "speakablePhrase": "Zeig mir meinen Posteingang", "actionId": "surface:inbox_cascade"},
                                ],
                            }
                        ]
                    ),
                )
                return {"ok": True, "reply": f"Ich öffne Nummer {num} von {m['sender']}."}
    return {"ok": True}


SURFACE_NAMES_DE = {
    "conversation": "das Gespräch",
    "home": "den Start",
    "inbox_cascade": "den Posteingang",
    "her_computer": "deine Bilder",
    "your_computer": "dein Ubuntu",
    "swarm": "alles, was läuft",
    "made_just_now": "die Karten",
    "connectors": "die Apps",
    "voice_picker": "die Stimmen",
    "memory": "das Gedächtnis",
}


async def _dispatch_matched(target: str, action: str, payload: dict[str, Any], phrase: str = "") -> dict[str, Any]:
    if target == "local" and action == "files":
        res = await asyncio.to_thread(local_apps.open_files)
        return {"matched": True, "target": target, "action": action, "result": res, "reply": res["message"]}

    if target == "surface":
        await hub.set_surface(action)
        return {"matched": True, "target": target, "action": action, "reply": f"Ich zeige {SURFACE_NAMES_DE.get(action, action.replace('_', ' '))}."}

    if target == "connect":
        res = await _start_connector_flow(action)
        return {"matched": True, "target": target, "action": action, "result": res, "reply": res.get("reply", "")}

    if target == "cua" and action == "revoke":
        res = await hub.revoke_cua()
        return {"matched": True, "target": target, "action": action, "result": res, "reply": "Ich lasse los. Du hast die volle Kontrolle."}

    if target == "undo":
        res = await run_undo(UndoRequest(undo_id=None if action == "latest" else action))
        return {"matched": True, "target": target, "action": action, "result": res, "reply": res.get("reply", "Rückgängig gemacht.")}

    if target == "voice_tweak":
        res = await _apply_voice_tweak(action)
        return {"matched": True, "target": target, "action": action, "result": res, "reply": res["label"] + "."}

    if target == "approval":
        action_id = payload.get("action_id") or (hub.current_pending_action().id if hub.current_pending_action() else "")
        choice = payload.get("choice") or action
        if action_id:
            res = await respond_approval(action_id, ApprovalRespondRequest(choice=choice))
            return {"matched": True, "target": target, "action": choice, "result": res, "reply": res.get("reply", "Erledigt.")}

    if target == "inbox":
        res = await _execute_inbox_action(action, payload)
        return {"matched": True, "target": target, "action": action, "result": res, "reply": res.get("reply", "")}

    if target == "canvas":
        hub.record_action(f"canvas_choice:{phrase or action}")
        await hub.broadcast()
        return {"matched": True, "target": target, "action": action, "phrase": phrase, "reply": ""}

    return {"matched": True, "target": target, "action": action, "phrase": phrase, "reply": ""}


@app.post("/osone/actions", dependencies=authed)
async def handle_action(req: ActionRequest) -> dict[str, Any]:
    """Unified voice-pill + UI-tap entry point. Zero-LLM deterministic match first."""
    if req.target and req.action:
        return await _dispatch_matched(req.target, req.action, req.payload, req.phrase)

    hit = match_pill(
        req.phrase,
        hub.visible_pills(),
        active_surface=hub.active_surface,
        has_undo=store.latest_undo() is not None,
    )
    if hit is None:
        return {"matched": False}
    return await _dispatch_matched(hit.target, hit.action, {**hit.payload, **req.payload}, hit.phrase)


# ------------------------------------------------------------------ Jev UI Director & Run Sync


class DirectorTickRequest(BaseModel):
    latest: str
    rolling_transcript: list[str] = Field(default_factory=list)


@app.post("/osone/director/tick", dependencies=authed)
async def director_tick(req: DirectorTickRequest) -> dict[str, Any]:
    dec = await director.evaluate_tick(
        latest=req.latest,
        rolling_transcript=req.rolling_transcript,
        active_surface=hub.active_surface,
        recent_actions=hub.recent_actions,
        memories=store.memory_shortlist(),
        has_pending_canvas=hub.canvas is not None,
    )
    hub.mood = {
        "warmth": round(dec.warmth, 2),
        "pace": round(dec.pace, 2),
        "overwhelm": round(dec.overwhelm, 2),
        "compactMode": dec.compact_mode,
    }
    if dec.surface:
        hub.active_surface = dec.surface
    elif dec.dismiss_surface:
        hub.active_surface = "conversation"

    await hub.broadcast()
    return {
        "activeSurface": hub.active_surface,
        "surfaceChanged": bool(dec.surface or dec.dismiss_surface),
        "mood": hub.mood,
        "worthRemembering": dec.worth_remembering >= MEMORY_THRESHOLD,
        "memoryKind": dec.memory_kind,
        "requestsIrreversible": dec.requests_irreversible >= 0.75,
        "latencyMs": dec.latency_ms,
        "source": dec.source,
    }


class RunsSyncRequest(BaseModel):
    runs: list[dict[str, Any]]


@app.post("/osone/runs/sync", dependencies=authed)
async def sync_runs(req: RunsSyncRequest) -> dict[str, Any]:
    await hub.set_runs(req.runs)
    return {"ok": True, "count": len(req.runs)}


# ------------------------------------------------------------------ Generative UI ("Made just now")


class PresentCanvasRequest(CanvasPayload):
    showNow: bool = True


@app.post("/osone/canvas", dependencies=authed)
async def present_canvas(req: PresentCanvasRequest) -> dict[str, Any]:
    cards = validate_cards([c.model_dump() for c in req.cards])
    await hub.set_canvas(req.title, req.subtitle, cards, show_now=req.showNow)
    return {"ok": True, "count": len(cards), "activeSurface": hub.active_surface}


# ------------------------------------------------------------------ Approvals Bus & 60s Undo Queue


class CreateApprovalRequest(BaseModel):
    source: str = "hermes"
    title: str
    summaryLines: list[str] = Field(default_factory=list)
    stakes: str = "shared"
    options: list[dict[str, str]] = Field(
        default_factory=lambda: [
            {"phrase": "Mach das", "choice": "once"},
            {"phrase": "Lass es", "choice": "deny"},
        ]
    )
    runId: str | None = None
    requestId: str | None = None
    executionGeneration: Any = None
    allowRememberRule: bool = False
    meta: dict[str, Any] = Field(default_factory=dict)


@app.get("/osone/approvals", dependencies=authed)
def list_approvals() -> dict[str, Any]:
    return {"items": [p.to_dict() for p in hub.pending_actions.values()]}


@app.post("/osone/approvals", dependencies=authed)
async def create_approval(req: CreateApprovalRequest) -> dict[str, Any]:
    pa = await hub.create_pending_action(
        source=req.source,
        title=req.title,
        summary_lines=req.summaryLines,
        stakes=req.stakes,
        options=req.options,
        run_id=req.runId,
        request_id=req.requestId,
        execution_generation=req.executionGeneration,
        allow_remember_rule=req.allowRememberRule,
        meta=req.meta,
    )
    return pa.to_dict()


class ApprovalRespondRequest(BaseModel):
    choice: str


@app.post("/osone/approvals/{action_id}/respond", dependencies=authed)
async def respond_approval(action_id: str, req: ApprovalRespondRequest) -> dict[str, Any]:
    pa = await hub.resolve_pending_action(action_id, req.choice)
    if pa is None:
        raise HTTPException(404, "pending action not found")

    reply = "Okay."
    if pa.source == "hermes" and pa.runId and pa.requestId:
        await _forward_hermes_approval(pa.runId, pa.requestId, pa.executionGeneration, req.choice)
        reply = "Ich mache weiter." if req.choice != "deny" else "Okay, ich habe es gestoppt."
    elif pa.source == "memory" and req.choice == "forget":
        deleted = store.forget_memory(memory_id=pa.meta.get("memory_id"), query=pa.meta.get("query"))
        asyncio.ensure_future(_trigger_hermes_forget(deleted))
        await hub.broadcast()
        reply = "Es ist weg, wirklich weg." if deleted else "Dazu habe ich nichts gefunden."
    elif pa.source == "inbox" and req.choice == "confirm_trash":
        nums = pa.meta.get("numbers") or []
        gmail_ids = pa.meta.get("gmail_ids") or []
        store.update_inbox_status(nums, "trashed")
        if gmail_ids and composio.configured:
            asyncio.ensure_future(composio.trash_gmail(gmail_ids))
        store.push_undo(
            label=f"{len(nums)} Newsletter in den Papierkorb verschoben",
            action_type="inbox_restore",
            payload={"numbers": nums, "gmail_ids": gmail_ids},
        )
        await hub.broadcast()
        reply = f"{len(nums)} Newsletter sind im Papierkorb. Sag in der nächsten Minute »Mach das rückgängig«, wenn du sie zurückwillst."
    elif pa.source == "triage" and req.choice == "later":
        hub.next_greeting_queue.append({"title": pa.title, "summary": " · ".join(pa.summaryLines)})
        await hub.broadcast()
        reply = "Ich erinnere dich in zehn Minuten."

    return {"ok": True, "id": action_id, "choice": req.choice, "reply": reply}


class VerifyApprovalRequest(BaseModel):
    expected_source: str | None = None


@app.post("/osone/approvals/{action_id}/verify", dependencies=authed)
def verify_approval(action_id: str, req: VerifyApprovalRequest) -> dict[str, Any]:
    """Consume a one-time server-verified human approval token (used by osone_composio / tools)."""
    rec = hub.consume_approval_token(action_id, expected_source=req.expected_source)
    if rec is None:
        raise HTTPException(403, "approval_id is missing, expired, denied, or already consumed")
    return {"ok": True, "approved": True, "stakes": rec.get("stakes"), "meta": rec.get("meta") or {}}


class UndoRequest(BaseModel):
    undo_id: str | None = None


@app.post("/osone/undo", dependencies=authed)
async def run_undo(req: UndoRequest) -> dict[str, Any]:
    entry = store.consume_undo(req.undo_id)
    if entry is None:
        return {"ok": False, "reply": "Es gibt gerade nichts rückgängig zu machen."}

    atype = entry["action_type"]
    payload = entry["payload"]
    if atype == "inbox_restore":
        store.update_inbox_status(payload.get("numbers", []), "active")
        gmail_ids = payload.get("gmail_ids") or []
        if gmail_ids and composio.configured:
            asyncio.ensure_future(composio.untrash_gmail(gmail_ids))
    elif atype == "voice_tweak":
        store.patch_profile(payload)
    await hub.broadcast()
    return {"ok": True, "undone": entry["label"], "reply": f"Rückgängig gemacht: {entry['label']}."}


# ------------------------------------------------------------------ Memory Ledger (Paper 15)


class MemoryCreateRequest(BaseModel):
    category: str = "things_you_love"
    summary: str = Field(min_length=1, max_length=320)
    detail: str = ""
    source: str = "voice"


@app.get("/osone/memories", dependencies=authed)
def list_memories(category: str | None = None, query: str | None = None, limit: int = 500) -> dict[str, Any]:
    items = store.list_memories(category=category, query=query, limit=max(1, min(limit, 2000)))
    return {"categories": list(MEMORY_CATEGORIES), "items": items}


@app.post("/osone/memories", dependencies=authed)
async def create_memory(req: MemoryCreateRequest) -> dict[str, Any]:
    mem = store.add_memory(category=req.category, summary=req.summary, detail=req.detail, source=req.source)
    await hub.notify_remembered(mem)
    return mem


class MemoryChange(BaseModel):
    summary: str | None = Field(default=None, max_length=320)
    category: str | None = None


@app.patch("/osone/memories/{memory_id}", dependencies=authed)
async def change_memory(memory_id: str, req: MemoryChange) -> dict[str, Any]:
    """Edit one entry of the memory (Gedächtnis tab, or One on request)."""
    mem = store.update_memory(memory_id, summary=req.summary, category=req.category)
    if mem is None:
        raise HTTPException(404, "Diesen Eintrag gibt es nicht.")
    await hub.broadcast()
    return {"ok": True, "memory": mem}


class MemoryRewrite(BaseModel):
    old: str = Field(min_length=2, max_length=320)
    new: str = Field(min_length=2, max_length=320)


@app.post("/osone/memories/rewrite", dependencies=authed)
async def rewrite_memory(req: MemoryRewrite) -> dict[str, Any]:
    """Change an entry found by its words (spoken: "Ändere im Gedächtnis … in …").
    A whole entry is replaced when `old` is the whole entry; otherwise only those words inside it."""
    part = req.old.strip().rstrip(".!?")
    # Whole words only: "Tom" means the entry about Tom, not the one about Tomaten, and must not turn it into "Timaten".
    as_words = re.compile(r"(?<!\w)" + re.escape(part) + r"(?!\w)", re.IGNORECASE)
    matches = [m for m in store.list_memories(query=part, limit=2000) if as_words.search(m["summary"])][:5]
    if not matches:
        return {"ok": False, "message": f"Im Gedächtnis steht nichts mit „{req.old[:60]}“."}
    if len(matches) > 1:
        return {"ok": False, "message": "Das passt auf mehrere Einträge.", "matches": [m["summary"] for m in matches]}
    mem = matches[0]
    whole = mem["summary"].strip().rstrip(".!").casefold() == req.old.strip().rstrip(".!").casefold()
    text = req.new.strip() if whole else as_words.sub(lambda _m: req.new.strip(), mem["summary"])
    changed = store.update_memory(mem["id"], summary=text)
    await hub.broadcast()
    return {"ok": True, "before": mem["summary"], "memory": changed}


class ForgetRequest(BaseModel):
    memory_id: str | None = None
    query: str | None = None
    confirmed: bool = False


@app.post("/osone/memories/forget", dependencies=authed)
async def forget_memory(req: ForgetRequest) -> dict[str, Any]:
    """Two-step forget: without `confirmed=True`, opens the high-stakes read-back modal ('Yes, forget it')."""
    matches = (
        [m for m in store.list_memories(limit=200) if m["id"] == req.memory_id]
        if req.memory_id
        else store.list_memories(query=req.query, limit=10)
    )
    if not matches:
        return {"ok": False, "deleted": [], "message": "No matching memory found."}
    if not req.confirmed:
        pa = await hub.create_pending_action(
            source="memory",
            title="Für immer vergessen?",
            summary_lines=[f"{m['category'].replace('_', ' ').title()}: {m['summary']}" for m in matches[:3]],
            stakes="forget",
            options=[
                {"phrase": "Ja, vergiss es", "choice": "forget"},
                {"phrase": "Behalt es", "choice": "cancel"},
            ],
            meta={"memory_id": req.memory_id, "query": req.query},
        )
        return {"ok": True, "requires_confirmation": True, "pending_action": pa.to_dict()}

    deleted = store.forget_memory(memory_id=req.memory_id, query=req.query)
    asyncio.ensure_future(_trigger_hermes_forget(deleted))
    await hub.broadcast()
    return {"ok": True, "deleted": deleted}


# ------------------------------------------------------------------ Connectors (Composio) & Triggers (Paper 13)


@app.get("/osone/connectors", dependencies=authed)
def list_connectors() -> dict[str, Any]:
    return {"composioConfigured": bool(os.environ.get("COMPOSIO_API_KEY")), "items": store.list_connectors()}


class ConnectorPatchRequest(BaseModel):
    policy: str | None = None
    connected: bool | None = None
    account_label: str | None = None
    label: str | None = None


@app.patch("/osone/connectors/{slug}", dependencies=authed)
async def patch_connector(slug: str, req: ConnectorPatchRequest) -> dict[str, Any]:
    if req.policy and req.policy not in CONNECTOR_POLICIES:
        raise HTTPException(400, f"policy must be one of {CONNECTOR_POLICIES}")
    updated = store.upsert_connector(
        slug, policy=req.policy, connected=req.connected, account_label=req.account_label, label=req.label
    )
    await hub.broadcast()
    return updated


@app.post("/osone/connectors/{slug}/connect", dependencies=authed)
async def connect_connector(slug: str) -> dict[str, Any]:
    """Generate a Composio v3 Connect Link and start polling for completion (auto-opens Spatial Inbox for Gmail)."""
    return await _start_connector_flow(slug)


@app.post("/osone/webhooks/composio")
async def composio_webhook(request: Request) -> dict[str, Any]:
    """Composio trigger webhook → Jev attention triage. Fails closed if COMPOSIO_WEBHOOK_SECRET is unset."""
    raw = await request.body()
    secret = os.environ.get("COMPOSIO_WEBHOOK_SECRET", "").strip()
    allow_unsigned = os.environ.get("OSONE_ALLOW_UNSIGNED_WEBHOOKS", "0") == "1"
    if not secret:
        if not allow_unsigned:
            raise HTTPException(
                503,
                "COMPOSIO_WEBHOOK_SECRET is not set; refusing unsigned webhook (set OSONE_ALLOW_UNSIGNED_WEBHOOKS=1 only in local tests)",
            )
    else:
        sig = request.headers.get("x-composio-signature", "") or request.headers.get("webhook-signature", "")
        expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        if not sig or not secrets.compare_digest(sig.removeprefix("sha256="), expected):
            raise HTTPException(401, "invalid webhook signature")

    event = json.loads(raw.decode() or "{}")
    triage = await director.triage_trigger(event, user_busy=hub.active_surface != "home")
    urgency = triage["urgency"]
    title = str(event.get("title") or event.get("type") or "Incoming update")
    summary = str(event.get("summary") or event.get("snippet") or "")

    store.add_activity(source="trigger", title=title, detail=f"[{urgency}] {summary}", status="done")
    if urgency == "medium":
        hub.next_greeting_queue.append({"title": title, "summary": summary})
        await hub.broadcast()
    elif urgency == "high":
        await hub.create_pending_action(
            source="triage",
            title="Entschuldige, darf ich kurz stören?",
            summary_lines=[title, summary] if summary else [title],
            stakes="shared",
            options=[
                {"phrase": "Mach das", "choice": "accept"},
                {"phrase": "In zehn Minuten", "choice": "later"},
            ],
        )
    return {"ok": True, "urgency": urgency, "source": triage["source"]}


# ------------------------------------------------------------------ Spatial Inbox (Paper 07/08)


class InboxSyncRequest(BaseModel):
    items: list[dict[str, Any]]


@app.get("/osone/inbox", dependencies=authed)
def get_inbox() -> dict[str, Any]:
    return {"items": store.list_inbox()}


@app.post("/osone/inbox/sync", dependencies=authed)
async def sync_inbox(req: InboxSyncRequest) -> dict[str, Any]:
    scored = await director.score_inbox_items(req.items)
    saved = store.set_inbox_items(scored)
    await hub.broadcast()
    return {"ok": True, "count": len(saved), "items": saved}


# ------------------------------------------------------------------ Voice Registry (Paper 14)


@app.get("/osone/voices", dependencies=authed)
def get_voices() -> dict[str, Any]:
    prof = read_profile()
    return {
        "active": {
            "voiceKey": prof.get("voice_key", "voice_1_warm"),
            "speed": prof.get("voice_speed", 0.96),
            "temperature": prof.get("voice_temperature", 0.72),
            "styleNote": prof.get("voice_style_note", ""),
        },
        "presets": [
            {"key": "voice_1_warm", "name": "Voice I", "subtitle": "Warm · intimate · Drama 3", "speed": 0.96, "temperature": 0.72},
            {"key": "voice_2_bright", "name": "Voice II", "subtitle": "Bright · quick · Drama 3", "speed": 1.05, "temperature": 0.65},
            {"key": "voice_male", "name": "Voice III", "subtitle": "Grounded · calm · Drama 3", "speed": 0.97, "temperature": 0.68},
        ],
    }


class VoicePatchRequest(BaseModel):
    voiceKey: str | None = None
    speed: float | None = None
    temperature: float | None = None
    styleNote: str | None = None


@app.patch("/osone/voices", dependencies=authed)
async def patch_voices(req: VoicePatchRequest) -> dict[str, Any]:
    updates: dict[str, Any] = {}
    if req.voiceKey is not None:
        updates["voice_key"] = req.voiceKey
    if req.speed is not None:
        updates["voice_speed"] = max(0.75, min(1.3, round(req.speed, 2)))
    if req.temperature is not None:
        updates["voice_temperature"] = max(0.3, min(1.0, round(req.temperature, 2)))
    if req.styleNote is not None:
        updates["voice_style_note"] = req.styleNote
    if updates:
        store.patch_profile(updates)
        await hub.broadcast()
    return get_voices()


# ------------------------------------------------------------------ Her Computer — Orgo + noVNC Proxy (Paper 10)


@app.get("/osone/her-computer/status", dependencies=authed)
def her_computer_status() -> dict[str, Any]:
    return {
        "online": True,
        "computerId": os.environ.get("ORGO_COMPUTER_ID", ""),
        "resolution": "1920x1080",
        "activity": store.list_activity(source="her_computer", limit=25),
    }


class ActivityCreateRequest(BaseModel):
    source: str = "her_computer"
    title: str
    detail: str = ""
    status: str = "done"


@app.post("/osone/her-computer/activity", dependencies=authed)
async def post_activity(req: ActivityCreateRequest) -> dict[str, Any]:
    item = store.add_activity(source=req.source, title=req.title, detail=req.detail, status=req.status)
    await hub.broadcast()
    return item


@app.post("/osone/her-computer/vnc-session", dependencies=authed)
async def her_computer_vnc_session() -> dict[str, Any]:
    """Fetch Orgo's VNC password server-side (never shipped in client bundle) and return proxy WS path."""
    api_key = os.environ.get("ORGO_API_KEY", "")
    cid = os.environ.get("ORGO_COMPUTER_ID", "")
    password = ""
    if api_key and cid:
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                r = await client.get(
                    f"https://www.orgo.ai/api/computers/{cid}/vnc-password",
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                if r.is_success:
                    password = str(r.json().get("password") or "")
        except Exception as exc:  # noqa: BLE001
            log.warning("orgo vnc-password fetch failed: %s", exc)
    return {
        "wsPath": "/osone/her-computer/vnc",
        "password": password,
        "readOnlyDefault": True,
        "resolution": "1920x1080",
    }


@app.websocket("/osone/her-computer/vnc")
async def her_computer_vnc_proxy(websocket: WebSocket, token: str = "") -> None:
    """Authenticated binary WebSocket proxy from desktop noVNC client → VM localhost:6080 websockify."""
    auth = token or websocket.headers.get("authorization", "")
    if not _check_token(auth):
        await websocket.close(code=4401)
        return
    subprotocols = websocket.headers.get("sec-websocket-protocol", "")
    chosen = "binary" if "binary" in subprotocols else None
    await websocket.accept(subprotocol=chosen)
    try:
        async with websockets.connect(
            VNC_UPSTREAM_WS,
            subprotocols=["binary"] if chosen else None,
            max_size=None,
        ) as upstream:

            async def client_to_vnc() -> None:
                while True:
                    msg = await websocket.receive()
                    if msg.get("type") == "websocket.disconnect":
                        break
                    if msg.get("bytes") is not None:
                        await upstream.send(msg["bytes"])
                    elif msg.get("text") is not None:
                        await upstream.send(msg["text"])

            async def vnc_to_client() -> None:
                async for data in upstream:
                    if isinstance(data, bytes):
                        await websocket.send_bytes(data)
                    else:
                        await websocket.send_text(data)

            done, pending = await asyncio.wait(
                [asyncio.create_task(client_to_vnc()), asyncio.create_task(vnc_to_client())],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for t in pending:
                t.cancel()
            for t in done:
                t.exception() if not t.cancelled() else None
    except Exception as exc:  # noqa: BLE001
        log.debug("vnc proxy ended: %s", exc)
    finally:
        try:
            await websocket.close()
        except Exception as exc:  # noqa: BLE001
            log.debug("vnc websocket close ignored: %s", exc)


# ------------------------------------------------------------------ Your Computer — Cua Outbound Tunnel (Paper 09)


@app.get("/osone/your-computer/status", dependencies=authed)
def your_computer_status() -> dict[str, Any]:
    return {
        "connected": hub.cua_ws is not None,
        "status": hub.cua_status,
        "manifest": hub.cua_manifest,
        "recentActivity": store.list_activity(source="your_computer", limit=20),
    }


@app.websocket("/osone/your-computer/tunnel")
async def your_computer_tunnel(websocket: WebSocket, token: str = "") -> None:
    """Outbound authenticated WebSocket tunnel opened BY the desktop Electron app's embedded Cua Driver."""
    auth = token or websocket.headers.get("authorization", "")
    if not _check_token(auth):
        await websocket.close(code=4401)
        return
    await websocket.accept()
    hub.cua_ws = websocket
    hub.cua_status = "ready"
    await hub.broadcast()
    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            mtype = msg.get("type")
            if mtype == "hello" and isinstance(msg.get("manifest"), dict):
                hub.cua_manifest = msg["manifest"]
                await hub.broadcast()
            elif mtype == "result":
                cid = str(msg.get("id") or "")
                fut = hub.cua_pending_calls.get(cid)
                if fut and not fut.done():
                    fut.set_result(msg.get("result") or {"ok": True})
            elif mtype == "activity":
                store.add_activity(
                    source="your_computer",
                    title=str(msg.get("title") or "Action"),
                    detail=str(msg.get("detail") or ""),
                    status=str(msg.get("status") or "done"),
                )
                await hub.broadcast()
    except WebSocketDisconnect:
        pass
    finally:
        if hub.cua_ws is websocket:
            hub.cua_ws = None
            hub.cua_status = "disconnected"
        await hub.broadcast()


class CuaCallRequest(BaseModel):
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    requireApproval: bool = True
    description: str = ""


@app.post("/osone/your-computer/call", dependencies=authed)
async def your_computer_call(req: CuaCallRequest) -> dict[str, Any]:
    """Called by Hermes's `user_computer` MCP bridge; gates mutations behind `computer` PendingAction."""
    if hub.cua_ws is None:
        raise HTTPException(503, "User computer Cua Driver tunnel is not connected.")
    if req.requireApproval:
        pa = await hub.create_pending_action(
            source="cua",
            title=f"Auf deinem Ubuntu: {req.tool}",
            summary_lines=[req.description or json.dumps(req.arguments)[:160]],
            stakes="computer",
            options=[
                {"phrase": "Mach das", "choice": "allow"},
                {"phrase": "Ich übernehme", "choice": "deny"},
            ],
        )
        fut: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        hub.action_waiters[pa.id] = fut
        try:
            choice = await asyncio.wait_for(fut, timeout=90.0)
        except TimeoutError:
            await hub.resolve_pending_action(pa.id, "deny")
            return {"ok": False, "error": "Approval timed out."}
        if choice != "allow":
            return {"ok": False, "error": "Denied by user."}
    return await hub.call_cua(req.tool, req.arguments)


@app.post("/osone/your-computer/revoke", dependencies=authed)
async def your_computer_revoke() -> dict[str, Any]:
    return await hub.revoke_cua()
