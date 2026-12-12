"""1.5.0: Muse von Meta. Off until switched on; the helper, the question and what Muse may ask of OSone.

No test talks to Meta or needs the package osone-muse: a helper, a status script and a `musegadget` made for
the test stand in for them (OSONE_MUSE_* point at them, and nothing is started through pkexec or sg).
"""

from __future__ import annotations

import importlib
import json
import os
import stat
import time
from pathlib import Path

import pytest

from osone_orchestrator import muse

GOOD_TOKEN = "mgst_" + "a" * 42 + "A"  # the shape of a token; not a real one


def _script(path: Path, body: str) -> Path:
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """A computer with the package osone-muse: helper, status script, musegadget and inbox, all made up."""
    box = tmp_path / "muse"
    box.mkdir()
    (box / "inbox").mkdir()
    state = box / "state.json"
    state.write_text('{"set_up":false,"token":false,"paired":false,"ble_name":"","token_hint":"","problem":""}')
    _script(
        box / "helper",
        f"""echo "$1" >> {box}/helper.log
case "$1" in
  setup) read token; echo "$token" > {box}/token.seen
         if [ -e {box}/fail ]; then echo "error: no Bluetooth adapter" >&2; exit 1; fi
         echo '{{"set_up":true,"token":true,"paired":false,"ble_name":"MuseGadget4F21A0","token_hint":"ab12","problem":""}}' > {state}
         cp {box}/cli.src {box}/musegadget; chmod +x {box}/musegadget; echo "Muse ist eingerichtet." ;;
  pair)  echo '{{"set_up":true,"token":true,"paired":true,"ble_name":"MuseGadget4F21A0","token_hint":"ab12","problem":""}}' > {state} ;;
  remove) rm -f {box}/musegadget; echo '{{"set_up":false,"token":false,"paired":false,"ble_name":"","token_hint":"","problem":""}}' > {state}; echo "Muse ist von diesem Rechner entfernt." ;;
esac
""",
    )
    _script(box / "status", f"cat {state}\n")
    _script(
        box / "cli.src",
        f"""echo "$@" >> {box}/cli.log
cat > {box}/question.seen
if [ -e {box}/late ]; then exit 3; fi
if [ -e {box}/down ]; then echo "Could not reach the musegadget service: [Errno 2]" >&2; exit 1; fi
echo "Mehl, Hackfleisch, Tomaten."
""",
    )
    _script(box / "systemctl", f'echo "$@" >> {box}/systemctl.log\n[ "$1" = is-active ] && [ ! -e {box}/running ] && exit 3\n[ "$1" = start ] && touch {box}/running\n[ "$1" = stop ] && rm -f {box}/running\nexit 0\n')
    monkeypatch.setenv("OSONE_MUSE_HELPER", str(box / "helper"))
    monkeypatch.setenv("OSONE_MUSE_STATUS", str(box / "status"))
    monkeypatch.setenv("OSONE_MUSE_CLI", str(box / "musegadget"))
    monkeypatch.setenv("OSONE_MUSE_INBOX", str(box / "inbox"))
    monkeypatch.setenv("OSONE_MUSE_SNAPSHOT", str(box / "snapshot.json"))
    monkeypatch.setenv("OSONE_MUSE_ROOT", "")
    monkeypatch.setenv("OSONE_MUSE_SG", "0")
    monkeypatch.setenv("OSONE_MUSE_SYSTEMCTL", str(box / "systemctl"))
    return box


@pytest.fixture
def desk(tmp_path, fake):
    return muse.Muse(muse.MuseStore(tmp_path / "state"))


def _log(box: Path, name: str) -> list[str]:
    path = box / name
    return path.read_text().splitlines() if path.exists() else []


# ------------------------------------------------------------------ off by default


def test_muse_is_off_until_it_is_switched_on(desk, fake):
    state = desk.status()
    assert state["package"] is True
    assert state["enabled"] is False and state["service"] is False and state["paired"] is False
    # Off means nothing was asked of root and nothing was started.
    assert _log(fake, "helper.log") == [] and _log(fake, "systemctl.log") == []
    assert desk.ask("Bist du da?")["ok"] is False
    assert _log(fake, "cli.log") == []


