"""The local brain: One answers from an Ollama server on this computer."""

from __future__ import annotations

import asyncio
import json

import httpx
from osone_voice.brain import Brain, BrainSettings, local_request


def settings(**kw):
    return BrainSettings(**kw)


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


async def collect(brain, history, note=None):
    return [t async for t in brain.stream(history, note)]


def brain_with(handler) -> Brain:
    brain = Brain(settings(local_url="http://127.0.0.1:11434", local_model="test-model"))
    brain._local_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return brain


def test_request_shape_keeps_persona_first_and_note_last():
    body = local_request(settings(), "PERSONA", [{"role": "user", "content": "Hallo"}], "NOTE")
    assert body["stream"] is True and body["think"] is False
    assert [m["role"] for m in body["messages"]] == ["system", "user", "system"]
    assert body["messages"][0]["content"] == "PERSONA" and body["messages"][-1]["content"] == "NOTE"
    # 1.3.0: a context of 8192 is asked for, because 4096 left no room for the answer; see BrainSettings.local_ctx.
    assert body["options"]["num_ctx"] == 8192 and body["options"]["num_predict"] == settings().local_max_tokens
    assert "num_ctx" not in local_request(settings(local_ctx=0), "P", [], None)["options"]  # 0: Ollama's own default
    assert local_request(settings(local_ctx=4096), "P", [], None)["options"]["num_ctx"] == 4096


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


def test_says_so_in_german_when_the_model_is_unreachable_or_fails():
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    out = run(collect(brain_with(refuse), [{"role": "user", "content": "Hallo"}]))
    assert out == ["Ich erreiche mein lokales Sprachmodell gerade nicht."]

    out = run(collect(brain_with(lambda r: httpx.Response(404, text="model not found")), [{"role": "user", "content": "Hallo"}]))
    assert out == ["Mein lokales Sprachmodell antwortet nicht richtig. Ist es geladen?"]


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


def test_warm_up_asks_for_one_token_with_the_same_persona_and_options_as_a_real_turn(monkeypatch):
    """2.0.0: the model is loaded and reads the fixed persona before the first question. The request must
    begin exactly like a real one (same model, same context size, same persona), or Ollama would read it all again."""
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, text=json.dumps({"message": {"role": "assistant", "content": "H"}, "done": True}) + "\n")

    monkeypatch.delenv("OSONE_WARM_UP", raising=False)
    brain = brain_with(handler)
    assert run(brain.warm_up()) is True
    run(collect(brain, [{"role": "user", "content": "Hallo"}]))
    warm, real = bodies
    assert warm["model"] == real["model"] and warm["keep_alive"] == real["keep_alive"] and warm["think"] is False
    assert warm["messages"] == [real["messages"][0]]  # the persona, word for word, and nothing after it
    assert warm["options"]["num_predict"] == 1 and warm["stream"] is False
    assert {k: v for k, v in warm["options"].items() if k != "num_predict"} == {k: v for k, v in real["options"].items() if k != "num_predict"}


def test_warm_up_never_raises_and_can_be_switched_off(monkeypatch):
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    assert run(brain_with(refuse).warm_up()) is False
    assert run(brain_with(lambda r: httpx.Response(404, text="model not found")).warm_up()) is False
    monkeypatch.setenv("OSONE_WARM_UP", "0")
    asked = []
    assert run(brain_with(lambda r: asked.append(r) or httpx.Response(200, text="{}")).warm_up()) is False and asked == []


def test_what_the_model_writes_next_to_a_lookup_is_not_part_of_the_answer():
    """2.0.0, seen with qwen3.5:4b: "Ich schaue mir den Kalender an und lese dir vor …" came before the lookup and
    was spoken together with the real answer. One speaks only once the whole answer is there, so that text is
    dropped, the model is not told it had said anything, and a length stop in that round does not shorten the answer."""
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        if len(bodies) == 1:
            call = {"function": {"name": "read_tab", "arguments": {"tab": "tag"}}}
            line = {"message": {"role": "assistant", "content": "Ich schaue kurz in den Kalender und", "tool_calls": [call]}, "done": True, "done_reason": "length"}
        else:
            line = {"message": {"role": "assistant", "content": "Um halb zehn hast du den Zahnarzt."}, "done": True, "done_reason": "stop"}
        return httpx.Response(200, text=json.dumps(line) + "\n")

    brain = brain_with(handler)

    async def lookup(name, args):
        return "Dein Tag, heute: 09:30 Zahnarzt."

    brain.lookup = lookup
    out = "".join(run(collect(brain, [{"role": "user", "content": "Was steht heute an?"}])))
    assert out == "Um halb zehn hast du den Zahnarzt." and brain.cut_off is False
    second = bodies[1]["messages"][-1]["content"]
    assert "09:30 Zahnarzt" in second and "already said" not in second and "Ich schaue kurz" not in second


def test_only_the_program_says_where_something_was_looked_up():
    """2.0.0, seen in the test run: after an answer with "Nachgeschlagen bei Wikipedia." in the conversation, a small
    model ended its answer to "Danke, das war nett." with the same words, although nothing had been looked up."""
    brain = brain_with(lambda r: httpx.Response(200, text="{}"))
    assert brain.finish("Gern geschehen. Nachgeschlagen bei Wikipedia.") == "Gern geschehen."
    assert brain.finish("Gern. Im Internet konnte ich das gerade nicht prüfen. Bis gleich.") == "Gern. Bis gleich."
    # After a real check the program still names the source itself, once, and from what the search found.
    brain._checked = "Results:\n1. Kölner Dom\n   157 Meter.\n   https://de.wikipedia.org/wiki/K%C3%B6lner_Dom"
    assert brain.finish("Er ist 157 Meter hoch. Nachgeschlagen bei Erfunden.") == "Er ist 157 Meter hoch. Nachgeschlagen bei Wikipedia."
