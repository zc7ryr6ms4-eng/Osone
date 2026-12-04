"""Claude online: a request the API turns down as malformed is repeated in the plain form."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import anthropic
import httpx

from osone_voice.brain import Brain, BrainSettings


class FakeStream:
    def __init__(self, words: list[str]) -> None:
        self._words = words

    async def __aenter__(self) -> FakeStream:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    @property
    def text_stream(self):
        async def gen():
            for w in self._words:
                yield w

        return gen()

    async def get_final_message(self):
        return SimpleNamespace(stop_reason="end_turn", usage=SimpleNamespace(input_tokens=1, output_tokens=1))


def bad_request() -> anthropic.BadRequestError:
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return anthropic.BadRequestError("thinking: unknown type", response=httpx.Response(400, request=req), body=None)


class FakeClient:
    def __init__(self) -> None:
        self.full: list[dict] = []
        self.plain: list[dict] = []
        outer = self

        class Beta:
            def stream(self, **kwargs):
                outer.full.append(kwargs)
                raise bad_request()

        class Plain:
            def stream(self, **kwargs):
                outer.plain.append(kwargs)
                return FakeStream(["Hallo ", "du."])

        self.beta = SimpleNamespace(messages=Beta())
        self.messages = Plain()


def collect(brain: Brain, note: str | None = None) -> str:
    async def run() -> str:
        return "".join([t async for t in brain.stream([{"role": "user", "content": "Hallo One"}], note, "Er heißt Tom.")])

    return asyncio.run(run())


def test_malformed_full_request_falls_back_to_plain_and_stays_there():
    brain = Brain("drama3", BrainSettings(model="claude-sonnet-5-5", effort="low", fallbacks=True, provider="claude"))
    client = FakeClient()
    brain._client = client  # type: ignore[assignment]

    assert collect(brain, "Sei kurz.") == "Hallo du."
    assert len(client.full) == 1 and len(client.plain) == 1
    sent = client.plain[0]
    assert set(sent) == {"model", "max_tokens", "system", "messages"}
    assert all(m["role"] in ("user", "assistant") for m in sent["messages"])
    assert "Er heißt Tom." in sent["system"][-1]["text"] and "Sei kurz." in sent["system"][-1]["text"]

    assert collect(brain) == "Hallo du."
    assert len(client.full) == 1 and len(client.plain) == 2  # the full form is not tried again


def test_new_settings_try_the_full_form_again():
    brain = Brain("drama3", BrainSettings(model="claude-sonnet-5-5", effort="low", fallbacks=True, provider="claude"))
    brain._plain = True
    brain.configure(provider="claude", claude_model="claude-haiku-5-5", api_key="k")
    assert brain._plain is False


def test_unknown_model_is_tried_in_the_plain_form_before_giving_up():
    brain = Brain("drama3", BrainSettings(model="claude-sonnet-5-5", effort="low", fallbacks=True, provider="claude"))
    client = FakeClient()
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")

    def not_found(**kwargs):
        client.full.append(kwargs)
        raise anthropic.NotFoundError("model: not found", response=httpx.Response(404, request=req), body=None)

    client.beta.messages.stream = not_found
    brain._client = client  # type: ignore[assignment]
    assert collect(brain) == "Hallo du."

    def plain_not_found(**kwargs):
        raise anthropic.NotFoundError("model: not found", response=httpx.Response(404, request=req), body=None)

    client.messages.stream = plain_not_found
    assert "claude-sonnet-5-5 gibt es für diesen Schlüssel nicht" in collect(brain)


class ToolStream(FakeStream):
    def __init__(self, words: list[str], calls: list[tuple[str, dict]]) -> None:
        super().__init__(words)
        self._calls = calls

    async def get_final_message(self):
        content = [SimpleNamespace(type="tool_use", name=n, input=a, id=f"tu_{i}") for i, (n, a) in enumerate(self._calls)]
        return SimpleNamespace(
            stop_reason="tool_use" if content else "end_turn", content=content, usage=SimpleNamespace(input_tokens=1, output_tokens=1)
        )


def lookup_brain(replies, *, full_ok: bool = True):
    """A brain whose Claude answers with `replies` in turn; returns (brain, requests seen, lookups made)."""
    brain = Brain("drama3", BrainSettings(model="claude-sonnet-5-5", effort="low", fallbacks=True, provider="claude"))
    seen: list[tuple[str, dict]] = []
    queue = list(replies)

    def make(form):
        def stream(**kwargs):
            seen.append((form, kwargs))
            if form == "full" and not full_ok:
                raise bad_request()
            reply = queue.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply

        return SimpleNamespace(stream=stream)

    brain._client = SimpleNamespace(beta=SimpleNamespace(messages=make("full")), messages=make("plain"))  # type: ignore[assignment]
    asked: list[tuple[str, dict]] = []

    async def lookup(name, args):
        asked.append((name, args))
        return "1. Kölner Dom\n   157 Meter hoch\n   https://de.wikipedia.org/wiki/K"

    brain.lookup = lookup
    return brain, seen, asked


def test_claude_looks_something_up_and_answers_from_it():
    brain, seen, asked = lookup_brain(
        [ToolStream(["Moment, ich schaue nach. "], [("web_search", {"query": "Kölner Dom Höhe"})]), ToolStream(["Er ist 157 Meter hoch."], [])]
    )
    assert collect(brain, "Sei kurz.") == "Moment, ich schaue nach. Er ist 157 Meter hoch."
    assert asked == [("web_search", {"query": "Kölner Dom Höhe"})]
    assert [form for form, _ in seen] == ["full", "full"]
    first, second = seen[0][1], seen[1][1]
    assert [t["name"] for t in first["tools"]] == ["web_search", "read_page", "weather", "read_tab", "open_tab", "start_program", "remember", "change_memory", "learn", "forget_memory"]
    assert first["tools"][0]["input_schema"]["required"] == ["query"]
    # The second request has the same shape as the first; what was found travels in the note.
    assert [m["role"] for m in second["messages"]] == [m["role"] for m in first["messages"]]
    note = second["messages"][-1]["content"]
    assert "157 Meter hoch" in note and "Sei kurz." in note and 'already said aloud: "Moment, ich schaue nach."' in note
    assert all(m["role"] != "assistant" or isinstance(m["content"], str) for m in second["messages"])


def test_lookups_work_in_the_plain_form_too_and_are_dropped_if_the_api_refuses_them():
    brain, seen, asked = lookup_brain(
        [ToolStream([], [("read_page", {"url": "https://example.org"})]), ToolStream(["Da steht es."], [])], full_ok=False
    )
    assert collect(brain) == "Da steht es."
    assert [form for form, _ in seen] == ["full", "plain", "plain"] and asked == [("read_page", {"url": "https://example.org"})]
    assert "tools" in seen[1][1] and "157 Meter hoch" in seen[2][1]["system"][-1]["text"]

    brain, seen, asked = lookup_brain([bad_request(), ToolStream(["Hallo du."], [])], full_ok=False)
    assert collect(brain) == "Hallo du."
    assert [("tools" in k) for _, k in seen] == [True, True, False] and brain._no_tools is True and asked == []


def test_a_failing_lookup_is_told_to_claude_and_does_not_end_the_turn():
    brain, seen, _ = lookup_brain([ToolStream([], [("web_search", {"query": "x"})]), ToolStream(["Ich habe nichts gefunden."], [])])

    async def broken(name, args):
        raise RuntimeError("offline")

    brain.lookup = broken
    assert collect(brain) == "Ich habe nichts gefunden."
    assert "This lookup failed." in seen[1][1]["messages"][-1]["content"]


def test_claude_saves_a_fact_to_memory_once():
    from osone_voice.one import OneAgent

    class Orch:
        def __init__(self) -> None:
            self.saved: list[tuple[str, str]] = []

        async def memories(self):
            return [{"summary": s, "category": c} for s, c in self.saved]

        async def remember(self, summary, category):
            self.saved.append((summary, category))
            return True

        async def local(self, method, path, *, json=None, params=None):
            return {"ok": True}

    agent = OneAgent.__new__(OneAgent)
    agent._orch = Orch()

    async def quiet(text):
        return None

    agent._doing = quiet
    first = asyncio.run(agent._lookup("remember", {"fact": "Meine Schwester heißt Anna."}))
    again = asyncio.run(agent._lookup("remember", {"fact": "meine Schwester heißt Anna"}))
    assert first == 'Saved to your memory: "Meine Schwester heißt Anna".' and "Already in your memory" in again
    assert agent._orch.saved == [("Meine Schwester heißt Anna", "people")]
    assert "empty" in asyncio.run(agent._lookup("remember", {"fact": " "}))

    brain, seen, _ = lookup_brain([ToolStream(["Das merke ich mir. "], [("remember", {"fact": "Ich trinke Tee."})]), ToolStream(["Tee also."], [])])
    brain.lookup = agent._lookup
    assert collect(brain) == "Das merke ich mir. Tee also."
    assert agent._orch.saved[-1] == ("Ich trinke Tee", "things_you_love")
    assert 'Saved to your memory: "Ich trinke Tee".' in seen[1][1]["messages"][-1]["content"]
