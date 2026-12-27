"""OSone Orchestrator — canonical state bus, UI director, approvals/undo, memory ledger, the apps on this
computer (mail, calendar, press, weather, office, photos), and the Cua tunnel behind the page "Mein Ubuntu".

    uv run uvicorn osone_orchestrator.app:app --port 8787
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
from urllib.parse import urlsplit
import secrets
import time
import uuid
from datetime import datetime, timedelta
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from livekit import api
from pydantic import BaseModel, Field

from .bus import StateHub
from .cards import CanvasPayload, validate_cards
from . import backup, briefing, caldav, diary, find, keys, linecheck, local_apps, mail1, mmp1, notes, office, press, reminders, voice_quality, weather, web, weekly
from .director import MEMORY_THRESHOLD, Director
from .pills import match_pill
from .safe import TextSafe
from .store import CONNECTOR_POLICIES, DEFAULT_PROFILE, MEMORY_CATEGORIES, OsoneStore
from .system_status import collect_status
from .vault import Vault, VaultLocked

if os.environ.get("OSONE_SKIP_DOTENV") != "1":
    load_dotenv(Path(__file__).resolve().parents[3] / ".env")
log = logging.getLogger("osone.orchestrator")

STATE_DIR = Path(os.environ.get("OSONE_STATE_DIR", Path.home() / ".osone"))
PROFILE = STATE_DIR / "profile.json"
AGENT_NAME = os.environ.get("OSONE_AGENT_NAME", "osone-one")
CLIENT_TOKEN = os.environ.get("OSONE_CLIENT_TOKEN", "")
DEV_NO_AUTH = os.environ.get("OSONE_DEV_NO_AUTH", "0") == "1"
ENABLE_DEV_RESET = os.environ.get("OSONE_ENABLE_DEV_RESET", "1") == "1"

text_safe = TextSafe(STATE_DIR)
store = OsoneStore(STATE_DIR, text_safe)
vault = Vault(STATE_DIR)
mail_store = local_apps.MailStore(STATE_DIR, vault)
calendar_store = local_apps.CalendarStore(STATE_DIR, vault)
local_apps.own_calendar = calendar_store.text
program_store = local_apps.ProgramStore(STATE_DIR)
voice_store = voice_quality.VoiceStore(STATE_DIR)
output_store = voice_quality.OutputStore(STATE_DIR)
place_store = weather.PlaceStore(STATE_DIR)
photo_store = local_apps.PhotoStore(STATE_DIR)
THUMB_DIR = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "osone" / "thumbs"
_thumb_slots = asyncio.Semaphore(3)
hub = StateHub(store)
director = Director()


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


@app.exception_handler(VaultLocked)
async def _texts_locked(request: Request, exc: VaultLocked) -> JSONResponse:
    """5.0.0: memory, diary or notes are there but cannot be opened now. Said plainly; never taken for empty."""
    local = request.url.path.startswith("/osone/local/")
    return JSONResponse({"ok": False, "locked": True, "message": str(exc), "detail": str(exc)}, status_code=200 if local else 423)


def read_profile() -> dict[str, Any]:
    return store.read_profile()


def write_profile(profile: dict[str, Any]) -> dict[str, Any]:
    return store.write_profile(profile)


def forget_other_models(state_dir: Path) -> list[str]:
    """Since 2.0.0 One thinks only with the language model on this computer. What earlier versions stored for
    other models is removed for good: brain.json held the API key of the online model, muse.json the switch
    of the Muse tab. Returns the names of the files that were removed."""
    gone = []
    for name in ("brain.json", "muse.json"):
        try:
            (state_dir / name).unlink()
            gone.append(name)
        except FileNotFoundError:
            pass
        except OSError as exc:
            log.warning("could not remove %s: %s", name, exc)
    return gone


if _removed := forget_other_models(STATE_DIR):
    log.info("removed settings of other models from earlier versions: %s", ", ".join(_removed))


# ------------------------------------------------------------------ health & profile


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "livekit": bool(os.environ.get("LIVEKIT_URL")),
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
    return status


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
    player: str = ""  # "spotify" | "mmp1"; empty: the one that plays, else the chosen one


class SpeakChoice(BaseModel):
    speak: bool


class VoiceChoice(BaseModel):
    engine: str
    voice: str = ""
    pace: str = ""  # sent by older windows; no longer used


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
    known = await asyncio.to_thread(mail1.preset, req.user)
    cfg = {"host": req.host.strip() or known["imap_host"], "port": req.port or local_apps.DEFAULT_IMAP_PORT,
           "user": req.user.strip(), "password": req.password}  # fmt: skip
    async with going_online():
        result = await asyncio.to_thread(local_apps.check_mail, cfg)
    if result["ok"]:
        try:
            await asyncio.to_thread(lambda: mail_store.write(**cfg))
        except VaultLocked as exc:
            result = {"ok": False, "message": str(exc)}
    return {**result, "mail": local_apps.mail_public(mail_store.read())}


@app.delete("/osone/local/mail", dependencies=authed)
def local_mail_logout() -> dict[str, Any]:
    try:
        mail_store.clear()
    except VaultLocked as exc:
        return {"ok": False, "message": str(exc), "mail": local_apps.mail_public(mail_store.read())}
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
    return await asyncio.to_thread(_music_now)


@app.post("/osone/local/music", dependencies=authed)
async def local_music(req: MusicAction) -> dict[str, Any]:
    action = req.action.strip().lower()
    player = req.player or await asyncio.to_thread(_music_player)
    if player == "mmp1" and action != "open":
        return await asyncio.to_thread(music_desk.action, action)
    return await asyncio.to_thread(local_apps.music, action)


# ---- Musik with the MMP-1 (4.0.0): its library and keys as a page; Spotify stays a program of its own

music_desk = mmp1.Mmp1(STATE_DIR)


def _music_player() -> str:
    """The player a spoken "Pause" or "Nächstes Lied" means: the one that plays, else the chosen one."""
    chosen = music_desk.preferred()
    if music_desk.status()["state"] == "playing":
        return "mmp1"
    if chosen == "mmp1" and local_apps._bus_running(local_apps.PLAYER_BUS) and local_apps.music_status()["state"] == "playing":  # noqa: SLF001
        return "spotify"
    return chosen


def _music_now() -> dict[str, Any]:
    return music_desk.status() if _music_player() == "mmp1" else local_apps.music_status()


class PlayerAction(BaseModel):
    action: str = Field(max_length=20)
    value: float = 0.0


class PlayRequest(BaseModel):
    view: str = Field(max_length=20)
    arg: str = Field(default="", max_length=600)
    index: int = Field(default=0, ge=0)


class PlayerPrefs(BaseModel):
    player: str | None = None
    mini: bool | None = None
    duck: bool | None = None


class PlayerSettings(BaseModel):
    settings: dict[str, Any]


class Switch(BaseModel):
    on: bool


@app.get("/osone/local/mmp1", dependencies=authed)
async def local_mmp1() -> dict[str, Any]:
    """What the display of the MMP-1 shows. Asked about every second while the page or the small player is open."""
    return await asyncio.to_thread(music_desk.status)


@app.post("/osone/local/mmp1", dependencies=authed)
async def local_mmp1_action(req: PlayerAction) -> dict[str, Any]:
    return await asyncio.to_thread(music_desk.action, req.action, req.value)


@app.get("/osone/local/mmp1/library", dependencies=authed)
async def local_mmp1_library(view: str = "albums", arg: str = "") -> dict[str, Any]:
    try:
        return await asyncio.to_thread(music_desk.library, view, arg[:600])
    except (OSError, ValueError, mmp1.sqlite3.Error) as exc:
        return {"ok": False, "message": f"Die Mediathek des MMP-1 ließ sich nicht lesen: {exc}"}


@app.post("/osone/local/mmp1/play", dependencies=authed)
async def local_mmp1_play(req: PlayRequest) -> dict[str, Any]:
    return await asyncio.to_thread(music_desk.play, req.view, req.arg, req.index)


@app.get("/osone/local/mmp1/cover", dependencies=authed)
async def local_mmp1_cover(key: str) -> FileResponse:
    path = music_desk.cover(key)
    if path is None:
        raise HTTPException(404, "Kein Cover.")
    async with _thumb_slots:
        thumb = await asyncio.to_thread(local_apps.photo_thumb, path, THUMB_DIR)
    return FileResponse(thumb, headers={"Cache-Control": "private, max-age=86400"})


@app.get("/osone/local/mmp1/settings", dependencies=authed)
async def local_mmp1_settings() -> dict[str, Any]:
    return await asyncio.to_thread(music_desk.settings)


@app.put("/osone/local/mmp1/settings", dependencies=authed)
async def local_mmp1_settings_save(req: PlayerSettings) -> dict[str, Any]:
    return await asyncio.to_thread(music_desk.save_settings, req.settings)


@app.put("/osone/local/mmp1/prefs", dependencies=authed)
def local_mmp1_prefs(req: PlayerPrefs) -> dict[str, Any]:
    return {"ok": True, "prefs": music_desk.save_prefs(**req.model_dump())}


@app.post("/osone/local/mmp1/rescan", dependencies=authed)
async def local_mmp1_rescan() -> dict[str, Any]:
    return await asyncio.to_thread(music_desk.rescan)


@app.post("/osone/local/mmp1/duck", dependencies=authed)
async def local_mmp1_duck(req: Switch) -> dict[str, Any]:
    if req.on and not music_desk.prefs()["duck"]:
        return {"ok": True}
    return await asyncio.to_thread(music_desk.duck, req.on)


# ---- MAIL-1 (4.0.0): its mailboxes as a page of their own; "Post" above stays the older read-only mailbox

mail_desk = mail1.Mail1(STATE_DIR, lambda: office.documents_dir() / "Mail-1")
_mail1_checks: dict[str, Any] = {"last": 0.0, "known": None, "unread": 0}


async def _mail1(job: Any, *args: Any, online: bool = True, **kw: Any) -> dict[str, Any]:
    """Runs a job of the mail desk; whatever goes wrong comes back as a sentence for the person."""

    def run() -> dict[str, Any]:
        with mail1.readable():
            return job(*args, **kw)

    try:
        if not online:
            return await asyncio.to_thread(run)
        async with going_online():
            return await asyncio.to_thread(run)
    except mail1.MailError as exc:
        return {"ok": False, "message": str(exc)}


class MailAccount(BaseModel):
    account: dict[str, Any]
    password: str = Field(default="", max_length=500)


class MailAct(BaseModel):
    action: str
    account: str
    folder: str
    uid: int
    on: bool = True
    target: str = ""


class MailFile(BaseModel):
    account: str
    folder: str
    uid: int
    n: int = Field(ge=0)


class MailOut(BaseModel):
    mail: dict[str, Any]


class MailPrefs(BaseModel):
    every: int | None = None
    notify: bool | None = None
    read_aloud: bool | None = None
    mini: bool | None = None


@app.get("/osone/local/mail1/folders", dependencies=authed)
async def local_mail1_folders() -> dict[str, Any]:
    return await _mail1(mail_desk.folders, online=mail_desk.configured())


@app.get("/osone/local/mail1/list", dependencies=authed)
async def local_mail1_list(account: str = "", folder: str = "", limit: int = 50, kind: str = "all", q: str = "") -> dict[str, Any]:
    got = await _mail1(mail_desk.list, account, folder, limit, kind, q, online=mail_desk.configured())
    if got.get("ok") and not account and not q and kind == "all":
        await _mail1_seen(got)
    return got


@app.get("/osone/local/mail1/message", dependencies=authed)
async def local_mail1_message(account: str, folder: str, uid: int, images: bool = False) -> dict[str, Any]:
    return await _mail1(mail_desk.read, account, folder, uid, images)


@app.post("/osone/local/mail1/act", dependencies=authed)
async def local_mail1_act(req: MailAct) -> dict[str, Any]:
    return await _mail1(mail_desk.act, req.action, req.account, req.folder, req.uid, req.on, req.target)


@app.post("/osone/local/mail1/file", dependencies=authed)
async def local_mail1_file(req: MailFile) -> dict[str, Any]:
    """Puts an attachment into Dokumente/OSone/Mail-1/Anhänge. It is only saved, never opened."""
    return await _mail1(mail_desk.save_file, req.account, req.folder, req.uid, req.n)


@app.get("/osone/local/mail1/draft", dependencies=authed)
async def local_mail1_draft(mode: str, account: str = "", folder: str = "", uid: int = 0) -> dict[str, Any]:
    if mode not in ("new", "reply", "all", "forward"):
        raise HTTPException(400, "unknown mode")
    return await _mail1(mail_desk.draft, mode, account, folder, uid, online=mode != "new")


@app.post("/osone/local/mail1/send", dependencies=authed)
async def local_mail1_send(req: MailOut) -> dict[str, Any]:
    """Sends one mail. Only the button in the window calls this; One has no way to it."""
    return await _mail1(mail_desk.send, req.mail)


@app.get("/osone/local/mail1/settings", dependencies=authed)
async def local_mail1_settings() -> dict[str, Any]:
    return await _mail1(mail_desk.settings, online=False)


@app.get("/osone/local/mail1/preset", dependencies=authed)
def local_mail1_preset(address: str) -> dict[str, Any]:
    return {"ok": True, **mail1.preset(address[:200])}


@app.put("/osone/local/mail1/account", dependencies=authed)
async def local_mail1_account(req: MailAccount) -> dict[str, Any]:
    return await _mail1(mail_desk.save_account, req.account, req.password)


@app.post("/osone/local/mail1/account/test", dependencies=authed)
async def local_mail1_account_test(req: MailAccount) -> dict[str, Any]:
    return await _mail1(mail_desk.test, req.account, req.password)


@app.delete("/osone/local/mail1/account", dependencies=authed)
async def local_mail1_account_remove(id: str) -> dict[str, Any]:  # noqa: A002
    return await _mail1(mail_desk.remove_account, id, online=False)


@app.put("/osone/local/mail1/prefs", dependencies=authed)
def local_mail1_prefs(req: MailPrefs) -> dict[str, Any]:
    return {"ok": True, "prefs": mail_desk.save_prefs(req.model_dump())}


@app.put("/osone/local/mail1/images", dependencies=authed)
async def local_mail1_images(req: Switch) -> dict[str, Any]:
    return await _mail1(mail_desk.remote_images, req.on, online=False)


@app.post("/osone/local/mail1/open", dependencies=authed)
async def local_mail1_open() -> dict[str, Any]:
    return await _mail1(mail_desk.open, online=False)


async def _mail1_seen(got: dict[str, Any]) -> list[dict[str, Any]]:
    """Remembers what the inboxes hold, tells the window how many are unread, and returns what is new."""
    keys = {(m["account"], m["uid"]) for m in got["items"]}
    known = _mail1_checks["known"]
    fresh = [m for m in got["items"] if m["unread"] and known is not None and (m["account"], m["uid"]) not in known]
    _mail1_checks.update(known=(known or set()) | keys, last=time.time(), unread=got["unread"])
    newest = next((m for m in got["items"] if m["unread"]), None)
    await hub.broadcast({"type": "mail1", "unread": got["unread"], "total": got["total"], "checked": got["checked"],
                         "newest": f"{newest['from']} – {newest['subject']}" if newest else ""})  # fmt: skip
    return fresh


async def check_mail1_now(force: bool = False) -> dict[str, Any]:
    """Every minute it is looked whether the time chosen in the settings has passed."""
    prefs = mail_desk.prefs()
    if not mail_desk.configured() or (not force and time.time() - _mail1_checks["last"] < prefs["every"] * 60 - 5):
        return {"ok": False, "new": 0}
    got = await _mail1(mail_desk.list, "", "", 40)
    if not got.get("ok"):
        _mail1_checks["last"] = time.time()  # the next try after the usual time, not every minute
        return {"ok": False, "new": 0}
    fresh = await _mail1_seen(got)
    if fresh and prefs["notify"]:
        await hub.broadcast({"type": "notice", "text": f"MAIL-1: {local_apps.mail_notice(fresh)}"})
    return {"ok": True, "new": len(fresh)}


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
    """A part of OSone reports that it is on the internet, or no longer; the window then shows "Internet"."""
    _online["count"] = max(0, _online["count"] + (1 if req.active else -1))
    await hub.broadcast({"type": "online", "active": _online["count"] > 0})
    return {"ok": True}


# ---- Meine Angaben (4.1.0): everything a person enters about themselves, in one place


class AboutMe(BaseModel):
    name: str = Field(max_length=60)


class CalendarChoice(BaseModel):
    source: str
    url: str = Field(default="", max_length=500)
    user: str = Field(default="", max_length=200)
    password: str = Field(default="", max_length=500)


def _about_me() -> dict[str, Any]:
    return {
        "ok": True,
        "name": str(read_profile().get("name") or ""),
        "place": place_store.get(),
        "photo_folder": str(photo_store.folder()),
        "mail": local_apps.mail_public(mail_store.read()),
        "calendar": calendar_store.public(),
        "vault": vault.state(),
        "texts": text_safe.state_words(),
    }


@app.get("/osone/local/me", dependencies=authed)
async def local_me() -> dict[str, Any]:
    return await asyncio.to_thread(_about_me)


@app.put("/osone/local/me", dependencies=authed)
async def local_me_save(req: AboutMe) -> dict[str, Any]:
    store.patch_profile({"name": " ".join(req.name.split())})
    await hub.broadcast()
    return await asyncio.to_thread(_about_me)


@app.get("/osone/local/me/mail-server", dependencies=authed)
async def local_me_mail_server(address: str) -> dict[str, Any]:
    """The server for an e-mail address: known, or tried at the address's own domain. No login is sent."""
    known = mail1.preset(address[:200])
    domain = address.rpartition("@")[2].strip().lower()
    if not re.fullmatch(r"[\w-]+(\.[\w-]+)+", domain):
        return {"ok": False}
    if domain in mail1.PRESETS or domain == "ionos.de":
        return {"ok": True, "host": known["imap_host"], "port": known["imap_port"], "hint": known["hint"]}
    async with going_online():
        for host in (f"imap.{domain}", f"mail.{domain}"):
            if (await asyncio.to_thread(linecheck.check, host, 993, timeout=5.0))["ok"]:
                return {"ok": True, "host": host, "port": 993, "hint": ""}
    return {"ok": False}


