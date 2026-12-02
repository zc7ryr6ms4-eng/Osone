"""Hermes plugin: osone_claude — hand a task to the user's own Claude Code CLI on this computer.

Security controls (server-enforced, never trusted to model booleans):
- EVERY run needs the user's OK. The first call only creates a PendingAction on the orchestrator;
  the user answers it by voice ("Mach das" / "Lass es") or by tapping the same pill.
- The run then needs the server-minted, one-time `approval_id` (`/osone/approvals/{id}/verify`),
  and the approval is bound to the exact prompt + folder that was shown: a different task with
  the same approval is rejected.
- Claude Code is started in print mode without any permission-bypass flag, so its own permission
  rules stay in force, inside a folder under the user's home.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SOURCE = "claude"
MAX_PROMPT_CHARS = 8000
MAX_OUTPUT_CHARS = 6000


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


def _resolve_folder(raw: str) -> Path | None:
    """Folder Claude Code runs in: the user's home or something below it. None when outside."""
    home = Path.home().resolve()
    target = (home / raw[2:] if raw.startswith("~/") else Path(raw or home)).expanduser().resolve()
    if target != home and home not in target.parents:
        return None
    return target if target.is_dir() else None


def _digest(prompt: str, folder: Path) -> str:
    return hashlib.sha256(f"{folder}\n{prompt}".encode()).hexdigest()


def _run_claude(prompt: str, folder: Path) -> dict[str, Any]:
    binary = shutil.which(os.environ.get("OSONE_CLAUDE_BIN", "claude"))
    if not binary:
        return {"ok": False, "error": "Claude Code is not installed on this computer (no `claude` command found)."}
    timeout_s = float(os.environ.get("OSONE_CLAUDE_TIMEOUT_S", "600"))
    try:
        proc = subprocess.run(  # noqa: S603 - argument list, no shell
            [binary, "-p", prompt, "--output-format", "json"],
            cwd=folder,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Claude Code did not finish within {timeout_s:.0f} seconds and was stopped."}
    except OSError as exc:
        return {"ok": False, "error": f"Could not start Claude Code: {exc}"}
    out = proc.stdout.strip()
    result: Any = out
    try:
        parsed = json.loads(out)
        if isinstance(parsed, dict) and "result" in parsed:
            result = parsed["result"]
    except ValueError:
        pass
    if proc.returncode != 0:
        return {"ok": False, "exit_code": proc.returncode, "error": (proc.stderr.strip() or str(result))[:MAX_OUTPUT_CHARS]}
    return {"ok": True, "folder": str(folder), "result": str(result)[:MAX_OUTPUT_CHARS]}


def handle_claude(args: dict[str, Any], **_kwargs: Any) -> str:
    prompt = str(args.get("prompt") or "").strip()
    description = str(args.get("description") or "").strip()
    if not prompt or not description:
        return json.dumps({"ok": False, "error": "Both `prompt` and `description` are required."})
    if len(prompt) > MAX_PROMPT_CHARS:
        return json.dumps({"ok": False, "error": f"Prompt is longer than {MAX_PROMPT_CHARS} characters."})
    folder = _resolve_folder(str(args.get("folder") or ""))
    if folder is None:
        return json.dumps({"ok": False, "error": "`folder` must be an existing folder inside the user's home."})
    digest = _digest(prompt, folder)

    approval_id = str(args.get("approval_id") or "").strip()
    if not approval_id:
        pa = _orch(
            "POST",
            "/osone/approvals",
            {
                "source": SOURCE,
                "title": f"Claude: {description[:90]}",
                "summaryLines": [f"Aufgabe: {prompt[:220]}", f"Ordner: {folder}"],
                "stakes": "computer",
                "options": [
                    {"phrase": "Mach das", "choice": "allow"},
                    {"phrase": "Lass es", "choice": "deny"},
                ],
                "meta": {"digest": digest},
            },
        )
        if not pa.get("id"):
            return json.dumps({"ok": False, "error": "Could not ask the user for approval.", "detail": pa})
        return json.dumps(
            {
                "ok": False,
                "requires_approval": True,
                "approval_id": pa["id"],
                "next": "Tell the user in one sentence what Claude would do and wait for their spoken OK. "
                "Only after they said yes, call osone_claude again with the same prompt, folder and this approval_id.",
            }
        )

    verified = _orch("POST", f"/osone/approvals/{approval_id}/verify", {"expected_source": SOURCE})
    if not verified.get("approved"):
        return json.dumps({"ok": False, "error": "The user has not approved this, or the approval expired or was already used."})
    if (verified.get("meta") or {}).get("digest") != digest:
        return json.dumps({"ok": False, "error": "This approval was given for a different task. Ask again for this one."})
    return json.dumps(_run_claude(prompt, folder))


def register(ctx: Any) -> None:
    ctx.register_tool(
        name="osone_claude",
        toolset="osone",
        description="Hand a task to the user's own Claude Code on this computer (coding, files, terminal work). "
        "EVERY run needs the user's spoken OK first: call once without approval_id to ask, then again with it.",
        schema={
            "name": "osone_claude",
            "description": "Run one task in the user's Claude Code CLI after their explicit approval.",
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "The full task for Claude Code, self-contained."},
                    "description": {"type": "string", "description": "One plain sentence shown and read to the user for approval."},
                    "folder": {"type": "string", "description": "Folder to work in, inside the user's home (default: home)."},
                    "approval_id": {"type": "string", "description": "The id returned by the first call, once the user said yes."},
                },
                "required": ["prompt", "description"],
            },
        },
        handler=handle_claude,
    )
