# OSone Agent & Contributor Safety Rules

Every rule below is backed by an enforced control in code, git hooks, or CI—not prose alone.

| Rule | Enforced by | Safe command |
|---|---|---|
| Never commit `.env`, `desktop.env`, `*.db`, `*.tgz`, `*.b64`, or live keys | `.gitignore` + `.githooks/pre-commit` (`git config core.hooksPath .githooks`) | `git status -s` |
| Never run tests against remote/production DBs or live `.env` | `services/orchestrator/tests/conftest.py` & `services/voice/tests/conftest.py` abort on non-local hosts or non-temp `OSONE_STATE_DIR` | `(cd services/orchestrator && uv run pytest -q)` · `(cd services/voice && uv run pytest -q)` |
| Never expose an unauthenticated orchestrator, and never add a webhook that takes calls from outside this computer | `services/orchestrator/osone_orchestrator/app.py` fails closed when `OSONE_CLIENT_TOKEN` is unset; `services/orchestrator/tests/test_state_bus.py` checks that the webhook of the original project is gone | Set it in `.env` |
| Never add a client, key field or switch for an AI service on the internet; One thinks only with the model on this computer | `.github/workflows/build-linux.yml` fails the build if the installed settings hold such a key, the services' environments install such a library, or the installed code names one; `services/voice/tests/test_outside_text.py` (a lookup the model was never offered is never carried out) | `(cd services/voice && uv run pytest -q)` |
| Never run unbounded actions on the user's Ubuntu computer | `apps/desktop/src/main/cuaHost.ts` enforces v3 bounded allowlist (`~/Desktop`, `~/Documents`, `~/Downloads`, no Terminal/Passwords and Keys/1Password) + global `Ctrl+Shift+Esc` kill switch | Say `"Let me drive"` or press `Ctrl+Shift+Esc` |