@app.put("/osone/local/me/calendar", dependencies=authed)
async def local_me_calendar(req: CalendarChoice) -> dict[str, Any]:
    """Ubuntu's calendar, or a server of one's own; that one is tried first and kept only when it answers."""
    try:
        if req.source != "server":
            calendar_store.choose("ubuntu")  # the login stays in the vault for the next time
        else:
            kept = await asyncio.to_thread(calendar_store.login)
            same = req.url.strip() == kept.get("url") and req.user.strip() == kept.get("user")
            password = req.password or (kept.get("password", "") if same else "")
            if not (req.url.strip() and req.user.strip() and password):
                return {"ok": False, "message": "Server, Benutzername und Passwort fehlen noch."}
            async with going_online():
                await asyncio.to_thread(calendar_store.connect, req.url, req.user.strip(), password)
    except (caldav.CalendarError, VaultLocked) as exc:
        return {"ok": False, "message": str(exc)}
    _checks.update(calendar_known=None, calendar_until=None)  # another calendar: nothing in it counts as new
    _briefing_kept["view"] = None
    got = await asyncio.to_thread(calendar_store.public)
    names = ", ".join(got["calendars"][:5])
    return {"ok": True, "calendar": got, "message": f"Verbunden: {names}." if got["source"] == "server" else "Die Termine kommen aus dem Kalender von Ubuntu."}