def test_without_the_package_the_switch_stays_off(tmp_path, monkeypatch):
    monkeypatch.setenv("OSONE_MUSE_HELPER", str(tmp_path / "nothing"))
    monkeypatch.setenv("OSONE_MUSE_STATUS", str(tmp_path / "nothing-either"))
    desk = muse.Muse(muse.MuseStore(tmp_path / "state"))
    result = desk.switch(True)
    assert result["ok"] is False and result["enabled"] is False and result["package"] is False
    assert "osone-muse fehlt" in result["message"]
    assert desk.store.read()["enabled"] is False


def test_a_switch_saved_as_on_counts_for_nothing_once_the_package_is_gone(tmp_path, monkeypatch):
    store = muse.MuseStore(tmp_path / "state")
    store.patch(enabled=True)
    monkeypatch.setenv("OSONE_MUSE_HELPER", str(tmp_path / "nothing"))
    monkeypatch.setenv("OSONE_MUSE_STATUS", str(tmp_path / "nothing-either"))
    assert muse.Muse(store).status()["enabled"] is False


# ------------------------------------------------------------------ setting up, pairing, removing


def test_setup_hands_the_token_to_the_helper_and_keeps_none_itself(desk, fake, tmp_path):
    result = desk.setup(GOOD_TOKEN)
    assert result["ok"] is True and result["set_up"] is True and result["enabled"] is True
    assert result["ble_name"] == "MuseGadget4F21A0"
    assert (fake / "token.seen").read_text().strip() == GOOD_TOKEN
    # The token is in no file of OSone and in nothing the window is told.
    assert GOOD_TOKEN not in (tmp_path / "state" / "muse.json").read_text()
    assert GOOD_TOKEN not in json.dumps(result)


def test_a_token_of_the_wrong_shape_never_reaches_the_helper(desk, fake):
    for bad in ("mgst_short", "sk-ant-" + "a" * 43, GOOD_TOKEN + "x", "mgst_" + "a" * 42 + "B"):
        result = desk.setup(bad)
        assert result["ok"] is False and "kein gültiges SDK-Token" in result["message"]
    assert _log(fake, "helper.log") == []


def test_a_failed_setup_says_why_and_leaves_muse_off(desk, fake):
    (fake / "fail").touch()
    result = desk.setup(GOOD_TOKEN)
    assert result["ok"] is False and result["enabled"] is False
    assert "no Bluetooth adapter" in result["message"]


def test_pairing_starts_the_service_and_removing_stops_everything(desk, fake):
    desk.setup(GOOD_TOKEN)
    paired = desk.pair()
    assert paired["ok"] is True and paired["paired"] is True and paired["service"] is True
    assert any(line.startswith("start") for line in _log(fake, "systemctl.log"))
    desk.store.add_chat("du", "Hallo")
    gone = desk.remove()
    assert gone["ok"] is True and gone["enabled"] is False and gone["set_up"] is False and gone["service"] is False
    assert desk.store.read()["chat"] == []
    assert _log(fake, "helper.log") == ["setup", "pair", "remove"]


def test_switching_off_stops_the_service_and_removes_nothing(desk, fake):
    desk.setup(GOOD_TOKEN)
    desk.pair()
    off = desk.switch(False)
    assert off["enabled"] is False and off["service"] is False
    assert not (fake / "running").exists()
    assert (fake / "musegadget").exists()  # still set up: switching on again needs no password
    on = desk.switch(True)
    assert on["enabled"] is True and on["service"] is True and on["paired"] is True


def test_without_a_way_to_ask_root_the_state_left_behind_still_counts(desk, fake, monkeypatch):
    desk.setup(GOOD_TOKEN)
    desk.pair()
    (fake / "snapshot.json").write_text((fake / "state.json").read_text())  # what the helper leaves after a step
    monkeypatch.setenv("OSONE_MUSE_ROOT", "/bin/false")  # pkexec refuses: no password window in this session
    desk._root_state = (0.0, {})
    state = desk.status(fresh=True)
    assert state["set_up"] is True and state["paired"] is True and state["ble_name"] == "MuseGadget4F21A0"
    refused, said = desk._helper("pair")
    assert refused is False and said  # and a step that needs root says that it did not happen


