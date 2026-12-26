# Execution Console

**Product framing:** the **primary** frontend is **Multi-Agent Chat** (message → multi-provider replies → optional **joint recommendation**). Compression, implementation-task generation, run completion/decision records, and legacy template summaries remain available under **Workflow & export tools**. Conversation selection, export, and deletion are available in Chats. The UI is intentionally **calm and chat-forward** (warm neutrals, system font stack, centered transcript, soft composer card) without a heavy UI framework.

## Local-first workspace update

The current release includes local Ollama and local OpenAI-compatible adapters, a persistent model registry, model discovery and synthetic connection testing, a chat-focused workspace and a persisted non-reasoning activity timeline. Select trusted loopback runtimes only; use Ollama local-only mode. Hosted providers remain optional and disabled by default. The explicit mock demo is available without keys. No model downloads or fallback calls to paid providers occur. A configured local endpoint is on the backend machine (not the browser or phone). The chat now supports independent replies, event-driven multi-model discussion in ten-message batches, and model-mediated synthesis with separately identified deterministic fallback. See the [root quick start](../README.md).

| Endpoint | Purpose |
| --- | --- |
| GET /local-models | Saved runtime settings and last discovered models |
| PUT /local-models/settings | Configure loopback backend and URL |
| POST /local-models/discover | Refresh eligible chat models; exclude known embeddings and check Ollama model capabilities |
| POST /local-models/test | Synthetic one-model reply test |
| GET /runs/{id}/activity | Recent actual agent lifecycle events |
| POST /runs/{id}/orchestrate | Start independent, discussion, or consensus flow; discuss again or synthesize |
| GET /runs/{id}/deliberation | Saved discussion messages and current batch progress |
| POST /runs/{id}/cancel | Stop active work on a turn |
| GET /conversations/{id}/export/markdown | Plain-text Markdown for all turns and visible model responses |
| DELETE /conversations/{id} | Delete the conversation and its run-scoped data; returns 409 if a turn is active |

## Local deployment and operational monitoring

Run `python scripts/launch_local.py` from this directory (or `python3` on Linux/macOS); see the [root quick start](../README.md) for requirements, ports, local storage, reinstall options and the synthetic prompt. PowerShell and shell wrappers are also available in `scripts/`. This is a local production frontend build served via Vite Preview, not a hardened public web service. Only the processes spawned by the launcher are stopped when it exits normally.

- `GET /health` reports API responsiveness.
- `GET /ops/monitor` reports local runtime and storage status, active work and per-provider operational metrics (call and failure counts, response time, and token and fee information when available).
- Live activity records show request lifecycle, not private chain-of-thought or hidden model reasoning.
- `GET /ops/preflight` remains a separate non-inference deployment checklist. Public deployment is outside this local launcher’s scope.

**Chat modes:** Independent = separate responses; Discussion = natural model-to-model conversation addressed by speaker names using a bounded shared transcript; each available model sees completed messages as they arrive and can respond immediately, without a global round barrier; Consensus = synthesis. The room controls allow another ten-message discussion batch, synthesis of available replies, and stopping an active request. Synthesis can be requested in Independent and Discussion as well. All selected models (up to eight) are dispatched concurrently by default. Configure 1–8 concurrent requests, a 10–300 s timeout and ten additional successful discussion messages per trigger (bounded attempts; failure or cancellation may end early). Ollama or another runtime may still schedule requests according to available memory. Cancellation and timeouts can prevent subsequent application work; an external runtime may take time to stop an already-started inference.

Metrics are operational evidence, not accuracy or agreement scores. Local inference has no per-token API fee; electricity, hardware and runtime costs are not calculated as fees. Unreported token or cost values should not be interpreted as measured zero.

## Earlier slices (historical; current defaults are described above)

