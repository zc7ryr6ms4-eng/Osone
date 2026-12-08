> **OSone** is the Ubuntu fork of [nickvasilescu/os1-her](https://github.com/nickvasilescu/os1-her) (MIT). The assistant is called **One**. The text below is the upstream README and still uses the original names. Ubuntu install: [`docs/ubuntu.md`](docs/ubuntu.md).

## Ein Experiment

OSone ist ein persönliches Experiment und kein fertiges Produkt. Ich habe es für mich gebaut, und es ist stark auf meine Bedürfnisse, meinen Rechner und meine Gewohnheiten zugeschnitten: Ubuntu mit GNOME, deutsche Sprache, meine Programme und meine Art zu arbeiten. Manches ist deshalb fest eingestellt, was bei dir anders sein wird, und nicht alles wird auf jedem Rechner laufen.

Ich freue mich über alle, die OSone weiterentwickeln, verbessern oder es besser machen als ich. Besonders freuen würde mich eine Fassung in Rust und eine für den COSMIC-Desktop. Der Code steht unter der MIT-Lizenz: Nimm ihn, bau ihn um und mach etwas Eigenes daraus.

Es gibt keine Gewähr und keinen Support. Benutzung auf eigene Verantwortung.

## An experiment

OSone is a personal experiment, not a finished product. I built it for myself, and it is closely tailored to my needs, my computer and my habits: Ubuntu with GNOME, the German language, my programs and my way of working. Some things are therefore fixed that will be different for you, and not everything will run on every computer.

I am glad about anyone who develops OSone further, improves it or does it better than I did. I would be especially happy about a version in Rust and one for the COSMIC desktop. The code is under the MIT licence: take it, rebuild it and make something of your own.

There is no warranty and no support. Use at your own risk.

---

<div align="center">
  <img src="assets/osone.svg" width="84" height="84" alt="OSone" />
  <h1>OSone</h1>
  <p>
    <strong>A <em>Her</em>-inspired, voice-first personal operating system.</strong><br />
    Dual-brain realtime voice · Three.js presence · Jev generative UI · Hermes background agent · Composio connectors · Bounded two-computer use
  </p>
  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-cd4f33.svg" alt="MIT License" /></a>
    <img src="https://img.shields.io/badge/python-3.12%2B-38281e.svg" alt="Python 3.12+" />
    <img src="https://img.shields.io/badge/desktop-Electron%20%2B%20React%20%2B%20Three.js-a84832.svg" alt="Electron + React + Three.js" />
    <a href="docs/architecture.md"><img src="https://img.shields.io/badge/docs-Architecture-d4bc9a.svg" alt="Architecture" /></a>
  </p>
  <br />
  <img src="assets/screenshots/01-startup.png" width="820" alt="OSone 3D Infinity Startup Sequence" />
</div>

---

## Philosophy

Most AI assistants look like chat logs with a microphone bolted on. **OSone** is built around four principles:

1. **Three loops at three speeds.** *Presence* (100–600 ms: listening, speaking, interruptions, UI choreography), *Work* (seconds to minutes: deep background runs on Hermes + Claude Opus), and *Ambient* (async: Composio webhooks, scheduled jobs, memory curation). Presence never waits on Work.
2. **Calm coral horizon by default.** The screen stays quiet while you talk. Tactile paper & studio surfaces materialize only when seeing something genuinely helps — driven by **Jev** (~100 ms System One judgments with anti-flicker hysteresis) — and dissolve cleanly when the conversation moves on.
3. **Voice-native, speakable UI.** Every control on screen carries a `speakablePhrase` (*"The 1:45"*, *"Open number 1"*, *"Trash the newsletters"*, *"Let me drive"*, *"Undo that"*). Spoken matches resolve deterministically on the orchestrator with **zero LLM latency**.
4. **Risk-tiered trust & real forgetting.** Low-stakes actions run with a **60-second undo queue**; outbound messages ask once; money and permanent forgetting require read-back confirmation, hard caps, and server-verified one-time approval tokens. *"Yes, forget it"* purges both the SQLite ledger and Hermes memory files.

---

## Surfaces

| Desktop Home (`06`) | Spatial Inbox (`07 / 08`) |
| :---: | :---: |
| <img src="assets/screenshots/07-home.png" width="420" alt="OSone Desktop Home" /> | <img src="assets/screenshots/08-inbox.png" width="420" alt="OSone Spatial Inbox" /> |
| **Made Just Now — Generative UI (`12`)** | **Memory Ledger (`15`)** |
| <img src="assets/screenshots/12-canvas.png" width="420" alt="OSone Generative UI Canvas" /> | <img src="assets/screenshots/15-memory.png" width="420" alt="OSone Memory Ledger" /> |

Also included in the desktop app:
- **3D Infinity Startup & Waking Loop:** Continuous 260×10 Bishop-frame Three.js WebGL helix → circle morph with custom Fresnel/depth shaders, volumetric glow, gossamer echo filament, and live `AnalyserNode` audio reactivity.
- **Movie-Style First-Run Onboarding:** Deterministic Operator agent (`01 Boot` → `02 Setup` Q1–Q3 with Jev hesitance & mid-answer cut-off → `03 Waking` → `05 Naming`) that hands off seamlessly into One inside the same LiveKit room.
- **Two Computers (`09` & `10`):** Watch One's dedicated cloud VM live via embedded **noVNC** (`10 Her Computer`) with a *"While you were away"* log, while her access to your own Mac (`09 Your Computer`) runs strictly as a last resort through an outbound authenticated **Cua Driver** tunnel in `bounded` mode with a global **`Cmd+Shift+Escape` / *"Let me drive"*** kill switch.
- **Swarm (`11`), Connectors (`13`), Voice (`14`), & S2 Modals:** Live parallel task cards, runtime per-app Composio policies (*"Mail · asks before sending"*), two-voice Fish Drama 3 presets & spoken tweaks (*"A little warmer"*, *"Slow down"*), and unified risk-tiered confirmation modals.

---

## Architecture

```text
 OSone Desktop Client (Electron + React + Three.js + noVNC)
  ├─ mic / speaker ────────────── LiveKit WebRTC room ─────────────────┐
  ├─ live UI state ◀── WS /osone/events ───┐                             │
  ├─ voice/tap pills ── POST /osone/actions┤                             │
  └─ Cua Driver (bounded, outbound WSS)──┼──────────┐                  │
                                         ▼          │                  ▼
 ┌─ OSone ORCHESTRATOR (:8787) ───────────────────────┼─┐  ┌─ VOICE STACK (:8788 / worker) ──┐
 │  SQLite Memory Ledger · Connector Policy Table   │ │  │  Dual-engine:                   │
 │  Zero-LLM Speakable-Pill Matcher                 │ │  │   • drama3 (LiveKit + Fish TTS) │
 │  Jev UI Director (hysteresis + mood + triage)    │ │  │   • live3  (Fish Live 3 + brain)│
 │  Unified PendingAction Bus + 60 s Undo Queue     │ │  │  Fast Brain: streaming Sonnet   │
 │  Composio v3 Tool Router (Connect Links + Gmail) │ │  │  Jev Turn Router (~100 ms)      │
 │  Orgo VNC WSS Proxy · Cua Tunnel Relay ◀─────────┘ │  └──────────────┬──────────────────┘
 └──────────────────────────┬─────────────────────────┘                 │ /v1/runs (async)
                            ▼                                           ▼
 ┌─ HERMES AGENT (Dedicated Cloud VM / Orgo, :8642) ───────────────────────────────────────┐
 │  Claude Opus main brain · SOUL.md · MEMORY.md / USER.md · cron · native computer_use    │
 │  Plugins: osone_ui · osone_memory · osone_composio · osone_user_computer                        │
 └─────────────────────────────────────────────────────────────────────────────────────────┘
```

Read the full system design in [`docs/architecture.md`](docs/architecture.md).

---

## Repository Layout

| Path | Description |
| --- | --- |
| `apps/desktop` | Electron shell, IPC config bridge, embedded bounded `CuaTunnelHost`, global kill switch |
| `packages/ui` | Reusable React + Three.js + noVNC surfaces (`StartupSequence`, `01`–`15`, `S2 Modals`) |
| `services/orchestrator` | FastAPI state bus, SQLite ledger, zero-LLM pill matcher, Jev UI Director, Composio v3 client, VNC & Cua relays |
| `services/voice` | LiveKit Agents worker (`drama3`), Fish Live 3 custom LLM brain server (`live3`), Operator onboarding, Jev turn router |
| `hermes/` | `one` Hermes profile (`SOUL.md`, `config.yaml`), installer, and 4 Hermes plugins (`osone_ui`, `osone_memory`, `osone_composio`, `osone_user_computer`) |
| `scripts/` | Desktop launcher, dry-run-by-default Orgo deploy script, Fish Live 3 agent publisher |
| `docs/` | Full architecture & research notes (Hermes, Fish Audio, Jev, Composio, Cua Driver) |

---

## Quickstart

### Prerequisites
- **Node.js 22+** and **[uv](https://docs.astral.sh/uv/)** (Python 3.12+)
- API keys in `.env` (see `.env.example`): **Anthropic**, **LiveKit Cloud**, **Fish Audio** (Drama 3), and optionally **TypeSafe / Jev**, **Composio**, and **Orgo**

### 1. Clone & enable the pre-commit secret guard
```bash
git clone https://github.com/nickvasilescu/os1-her.git
cd osone-her
git config core.hooksPath .githooks
cp .env.example .env    # fill in your keys (never commit .env)
npm install
```

### 2. Preview any UI surface immediately (no API keys required)
```bash
OSONE_PREVIEW="startup&motion" npm run dev   # 3D infinity startup sequence
OSONE_PREVIEW=home npm run dev               # 06 Desktop Home
OSONE_PREVIEW=inbox_cascade npm run dev      # 07 Spatial Inbox
OSONE_PREVIEW=made_just_now npm run dev      # 12 Generative UI cards
OSONE_PREVIEW=her_computer npm run dev       # 10 Her Computer (noVNC)
OSONE_PREVIEW=your_computer npm run dev      # 09 Your Mac (Cua bounded fence)
OSONE_PREVIEW=memory npm run dev             # 15 Memory Ledger
OSONE_PREVIEW=connectors npm run dev         # 13 Connectors
OSONE_PREVIEW=voice_picker npm run dev       # 14 Voice
OSONE_PREVIEW=modal_forget npm run dev       # S2 Read-back Confirmation Modal
```

### 3. Run the full stack locally
```bash
# 1. Install the Hermes profile + 4 OSone plugins and start Hermes API server (:8642)
./hermes/install-profile.sh
hermes -p one gateway run

# 2. Orchestrator state bus (:8787)
(cd services/orchestrator && uv run uvicorn osone_orchestrator.app:app --port 8787)

# 3. Voice worker (Onboarding + Drama 3 voice engine)
(cd services/voice && uv run python -m osone_voice.worker download-files)  # first run only
(cd services/voice && uv run python -m osone_voice.worker dev)

# 3b. Optional: Fish Live 3 brain server (:8788, requires public HTTPS)
(cd services/voice && uv run uvicorn osone_voice.brain_server:app --host 127.0.0.1 --port 8788)
python3 scripts/fish_live3_agent.py https://<public-url-of-8788>

# 4. Desktop app
npm run dev
```

*(Optional local startup audio: if you have your own licensed boot sound, drop it at `packages/ui/src/assets/init_sound.mp3` — gitignored — and `StartupSequence` will automatically lock the 3D WebGL animation and `AnalyserNode` bloom to it. Without it, the app falls back to synthesized WebAudio.)*

---

## Ubuntu / Linux

Download `osone-installer.run` from Releases and run `bash osone-installer.run`. Details: [`docs/ubuntu.md`](docs/ubuntu.md).

---

## Deploying to a Cloud VM (Orgo)

`scripts/deploy_orgo.py` defaults to a **safe dry-run** that prints the bundle file count and target VM without modifying anything:

```bash
python3 scripts/deploy_orgo.py          # dry-run (safe default)
python3 scripts/deploy_orgo.py --apply  # upload services/ + hermes/ + .env and restart Supervisor
```

---

## Security & Safety Controls

See [`AGENTS.md`](AGENTS.md) for the full control matrix. Highlights:
- **Fail-closed auth:** Orchestrator routes fail closed (`503`) if `OSONE_CLIENT_TOKEN` is unset; Composio webhooks fail closed (`503`) if `COMPOSIO_WEBHOOK_SECRET` is unset.
- **No model self-approval:** `osone_composio` rejects writes/messages/payments without a server-minted, one-time human-confirmed `approval_id`, enforces `OSONE_MAX_PAYMENT_USD` with explicit `currency` + `amount_cents`/`amount_usd`, and checks `OSONE_ALLOWED_RECIPIENTS`.
- **Bounded Mac access:** `apps/desktop/src/main/cuaHost.ts` connects outbound only (zero local ports), restricts file access to `~/Desktop`, `~/Documents`, `~/Downloads`, blocks Terminal/Keychain/System Settings/password managers, disables telemetry, and binds **`Cmd+Shift+Escape`** globally to revoke all permissions immediately.
- **Local-only test guards:** `conftest.py` in both Python services aborts pytest if any DB/service URL points to a non-local host.

---

## Tests & Lint

```bash
(cd services/orchestrator && uv run ruff check . && uv run pytest -q)
(cd services/voice && uv run ruff check . && uv run pytest -q)
npm run typecheck
npm run build
```

---

## License

[MIT](LICENSE)