@app.delete("/osone/local/me/calendar", dependencies=authed)
async def local_me_calendar_forget() -> dict[str, Any]:
    try:
        await asyncio.to_thread(calendar_store.forget)
    except VaultLocked as exc:
        return {"ok": False, "message": str(exc)}
    _briefing_kept["view"] = None
    return {"ok": True, "calendar": calendar_store.public(), "message": "Der Zugang zum Kalender-Server ist gelöscht."}


@app.post("/osone/local/me/check", dependencies=authed)
async def local_me_check() -> dict[str, Any]:
    """Which encryption does each provider support, the quantum-safe kind included? No login is sent for it."""
    todo: dict[tuple[str, int, str], str] = {}
    cfg = mail_store.read()
    if cfg["host"] and cfg["user"]:
        todo[(cfg["host"], cfg["port"], "")] = "Post"
    cal = calendar_store.public()
    if cal["url"]:
        at = urlsplit(cal["url"])
        if at.scheme == "https" and at.hostname:
            todo.setdefault((at.hostname, at.port or 443, ""), "Kalender")
    for acc in mail_desk.accounts.all():
        shown = mail1.public(acc)
        for kind in ("imap", "smtp"):
            host, port = str(shown[f"{kind}_host"]), int(shown[f"{kind}_port"] or 0)
            how = shown[f"{kind}_security"]
            start = how == "StartTls" or (how == "Auto" and port in (143, 587, 25))
            if host and port:
                todo.setdefault((host, port, kind if start else ""), f"MAIL-1, {shown['label']}, {'Empfang' if kind == 'imap' else 'Versand'}")
    async with going_online():
        got = await asyncio.gather(*(asyncio.to_thread(linecheck.check, h, p, how) for h, p, how in todo))
    return {"ok": True, "items": [{"name": name, **res} for name, res in zip(todo.values(), got, strict=True)]}


