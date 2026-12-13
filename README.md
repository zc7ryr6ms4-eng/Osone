> **OSone** is the Ubuntu fork of [nickvasilescu/os1-her](https://github.com/nickvasilescu/os1-her) (MIT). The assistant is called **One**. Since 2.0.0 it uses one AI only: a language model on your own computer. Ubuntu install: [`docs/ubuntu.md`](docs/ubuntu.md).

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
    Local language model · local speech in German · Three.js presence · everything by voice
  </p>
  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-cd4f33.svg" alt="MIT License" /></a>
    <img src="https://img.shields.io/badge/python-3.12%2B-38281e.svg" alt="Python 3.12+" />
    <img src="https://img.shields.io/badge/desktop-Electron%20%2B%20React%20%2B%20Three.js-a84832.svg" alt="Electron + React + Three.js" />
    <a href="OSone.md"><img src="https://img.shields.io/badge/docs-OSone.md-d4bc9a.svg" alt="OSone.md" /></a>
  </p>
  <br />
  <img src="assets/screenshots/01-startup.png" width="820" alt="OSone 3D Infinity Startup Sequence" />
</div>

---

## What it is

OSone is a voice-first personal system for Ubuntu with GNOME. You talk to **One**, and she answers in German.

- **One AI, on your computer.** One thinks with a language model in [Ollama](https://ollama.com) (`qwen3.5:4b` by default). Speech recognition (faster-whisper) and the voices (Ramona, Jürgen) run on the computer too. No sentence and no memory entry goes to an AI service on the internet; the code holds no key and no client for one.
- **Everything by voice.** Spoken commands for tabs, programs, memory, backups, weather, mail, calendar, press and music are matched by fixed rules and carried out by the program, not by the model.
- **The internet only to look things up.** Web search, pages, weather, press, mail, and the pages shown in the browser, delivery and game tabs.
- **Text from outside gives no orders.** What One reads on the web or in a mail is marked as data; after reading it she can save nothing in the same answer, and a lookup the model was never offered is never carried out.

The full description, in German, is [`OSone.md`](OSone.md). It is updated with every version and shipped with every release.

Until 1.5.1 OSone could also use Claude online and showed Muse (Meta) in a tab, and the code still carried the cloud models of the original project (Hermes, Jev, Fish Audio). All of that was removed in 2.0.0.

---

## Install on Ubuntu

Download `osone_<version>_amd64.deb` from [Releases](https://github.com/zc7ryr6ms4-eng/Osone/releases) and install it:

```bash
sudo apt install ./osone_2.0.0_amd64.deb     # install or update
bash osone-uninstall.sh                      # remove everything again
```

The first start sets up the language model, speech and the audio server in a guided window. Details: [`docs/ubuntu.md`](docs/ubuntu.md).

---

## Repository Layout

| Path | Description |
| --- | --- |
| `apps/desktop` | Electron window, the setup of the first start, the locked-down web views |
| `packages/ui` | React + Three.js surfaces and tabs |
| `services/orchestrator` | FastAPI on `127.0.0.1:8787`: state, memory ledger, the apps on this computer (mail, calendar, press, weather, office, photos), spoken-phrase matcher, UI director (rules only) |
| `services/voice` | LiveKit Agents worker: turns, spoken commands, the brain (`brain.py`, one call to Ollama per answer), One's persona (`SOUL.md`), first-run interview |
| `services/pocket` | Jürgen's voice (Pocket TTS) as its own small service |
| `installer/` | `install.sh` (setup of the services) and `uninstall.sh` |
| `scripts/` | Build, window tests, speech test, probes |
| `docs/` | `ubuntu.md`, and notes of the original project on its connector and canvas parts |

Parts of the original project that are still in the code but not used by OSone on a local installation, and that are not AI models: the Composio connector client, the VNC view of a cloud computer, and the Cua driver relay. Without keys they do nothing.

---

## Development

```bash
git config core.hooksPath .githooks          # pre-commit guard against committing secrets
cp .env.example .env                         # never commit .env
npm install

(cd services/orchestrator && uv run uvicorn osone_orchestrator.app:app --port 8787)
(cd services/voice && uv run python -m osone_voice.worker dev)
npm run dev
```

A local Ollama with the model, a Speaches server and a LiveKit server are needed for a conversation; `installer/install.sh` sets them up.

```bash
(cd services/orchestrator && uv run pytest -q)
(cd services/voice && uv run pytest -q)
npm run typecheck
```

---

## Security & Safety Controls

See [`AGENTS.md`](AGENTS.md). Highlights:
- **Fail-closed auth:** Orchestrator routes fail closed (`503`) if `OSONE_CLIENT_TOKEN` is unset; Composio webhooks fail closed (`503`) if `COMPOSIO_WEBHOOK_SECRET` is unset.
- **Outside text is data:** see above; enforced in `services/voice/osone_voice/brain.py` and tested in `tests/test_outside_text.py`.
- **Public addresses only:** One fetches web pages only from addresses checked to be public (`services/orchestrator/osone_orchestrator/web.py`).
- **Local-only test guards:** `conftest.py` in both Python services aborts pytest if a service URL points to a non-local host.

---

## License

[MIT](LICENSE). Original project: [nickvasilescu/os1-her](https://github.com/nickvasilescu/os1-her) by Nick Vasilescu.
