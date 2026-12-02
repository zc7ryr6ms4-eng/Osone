"""osone_claude: no run without a matching, user-given approval."""

from __future__ import annotations

import importlib.util
import json
import stat
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[3] / "hermes" / "plugins" / "osone_claude" / "__init__.py"


@pytest.fixture
def plugin(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("osone_claude_plugin", PLUGIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    home = tmp_path / "home"
    (home / "project").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))

    marker = tmp_path / "ran.txt"
    fake = tmp_path / "claude"
    fake.write_text(f'#!/bin/sh\necho "$PWD|$2" >> "{marker}"\necho \'{{"result": "done"}}\'\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("OSONE_CLAUDE_BIN", str(fake))

    state = {"pending": {}, "approved": {}, "n": 0}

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

    monkeypatch.setattr(mod, "_orch", fake_orch)

    def approve(pid):
        state["approved"][pid] = state["pending"].pop(pid)

    return mod, approve, marker


def call(mod, **args):
    return json.loads(mod.handle_claude(args))


def test_first_call_only_asks(plugin):
    mod, _approve, marker = plugin
    res = call(mod, prompt="list files", description="List your files", folder="~/project")
    assert res["requires_approval"] and res["approval_id"]
    assert not marker.exists()


def test_runs_after_user_approval_and_only_once(plugin):
    mod, approve, marker = plugin
    args = {"prompt": "list files", "description": "List your files", "folder": "~/project"}
    pid = call(mod, **args)["approval_id"]
    approve(pid)
    res = call(mod, **args, approval_id=pid)
    assert res == {"ok": True, "folder": str(Path.home() / "project"), "result": "done"}
    assert marker.read_text().strip().endswith("project|list files")
    again = call(mod, **args, approval_id=pid)
    assert not again["ok"]
    assert len(marker.read_text().splitlines()) == 1


def test_unapproved_or_invented_id_does_not_run(plugin):
    mod, _approve, marker = plugin
    args = {"prompt": "list files", "description": "List your files"}
    pid = call(mod, **args)["approval_id"]
    assert not call(mod, **args, approval_id=pid)["ok"]
    assert not call(mod, **args, approval_id="pa_made_up")["ok"]
    assert not marker.exists()


def test_approval_is_bound_to_the_task_shown(plugin):
    mod, approve, marker = plugin
    pid = call(mod, prompt="list files", description="List your files")["approval_id"]
    approve(pid)
    res = call(mod, prompt="delete everything", description="List your files", approval_id=pid)
    assert not res["ok"] and "different task" in res["error"]
    assert not marker.exists()


def test_folder_outside_home_is_refused(plugin):
    mod, _approve, marker = plugin
    assert not call(mod, prompt="x", description="y", folder="/etc")["ok"]
    assert not call(mod, prompt="x", description="y", folder="~/../..")["ok"]
    assert not marker.exists()
