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
