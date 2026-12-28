"""1.3.0, the three rules the user asked for: whole sentences, the whole answer spoken through, and questions
of knowledge checked on the web with the source named."""

from __future__ import annotations

import asyncio
import inspect
import json

import httpx
import pytest
from osone_voice import knowledge as K
from osone_voice.brain import BROKEN_OFF, VOICE_RULES, Brain, BrainSettings, fit_history
from osone_voice.local_speech import STOP_WORD, interrupt_now, turn_options
from osone_voice.speech_text import whole_sentences


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def local_brain(handler) -> Brain:
    settings = BrainSettings(local_model="test-model")
    brain = Brain(settings)
    brain._local_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return brain


def lines(*chunks: dict) -> httpx.Response:
    return httpx.Response(200, text="\n".join(json.dumps(c) for c in chunks))


# --- rule 1: whole sentences ---


def test_rule_1_an_answer_cut_off_in_the_middle_ends_with_a_whole_sentence():
    cut = "Der Dom ist 157 Meter hoch. Gebaut wurde er ab 1248. Danach dauerte es noch mehr als"
    assert whole_sentences(cut) == "Der Dom ist 157 Meter hoch. Gebaut wurde er ab 1248."
    # Nothing finished yet: what is there gets its full stop instead of hanging in the air.
    assert whole_sentences("Der Dom ist sehr hoch und") == "Der Dom ist sehr hoch und."
    # A number with a full stop is not the end of a sentence.
    assert whole_sentences("Er wurde am 3. Mai eröffnet. Am 4. Juni kamen dann die ersten") == "Er wurde am 3. Mai eröffnet."
    # A finished answer stays as it is, also with a quotation mark or a question at its end.
    for whole in ("Das stimmt.", "Wirklich?", "Sie sagte: „Komm!“", ""):
        assert whole_sentences(whole) == whole
    assert "Finish every sentence you begin" in VOICE_RULES


def test_rule_1_the_brain_notices_the_length_limit_and_keeps_whole_sentences_only():
    def handler(request: httpx.Request) -> httpx.Response:
        return lines(
            {"message": {"content": "Der Dom ist hoch. Er steht in "}},
            {"message": {"content": "Köln und wurde"}, "done": True, "done_reason": "length", "prompt_eval_count": 3900, "eval_count": 320},
        )

    brain = local_brain(handler)

    async def answer():
        return "".join([t async for t in brain.stream([{"role": "user", "content": "Erzähl."}])])

    said = run(answer())
    assert said.endswith("wurde") and brain.cut_off is True
    assert brain.finish(said) == "Der Dom ist hoch."

    # An answer that ended on its own is not touched, even without a full stop at its end.
    def whole(request: httpx.Request) -> httpx.Response:
        return lines({"message": {"content": "Gern geschehen"}, "done": True, "done_reason": "stop"})

    brain = local_brain(whole)
    said = run(_collect(brain))
    assert brain.cut_off is False and brain.finish(said) == "Gern geschehen"


def test_rule_1_question_and_answer_fit_into_the_models_context():
    """The cause found in the test run of 1.3.0: the prompt filled the context, so the answer broke off after
    a few tokens. A larger context is asked for, older turns are left out before it overflows, and an answer
    that still breaks off after a few words is not spoken as a fragment."""
    turns = []
    for n in range(20):
        turns += [{"role": "user", "content": f"Frage {n} " + "x" * 300}, {"role": "assistant", "content": f"Antwort {n} " + "y" * 300}]
    turns.append({"role": "user", "content": "Und jetzt?"})
    kept = fit_history(turns, fixed_chars=10_000, room_tokens=5000, tokens_per_char=0.34)
    assert kept[-1] == turns[-1] and kept[0]["role"] == "user" and 1 < len(kept) < len(turns)
    assert (10_000 + sum(len(m["content"]) for m in kept)) * 0.34 <= 5000
    assert fit_history(turns, 10_000, 100_000, 0.34) == turns  # room enough: nothing is left out
    assert fit_history(turns, 50_000, 5000, 0.34) == [turns[-1]]  # never less than the turn to answer

    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return lines({"message": {"content": "Der Dom"}, "done": True, "done_reason": "length", "prompt_eval_count": 6000, "eval_count": 2})

    brain = local_brain(handler)
    assert brain.settings.local_ctx == 8192
    said = run(_collect_turns(brain, turns))
    assert bodies[0]["options"]["num_ctx"] == 8192
    assert brain.finish(said) == BROKEN_OFF  # two words and then the limit: said honestly
    # The model's own count teaches how many tokens our text makes; the next request is cut to fit by it.
    assert 0.25 <= brain._tokens_per_char <= 0.6 and brain._tokens_per_char != 0.34
    # Nothing but signs is not spoken at all, and gets neither a full stop nor a source.
    brain.cut_off, brain._checked = False, FOUND
    assert brain.finish(" ** ") == "" and brain.finish("") == ""


