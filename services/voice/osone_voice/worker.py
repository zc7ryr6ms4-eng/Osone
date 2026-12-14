"""OSone voice worker entry point.

    uv run python -m osone_voice.worker dev      # local development (auto-reload)
    uv run python -m osone_voice.worker start    # production

One AgentSession per room. First run: OperatorAgent -> (initiating) -> OneAgent
(first meeting). Afterwards: OneAgent directly. Agent handoffs keep the room.

Everything runs on this computer: speech recognition and voice from the Speaches server
(and Jürgen's service), the words from the language model in Ollama.
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import logging
import math
import os

from livekit.agents import AgentServer, AgentSession, JobContext, JobProcess, cli, inference, room_io
from livekit.plugins import openai as lk_openai
from livekit.plugins import silero

from .brain import Brain
from .bus import Bus, Phase
from .config import DEFAULT_VOICE, Voice, voices
from .local_speech import STOP_WORD, LocalSpeech, interrupt_now, listen_pause, speak_aloud, turn_options, voice_ready, warm_pocket
from .onboarding import Dossier, OperatorAgent
from .orchestrator_client import OrchestratorClient
from .profile import ProfileStore
from .tasks import in_background
from .one import OneAgent
from .turns import TurnEngine

log = logging.getLogger("osone.worker")
INITIATION_S = float(os.environ.get("OSONE_INITIATION_S", "6"))
AGENT_NAME = os.environ.get("OSONE_AGENT_NAME", "osone-one")

# Speech recognition and voice from the Speaches server on this computer.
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


def make_tts(voice: Voice) -> lk_openai.TTS:
    return SPEECH.tts(operator=voice.key == "operator", speed=voice.speed)


def prewarm(proc: JobProcess) -> None:
    # Rule 3: One listens until the person has finished (see local_speech.listen_pause).
    proc.userdata["vad"] = silero.VAD.load(min_silence_duration=listen_pause(), min_speech_duration=0.1)


server.setup_fnc = prewarm


@server.rtc_session(agent_name=AGENT_NAME)
async def entrypoint(ctx: JobContext) -> None:
    registry = voices()
    profiles = ProfileStore(
        os.environ.get("ORCHESTRATOR_URL", "http://127.0.0.1:8787"), os.environ.get("OSONE_CLIENT_TOKEN", "")
    )
    profile = await profiles.get()

    await ctx.connect()
    bus = Bus(ctx.room)
    orch = OrchestratorClient()
    brain = Brain()

    # Speech output can be switched off in the settings: One then listens to the microphone and answers as text.
    aloud = speak_aloud()
    if aloud:
        # One has one voice (Jürgen, 2.0.1). If his service does not answer, it is started again; if it still
        # does not, this conversation is answered as text and the window says why.
        if await asyncio.to_thread(voice_ready):
            in_background(asyncio.to_thread(warm_pocket))
        else:
            aloud = False
            log.warning("Jürgen's service does not answer: this conversation is answered as text")
            in_background(orch.local("POST", "notice", json={"text": "Jürgens Stimme ist gerade nicht bereit. One antwortet als Text."}))
    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        stt=SPEECH.stt(),
        # Unused for One (OneAgent.llm_node streams from Brain); kept so the session has an LLM.
        llm=SPEECH.placeholder_llm(brain.settings),
        # A voice key that no longer exists (an old profile) must not keep One from joining the conversation.
        tts=make_tts(registry.get(profile.get("voice_key") or "") or registry[DEFAULT_VOICE]),
        turn_handling=turn_options(SPEECH.vad_turns, None if SPEECH.vad_turns else inference.TurnDetector()),
    )

    def one(voice_key: str, *, first_meeting: bool) -> OneAgent:
        voice = registry.get(voice_key) or registry[DEFAULT_VOICE]
        engine = TurnEngine(
            ui=bus,
            orch=orch,
            user_name=profile.get("name", ""),
            first_meeting=first_meeting,
            asleep_phase=Phase.ASLEEP,
            active_phase=Phase.ACTIVE,
        )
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
        )
        await asyncio.sleep(INITIATION_S)  # the client plays the waking loop + chime (Paper 03)
        session.update_agent(one(dossier.voice_key, first_meeting=True))

    if profile.get("onboarded"):
        agent = one(profile.get("voice_key", DEFAULT_VOICE), first_meeting=False)
        # While the person is still saying their first sentence, the model is loaded and reads One's
        # persona, so the first answer does not have to wait for that (see Brain.warm_up).
        in_background(brain.warm_up())
    else:
        agent = OperatorAgent(
            bus=bus,
            tts=make_tts(registry["operator"]),
            voices=registry,
            user_name=profile.get("name", ""),
            on_complete=onboarding_complete,
        )

    async def cleanup() -> None:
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