def test_a_closed_password_window_names_the_way_through_the_terminal(desk, fake, tmp_path, monkeypatch):
    closed = tmp_path / "pkexec"
    closed.write_text("#!/bin/sh\nexit 126\n")
    closed.chmod(0o755)
    monkeypatch.setenv("OSONE_MUSE_ROOT", str(closed))
    result = desk.setup(GOOD_TOKEN)
    assert result["ok"] is False and result["enabled"] is False
    assert "Abgebrochen" in result["message"] and "sudo" in result["message"] and "setup" in result["message"]


def test_two_steps_do_not_run_at_once(desk):
    desk._busy = "pair"
    ok, said = desk._helper("setup")
    assert ok is False and "läuft schon" in said


# ------------------------------------------------------------------ Frag Muse


def test_a_question_goes_to_the_side_chat_and_the_answer_is_kept(desk, fake):
    desk.setup(GOOD_TOKEN)
    result = desk.ask("  Schreib mir eine   Einkaufsliste für Lasagne. ")
    assert result == {"ok": True, "reply": "Mehl, Hackfleisch, Tomaten.", "late": False}
    assert (fake / "question.seen").read_text() == "Schreib mir eine Einkaufsliste für Lasagne."
    args = _log(fake, "cli.log")[-1].split()
    assert args[0] == "send-user-msg" and args[1] == "--session-id" and args[-1] == "-"
    assert args[2] == desk.store.session_id()  # one side chat, the same every time
    chat = desk.store.read()["chat"]
    assert [c["who"] for c in chat] == ["du", "muse"] and chat[1]["text"] == "Mehl, Hackfleisch, Tomaten."


def test_a_late_answer_and_an_unreachable_service_are_said_plainly(desk, fake):
    desk.setup(GOOD_TOKEN)
    (fake / "late").touch()
    late = desk.ask("Dauert das lange?")
    assert late["ok"] is False and late["late"] is True and "Muse-App" in late["message"]
    (fake / "late").unlink()
    (fake / "down").touch()
    down = desk.ask("Bist du da?")
    assert down["ok"] is False and "nicht erreichbar" in down["message"]
    # What the real service says while it is not paired (seen on the test computer).
    (fake / "musegadget").write_text("#!/bin/sh\ncat >/dev/null\necho 'Not delivered: not connected to the Muse' >&2\nexit 1\n")
    unpaired = desk.ask("Bist du da?")
    assert unpaired["ok"] is False and "nicht verbunden" in unpaired["message"]


def test_only_the_last_questions_are_kept(desk, fake):
    desk.setup(GOOD_TOKEN)
    for n in range(muse.CHAT_KEPT + 6):
        desk.store.add_chat("du", f"Frage {n}")
    chat = desk.store.read()["chat"]
    assert len(chat) == muse.CHAT_KEPT and chat[-1]["text"] == f"Frage {muse.CHAT_KEPT + 5}"


# ------------------------------------------------------------------ what Muse may ask of OSone


def _leave(box: Path, note: object, age: float = 0.0) -> Path:
    path = box / "inbox" / f"{time.time_ns():020d}.json"
    path.write_text(json.dumps(note) if not isinstance(note, str) else note)
    if age:
        old = time.time() - age
        os.utime(path, (old, old))
    return path


TABS = {"wetter", "post", "muse"}


def test_nothing_muse_asks_is_done_while_muse_is_off(desk, fake):
    _leave(fake, {"cmd": "tab", "tab": "wetter"})
    assert desk.take_inbox(TABS) == []


def test_muse_may_open_a_tab_or_show_a_line_and_nothing_else(desk, fake):
    desk.store.patch(enabled=True)
    _leave(fake, {"cmd": "tab", "tab": "wetter"})
    assert desk.take_inbox(TABS) == [{"cmd": "tab", "tab": "wetter"}]
    for refused in (
        {"cmd": "tab", "tab": "einstellungen"},  # not a tab of the window
        {"cmd": "run", "text": "rm -rf ~"},  # no such request
        {"cmd": "notice", "text": "   "},
        ["cmd", "tab"],
        "{not json",
    ):
        _leave(fake, refused)
        desk._inbox_last = 0.0  # not held back for coming too soon: refused for what it is
        assert desk.take_inbox(TABS) == []
    _leave(fake, {"cmd": "notice", "text": "Dein  Paket ist da. " + "x" * 400})
    desk._inbox_last = 0.0
    shown = desk.take_inbox(TABS)
    assert shown[0]["cmd"] == "notice" and shown[0]["text"].startswith("Dein Paket ist da.") and len(shown[0]["text"]) == 200


