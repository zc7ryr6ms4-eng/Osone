"""The local brain: One answers from an Ollama server on this computer."""

from __future__ import annotations

import asyncio
import json

import httpx
from osone_voice.brain import Brain, BrainSettings, local_request


def settings(**kw):
    return BrainSettings(model="unused", effort="low", fallbacks=False, provider="local", **kw)


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


async def collect(brain, history, note=None):
    return [t async for t in brain.stream(history, note)]


def brain_with(handler) -> Brain:
    brain = Brain("drama3", settings(local_url="http://127.0.0.1:11434", local_model="test-model"))
    brain._local_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return brain


def test_request_shape_keeps_persona_first_and_note_last():
    body = local_request(settings(), "PERSONA", [{"role": "user", "content": "Hallo"}], "NOTE")
    assert body["stream"] is True and body["think"] is False
    assert [m["role"] for m in body["messages"]] == ["system", "user", "system"]
    assert body["messages"][0]["content"] == "PERSONA" and body["messages"][-1]["content"] == "NOTE"
    # The context size is left to Ollama unless one is set (OSONE_LOCAL_LLM_CTX); see BrainSettings.local_ctx.
    assert "num_ctx" not in body["options"] and body["options"]["num_predict"] == settings().local_max_tokens
    assert local_request(settings(local_ctx=8192), "P", [], None)["options"]["num_ctx"] == 8192


def test_streams_words_from_the_local_server_only():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        lines = [
            {"message": {"role": "assistant", "content": "Hallo, "}, "done": False},
            {"message": {"role": "assistant", "content": "ich bin da."}, "done": False},
            {"message": {"role": "assistant", "content": ""}, "done": True},
        ]
        return httpx.Response(200, text="\n".join(json.dumps(x) for x in lines) + "\n")

    brain = brain_with(handler)
    out = run(collect(brain, [{"role": "user", "content": "Bist du da?"}], note="Sei kurz."))
    assert "".join(out) == "Hallo, ich bin da."
    assert seen["url"] == "http://127.0.0.1:11434/api/chat"
    assert seen["body"]["model"] == "test-model"
    assert "bracketed stage directions" in seen["body"]["messages"][0]["content"]
    assert seen["body"]["messages"][-1] == {"role": "system", "content": "Sei kurz."}
    assert brain._client is None  # no cloud client exists in local mode


def test_says_so_in_german_when_the_model_is_unreachable_or_fails():
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    out = run(collect(brain_with(refuse), [{"role": "user", "content": "Hallo"}]))
    assert out == ["Ich erreiche mein lokales Sprachmodell gerade nicht."]

    out = run(collect(brain_with(lambda r: httpx.Response(404, text="model not found")), [{"role": "user", "content": "Hallo"}]))
    assert out == ["Mein lokales Sprachmodell antwortet nicht richtig. Ist es geladen?"]


def test_switching_between_local_and_online(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    brain = Brain("drama3", settings(local_model="test-model"))
    assert brain.settings.is_local and brain._client is None

    # online chosen in Einstellungen, but no key yet: she says so instead of failing
    brain.configure(provider="claude", claude_model="claude-sonnet-5-5", api_key="")
    assert not brain.settings.is_local
    out = run(collect(brain, [{"role": "user", "content": "Hallo"}]))
    assert out == ["Für die Online-KI fehlt der API-Schlüssel. Trag ihn bitte in den Einstellungen ein."]
    assert brain._client is None

    # with a key the online client is prepared for that model
    brain.configure(provider="claude", claude_model="claude-haiku-5-5", api_key="sk-ant-test")
    assert brain.settings.model == "claude-haiku-5-5" and brain._api_key == "sk-ant-test"

    # and back to local: no online client is kept
    brain.configure(provider="local")
    assert brain.settings.is_local and brain._client is None
    assert brain.settings.local_model == "test-model"


def test_the_local_model_looks_something_up_and_answers_from_it():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if len(bodies) == 1:
            lines = [
                {"message": {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "web_search", "arguments": {"query": "Kölner Dom Höhe"}}}]}, "done": False},
                {"message": {"role": "assistant", "content": ""}, "done": True},
            ]
        else:
            lines = [{"message": {"role": "assistant", "content": "Er ist 157 Meter hoch."}, "done": True}]
        return httpx.Response(200, text="\n".join(json.dumps(x) for x in lines) + "\n")

    brain = brain_with(handler)
    asked = []

    async def lookup(name, args):
        asked.append((name, args))
        return "1. Kölner Dom\n   157 Meter hoch\n   https://de.wikipedia.org/wiki/K"

    brain.lookup = lookup
    out = run(collect(brain, [{"role": "user", "content": "Wie hoch ist der Kölner Dom?"}], note="Sei kurz."))
    assert "".join(out) == "Er ist 157 Meter hoch."
    assert asked == [("web_search", {"query": "Kölner Dom Höhe"})]
    assert [t["function"]["name"] for t in bodies[0]["tools"]] == ["web_search", "read_page", "weather", "read_tab", "remember"]
    last = bodies[1]["messages"][-1]["content"]
    assert last.startswith("Sei kurz.") and "157 Meter hoch" in last and "done this yourself" in last