async def _collect_turns(brain, turns):
    return "".join([t async for t in brain.stream(turns)])


async def _collect(brain, said="Erzähl.", **kw):
    return "".join([t async for t in brain.stream([{"role": "user", "content": said}], **kw)])


# --- rule 2: the whole answer is spoken ---


def test_rule_2_sounds_do_not_stop_one_but_the_person_still_can(monkeypatch):
    from livekit.agents.voice import turn

    monkeypatch.delenv("OSONE_INTERRUPT", raising=False)
    options = turn_options(True)
    assert options == {"turn_detection": "vad", "interruption": {"enabled": False, "discard_audio_if_uninterruptible": True}}
    # The names are the ones this LiveKit version knows: a wrong one would be ignored silently.
    handling = next(obj for name, obj in vars(turn).items() if name == "TurnHandlingOptions")
    assert set(options) <= set(handling.__annotations__), sorted(handling.__annotations__)
    assert set(options["interruption"]) <= set(turn.InterruptionOptions.__annotations__)
    detector = object()
    assert turn_options(False, detector)["turn_detection"] is detector
    monkeypatch.setenv("OSONE_INTERRUPT", "voice")
    assert turn_options(True)["interruption"]["enabled"] is True

    # Typed text and the "Stopp" button stop her all the same: with `force` where LiveKit has it.
    from livekit.agents import AgentSession

    assert "force" in inspect.signature(AgentSession.interrupt).parameters

    class Forced:
        def interrupt(self, *, force=False):
            return ("stopped", force)

    class Old:
        def interrupt(self):
            return "stopped"

    assert interrupt_now(Forced()) == ("stopped", True) and interrupt_now(Old()) == "stopped"
    assert STOP_WORD == "/stopp"


def test_rule_2_the_stop_button_is_not_a_turn():
    """The worker's entry for typed text, run with stand-ins (the module itself starts a LiveKit server)."""
    from pathlib import Path

    import osone_voice

    source = (Path(osone_voice.__file__).parent / "worker.py").read_text()
    start = source.index("async def on_text_input(")
    body = source[start : source.index("\n\n\n", start)]
    space = {"STOP_WORD": STOP_WORD, "interrupt_now": interrupt_now, "AgentSession": object, "room_io": type("R", (), {"TextInputEvent": object})}
    exec(body, space)  # noqa: S102 - our own source
    calls: list[str] = []

    class Agent:
        async def _doing(self, text):
            calls.append(f"doing: {text}")

        async def handle_text(self, text):
            calls.append(f"turn: {text}")
            return "note"

    class Session:
        current_agent = Agent()

        async def interrupt(self, *, force=False):
            calls.append(f"interrupt force={force}")

        def generate_reply(self, **kw):
            calls.append("reply")

    run(space["on_text_input"](Session(), type("Ev", (), {"text": " /stopp "})()))
    assert calls == ["interrupt force=True", "doing: One hört zu"]
    calls.clear()
    run(space["on_text_input"](Session(), type("Ev", (), {"text": "Hallo One"})()))
    assert calls == ["interrupt force=True", "turn: Hallo One", "reply"]


# --- rule 3: questions of knowledge are checked on the web, with the source ---


@pytest.mark.parametrize(
    ("said", "query"),
    [
        ("Wie hoch ist der Kölner Dom?", "Wie hoch ist der Kölner Dom"),
        ("Sag mir bitte, wer hat die Glühbirne erfunden?", "wer hat die Glühbirne erfunden"),
        ("Weißt du, wann die Berliner Mauer gefallen ist?", "wann die Berliner Mauer gefallen ist"),
        ("Hey One, wie viele Einwohner hat Köln?", "wie viele Einwohner hat Köln"),
        ("Ist Berlin größer als Hamburg?", "Ist Berlin größer als Hamburg"),
        ("Erklär mir die Relativitätstheorie", "die Relativitätstheorie"),
        ("Warum ist der Himmel blau?", "Warum ist der Himmel blau"),
    ],
)
def test_rule_3_questions_of_knowledge_are_recognised(said, query):
    assert K.knowledge_question(said) == query


@pytest.mark.parametrize(
    "said",
    [
        "Wie geht es dir?", "Wer bist du eigentlich?", "Was weißt du über mich?", "Wie alt ist mein Hund?",
        "Was haben wir gestern besprochen?", "Wie spät ist es?", "Wie wird das Wetter morgen?",
        "Wann ist mein nächster Termin?", "Was steht in meiner letzten E-Mail?", "Öffne den Reiter Post",
        "Spiel Musik von Queen", "Lies mir die Presse vor", "Ich bin müde.", "Danke schön", "Guten Morgen",
        "Was ist das?", "Was ist los?", "Ist das so richtig?", "Erklär mir das", "",
    ],
)
def test_rule_3_small_talk_commands_and_private_matters_never_go_to_a_search_engine(said):
    assert K.knowledge_question(said) is None