# ---- Die Suche über alles (4.1.0): diary, notes, inbox and memory, without the language model


class FindRequest(BaseModel):
    query: str = Field(max_length=120)


_found: dict[str, Any] = {"ok": True, "query": "", "total": 0, "groups": [], "say": ""}


def _diary_texts() -> list[dict[str, Any]]:
    days = (diary.parse_day(e["date"]) for e in diary_book.entries())
    return [e for d in days if d is not None and (e := diary_book.read(d)) is not None]


@app.get("/osone/local/find", dependencies=authed)
async def local_find_last() -> dict[str, Any]:
    return _found


@app.post("/osone/local/find", dependencies=authed)
async def local_find(req: FindRequest) -> dict[str, Any]:
    """Looks everywhere and shows the page with what was found."""
    query = " ".join(req.query.split()).strip(" .!?\"'„“")
    words = find.terms(query)
    if not words:
        return {"ok": False, "message": "Wonach soll ich suchen?"}

    async def mail() -> dict[str, Any]:
        cfg = mail_store.read()
        if not local_apps.mail_public(cfg)["configured"]:
            return {"ok": True, "items": []}
        async with going_online():
            return await asyncio.to_thread(local_apps.search_inbox, cfg, words)

    days, hanging, letters = await asyncio.gather(asyncio.to_thread(_diary_texts), asyncio.to_thread(notes_book.all), mail())
    _found.clear()
    _found.update(find.search(query, diary=days, notes=hanging, memories=store.list_memories(limit=100000), mail=letters))
    await hub.broadcast({"type": "tab", "tab": "find"})
    return _found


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
    if calendar_store.source() == "server":
        try:
            async with going_online():
                await asyncio.to_thread(calendar_store.fetch)
        except (caldav.CalendarError, VaultLocked) as exc:
            log.warning("calendar server: %s", exc)  # the appointments of the last time stay
    data = await asyncio.to_thread(local_apps.read_calendar, 7)
    now = datetime.now().astimezone()
    text, _checks["calendar_known"] = local_apps.calendar_notice(data["items"], _checks["calendar_known"], now, _checks["calendar_until"])
    # The days this check looked at end here; what lies beyond comes into view later without being new.
    _checks["calendar_until"] = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=7)).isoformat()
    _checks["calendar_last"] = time.time()
    if text:
        await hub.broadcast({"type": "notice", "text": text})
    return {"ok": True, "notice": text}


async def move_logins_in() -> None:
    """4.1.0: the login of an earlier version goes into the vault. If that fails, it stays where it was and works on."""
    try:
        if await asyncio.to_thread(mail_store.move_in):
            log.info("the mail login of an earlier version is in the vault now")
    except Exception as exc:  # noqa: BLE001 - never a reason not to start
        log.warning("the mail login stays in its old place: %s", exc)


_texts: dict[str, Any] = {"in": False}


async def move_texts_in() -> None:
    """5.0.0: memory, lessons, diary and notes of earlier versions are encrypted, each only after its sealed copy was
    read back. While the keyring is locked everything stays as it is and it is tried again a minute later."""

    def work() -> None:
        store.move_memories_in()
        lesson_store.move_in()
        diary_book.move_in()
        notes_book.move_in()

    try:
        await asyncio.to_thread(work)
    except (VaultLocked, OSError, ValueError) as exc:
        if _texts["in"] is not None:
            log.warning("the texts stay as they are for now: %s", exc)
        _texts["in"] = None
        return
    if not _texts["in"]:
        _texts["in"] = True
        await hub.broadcast()


# ---- Erinnerungen und Timer (5.0.0): One says them by herself when their time has come

reminder_book = reminders.Reminders(STATE_DIR)


class ReminderNew(BaseModel):
    text: str = Field(default="", max_length=reminders.MAX_TEXT * 2)
    kind: str = "erinnerung"
    at: str = Field(default="", max_length=40)  # a time of this computer's clock, "2026-12-26T09:00"
    seconds: float | None = Field(default=None, gt=0, le=reminders.MAX_AHEAD)  # or a span from now


async def _reminders_changed() -> None:
    await hub.broadcast({"type": "reminders", "items": await asyncio.to_thread(reminder_book.all)})


@app.get("/osone/local/reminders", dependencies=authed)
async def local_reminders() -> dict[str, Any]:
    return {"ok": True, "items": await asyncio.to_thread(reminder_book.all)}


@app.post("/osone/local/reminders", dependencies=authed)
async def local_reminder_add(req: ReminderNew) -> dict[str, Any]:
    try:
        due = time.time() + req.seconds if req.seconds else datetime.fromisoformat(req.at).timestamp()
    except (ValueError, OverflowError):
        return {"ok": False, "message": "Diese Zeit verstehe ich nicht."}
    try:
        item = await asyncio.to_thread(reminder_book.add, req.text, due, req.kind)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    except OSError as exc:
        return {"ok": False, "message": f"Das konnte ich nicht speichern: {str(exc)[:120]}"}
    await _reminders_changed()
    return {"ok": True, "item": item}


@app.delete("/osone/local/reminders", dependencies=authed)
async def local_reminder_remove(id: str) -> dict[str, Any]:
    gone = await asyncio.to_thread(reminder_book.remove, id[:40])
    await _reminders_changed()
    return {"ok": gone is not None, "item": gone}


@app.post("/osone/local/reminders/claim", dependencies=authed)
async def local_reminders_claim() -> dict[str, Any]:
    """One, while she is in a conversation, takes what is due and says it. `next_in`: seconds until the next one."""
    due = await asyncio.to_thread(reminder_book.claim)
    ahead = [i["due"] for i in await asyncio.to_thread(reminder_book.all) if not i["rung"]]
    return {"ok": True, "items": due, "next_in": max(0.0, min(ahead) - time.time()) if ahead else None}


