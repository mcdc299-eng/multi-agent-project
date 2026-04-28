# Multi-Agent Project

This repository delivers a **Multi-Agent Chat** experience: one UI to message several AI models/providers in one room, read their individual replies, optionally **confer** for a **joint recommendation**, and keep **chat history** (persisted as runs). The same codebase still includes **advanced execution utilities** (compression, implementation handoff, decision records, exports)—see `docs/PRODUCT_SPEC.md`.

Implemented through **Slice 11** (stack) plus ongoing UX direction above:

- Slices 1–4: prompt reframing, compression, SQLite persistence, artifacts, mock provider fanout, local synthesis, exports.
- **Slice 5:** **opt-in** real providers using official SDKs only:
  - **OpenAI** — Responses API (`openai` package), provider id `openai_responses`
  - **Anthropic** — Messages API (`anthropic` package), provider id `anthropic_messages`
- Real calls require `ENABLE_REAL_PROVIDERS=true` **and** API keys in server environment (see `execution-console/backend/.env.example`). **No keys are committed.** Keys are never sent to the frontend.
- **Slice 6:** **Per-run sensitivity policy** and **explicit confirmation** (`external_provider_confirmation` on fanout, plus `POST /runs/{run_id}/provider-policy`) so work-related, private, and sensitive runs do not fan out to external-network providers unless the client confirms. Mock/local providers never require this confirmation. See `docs/SECURITY_NOTES.md` and `docs/PROVIDER_STRATEGY.md`.
- **Slice 7:** **Private / LAN / Tailscale-friendly access** (not public): backend **CORS** defaults to local Vite origins only (`EXECUTION_CONSOLE_CORS_ORIGINS` for extra origins), configurable **API base URL** in the frontend (`VITE_EXECUTION_CONSOLE_API_BASE_URL`), helper scripts under `execution-console/scripts/`, and mobile-friendly UI. **No auth** and **no public hosting**—use only on a trusted private network; do not port-forward. See `docs/PHONE_ACCESS_PLAN.md`.
- **Slice 8:** **Run review and decision records**—every run can be **completed** (or **deferred**) with an explicit `compressed_output_type` in `{ decision, implementation_task, experiment, artifact, behavior_change, defer_with_reason }`. `GET /runs/{id}/review` surfaces a deterministic checklist; `POST /runs/{id}/complete` persists a **decision record**, updates **completion_status** (`completed` or `deferred` for `defer_with_reason`), and creates a **`decision_record` artifact**. Exports include decision records and completion fields. Completion is terminal for MVP: re-completing a closed run returns **409 Conflict** (future slices may add explicit reopen/revision).
- **Slice 10:** **Single-user authentication gate** for private VPS/public-domain testing. Auth is off by default for local development (`EXECUTION_CONSOLE_AUTH_ENABLED=false`). When enabled, protected endpoints require login via HttpOnly signed session cookie (`/auth/login`, `/auth/logout`, `/auth/status`).
- **Slice 11:** **Deployment readiness without deploying**: production env template, Docker/compose examples, deployment checklist, risk audit, backup/restore guidance, and preflight/smoke runbook docs.
- **Conversation continuity (lightweight):** the UI keeps an **active chat**—follow-up messages use `POST /runs/{run_id}/follow-up` so each turn is still a **run** in SQLite, linked by optional `parent_run_id` and shared `conversation_id`. Fanout builds a **bounded** “Conversation so far” block from prior turns (user `raw_ask` and truncated agent text only—**no** internal reframe wrapper, run ids, or provider ids in that prompt). **New chat** starts a fresh thread. Full conversation tables or multi-run export may come later.
- **Mock providers** remain the default for tests and for `ENABLE_REAL_PROVIDERS=false`. Default **room** mocks (**Mock ChatGPT**, **Mock Claude**, **Mock Gemini**) are deterministic local stand-ins—not live OpenAI, Anthropic, or Google services; they echo the user’s topic without web lookup. **Development scaffold** mocks remain for regression tests. **Real** OpenAI/Anthropic adapters stay opt-in and policy-gated. True shopping or domain truth needs **real providers** (and future search), not mocks alone.

