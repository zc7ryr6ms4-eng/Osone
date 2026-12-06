"""The three speaking rules and everything One does by voice, as the program enforces them."""

from __future__ import annotations

import asyncio

import pytest

from osone_voice import local_speech as LS
from osone_voice.lessons import format_lessons, parse_lesson
from osone_voice.local_apps import Intent, LocalApps, detect
from osone_voice.memory import parse_change, parse_forget, parse_remember
from osone_voice.one import OneAgent
from osone_voice.speech_text import for_speech


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize(
    ("written", "spoken"),
    [
        ("Hallo! 😊 Heute sind es 7 °C, z. B. um 14:30 Uhr bei 80 % und 15 km/h.",
         "Hallo! Heute sind es sieben Grad, zum Beispiel um vierzehn Uhr dreißig bei achtzig Prozent und fünfzehn Kilometer pro Stunde."),
        ("**Wichtig:** Der Dom ist 157,22 m hoch (laut Wikipedia) – gebaut 1248 bis 1880.",
         "Wichtig: Der Dom ist einhundertsiebenundfünfzig Komma zwei zwei Meter hoch, laut Wikipedia, gebaut zwölfhundertachtundvierzig bis achtzehnhundertachtzig."),
        ("- Erstens: 3 Äpfel\n- Zweitens: 12.500 € usw.", "Erstens: drei Äpfel. Zweitens: zwölftausendfünfhundert Euro und so weiter"),
        ("Um 9:00 kommt Dr. Müller, 1 Stunde, 1 Termin, 1,5 l.", "Um neun Uhr kommt Doktor Müller, eine Stunde, ein Termin, eins Komma fünf Liter."),
        ("Es wird -3 Grad, 5-7 mm Regen, im Jahr 2026.", "Es wird minus drei Grad, fünf bis sieben Millimeter Regen, im Jahr zweitausendsechsundzwanzig."),
    ],
)
def test_rule_2_the_answer_is_written_for_the_ear(written, spoken):
    assert for_speech(written) == spoken


def test_nothing_unspeakable_is_left():
    out = for_speech("Mehr unter https://example.org/x oder [hier](https://a.b/c) 👍 `code` # Titel | a_b <tag> Tel. 0221123456")
    assert "http" not in out and not any(c in out for c in "*_`#|<>[]()👍") and not any(c.isdigit() for c in out)


class Session:
    def __init__(self) -> None:
        self.interrupted = 0

    def interrupt(self):
        self.interrupted += 1