@app.post("/osone/local/reminders/unclaim", dependencies=authed)
async def local_reminders_unclaim(id: str) -> dict[str, Any]:
    await asyncio.to_thread(reminder_book.unclaim, id[:40])
    return {"ok": True}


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
        asyncio.create_task(move_logins_in()),
        asyncio.create_task(_every(60, 0, move_texts_in)),
        asyncio.create_task(_every(local_apps.MAIL_CHECK_MINUTES * 60, 60, check_mail_now)),
        asyncio.create_task(_every(60, 30, check_mail1_now)),
        asyncio.create_task(_every(local_apps.CALENDAR_CHECK_HOURS * 3600, 20, check_calendar_now)),
        asyncio.create_task(_every(600, 45, daily_backup_now)),
        asyncio.create_task(_every(600, 75, weekly_backup_now)),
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
        self.old = state_dir / "lessons.json"  # readable, before 5.0.0
        self.path = state_dir / "lessons.tresor"

    def list(self) -> list[dict[str, Any]]:
        try:
            raw = text_safe.read(self.path)
        except FileNotFoundError:
            try:
                raw = self.old.read_text(encoding="utf-8")
            except OSError:
                return []
        try:
            return [i for i in json.loads(raw) if isinstance(i, dict) and isinstance(i.get("text"), str)]
        except ValueError:
            return []

    def _write(self, items: list[dict[str, Any]]) -> None:
        text_safe.write(self.path, json.dumps(items, ensure_ascii=False))
        self.old.unlink(missing_ok=True)

    def move_in(self) -> None:
        if self.old.exists():
            self._write(self.list())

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


backup_store = backup.BackupStore(STATE_DIR, text_safe)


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


# Every tab of the window, by the names One may use for it. Value: ("surface", id) or ("extra", id).
TABS: dict[str, tuple[str, str]] = {
    "reden": ("surface", "conversation"),
    "start": ("surface", "home"),
    "tag": ("extra", "day"),
    "tagebuch": ("extra", "diary"),
    "notizen": ("extra", "notes"),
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
    "messages": ("program", "whatsie"),
    # 4.0.0: "Musik" is the page with the MMP-1; Spotify has a name of its own. MAIL-1 stands beside "Post".
    "musik": ("extra", "music"),
    "spotify": ("music", "spotify"),
    "mail1": ("extra", "mail1"),
    "gedaechtnis": ("surface", "memory"),
    "photos": ("surface", "her_computer"),
    "apps": ("surface", "connectors"),
    "office": ("extra", "office"),
    "browser": ("extra", "browser"),
}
TAB_LABELS = {
    "reden": "Reden", "start": "Start", "tag": "Dein Tag", "tagebuch": "Dein Tagebuch", "notizen": "Deine Notizen", "wetter": "Dein Wetter", "schwarm": "Schwarm",
    "karten": "Dein Chat", "post": "Post", "presse": "Meine Presse-Nachrichten", "lieferungen": "Meine Lieferungen", "lieferungen-dhl": "Meine Lieferungen (DHL)", "spiele": "Deine Spiele", "messages": "Deine Messages", "musik": "Meine Musik", "spotify": "Spotify", "mail1": "MAIL-1", "gedaechtnis": "Gedächtnis", "photos": "Deine Photos", "apps": "Apps",
    "office": "Office", "browser": "Browser",
}  # fmt: skip
_TAB_ALIASES = {
    "dein tagebuch": "tagebuch", "mein tagebuch": "tagebuch", "diary": "tagebuch", "journal": "tagebuch",
    "deine notizen": "notizen", "meine notizen": "notizen", "notizzettel": "notizen", "zettel": "notizen",
    "dein tag": "tag", "kalender": "tag", "kalendar": "tag", "termine": "tag", "day": "tag", "calendar": "tag",
    "dein wetter": "wetter", "weather": "wetter", "deine karten": "karten", "chat": "karten", "dein chat": "karten", "mein chat": "karten", "posteingang": "post",
    "mail": "post", "e-mail": "post", "email": "post", "mails": "post", "gedächtnis": "gedaechtnis", "memory": "gedaechtnis",
    "deine photos": "photos", "fotos": "photos", "bilder": "photos", "deine fotos": "photos", "programme": "apps",
    "dokumente": "office", "euro-office": "office", "internet": "browser", "gespräch": "reden", "home": "start",
    "swarm": "schwarm", "deine messages": "messages", "whatsapp": "messages", "whatsie": "messages", "messenger": "messages",
    "meine presse-nachrichten": "presse", "presse-nachrichten": "presse", "meine presse nachrichten": "presse", "presse nachrichten": "presse",
    "pressenachrichten": "presse", "meine pressenachrichten": "presse", "presseschau": "presse", "press": "presse",
    "meine musik": "musik", "deine musik": "musik", "music": "musik", "mmp-1": "musik", "mmp1": "musik", "mail-1": "mail1", "mail 1": "mail1", "mail eins": "mail1",
    "meine lieferungen": "lieferungen", "deine lieferungen": "lieferungen", "lieferung": "lieferungen", "pakete": "lieferungen",
    "meine pakete": "lieferungen", "bestellungen": "lieferungen", "meine bestellungen": "lieferungen", "amazon": "lieferungen",
    "dhl": "lieferungen-dhl", "meine sendungen": "lieferungen-dhl", "sendungen": "lieferungen-dhl",
    "deine spiele": "spiele", "meine spiele": "spiele", "spiel": "spiele", "games": "spiele",
}  # fmt: skip


MESSAGES_MISSING = "Whatsie ist auf diesem Rechner nicht installiert. Einrichten im Terminal: sudo snap install whatsie"


