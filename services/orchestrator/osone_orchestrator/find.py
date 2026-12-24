"""Die Suche über alles (4.1.0): one word, looked for in the diary, the notes, the mailbox and the memory.

Without the language model: what is found is what stands there. The sentence One says is put together here, and it holds
nothing that a stranger wrote (no sender, no subject): those stand only on the page.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

MAX_EACH = 20
CATEGORIES = {"people": "Menschen", "places": "Orte", "things_you_love": "Was du liebst", "things_that_hurt": "Was wehtut", "promises": "Versprechen"}
_MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def terms(query: str) -> list[str]:
    return [w for w in re.findall(r"[\w@.+-]+", query.casefold()) if len(w.strip(".-+")) >= 2][:6]


def fits(text: str, words: list[str]) -> bool:
    low = text.casefold()
    return bool(words) and all(w in low for w in words)


def spoken_day(iso: str, today: datetime | None = None) -> str:
    try:
        d = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    year = "" if d.year == (today or datetime.now()).year else f" {d.year}"
    return f"{d.day}. {_MONTHS[d.month - 1]}{year}"


def extract(text: str, words: list[str], limit: int = 200) -> str:
    """The sentence the first word stands in, shortened around it."""
    flat = " ".join(text.split())
    parts = re.findall(r"[^.!?…]+[.!?…]*", flat) or [flat]
    hit = next((p.strip() for p in parts if words and words[0] in p.casefold()), flat)
    if len(hit) <= limit:
        return hit
    at = max(0, hit.casefold().find(words[0]) - limit // 2)
    return ("…" if at else "") + hit[at : at + limit].strip() + "…"


def search(query: str, *, diary: list[dict[str, Any]], notes: list[dict[str, Any]], memories: list[dict[str, Any]], mail: dict[str, Any]) -> dict[str, Any]:
    words = terms(query)
    groups: list[dict[str, Any]] = []

    def group(key: str, title: str, rows: list[dict[str, str]], message: str = "") -> None:
        groups.append({"key": key, "title": title, "items": rows[:MAX_EACH], "count": len(rows), "message": message})

    days = [e for e in diary if fits(f"{e.get('text', '')} {e.get('told', '')}", words)]
    group("tagebuch", "Tagebuch", [
        {"at": e["date"], "label": spoken_day(e["date"]), "text": extract(e["text"] if words[0] in e["text"].casefold() else e.get("told", ""), words)} for e in days
    ])  # fmt: skip
    group("notizen", "Notizen", [{"at": n["at"], "label": spoken_day(n["at"]) or "Notiz", "text": n["text"]} for n in notes if fits(n["text"], words)])
    group("post", "Post", [
        {"at": m["date"], "label": spoken_day(m["date"]), "text": f"{m['from']}: {m['subject']}"} for m in mail.get("items") or []
    ], "" if mail.get("ok") else str(mail.get("message") or ""))  # fmt: skip
    group("gedaechtnis", "Gedächtnis", [
        {"at": "", "label": CATEGORIES.get(m.get("category", ""), "Eintrag"), "text": " ".join(filter(None, (m.get("summary"), m.get("detail"))))}
        for m in memories if fits(f"{m.get('summary', '')} {m.get('detail', '')}", words)
    ])  # fmt: skip
    total = sum(g["count"] for g in groups)
    return {"ok": True, "query": query, "total": total, "groups": groups, "say": say(query, groups, total)}


def _count(n: int, one: str, many: str) -> str:
    return f"eine {one}" if n == 1 else f"{n} {many}"


def say(query: str, groups: list[dict[str, Any]], total: int) -> str:
    by = {g["key"]: g for g in groups}
    unread = " Deine Post konnte ich dabei nicht durchsuchen." if by["post"]["message"] else ""
    if not total:
        return f"Zu „{query}“ habe ich nichts gefunden.{unread}"
    where = [
        text
        for key, text in (
            ("tagebuch", "im Tagebuch"),
            ("notizen", "in den Notizen"),
            ("post", "in der Post"),
            ("gedaechtnis", "im Gedächtnis"),
        )
        if by[key]["count"]
    ]
    places = where[0] if len(where) == 1 else ", ".join(where[:-1]) + " und " + where[-1]
    out = f"Zu „{query}“ habe ich {_count(total, 'Stelle', 'Stellen')} gefunden, {places}."
    own = sorted((r for k in ("tagebuch", "notizen") for r in by[k]["items"] if r["at"]), key=lambda r: r["at"], reverse=True)
    if own:
        text = own[0]["text"].rstrip(" .")
        out += f" Zuletzt hast du am {own[0]['label']} geschrieben: {text}."
    return out + unread
