# OSone Agent & Contributor Safety Rules

Every rule below is backed by an enforced control in code, git hooks, or CI—not prose alone.

| Rule | Enforced by | Safe command |
|---|---|---|
| Never commit `.env`, `desktop.env`, `*.db`, `*.tgz`, `*.b64`, or live keys | `.gitignore` + `.githooks/pre-commit` (`git config core.hooksPath .githooks`) | `git status -s` |
| Never run tests against remote/production DBs or live `.env` | `services/orchestrator/tests/conftest.py` & `services/voice/tests/conftest.py` abort on non-local hosts or non-temp `OSONE_STATE_DIR` | `(cd services/orchestrator && uv run pytest -q)` · `(cd services/voice && uv run pytest -q)` |
| Never deploy or restart live Orgo services accidentally | `scripts/deploy_orgo.py` defaults to `--dry-run` and prints a live-VM hazard warning | `python3 scripts/deploy_orgo.py` (dry-run) · `python3 scripts/deploy_orgo.py --apply` (explicit deploy) |
| Never execute write/message/payment tools without human confirmation & caps | `hermes/plugins/osone_composio/__init__.py` enforces `OSONE_MAX_PAYMENT_USD`, explicit `currency` + `amount_cents`/`amount_usd`, `OSONE_ALLOWED_RECIPIENTS`, and server-verified one-time `approval_id` (`/osone/approvals/{id}/verify`) | Configure via Connectors (`13`) or `.env` |
| Never expose unauthenticated orchestrator or unsigned Composio webhooks | `services/orchestrator/osone_orchestrator/app.py` fails closed when `OSONE_CLIENT_TOKEN` or `COMPOSIO_WEBHOOK_SECRET` is unset | Set both in `.env` |
| Never run unbounded actions on the user's Ubuntu computer | `apps/desktop/src/main/cuaHost.ts` enforces v3 bounded allowlist (`~/Desktop`, `~/Documents`, `~/Downloads`, no Terminal/Passwords and Keys/1Password) + global `Ctrl+Shift+Esc` kill switch | Say `"Let me drive"` or press `Ctrl+Shift+Esc` |