def _tab_names() -> list[str]:
    """The tabs One may name to the person."""
    return list(TAB_LABELS.values())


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
    if kind == "program":
        # "Deine Messages" is a program of its own (Whatsie); the window stays where it is.
        progs = await asyncio.to_thread(program_store.scan)
        hit = next((a for a in progs if target in a["name"].casefold() or target in a["id"].casefold()), None)
        if hit is None:
            return {"ok": False, "tab": key, "label": TAB_LABELS[key], "message": MESSAGES_MISSING}
        started = await asyncio.to_thread(local_apps.start_program, hit["id"])
        return {**started, "tab": key, "label": TAB_LABELS[key]}
    if kind == "music":
        # Spotify is a program of its own on this computer; the window stays where it is.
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
    if key == "notizen":
        hanging = await asyncio.to_thread(notes_book.all)
        if not hanging:
            return 'Deine Notizen is empty. They can say "One, notiere: …" to pin a note.'
        return f"Deine Notizen ({len(hanging)} notes they pinned, newest first):\n" + "\n".join(f"- {n['text']}" for n in hanging[:20])
    if key == "tagebuch":
        entries = await asyncio.to_thread(diary_book.entries)
        if not entries:
            return 'Dein Tagebuch is empty. They can say "One, Tagebuch" and tell you about their day.'
        lines = [f"- {e['day']}: {e['first']}" for e in entries[:12]]
        return f"Dein Tagebuch ({len(entries)} entries, written by you from what they told you), newest first:\n" + "\n".join(lines)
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
        return "Dein Chat shows this very conversation as text."
    if key == "browser":
        return "Browser: you cannot see the page that is open there; use read_page with an address to read a page."
    if key == "mail1":
        if not mail_desk.configured():
            return "MAIL-1: no mailbox is set up yet. They enter it in Einstellungen, MAIL-1."
        if not mail_desk.prefs()["read_aloud"]:
            return "MAIL-1 is open. They do not want you to read this mail out: say only that it is open."
        box = await _mail1(mail_desk.list, "", "", 12)
        if not box.get("ok"):
            return f"MAIL-1: {box.get('message', 'the mailboxes could not be read')}"
        lines = [f"- {'UNREAD ' if m['unread'] else ''}{_day_label(m['date'])} from {m['from']}: {m['subject']}" for m in box["items"]]
        return f"MAIL-1, all inboxes, unread: {box['unread']}. You cannot write, send or delete here, only they can. Newest first:\n" + ("\n".join(lines) or "empty")
    if key == "musik":
        now = await asyncio.to_thread(music_desk.status)
        if not now["installed"]:
            return f"Meine Musik: {mmp1.MISSING}"
        found = await asyncio.to_thread(music_desk.library, "recent")
        newest = ", ".join(f"{a['album']} ({a['artist']})" for a in (found.get("albums") or [])[:8])
        playing = f"Right now ({now['state']}): {now['artist']} – {now['title']}." if now["title"] else "Nothing is playing right now."
        return f"Meine Musik, the library of the MMP-1 with {found.get('total', 0)} titles. {playing} Added last: {newest or 'nothing yet'}"
    if key == "spotify":
        now = await asyncio.to_thread(local_apps.music_status)
        playing = " – ".join(str(now.get(k)) for k in ("artist", "title") if now.get(k))
        return "Spotify opens the Spotify program on this computer. " + (f"Right now: {playing}." if playing else "Nothing is playing right now.")
    if key == "messages":
        return "Deine Messages opens the program Whatsie (WhatsApp) in its own window. You cannot read or send messages there."
    if key in ("lieferungen", "lieferungen-dhl"):
        return (
            "Meine Lieferungen shows the person's own pages at Amazon (Meine Bestellungen) and DHL (Meine Sendungen). "
            "You cannot read these pages: OSone only displays them. Say so and offer to open the tab."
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


BRIEFING_PART_SECONDS = 20.0  # one part that hangs must not hold back the others


async def _briefing_part(work: Any) -> dict[str, Any] | None:
    """One part of the overview (mailbox, weather, press), or None when it failed or took too long."""
    try:
        got = await asyncio.wait_for(work, BRIEFING_PART_SECONDS)
    except (asyncio.TimeoutError, OSError, ValueError) as exc:
        log.info("briefing: a part did not answer: %s", type(exc).__name__)
        return None
    return got if isinstance(got, dict) else None


BRIEFING_KEEP_SECONDS = 60.0  # the board and One's words within a minute are the same overview
_briefing_kept: dict[str, Any] = {"at": 0.0, "view": None}


@app.get("/osone/local/briefing", dependencies=authed)
async def local_briefing(refresh: bool = False) -> dict[str, Any]:
    """Der Tagesüberblick for the "Dein Tag" board and for "Was liegt an?": today's appointments, the unread
    mail, the weather and the first headlines, with the sentences One says (put together without a model).
    Reads only; goes online for the mailbox, the weather and the press. Kept for a minute, so what One says
    is what the board shows; `refresh=1` (the "Aktualisieren" button) reads anew at once."""
    kept = _briefing_kept["view"]
    if kept is not None and not refresh and time.time() - _briefing_kept["at"] < BRIEFING_KEEP_SECONDS:
        return kept
    calendar = await asyncio.to_thread(local_apps.read_calendar, 7)
    async with going_online():
        mail, forecast, news = await asyncio.gather(
            _briefing_part(asyncio.to_thread(local_apps.fetch_inbox, mail_store.read(), 12)),
            _briefing_part(asyncio.to_thread(weather.weather, place_store, "")),
            _briefing_part(asyncio.to_thread(press_desk.refresh, False)),
        )
    view = briefing.compose(now=datetime.now(), calendar=calendar, mail=mail, weather=forecast, press=news)
    _briefing_kept.update(at=time.time(), view=view)
    return view


# ---- Dein Tagebuch (2.7.0): one file per day, encrypted since 5.0.0, in Dokumente/OSone/Tagebuch, saved only after a yes

diary_book = diary.Diary(lambda: office.documents_dir() / "Tagebuch", STATE_DIR, text_safe)


class DiaryEntry(BaseModel):
    date: str = Field(max_length=10)
    text: str = Field(max_length=diary.MAX_TEXT)


class DiaryDraft(BaseModel):
    text: str = Field(max_length=diary.MAX_TEXT)
    told: str = Field(default="", max_length=diary.MAX_TOLD)


class DiaryKeep(BaseModel):
    text: str = Field(default="", max_length=diary.MAX_TEXT)  # the draft as changed in the window; "" keeps it as it is


def _diary_day(value: str) -> Any:
    day = diary.parse_day(value)
    if day is None:
        raise HTTPException(400, "Das ist kein Tag.")
    return day


def _photo_of_day(day: Any) -> str:
    """The picture of that day out of the photo folder (its path there), or "" — the picture is never copied."""
    found = local_apps.list_photos(photo_store.folder())
    return diary.photo_of(day, found.get("items") or []) if found.get("ok") else ""


@app.get("/osone/local/diary", dependencies=authed)
async def local_diary() -> dict[str, Any]:
    """Every entry (newest first, with its beginning) and the draft that waits for a yes."""
    entries = await asyncio.to_thread(diary_book.entries)
    return {"ok": True, "folder": str(diary_book.folder()), "today": datetime.now().date().isoformat(), "entries": entries, "draft": diary_book.draft()}


@app.get("/osone/local/diary/entry", dependencies=authed)
async def local_diary_entry(date: str) -> dict[str, Any]:
    entry = await asyncio.to_thread(diary_book.read, _diary_day(date))
    if entry is None:
        return {"ok": False, "message": "Für diesen Tag gibt es keinen Eintrag."}
    return {"ok": True, "entry": entry}


@app.put("/osone/local/diary/entry", dependencies=authed)
async def local_diary_change(req: DiaryEntry) -> dict[str, Any]:
    """Change an entry by hand ("Ändern"). What was told and the picture stay."""
    try:
        entry = await asyncio.to_thread(diary_book.save, _diary_day(req.date), req.text)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    except OSError as exc:
        return {"ok": False, "message": f"Der Eintrag konnte nicht gespeichert werden: {str(exc)[:120]}"}
    return {"ok": True, "entry": entry}


@app.delete("/osone/local/diary/entry", dependencies=authed)
async def local_diary_delete(date: str) -> dict[str, Any]:
    """Remove one day's entry for good. Only the window's "Löschen" (asked twice there) calls this."""
    return {"ok": await asyncio.to_thread(diary_book.delete, _diary_day(date))}


@app.get("/osone/local/diary/lookback", dependencies=authed)
async def local_diary_lookback() -> dict[str, Any]:
    """The note on "Dein Tag": the entry of a year ago, else of a month ago, else of a week ago."""
    note = await asyncio.to_thread(diary_book.lookback, datetime.now().date())
    return {"ok": True, "note": note}


@app.post("/osone/local/diary/draft", dependencies=authed)
async def local_diary_draft(req: DiaryDraft) -> dict[str, Any]:
    """What One wrote from what she was told. It is shown and waits; nothing is saved yet."""
    try:
        draft = diary_book.set_draft(datetime.now().date(), req.text, req.told)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    await hub.broadcast({"type": "tab", "tab": "diary"})
    return {"ok": True, "draft": draft}


@app.delete("/osone/local/diary/draft", dependencies=authed)
def local_diary_draft_drop() -> dict[str, Any]:
    diary_book.clear_draft()
    return {"ok": True}


@app.post("/osone/local/diary/draft/keep", dependencies=authed)
async def local_diary_draft_keep(req: DiaryKeep) -> dict[str, Any]:
    """The yes: the draft becomes the entry of its day (added to what that day already holds)."""
    draft = diary_book.draft()
    if draft is None:
        return {"ok": False, "message": "Es gibt keinen Entwurf."}
    day = _diary_day(draft["date"])
    try:
        photo = await asyncio.to_thread(_photo_of_day, day)
        entry = await asyncio.to_thread(lambda: diary_book.save(day, req.text.strip() or draft["text"], draft["told"], photo, add=True))
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    except OSError as exc:
        return {"ok": False, "message": f"Der Eintrag konnte nicht gespeichert werden: {str(exc)[:120]}"}
    diary_book.clear_draft()
    return {"ok": True, "entry": entry, "folder": str(diary_book.folder())}


# ---- Deine Notizen (2.8.0): short notes in Dokumente/OSone/Notizen.tresor, hanging until they are taken off

notes_book = notes.Notes(lambda: office.documents_dir() / "Notizen.md", text_safe)


# ---- Schlüssel und Wochensicherung (6.2.1)

weekly_store = weekly.Weekly(STATE_DIR, text_safe, diary_book, notes_book, backup_store)
_weekly_said = {"missing": False}


class KeyAsked(BaseModel):
    id: str = Field(max_length=20)


class KeyText(BaseModel):
    text: str = Field(min_length=1, max_length=400)


class WeeklyDrive(BaseModel):
    drive: str = Field(default="", max_length=400)


class WeeklyId(BaseModel):
    id: str = Field(max_length=60)


def _key_text(which: str) -> str:
    """One key as it is shown; "" when there is none (yet)."""
    if which in ("texte", "angaben"):
        box = text_safe if which == "texte" else vault
        ident = box.own_ident()
        return keys.as_text(which, ident, box.key_of(ident)) if ident else ""
    if which == "dienste":
        return CLIENT_TOKEN
    if which == "office":
        return office_store.secret()
    if which == "ton":
        name, secret = os.environ.get("LIVEKIT_API_KEY", ""), os.environ.get("LIVEKIT_API_SECRET", "")
        return f"{name} / {secret}" if name else ""
    return ""


def _keys_overview() -> dict[str, Any]:
    """Which keys there are and where they lie. Never a key itself."""
    return {
        "ok": True,
        "texts_in_file": text_safe.key_file.exists(),
        "login_in_file": vault.key_file.exists(),
        "login": bool(vault.own_ident()),
    }


@app.get("/osone/local/keys", dependencies=authed)
async def local_keys() -> dict[str, Any]:
    return await asyncio.to_thread(_keys_overview)


@app.post("/osone/local/keys/show", dependencies=authed)
async def local_key_show(req: KeyAsked) -> dict[str, Any]:
    value = await asyncio.to_thread(_key_text, req.id)
    return {"ok": True, "value": value} if value else {"ok": False, "message": "Diesen Schlüssel gibt es hier noch nicht."}


@app.post("/osone/local/keys/insert", dependencies=authed)
async def local_key_insert(req: KeyText) -> dict[str, Any]:
    def work() -> int:
        kind, ident, key = keys.parse(req.text)
        if kind == "texte":
            return keys.insert(text_safe, ident, key, [(f, "text") for f in weekly_store.sealed_files()])
        return keys.insert(vault, ident, key, [(vault.path, "angaben")])

    try:
        opened = await asyncio.to_thread(work)
    except keys.KeyProblem as exc:
        return {"ok": False, "message": str(exc)}
    except OSError as exc:
        log.warning("the key could not be kept: %s", exc)
        return {"ok": False, "message": "Der Schlüssel ließ sich nicht speichern."}
    await hub.broadcast()
    return {"ok": True, "message": "Eingesetzt. Er passt zu deinen Dateien." if opened else "Eingesetzt. Dateien, die dazu gehören, habe ich noch nicht gefunden."}


@app.get("/osone/local/weekly", dependencies=authed)
async def local_weekly() -> dict[str, Any]:
    return {"ok": True, **await asyncio.to_thread(weekly_store.overview)}


async def _weekly(job: Any, words: Any) -> dict[str, Any]:
    try:
        got = await asyncio.to_thread(job)
    except backup.BackupError as exc:  # the window shows the reason
        return {"ok": False, "message": str(exc)}
    return {"ok": True, "message": words(got), **await asyncio.to_thread(weekly_store.overview)}


@app.put("/osone/local/weekly", dependencies=authed)
async def local_weekly_drive(req: WeeklyDrive) -> dict[str, Any]:
    return await _weekly(lambda: weekly_store.choose(req.drive), lambda _: "Gespeichert." if req.drive else "Die Wochensicherung ist aus.")


@app.post("/osone/local/weekly", dependencies=authed)
async def local_weekly_make() -> dict[str, Any]:
    return await _weekly(weekly_store.create, lambda _: "Gesichert.")


@app.post("/osone/local/weekly/restore", dependencies=authed)
async def local_weekly_restore(req: WeeklyId) -> dict[str, Any]:
    done = await _weekly(
        lambda: weekly_store.restore(req.id),
        lambda n: f"Zurückgeholt: Tagebuch {n['days']}, Notizen {n['notes']}, Gedächtnis {n['entries']}." if any(n.values()) else "Hier fehlt nichts aus dieser Sicherung.",
    )
    await hub.broadcast()
    return done


async def weekly_backup_now() -> None:
    """Once a week, as soon as the drive is there. While it is not, the window says so once."""
    if not await asyncio.to_thread(weekly_store.due):
        return
    now = await asyncio.to_thread(weekly_store.overview)
    if not now["connected"]:
        if not _weekly_said["missing"]:
            _weekly_said["missing"] = True
            await hub.broadcast({"type": "notice", "text": f"Die Wochensicherung ist fällig. Steck bitte „{now['name']}“ an."})
        return
    _weekly_said["missing"] = False
    try:
        await asyncio.to_thread(weekly_store.create)
    except backup.BackupError as exc:
        log.warning("weekly backup failed: %s", exc)


class NoteText(BaseModel):
    text: str = Field(max_length=notes.MAX_TEXT * 2)


class NoteWords(BaseModel):
    words: str = Field(max_length=200)


@app.get("/osone/local/notes", dependencies=authed)
async def local_notes() -> dict[str, Any]:
    return {"ok": True, "file": str(notes_book.file()), "notes": await asyncio.to_thread(notes_book.all)}


@app.post("/osone/local/notes", dependencies=authed)
async def local_notes_add(req: NoteText) -> dict[str, Any]:
    try:
        note = await asyncio.to_thread(notes_book.add, req.text)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    except OSError as exc:
        return {"ok": False, "message": f"Die Notiz konnte nicht gespeichert werden: {str(exc)[:120]}"}
    return {"ok": True, "note": note}


@app.delete("/osone/local/notes", dependencies=authed)
async def local_notes_remove(id: str) -> dict[str, Any]:
    gone = await asyncio.to_thread(notes_book.remove, id[:40])
    return {"ok": gone is not None, "note": gone}


@app.post("/osone/local/notes/take", dependencies=authed)
async def local_notes_take(req: NoteWords) -> dict[str, Any]:
    """Take off the note that fits spoken words ("Milch"). When several fit, none is taken off and they are
    returned, so One can ask which one."""
    found = await asyncio.to_thread(notes_book.find, req.words)
    if len(found) != 1:
        return {"ok": False, "found": found}
    gone = await asyncio.to_thread(notes_book.remove, found[0]["id"])
    return {"ok": gone is not None, "note": gone, "found": found}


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
    """Kept for older windows: Jürgen is the only voice (2.0.1), anything else is refused."""
    try:
        voice_store.set(req.engine.strip(), req.voice.strip())
    except ValueError:
        raise HTTPException(400, "Diese Stimme gibt es nicht.") from None
    await asyncio.to_thread(voice_quality.pocket_call, "warm", 60)
    return {**await asyncio.to_thread(voice_quality.overview, voice_store), "speak": output_store.speak()}


@app.get("/osone/local/voice/sample", dependencies=authed)
async def local_voice_sample(voice: str = "pocket") -> Response:
    data = await asyncio.to_thread(voice_quality.sample, voice)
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


class SiteRequest(BaseModel):
    name: str = Field(max_length=200)


@app.post("/osone/local/site", dependencies=authed)
async def local_site(req: SiteRequest) -> dict[str, Any]:
    """"One, öffne Spiegel" (2.8.0): put the site with that name into the app's browser, without asking.

    An address ("wetter.com") is opened as it is. A name is looked up with a web search: the front page of the
    site that carries the name, else the first result. When the search finds nothing, the browser shows the
    search for the name instead, and the answer says so (`how`: address, site, result or search)."""
    name = " ".join(req.name.split())
    if not name:
        raise HTTPException(400, "Es fehlt der Name der Seite.")
    how = "address"
    target = local_apps.browser_target("", name) if re.fullmatch(r"(https?://)?[\w.-]+\.[a-zA-Z]{2,}(/\S*)?", name) else None
    if target is None:
        async with going_online():
            found = await asyncio.to_thread(web.find_site, name)
        if found.get("ok"):
            target = local_apps.browser_target("", str(found["url"]))
            how = "site" if found.get("own") else "result"
        if target is None:
            target, how = local_apps.browser_target(name, ""), "search"
    if target is None:
        raise HTTPException(400, "Nur Web-Adressen (http/https) oder Namen von Seiten.")
    await hub.broadcast({"type": "browser", "url": target})
    return {"ok": True, "url": target, "host": urlsplit(target).hostname or "", "how": how}


# ------------------------------------------------------------------ LiveKit / Fish tokens


class TokenRequest(BaseModel):
    name: str | None = None


@app.post("/osone/token", dependencies=authed)
def token(req: TokenRequest) -> dict[str, Any]:
    url, key, secret = (os.environ.get(k, "") for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"))
    if not (url and key and secret):
        raise HTTPException(503, "LiveKit is not configured (LIVEKIT_URL / LIVEKIT_API_KEY / LIVEKIT_API_SECRET)")
    if req.name and req.name.strip():
        store.patch_profile({"name": req.name.strip()})
    room = f"osone-{uuid.uuid4().hex[:8]}"
    jwt = (
        api.AccessToken(key, secret)
        .with_identity("user")
        .with_name(read_profile()["name"] or "user")
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .with_room_config(api.RoomConfiguration(agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME)]))
        .to_jwt()
    )
    return {"url": url, "token": jwt, "room": room}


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