FOUND = (
    'Results for "Wie hoch ist der Kölner Dom" (via DuckDuckGo):\n'
    "1. Kölner Dom – Wikipedia\n   Der Dom ist 157,22 Meter hoch " + "und sehr alt " * 30 + "\n   https://de.wikipedia.org/wiki/K%C3%B6lner_Dom\n"
    "2. Der Dom\n   Zahlen und Fakten\n   https://www.koelner-dom.de/erleben/zahlen\n"
    "3. BBC\n   Cologne Cathedral\n   https://www.bbc.co.uk/travel/cologne\n"
    "4. Noch eine\n   Seite\n   https://example.org/dom"
)


def test_rule_3_the_source_is_named_also_when_the_model_forgets_it():
    assert K.source_name("https://de.wikipedia.org/wiki/X") == "Wikipedia" and K.source_name("https://www.bbc.co.uk/a") == "Bbc"
    assert K.source_name("https://n-tv.de/politik") == "N-tv" and K.source_name("kein link") == ""
    assert K.sources(FOUND) == ["Wikipedia", "Koelner-dom"]
    assert K.source_sentence("Er ist 157 Meter hoch.", FOUND) == "Nachgeschlagen bei Wikipedia und Koelner-dom."
    assert K.source_sentence("Er ist 157 Meter hoch. Quelle: Wikipedia.", FOUND) == ""
    nothing = 'The search for "x" returned nothing. '
    assert K.source_sentence("Ich glaube, 157 Meter.", nothing) == K.NOT_CHECKED
    # 7.0.0: Wikipedia's refusal names an address; that is no place where anything was looked up.
    refused = f'{K.NOTHING_FOUND}"Kölner Dom" returned nothing. Wikipedia: HTTP Error 429: see our policy (https://w.wiki/4wJS)'
    assert K.source_sentence("Ich glaube, 157 Meter.", refused) == K.NOT_CHECKED
    # The model's prompt has little room: three results, short excerpts, the addresses kept.
    short = K.short_results(FOUND)
    assert "3. BBC" in short and "4. Noch eine" not in short and max(len(line) for line in short.splitlines()) <= 170
    assert "https://de.wikipedia.org/wiki/K%C3%B6lner_Dom" in short


def test_rule_3_the_program_searches_first_and_the_model_answers_from_the_results():
    asked: list[tuple[str, dict]] = []
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return lines({"message": {"content": "Der Kölner Dom ist rund 157 Meter hoch."}, "done": True, "done_reason": "stop"})

    async def lookup(name, args):
        asked.append((name, args))
        return FOUND

    brain = local_brain(handler)
    brain.lookup = lookup
    said = run(_collect(brain, "Wie hoch ist der Kölner Dom?", check="Wie hoch ist der Kölner Dom"))
    assert asked == [("web_search", {"query": "Wie hoch ist der Kölner Dom"})]  # before the model wrote a word
    note = bodies[0]["messages"][-1]["content"]
    assert len(bodies) == 1 and "<outside-text>" in note and "157,22" in note and "question of knowledge" in note
    assert "4. Noch eine" not in note  # shortened for the model
    assert brain.finish(said) == "Der Kölner Dom ist rund 157 Meter hoch. Nachgeschlagen bei Wikipedia und Koelner-dom."

    # After that search the turn has read outside text: nothing is saved or started in it any more.
    def wants_to_save(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if len([m for m in body["messages"] if "Not done." in m["content"]]) == 0 and "tools" in body:
            return lines({"message": {"content": "", "tool_calls": [{"function": {"name": "remember", "arguments": {"fact": "x"}}}]}, "done": True})
        return lines({"message": {"content": "Gut."}, "done": True, "done_reason": "stop"})

    asked.clear()
    brain = local_brain(wants_to_save)
    brain.lookup = lookup
    run(_collect(brain, "Wie hoch ist der Kölner Dom?", check="Kölner Dom"))
    assert [name for name, _ in asked] == ["web_search"]  # `remember` was refused, not carried out

    # The search brings nothing: the answer says that it could not be checked.
    async def nothing(name, args):
        return 'The search for "x" returned nothing. '

    brain = local_brain(handler)
    brain.lookup = nothing
    said = run(_collect(brain, "Wie hoch ist der Kölner Dom?", check="Kölner Dom"))
    assert brain.finish(said).endswith(K.NOT_CHECKED)

    # No question of knowledge: no search, nothing added.
    asked.clear()
    brain = local_brain(handler)
    brain.lookup = lookup
    said = run(_collect(brain, "Wie geht es dir?"))
    assert asked == [] and brain.finish(said) == "Der Kölner Dom ist rund 157 Meter hoch."