- **Mocks:** always available; deterministic, no network; **never** require external-provider confirmation. **Mock demo room models:** `mock_chatgpt` (**Mock ChatGPT**), `mock_claude` (**Mock Claude**), `mock_gemini` (**Mock Gemini**) — clearly labeled stand-ins that echo the user’s topic (shopping, planning, or software workflows) without live web or prices. **Compatibility only:** legacy IDs `mock_generalist` / `mock_critic` / `mock_recommender` still **resolve** to the same adapters as `mock_chatgpt` / `mock_claude` / `mock_gemini` for older clients; new fanout rows should use the canonical IDs. **Fanout uses `raw_ask`** so models answer the natural user message; the **reframed prompt** stays a separate artifact for **Advanced**. **Development / regression mocks:** `mock_architect`, `mock_dev_critic`, `mock_implementer` (repo-scaffold text), plus `mock_faulty`. Real product answers and current shopping data require **real providers** (and eventually search), not mocks alone.
- **Real providers (opt-in):** `openai_responses` (OpenAI Responses API), `anthropic_messages` (Anthropic Messages API), official Python SDKs only.
- **Global gating:** `ENABLE_REAL_PROVIDERS=true` **and** the matching API key must be set on the **server**. Otherwise adapters record `provider_disabled:` and **no outbound call** is made.
- **Readiness + smoke (Slice):** `GET /providers/readiness` summarizes whether real providers are globally enabled and per-vendor configured/enabled (no secrets). `POST /providers/smoke-test` sends one short prompt through **selected** real adapters only, with **`external_provider_confirmation: true` required**; it does **not** create runs. The **Agent room** UI surfaces readiness, `.env` setup help, and the smoke action; hosted models are only selectable after explicit backend opt-in.
- **Sensitivity policy (external providers only):** the strictest sensitivity across a run's complete parent lineage governs both policy preview and fanout. `work-related`, `private`, and `sensitive` require `external_provider_confirmation: true` on each fanout request; the UI clears its consent checkbox after each send and when starting/changing context. `shareable` and `project-related` allow external fanout without that flag only when no stricter ancestor exists. Mock/local providers never require this confirmation. Blocked attempts persist `external_provider_blocked:` on the provider run. The request flag is a gate, not a durable consent audit record.
- **Policy preview:** `POST /runs/{run_id}/provider-policy` with `{ "selected_providers": [...] }` returns per-provider decisions and warning levels (no outbound calls).
- **Secrets:** use `backend/.env` from `.env.example`; never commit `.env`. The frontend never receives API keys.
- **Private network access (not public):** backend **CORS** defaults to `http://127.0.0.1:5173` and `http://localhost:5173`. Set **`EXECUTION_CONSOLE_CORS_ORIGINS`** (comma-separated) for Tailscale/LAN phone dev URLs. Frontend API URL: **`VITE_EXECUTION_CONSOLE_API_BASE_URL`** in `frontend/.env` (see `frontend/.env.example`). There is **no production auth** yet—use only on a **trusted** Tailscale or LAN; **do not** port-forward or expose URLs on the public internet.
- **Run completion (Slice 8):** `GET /runs/{id}/review` returns `recommended_completion_type`, `missing_items`, and `completion_status`. `POST /runs/{id}/complete` with a **decision record** sets `completion_status` to **`completed`**, or **`deferred`** when `compressed_output_type` is **`defer_with_reason`**, writes a row to **`decision_records`**, and creates a **`decision_record`** artifact. Markdown/JSON exports include **Decision Records** and **Completion**.
- **Completion is terminal in MVP:** once a run is `completed` or `deferred`, `POST /runs/{id}/complete` returns **409 Conflict** and does not create another decision record/artifact. A future slice may add explicit reopen/revision flows.
- **Single-user auth gate (Slice 10):** optional login protection for private VPS/public-domain testing. Endpoints: `GET /auth/status`, `POST /auth/login`, `POST /auth/logout`. When enabled, all endpoints except `/health` and `/auth/*` require authentication.
- **Slice 11 deployment readiness (no deploy):** adds VPS/Coolify deployment checklist, production env template, reverse-proxy assumptions, Docker/compose examples, SQLite backup guidance, and deployment risk audit docs.
- **Slice 11 UI polish:** desktop/mobile frontend layout refreshed with clearer workflow steps, improved provider/run cards, stronger status/warning visuals, and consistent controls. No backend behavior, provider policy, or security model changes.
- **Chat-first recenter:** main UX is **Multi-Agent Chat**; execution and decision utilities are under **Workflow & export tools** (see root `README.md` and `docs/PRODUCT_SPEC.md`).
- **Conversational shell UI:** sidebar (new chat + history), centered conversation column, sticky bottom composer with agent presets and collapsible agent settings; **Advanced tools** collapsed separately.
- **Conversation continuity:** while each message is still stored as a **run**, the main composer sends **`POST /runs/{id}/follow-up`** when a chat is active so agents receive bounded prior context on fanout. **`GET /runs/{id}/conversation-thread`** drives multi-turn display in the main column. **New chat** clears the active run and starts a new `conversation_id`. Internal reframe text is not injected into normal fanout prompts. **Default mocks** use that bounded context with **deterministic topic inference** (e.g. laptop thread + short follow-up) so replies stay on-topic; they are not web/search agents.
- **Ops preflight endpoint:** `GET /ops/preflight` reports quick readiness checks for VPS trial (auth/cookie/CORS posture) without making external calls.

## Database

- Default SQLite: `backend/data/execution_console.db`
- Tests / verifier: `EXECUTION_CONSOLE_DB_PATH`

## Backend Commands (PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
python scripts\verify_backend.py
uvicorn app.main:app --reload
```

Server (desktop default): `http://127.0.0.1:8000`

**Phone / Tailscale (trusted network only):** bind all interfaces, e.g.

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Or: `.\scripts\run_backend_lan.ps1` from `execution-console` (starts uvicorn on `0.0.0.0:8000`).

Add the phone’s Vite origin to **`EXECUTION_CONSOLE_CORS_ORIGINS`** in `backend/.env`, for example:

`http://127.0.0.1:5173,http://localhost:5173,http://100.x.y.z:5173`

## Frontend Commands (PowerShell)

```powershell
cd frontend
npm install
npm run dev
```