class Orch:
    """Stands in for the orchestrator: records what One did."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict | None]] = []
        self.saved: list[tuple[str, str]] = []
        self.store = [{"id": "m1", "summary": "Mein Hund heißt Bello", "category": "people"}]

    async def local(self, method, path, *, json=None, params=None):
        self.calls.append((method, path, json or params))
        if path == "weather":
            return {"ok": True, "place": {"name": (params or {}).get("place") or "Bergheim"},
                    "now": {"word": "Regen", "temperature": 7.2, "feels": 4.1, "wind": 15, "humidity": 80},
                    "days": [{"date": "2026-12-04", "word": "Regen", "min": 3, "max": 8, "rain_chance": 90, "wind": 25}]}  # fmt: skip
        if path == "tab":
            return {"ok": True, "tab": json["tab"], "label": "Dein Tag"}
        if path == "tab/read":
            return {"ok": True, "text": "- Fri 04.12. 10:00: Zahnarzt"}
        if path == "programs/start-by-name":
            return {"ok": json["tab"] == "firefox", "message": "Firefox wird geöffnet."}
        if path == "lessons":
            return {"ok": True, "items": [{"id": "l1", "text": "Antworte kürzer."}]}
        return {"ok": True}

    async def remember(self, summary, category):
        self.saved.append((summary, category))
        return True

    async def memories(self):
        return self.store

    async def find_memories(self, query):
        return [m for m in self.store if query.lower() in m["summary"].lower()]

    async def change_memory(self, old, new):
        hit = (await self.find_memories(old))[:1]
        if not hit:
            return {"ok": False, "message": "nichts"}
        before = hit[0]["summary"]
        hit[0]["summary"] = before.replace(old, new)
        return {"ok": True, "before": before, "memory": hit[0]}

    async def forget_memory(self, memory_id):
        self.store = [m for m in self.store if m["id"] != memory_id]
        return True

    async def assistant_name(self):
        return "One"

    async def brain_settings(self):
        return None


class Engine:
    def __init__(self) -> None:
        self.recent: list[str] = []
        self.decided: list[str] = []

    async def decide(self, text):
        self.decided.append(text)
        from osone_voice.turns import TurnResult

        return TurnResult(None)  # even when the engine would stay quiet, memory commands must be carried out


def agent() -> tuple[OneAgent, Orch, Engine]:
    a = OneAgent.__new__(OneAgent)
    orch, engine = Orch(), Engine()
    a._orch, a._engine, a._apps = orch, engine, LocalApps(orch)
    a._spoke_since_hello, a._next_note = False, None
    a._aloud = True
    return a, orch, engine


def test_everything_is_done_by_voice_weather_tabs_programs():
    a, orch, engine = agent()
    note = run(a.handle_text("Wie wird das Wetter morgen in Köln?"))
    assert ("GET", "weather", {"place": "Köln"}) in orch.calls and "Regen" in note and "tomorrow" in note
    note = run(a.handle_text("Zeig mir Dein Tag"))
    assert ("POST", "tab", {"tab": "tag"}) in orch.calls and "Zahnarzt" in note
    note = run(a.handle_text("Starte Firefox"))
    assert "Firefox wird geöffnet." in note
    assert run(a.handle_text("Öffne die Tür")) is None and engine.decided == ["Öffne die Tür"]  # no such program: ordinary talk
    assert any(c[1] == "activity" for c in orch.calls)  # the running line was told what happens


@pytest.mark.parametrize(
    ("said", "fact"),
    [
        ("Merk dir, dass mein Hund Bello heißt", "mein Hund Bello heißt"),
        ("Kannst du dir bitte merken, dass ich Vegetarier bin?", "ich Vegetarier bin"),
        ("Merke dir das mein Auto rot ist", "mein Auto rot ist"),
        ("Trag ins Gedächtnis ein, dass ich Tee mag", "ich Tee mag"),
        ("Speichere im Gedächtnis: Ich wohne in Bergheim", "Ich wohne in Bergheim"),
        ("Notier dir mal, dass der Müll dienstags kommt", "der Müll dienstags kommt"),
    ],
)
def test_memory_entries_are_made_by_voice_in_many_wordings(said, fact):
    assert parse_remember(said) == fact
    a, orch, _ = agent()
    note = run(a.handle_text(said))  # the turn engine would stay quiet; it is saved all the same
    assert orch.saved and orch.saved[0][0] == fact and "saved this to your memory" in note


def test_ordinary_sentences_are_not_memory_commands():
    for said in ["Ich kann mir nichts merken", "Bitte merk dir das", "Vergiss es", "Vergiss das", "Lösche die Datei", "Ändere die Musik in etwas Ruhiges"]:
        assert parse_remember(said) is None and parse_change(said) is None and parse_forget(said) is None, said


def test_memory_entries_are_changed_and_removed_by_voice():
    a, orch, _ = agent()
    note = run(a.handle_text("Ändere im Gedächtnis Bello in Rex"))
    assert orch.store[0]["summary"] == "Mein Hund heißt Rex" and 'Now: "Mein Hund heißt Rex"' in note
    note = run(a.handle_text("Ändere im Gedächtnis Katze in Hund"))
    assert "nothing was changed" in note
    note = run(a.handle_text("Vergiss, dass mein Hund Rex heißt"))
    assert "no entry" in note and len(orch.store) == 1  # the wording must be found in an entry
    note = run(a.handle_text("Lösche den Eintrag Rex aus dem Gedächtnis"))
    assert orch.store == [] and "removed this entry" in note
    assert parse_forget("Vergiss nicht, dass ich frei habe") is None and parse_remember("Vergiss nicht, dass ich frei habe") == "ich frei habe"


def test_one_learns_how_to_speak_and_act():
    assert parse_lesson("In Zukunft sprichst du langsamer") == "In Zukunft sprichst du langsamer"
    assert parse_lesson("Lerne: Antworte immer in ganzen Sätzen") == "Antworte immer in ganzen Sätzen"
    assert parse_lesson("One, ab sofort sagst du erst das Wichtigste") == "Ab sofort sagst du erst das Wichtigste"
    assert parse_lesson("In Zukunft will ich mehr Sport machen") is None  # about them, not about how One acts
    assert parse_lesson("Merk dir, dass ich montags frei habe") is None
    a, orch, _ = agent()
    note = run(a.handle_text("Ab jetzt nennst du mich Tom"))
    assert ("POST", "lessons", {"text": "Ab jetzt nennst du mich Tom"}) in orch.calls and "learned this" in note
    text = format_lessons([{"text": "Antworte kürzer."}])
    assert "Antworte kürzer." in text and "Follow every one of them" in text and format_lessons([]) == ""


def test_rule_1_one_speaks_only_when_the_whole_answer_is_there():
    a, orch, _ = agent()
    a._next_note, a._user_name = None, ""
    a._next_outside = True  # the note for this answer held text from outside (mail, news, a helper)
    a._memory_text = a._name_text = a._lessons_text = ""
    gave: list[str] = []
    flags: list[bool] = []

    class Brain:
        settings = type("S", (), {"is_local": True})()

        def configure(self, **kw):
            pass

        def finish(self, answer):
            return answer.strip()

        async def stream(self, history, note, memory, *, outside=False, check=None):
            flags.append(outside)
            for part in ["Es sind ", "7 °C ", "in Köln. 😊"]:
                gave.append(part)
                yield part

    a._brain = Brain()
    ctx = type("Ctx", (), {"items": []})()

    async def collect():
        out = []
        async for piece in a.llm_node(ctx, [], None):
            out.append((piece, len(gave)))
        return out

    out = run(collect())
    assert out == [("Es sind sieben Grad in Köln.", 3)]  # one piece, only after all three parts had arrived
    assert flags == [True] and a._next_outside is False  # the brain is told once; the next answer starts clean
    said = [c[2]["text"] for c in orch.calls if c[1] == "activity"]
    assert said[0].startswith("One denkt nach") and said[-1] == "One spricht"

    # 0.9.7, speech output off: still one piece after the whole answer, but as she wrote it, for reading.
    a._aloud = False
    gave.clear()
    orch.calls.clear()
    assert run(collect()) == [("Es sind 7 °C in Köln. 😊", 3)]
    assert [c[2]["text"] for c in orch.calls if c[1] == "activity"][-1] == "One antwortet"


def test_a_sentence_of_the_program_is_said_word_for_word_without_the_model():
    """1.0.1: the question before a restore is said exactly as written; no model phrases it."""
    a, orch, _ = agent()
    a._next_note, a._user_name, a._next_outside = "a note the model would get", "", False
    a._memory_text = a._name_text = a._lessons_text = ""
    a._next_say = "Soll ich den Stand von gestern zurückholen? Sag Ja, dann mache ich es."

    class Brain:
        settings = type("S", (), {"is_local": False})()

        def configure(self, **kw):
            pass

        def finish(self, answer):
            return answer.strip()

        async def stream(self, history, note, memory, *, outside=False, check=None):
            raise AssertionError("the model must not be asked")
            yield ""

    a._brain = Brain()
    ctx = type("Ctx", (), {"items": []})()

    async def collect():
        return [piece async for piece in a.llm_node(ctx, [], None)]

    assert run(collect()) == ["Soll ich den Stand von gestern zurückholen? Sag Ja, dann mache ich es."]
    assert a._next_say is None and a._next_note is None
    assert not [c for c in orch.calls if c[1] == "online"]  # nothing goes online for it


def test_rule_2_one_reads_slowly_unless_told_otherwise(tmp_path, monkeypatch):
    import json

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    sp = LS.LocalSpeech.from_env()
    assert sp.tts_options()["speed"] == 0.75  # slow is the rule
    (tmp_path / "voice.json").write_text(json.dumps({"engine": "standard", "voice": "", "pace": "very_slow"}))
    assert sp.tts_options()["speed"] == 0.6
    (tmp_path / "voice.json").write_text(json.dumps({"engine": "standard", "voice": "", "pace": "normal"}))
    assert sp.tts_options()["speed"] == 1.0


def test_rule_3_one_waits_for_the_end_of_the_sentence(monkeypatch):
    monkeypatch.delenv("OSONE_LISTEN_PAUSE", raising=False)
    assert LS.listen_pause() >= 1.2  # a thinking pause does not end the turn
    monkeypatch.setenv("OSONE_LISTEN_PAUSE", "2.5")
    assert LS.listen_pause() == 2.5
    monkeypatch.setenv("OSONE_LISTEN_PAUSE", "kaputt")
    assert LS.listen_pause() == 1.4
    monkeypatch.setenv("OSONE_LISTEN_PAUSE", "0")
    assert LS.listen_pause() == 0.4


def test_the_rules_and_the_program_are_part_of_what_every_model_is_told():
    from osone_voice.brain import PROGRAM_GUIDE, VOICE_RULES, claude_tools, local_tools

    for needle in ("whole answer is finished", "read aloud slowly", "only after they have finished speaking"):
        assert needle in VOICE_RULES
    for tab in ("Dein Tag", "Dein Wetter", "Gedächtnis", "Deine Photos", "Office", "Post"):
        assert tab in PROGRAM_GUIDE
    assert "by talking to you" in PROGRAM_GUIDE
    names = [t["name"] for t in claude_tools()]
    assert names == ["web_search", "read_page", "weather", "read_tab", "open_tab", "start_program", "remember", "change_memory", "learn", "forget_memory"]
    # A small local model gets few tools, and never one that alters or removes stored entries.
    assert [t["function"]["name"] for t in local_tools()] == ["web_search", "read_page", "weather", "read_tab", "remember"]
    assert claude_tools()[7]["input_schema"]["required"] == ["old", "new"]


def test_detection_keeps_the_older_commands():
    assert detect("Öffne den Kalender") == Intent("open_calendar", "")
    assert detect("Öffne Office") == Intent("office", "")
    assert detect("Zeig mir meinen Posteingang") == Intent("mail", "")
    assert detect("Öffne n-tv.de") == Intent("browser", "n-tv.de")
    assert detect("Wie ist das Wetter in Frankfurt am Main?") == Intent("weather", "now|Frankfurt am Main")
    assert detect("Wechsle zum Reiter Post") == Intent("tab", "post")
    for said in ("Öffne Deine Messages", "Zeig mir WhatsApp", "Öffne Whatsie"):
        assert detect(said) == Intent("tab", "messages"), said
    assert detect("Öffne Meine Musik") == Intent("tab", "musik") and detect("Zeig mir meine Musik") == Intent("tab", "musik")
    assert detect("Mach Musik an") == Intent("music", "play")  # playing stays what it was
    assert detect("Wie geht es dir?") is None
