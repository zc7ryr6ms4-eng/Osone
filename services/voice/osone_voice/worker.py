"""OSone voice worker entry point.

    uv run python -m osone_voice.worker dev      # local development (auto-reload)
    uv run python -m osone_voice.worker start    # production

One AgentSession per room. First run: OperatorAgent -> (initiating) -> OneAgent
(first meeting). Afterwards: OneAgent directly. Agent handoffs keep the room and
swap TTS voices.
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import logging
import math
import os

from livekit.agents import AgentServer, AgentSession, JobContext, JobProcess, cli, inference, room_io
from livekit.plugins import fishaudio, silero
from livekit.plugins import openai as lk_openai

from .brain import Brain
from .bus import Bus, Phase
from .config import Settings, Voice, voices
from .hermes import HermesRuns, new_session_id, voice_llm
from .local_speech import STOP_WORD, LocalSpeech, interrupt_now, listen_pause, speak_aloud, turn_options
from .jev import Jev
from .onboarding import Dossier, OperatorAgent
from .orchestrator_client import OrchestratorClient
from .profile import ProfileStore
from .router import TurnRouter
from .one import OneAgent
from .turns import TurnEngine, WorkManager

log = logging.getLogger("osone.worker")
INITIATION_S = float(os.environ.get("OSONE_INITIATION_S", "6"))
AGENT_NAME = os.environ.get("OSONE_AGENT_NAME", "osone-one")
# drama3: One speaks through this worker (exact Drama 3 voice).
# live3:  onboarding runs here, then the app hands off to a Fish Live 3 session (brain_server.py).
VOICE_ENGINE = os.environ.get("OSONE_VOICE_ENGINE", "drama3")

# fish:  cloud speech (Fish Audio), as upstream.
# local: speech recognition and voice from a Speaches server on this computer.
SPEECH = LocalSpeech.from_env()



def _always_available() -> dict[str, object]:
    """One has exactly one user on this computer. LiveKit's default lets a worker refuse new
    conversations while the processor is busy (above 70 % load), which is right for a server farm
    and wrong here: with the language model or the speech server working, One would silently not
    join the conversation at all. So the load never makes her unavailable."""
    params = inspect.signature(AgentServer.__init__).parameters
    options: dict[str, object] = {}
    if "load_threshold" in params:
        options["load_threshold"] = math.inf
    if "load_fnc" in params:
        options["load_fnc"] = lambda *_args, **_kwargs: 0.0
    return options


_availability = _always_available()
server = AgentServer(**_availability)
log.info("worker availability options: %s", sorted(_availability) or "none supported by this LiveKit version")


async def on_text_input(sess: AgentSession, ev: room_io.TextInputEvent) -> None:
    """Typed text and tapped say-chips take the same path as a spoken turn
    (LiveKit's default would call generate_reply and skip our turn logic)."""
    agent = sess.current_agent
    if ev.text.strip() == STOP_WORD:
        # The "Stopp" button of the window: One stops speaking at once; it is not a turn and gets no answer.
        await interrupt_now(sess)
        doing = getattr(agent, "_doing", None)
        if doing is not None:
            await doing("One hört zu")
        return
    handle = getattr(agent, "handle_text", None)
    if handle is None:
        await interrupt_now(sess)
        sess.generate_reply(user_input=ev.text)
        return
    await interrupt_now(sess)
    if await handle(ev.text.strip()) is not None:
        sess.generate_reply(user_input=ev.text)


def make_tts(voice: Voice) -> fishaudio.TTS | lk_openai.TTS:
    if SPEECH.enabled:
        return SPEECH.tts(operator=voice.key == "operator", speed=voice.speed)
    if not voice.reference_id:
        log.warning("Fish voice %s has no reference_id; Fish will use its default voice", voice.key)
    return fishaudio.TTS(
        model=voice.model,
        voice_id=voice.reference_id or fishaudio.tts.DEFAULT_VOICE_ID,
        output_format="pcm",
        sample_rate=24000,
        latency_mode="balanced",
        speed=voice.speed,
        temperature=voice.temperature,
    )


def prewarm(proc: JobProcess) -> None:
    # Rule 3: One listens until the person has finished (see local_speech.listen_pause).
    proc.userdata["vad"] = silero.VAD.load(min_silence_duration=listen_pause(), min_speech_duration=0.1)


server.setup_fnc = prewarm


@server.rtc_session(agent_name=AGENT_NAME)
async def entrypoint(ctx: JobContext) -> None:
    settings = Settings()
    registry = voices()
    jev = Jev(settings)
    runs = HermesRuns(settings)
    profiles = ProfileStore(
        os.environ.get("ORCHESTRATOR_URL", "http://127.0.0.1:8787"), os.environ.get("OSONE_CLIENT_TOKEN", "")
    )
    profile = await profiles.get()

    await ctx.connect()
    bus = Bus(ctx.room)
    orch = OrchestratorClient()
    router = TurnRouter(jev)
    work = WorkManager(runs, bus, orch=orch)
    brain = Brain("drama3")
    engines: list[TurnEngine] = []

    # Speech output can be switched off in the settings: One then listens to the microphone and answers as text.
    aloud = speak_aloud() if SPEECH.enabled else True
    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        stt=SPEECH.stt() if SPEECH.enabled else fishaudio.STT(),
        # Unused for One (OneAgent.llm_node streams from Brain); kept so the session has an LLM.
        llm=SPEECH.placeholder_llm(brain.settings) if SPEECH.enabled else voice_llm(settings, new_session_id("voice")),
        # A voice key that no longer exists (an old profile) must not keep One from joining the conversation.
        tts=make_tts(registry.get(profile.get("voice_key") or "") or registry[settings.default_voice]),
        turn_handling=turn_options(SPEECH.vad_turns, None if SPEECH.vad_turns else inference.TurnDetector()),
    )

    def one(voice_key: str, *, first_meeting: bool) -> OneAgent:
        voice = registry.get(voice_key) or registry[settings.default_voice]
        engine = TurnEngine(
            router=router,
            work=work,
            ui=bus,
            orch=orch,
            user_name=profile.get("name", ""),
            first_meeting=first_meeting,
            asleep_phase=Phase.ASLEEP,
            active_phase=Phase.ACTIVE,
        )
        engines.append(engine)
        return OneAgent(
            engine=engine,
            brain=brain,
            bus=bus,
            tts=make_tts(voice),
            aloud=aloud,
            voice_key=voice.key,
            orch=orch,
            user_name=profile.get("name", ""),
        )

    async def onboarding_complete(dossier: Dossier) -> None:
        await profiles.patch(
            onboarded=True,
            voice_key=dossier.voice_key,
            dossier=dataclasses.asdict(dossier),
            first_meeting_pending=VOICE_ENGINE == "live3",
        )
        # Seed Hermes memory so she wakes up knowing what the interview revealed.
        memory = dossier.as_memory_text()
        if memory:
            try:
                await runs.start(
                    "Save these facts about the user to your long-term user memory (USER.md). "
                    "Do not reply with anything else.\n\n" + memory
                )
            except Exception as exc:  # noqa: BLE001
                log.warning("could not seed Hermes memory: %s", exc)
        await asyncio.sleep(INITIATION_S)  # the client plays the waking loop + chime (Paper 03)
        if VOICE_ENGINE == "live3":
            await bus.set_handoff("live3")  # the app leaves this room and joins the Fish Live 3 session
        else:
            session.update_agent(one(dossier.voice_key, first_meeting=True))

    if profile.get("onboarded"):
        agent = one(profile.get("voice_key", settings.default_voice), first_meeting=False)
    else:
        agent = OperatorAgent(
            jev=jev,
            bus=bus,
            tts=make_tts(registry["operator"]),
            voices=registry,
            user_name=profile.get("name", ""),
            on_complete=onboarding_complete,
        )

    async def cleanup() -> None:
        # Hermes isn't in the per-turn path, so hand it the conversation for long-term memory.
        lines = [line for e in engines for line in e.recent]
        if sum(1 for line in lines if line.startswith("user:")) >= 2:
            try:
                await runs.start(
                    "This is a transcript of a voice conversation you just had with the user. Save anything worth "
                    "remembering about them to long-term memory. Do not reply with anything else.\n\n"
                    + "\n".join(lines[-80:])
                )
            except Exception as exc:  # noqa: BLE001
                log.warning("could not send transcript to Hermes: %s", exc)
        await runs.aclose()
        await jev.aclose()
        await orch.aclose()

    ctx.add_shutdown_callback(cleanup)
    await session.start(
        agent=agent,
        room=ctx.room,
        room_options=room_io.RoomOptions(
            text_input=room_io.TextInputOptions(text_input_cb=on_text_input),
            **({} if aloud else {"audio_output": False}),  # no sound track at all when she is not to speak
        ),
    )


if __name__ == "__main__":
    cli.run_app(server)