**Reach Vite from a phone on the same Tailscale/LAN:**

```powershell
npm run dev -- --host 0.0.0.0
```

Or: `.\scripts\run_frontend_lan.ps1` from `execution-console`.

Set **`VITE_EXECUTION_CONSOLE_API_BASE_URL`** (e.g. `http://100.x.y.z:8000`) so the phone loads the UI from the dev server but calls the API on your desktop.

## Environment

Example file: `backend/.env.example`

```env
OPENAI_API_KEY=
OPENAI_MODEL=gpt-5.2
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-sonnet-4-5
ENABLE_REAL_PROVIDERS=false
# EXECUTION_CONSOLE_CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173
# EXECUTION_CONSOLE_AUTH_ENABLED=false
# EXECUTION_CONSOLE_AUTH_USERNAME=
# EXECUTION_CONSOLE_AUTH_PASSWORD_HASH=
# EXECUTION_CONSOLE_SESSION_SECRET=
# EXECUTION_CONSOLE_SESSION_COOKIE_NAME=execution_console_session
# EXECUTION_CONSOLE_SESSION_TTL_HOURS=24
# EXECUTION_CONSOLE_COOKIE_SECURE=false
```

Example file: `frontend/.env.example`

```env
VITE_EXECUTION_CONSOLE_API_BASE_URL=http://127.0.0.1:8000
```

- **Mock-only:** leave `ENABLE_REAL_PROVIDERS=false` (or unset) and/or leave keys blank. Tests and the default verifier use this mode; **no real network calls** in `pytest`.
- **Real providers:** set keys and `ENABLE_REAL_PROVIDERS=true`, restart `uvicorn`. Optional: run `python scripts\verify_backend.py` with those variables set in the shell to attempt the optional live smoke step (see script output; failures are WARN only).
- **Auth disabled (default local dev):** app behaves as before.
- **Auth enabled:** configure username/password hash/session secret; then login in UI or call `/auth/login`. For HTTPS deployments set `EXECUTION_CONSOLE_COOKIE_SECURE=true`.

Generate password hash locally:

```powershell
cd backend
python scripts\hash_password.py
```

Deployment smoke script (against running backend):

```powershell
cd backend
python scripts\deploy_smoke.py --base-url "http://127.0.0.1:8000"
```

## Endpoints

### Auth

```powershell
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/auth/status"
```

```powershell
$body = @{ username = "YOUR_USERNAME"; password = "YOUR_PASSWORD" } | ConvertTo-Json
Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/auth/login" -ContentType "application/json" -Body $body
Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/auth/logout" -ContentType "application/json" -Body "{}"
```

See also `..\docs\AUTH_SETUP.md` for full auth setup.

Deployment readiness docs:

- `..\docs\DEPLOYMENT_CHECKLIST.md`
- `..\docs\DEPLOYMENT_RISK_AUDIT.md`
- `backend\.env.production.example`
- `..\execution-console\docker-compose.vps.example.yml`

### Providers

```powershell
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/providers"
```

Response entries include `configured`, `enabled`, and `disabled_reason` (no key material).

### Provider policy (preview)

```powershell
$runId = "YOUR_RUN_ID"
$body = @{ selected_providers = @("mock_architect", "openai_responses") } | ConvertTo-Json
Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs/$runId/provider-policy" -ContentType "application/json" -Body $body
```

### Follow-up turn (same conversation)

```powershell
$parentRunId = "YOUR_RUN_ID"
$body = @{ message = "Follow-up question here" } | ConvertTo-Json
Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs/$parentRunId/follow-up" -ContentType "application/json" -Body $body
```

Then call `reframe` and `fanout` on the **returned** run id as usual.

### Conversation thread

```powershell
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/runs/$runId/conversation-thread"
```

### Fanout (mock example)

```powershell
$runId = "YOUR_RUN_ID"
$body = @{
  selected_providers = @("mock_chatgpt", "mock_claude", "mock_gemini")
  provider_roles = @{
    mock_chatgpt = "researcher"
    mock_claude = "critic"
    mock_gemini = "synthesizer"
  }
} | ConvertTo-Json -Depth 5

Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs/$runId/fanout" -ContentType "application/json" -Body $body
```

### Fanout (real providers — only when enabled on server)

Use `openai_responses` and/or `anthropic_messages` in `selected_providers` with appropriate `provider_roles`. If the provider is disabled, the run row will have `status: "error"` and a `provider_disabled:` message, without failing the whole fanout. For restricted sensitivities, add `external_provider_confirmation = $true` when you intend to send the prompt externally.

### Testing policy behavior

- Run `pytest` (uses fakes; **no** real network).
- Run `python scripts\verify_backend.py` without API keys; it creates a **sensitive** run, checks `/provider-policy`, and asserts fanout without confirmation does not call OpenAI (patched client).

### Synthesis

```powershell
Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs/$runId/synthesize" -ContentType "application/json" -Body "{}"
```

### Exports

```powershell
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/runs/$runId/export/markdown"
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/runs/$runId/export/json"
```

JSON `content` includes `provider_runs` (no API keys).