def test_a_local_model_without_tools_still_answers():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "tools" in body:
            return httpx.Response(400, text='{"error":"this model does not support tools"}')
        return httpx.Response(200, text=json.dumps({"message": {"role": "assistant", "content": "Hallo."}, "done": True}) + "\n")

    brain = brain_with(handler)

    async def lookup(name, args):
        raise AssertionError("must not be called")

    brain.lookup = lookup
    assert "".join(run(collect(brain, [{"role": "user", "content": "Hallo"}]))) == "Hallo."
    assert "".join(run(collect(brain, [{"role": "user", "content": "Hallo"}]))) == "Hallo."
    assert ["tools" in b for b in bodies] == [True, False, False]  # asked once, then never again


def test_lookups_end_after_three_rounds():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "tools" in body:
            line = {"message": {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "web_search", "arguments": '{"query": "x"}'}}]}, "done": True}
        else:
            line = {"message": {"role": "assistant", "content": "Ich habe nichts gefunden."}, "done": True}
        return httpx.Response(200, text=json.dumps(line) + "\n")

    brain = brain_with(handler)

    async def lookup(name, args):
        assert args == {"query": "x"}  # arguments given as text are read too
        return "nichts"

    brain.lookup = lookup
    assert "".join(run(collect(brain, [{"role": "user", "content": "Such x"}]))) == "Ich habe nichts gefunden."
    assert ["tools" in b for b in bodies] == [True, True, True, False]


def test_another_local_model_chosen_in_the_settings_is_used_from_the_next_turn():
    """1.0.1: e.g. qwen3.5:9b from the person's own Ollama instead of the model the installer set up."""
    asked: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append((f"{request.url.scheme}://{request.url.host}:{request.url.port}", json.loads(request.content)["model"]))
        return httpx.Response(200, text=json.dumps({"message": {"role": "assistant", "content": "Hallo."}, "done": True}) + "\n")

    brain = Brain("drama3", BrainSettings(model="unused", effort="low", fallbacks=False, provider="local", local_model="qwen3.5:4b", local_url="http://127.0.0.1:11435"))
    brain._local_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    brain._no_local_tools = True

    async def turn():
        return "".join([t async for t in brain.stream([{"role": "user", "content": "Hallo"}])])

    assert asyncio.run(turn()) == "Hallo."
    brain.configure(provider="local", local_model="qwen3.5:9b", local_url="http://127.0.0.1:11434/")
    assert brain.settings.local_model == "qwen3.5:9b" and brain._no_local_tools is False
    assert asyncio.run(turn()) == "Hallo."
    assert asked == [("http://127.0.0.1:11435", "qwen3.5:4b"), ("http://127.0.0.1:11434", "qwen3.5:9b")]
    # Settings that name no local model leave the one in use alone.
    brain.configure(provider="local")
    assert brain.settings.local_model == "qwen3.5:9b" and brain.settings.local_url == "http://127.0.0.1:11434"