async def _execute_inbox_action(action: str, payload: dict[str, Any]) -> dict[str, Any]:
    if action in ("open_inbox", "refresh"):
        # The mailbox set up under Apps (IMAP, read-only) fills the Post screen.
        if local_apps.mail_public(mail_store.read())["configured"]:
            res = await _fetch_local_inbox(12, show=True)
            if res.get("ok"):
                return {"ok": True, "reply": f"Hier ist dein Posteingang: {len(res['items'])} Nachrichten, {res['unread']} ungelesen."}
            await hub.set_surface("inbox_cascade")
            return {"ok": False, "reply": str(res.get("message") or "Das Postfach konnte nicht gelesen werden.")}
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
    "made_just_now": "deinen Chat",
    "connectors": "die Apps",
    "memory": "das Gedächtnis",
}


async def _dispatch_matched(target: str, action: str, payload: dict[str, Any], phrase: str = "") -> dict[str, Any]:
    if target == "local" and action == "files":
        res = await asyncio.to_thread(local_apps.open_files)
        return {"matched": True, "target": target, "action": action, "result": res, "reply": res["message"]}

    if target == "surface":
        await hub.set_surface(action)
        return {"matched": True, "target": target, "action": action, "reply": f"Ich zeige {SURFACE_NAMES_DE.get(action, action.replace('_', ' '))}."}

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


# ------------------------------------------------------------------ UI Director & Run Sync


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
    source: str = "cua"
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
    if pa.source == "memory" and req.choice == "forget":
        deleted = store.forget_memory(memory_id=pa.meta.get("memory_id"), query=pa.meta.get("query"))
        await hub.broadcast()
        reply = "Es ist weg, wirklich weg." if deleted else "Dazu habe ich nichts gefunden."
    elif pa.source == "inbox" and req.choice == "confirm_trash":
        nums = pa.meta.get("numbers") or []
        gmail_ids = pa.meta.get("gmail_ids") or []
        store.update_inbox_status(nums, "trashed")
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
    """Consume a one-time server-verified human approval token (used by tools that act for the person)."""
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
    await hub.broadcast()
    return {"ok": True, "deleted": deleted}


# ------------------------------------------------------------------ Connectors (the table on this computer)


@app.get("/osone/connectors", dependencies=authed)
def list_connectors() -> dict[str, Any]:
    return {"items": store.list_connectors()}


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


# ------------------------------------------------------------------ Activity log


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
    """A call to the Cua driver on the user's computer; mutations are gated behind a `computer` PendingAction."""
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