def test_old_requests_and_bursts_are_not_played_back(desk, fake):
    desk.store.patch(enabled=True)
    _leave(fake, {"cmd": "notice", "text": "von gestern"}, age=300)
    assert desk.take_inbox(TABS) == []  # OSone was closed when Muse asked
    for n in range(5):
        _leave(fake, {"cmd": "notice", "text": f"Zeile {n}"})
    burst = desk.take_inbox(TABS)
    assert burst == [{"cmd": "notice", "text": "Zeile 4"}]
    _leave(fake, {"cmd": "notice", "text": "gleich danach"})
    assert desk.take_inbox(TABS) == []  # too soon after the last one


# ------------------------------------------------------------------ the window's side (HTTP)


@pytest.fixture
def client(tmp_path, monkeypatch, fake):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "devkey")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "devsecret-devsecret-devsecret-devsecret")
    monkeypatch.setenv("JEV_TRANSPORT", "mock")
    monkeypatch.setenv("HERMES_API_URL", "")
    monkeypatch.setenv("OSONE_REGULAR_CHECKS", "0")
    monkeypatch.setenv("OSONE_OFFICE_AUTOSTART", "0")
    import osone_orchestrator.app as app_module

    app_module = importlib.reload(app_module)
    return TestClient(app_module.app, headers={"Authorization": "Bearer test-token"}), app_module


def test_the_window_sees_muse_off_and_cannot_open_its_tab(client):
    http, _ = client
    state = http.get("/osone/local/muse").json()
    assert state["enabled"] is False and state["package"] is True and state["chat"] == []
    opened = http.post("/osone/local/tab", json={"tab": "muse"}).json()
    assert opened["ok"] is False and "Muse ist aus" in opened["message"]
    asked = http.post("/osone/local/muse/ask", json={"text": "Hallo"}).json()
    assert asked["ok"] is False and "Muse ist aus" in asked["message"]


def test_muse_needs_the_client_token_like_everything_else(client):
    http, app_module = client
    from fastapi.testclient import TestClient

    bare = TestClient(app_module.app)
    assert bare.get("/osone/local/muse").status_code in (401, 403)
    assert bare.post("/osone/local/muse/ask", json={"text": "Hallo"}).status_code in (401, 403)


def test_switching_on_asking_and_switching_off_through_the_window(client, fake):
    http, app_module = client
    assert http.post("/osone/local/muse/setup", json={"token": "falsch"}).json()["started"] is False
    app_module.muse_desk.setup(GOOD_TOKEN)  # what the started step does
    state = http.get("/osone/local/muse", params={"fresh": True}).json()
    assert state["enabled"] is True and state["set_up"] is True and state["ble_name"] == "MuseGadget4F21A0"
    assert http.post("/osone/local/tab", json={"tab": "muse"}).json()["ok"] is True
    answer = http.post("/osone/local/muse/ask", json={"text": "Einkaufsliste für Lasagne?"}).json()
    assert answer["ok"] is True and answer["reply"] == "Mehl, Hackfleisch, Tomaten."
    assert [c["who"] for c in http.get("/osone/local/muse").json()["chat"]] == ["du", "muse"]
    off = http.put("/osone/local/muse", json={"enabled": False}).json()
    assert off["enabled"] is False
    assert http.post("/osone/local/tab", json={"tab": "muse"}).json()["ok"] is False
    assert http.delete("/osone/local/muse/chat").json()["ok"] is True
    assert http.get("/osone/local/muse").json()["chat"] == []


def test_one_is_told_what_the_muse_tab_is(client):
    http, app_module = client
    off = http.get("/osone/local/tab/read", params={"tab": "muse"}).json()
    assert off["ok"] is True and "switched off" in off["text"]
    app_module.muse_desk.setup(GOOD_TOKEN)
    on = http.get("/osone/local/tab/read", params={"tab": "muse"}).json()
    assert "not you" in on["text"] and "Frag Muse" in on["text"]