Still excluded: Gemini, Perplexity, Grok, Copilot APIs, LibreChat/Open WebUI, browser automation, multi-user enterprise auth, and production-hardening/public rollout.

## Repository Layout

- `docs/`: product, architecture, **`SECURITY_NOTES.md`**
- `foundation/`: evaluation notes
- `execution-console/backend/`: FastAPI, tests, verifier
- `execution-console/frontend/`: React + Vite + TypeScript UI

## Database Location

- SQLite: `execution-console/backend/data/execution_console.db`
- Tests / verifier: set `EXECUTION_CONSOLE_DB_PATH` to an isolated path.

## Environment (backend)

Copy `execution-console/backend/.env.example` to `execution-console/backend/.env` (local only). For phone access from another device, copy `execution-console/frontend/.env.example` to `execution-console/frontend/.env` and set `VITE_EXECUTION_CONSOLE_API_BASE_URL` to your desktop’s API URL (Tailscale or LAN IP).

| Mode | Settings |
|------|-----------|
| **Mock-only** (default tests / CI) | `ENABLE_REAL_PROVIDERS=false` or unset; omit or blank API keys. |
| **Real providers locally** | `ENABLE_REAL_PROVIDERS=true`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` set. |
| **Phone / Tailscale** | Backend: `uvicorn ... --host 0.0.0.0 --port 8000` on trusted network; set `EXECUTION_CONSOLE_CORS_ORIGINS` to include your phone’s dev origin (e.g. `http://100.x.y.z:5173`). Frontend: `npm run dev -- --host 0.0.0.0` and matching `VITE_EXECUTION_CONSOLE_API_BASE_URL`. |

## Backend Commands (PowerShell)

```powershell
cd execution-console\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
python scripts\verify_backend.py
uvicorn app.main:app --reload
```

`verify_backend.py` passes **without** API keys (includes sensitive-run policy and blocked fanout checks with a faked OpenAI client). An **optional** live-network smoke step runs only if restored environment has `ENABLE_REAL_PROVIDERS=true` and both keys; otherwise it prints `SKIP`.

## Frontend Commands (PowerShell)

```powershell
cd execution-console\frontend
npm install
npm run dev
```

**Reach dev server from another device (trusted LAN / Tailscale only):**

```powershell
cd execution-console\frontend
npm run dev -- --host 0.0.0.0
```

Optional helpers: `execution-console\scripts\run_backend_lan.ps1` and `run_frontend_lan.ps1`.

## API Endpoints (high level)

- `GET /health`
- `GET /providers` — mocks + real provider metadata (`configured`, `enabled`, `disabled_reason`; **no secrets**)
- `GET /providers/readiness` — real providers only (OpenAI / Anthropic): enabled flags, reasons, and setup **notes** (**no secrets**)
- `POST /providers/smoke-test` — optional **stateless** live check (real providers only; requires `external_provider_confirmation`; does not create runs)
- `POST /runs/{run_id}/provider-policy` — policy preview for selected providers (no outbound calls; **no secrets**)
- `GET /runs/{run_id}/review` — run review (recommended completion type, missing items)
- `POST /runs/{run_id}/decision-records` / `GET .../decision-records` — decision record CRUD (persisted)
- `POST /runs/{run_id}/complete` — complete or defer run + decision artifact
- `POST /runs/{run_id}/follow-up` — create the next turn in the same conversation (client then calls reframe / fanout as today)
- `GET /runs/{run_id}/conversation-thread` — ordered turns (run + provider_runs) for the same `conversation_id`
- `POST /runs/{run_id}/fanout` — persists `provider_runs` (`status`: `success` or `error`; policy-blocked externals use `external_provider_blocked:` errors)
- `POST /runs/{run_id}/synthesize` — **joint recommendation** (agents confer) in the chat UI
- Plus reframe, compress, implementation-task, artifacts, exports (see `execution-console/README.md`)

See `execution-console/README.md` for PowerShell examples and `docs/SECURITY_NOTES.md` for key handling.

Read the current audit: `docs/MVP_READINESS_AUDIT.md`.
Auth setup reference: `docs/AUTH_SETUP.md`.
Deployment readiness references: `docs/DEPLOYMENT_CHECKLIST.md`, `docs/DEPLOYMENT_RISK_AUDIT.md`.
