# MVP Readiness Audit

Date: 2026-04-27

> **Product direction (post-audit):** the **primary** experience is **Multi-Agent Chat** (multi-provider replies + optional **joint recommendation** / confer). Run completion, implementation-task generation, and exports are **advanced** utilities; see `docs/PRODUCT_SPEC.md` and `docs/MVP_SCOPE.md`.

> Note: this audit captured status before Slice 10 auth gate. See `docs/AUTH_SETUP.md` for the current single-user authentication controls.

## Current implementation summary

Slices 1-8 are implemented and coherent:

- Slice 1: project/docs foundation + minimal FastAPI.
- Slice 2: deterministic compression, tests, verifier, basic frontend.
- Slice 3: SQLite persistence for runs/artifacts/implementation tasks + exports.
- Slice 4: provider abstraction, mock fanout, persisted provider runs, local synthesis.
- **Default room mocks (product):** `mock_chatgpt`, `mock_claude`, `mock_gemini` (**Mock ChatGPT / Mock Claude / Mock Gemini**) provide conversational, model-flavored placeholder outputs; legacy IDs alias to the same adapters. **Scaffold** mocks (`mock_architect`, `mock_dev_critic`, `mock_implementer`, `mock_faulty`) remain for deterministic regression tests. Joint synthesis merges successful model replies without external APIs, using display names in user-facing copy.
- Slice 5: opt-in OpenAI/Anthropic adapters (official SDKs).
- Slice 6: sensitivity-aware external provider confirmation policy + provider-policy endpoint.
- **Real-provider readiness / smoke:** `GET /providers/readiness` (OpenAI + Anthropic only, no secrets) and **`POST /providers/smoke-test`** (stateless, real adapters only, **`external_provider_confirmation` required**). The **Agent room** surfaces readiness, `.env` help, and an optional smoke action; mocks remain the default for chat.
- Slice 7: private-network readiness (CORS defaults, configurable frontend API base URL, LAN/Tailscale docs/scripts, mobile polish).
- Slice 8: run review + decision records + terminal run completion/defer semantics + completion fields in exports.

## End-to-end workflow

**Chat-first (primary UI):** send message → create run (or **`POST /runs/{id}/follow-up`** when a chat is active) → internal reframe → provider fanout (with **bounded** prior-turn context, no reframe leakage) → optional **joint recommendation** (synthesize). Recent chats = run list; the main column can show **multiple turns** in the same `conversation_id`. **New chat** clears the active run and starts a fresh conversation id.

**Advanced (still in API + UI):** compression, implementation task, run review/complete, exports—unchanged endpoints, collapsed under **Advanced** in the frontend.

Legacy numbered workflow (still valid at the API level):

1. Create run (`POST /runs`) with run type + sensitivity, or append a turn with `POST /runs/{id}/follow-up` (then reframe/fanout on the **new** run id).
2. Reframe (`POST /runs/{id}/reframe`).
3. Select providers in UI.
4. Policy check (`POST /runs/{id}/provider-policy`), including confirmation requirements.
5. Fanout (`POST /runs/{id}/fanout`) with mock providers by default.
6. Synthesize (`POST /runs/{id}/synthesize`) — **joint recommendation** in the chat UI.
7. Compress (`POST /runs/{id}/compress`).
8. Generate implementation task (`POST /runs/{id}/implementation-task`).
9. Review (`GET /runs/{id}/review`) for recommended completion + missing items.
10. Complete run (`POST /runs/{id}/complete`) with decision record.
11. Export Markdown/JSON (`GET /runs/{id}/export/markdown|json`).

## Verification results

### `pytest`

```text
77 passed (conversation continuity + existing suite)
```

### `python scripts\verify_backend.py`

```text
PASS: GET /health
INFO: CORS allow_origins (from get_settings, diagnostic): ['http://127.0.0.1:5173', 'http://localhost:5173']
PASS: GET /providers (mocks + real entries, real disabled without keys)
PASS: POST /runs
PASS: POST /runs/{run_id}/reframe
PASS: POST /runs/{run_id}/fanout
PASS: GET /runs/{run_id}/provider-runs
PASS: POST /runs/{run_id}/synthesize
PASS: synthesis_summary artifact exists
PASS: GET /runs/{run_id}/export/markdown includes provider runs
PASS: GET /runs/{run_id}/export/json includes provider_runs
PASS: POST /runs (sensitive, for provider policy)
PASS: POST /runs/{sensitive}/reframe
PASS: POST /runs/{id}/provider-policy (sensitive: external requires confirmation, high warning)
PASS: POST /runs/{sensitive}/fanout blocks external without confirmation
PASS: POST /runs/{run_id}/compress
PASS: POST /runs/{run_id}/implementation-task
PASS: GET /runs/{run_id}/artifacts
PASS: GET /runs/{run_id}/review
PASS: POST /runs/{run_id}/complete
PASS: second completion blocked for closed run
PASS: decision_record artifact exists after complete
PASS: GET /runs/{run_id}/export/markdown includes Decision Records and Completion
PASS: GET /runs/{run_id}/export/json includes decision_records
PASS: backend verification complete
SKIP: optional real provider smoke (ENABLE_REAL_PROVIDERS not true in restored env)
```

### `npm run build`

```text
> execution-console-frontend@0.1.0 build
> tsc -b && vite build

vite v5.4.21 building for production...
transforming...
✓ 39 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                   0.41 kB │ gzip:  0.28 kB
dist/assets/index-Dhu_W6Gk.css    2.48 kB │ gzip:  0.87 kB
dist/assets/index-Cf6XZLge.js   164.42 kB │ gzip: 51.27 kB
✓ built in 503ms
```

## MVP usability assessment

- Can a user complete a full local run? **Yes** (create -> reframe -> fanout -> synthesize -> compress -> implementation task -> review -> complete -> export).
- Can a user use mock providers safely? **Yes** (default mode, no external network).
- Can a user enable OpenAI/Anthropic intentionally? **Yes** (`ENABLE_REAL_PROVIDERS=true` + API keys; otherwise disabled with explicit errors).
- Can a user access from phone over private network? **Yes**, with LAN/Tailscale setup + explicit CORS/API base URL config.
- Can outputs be persisted and exported? **Yes** (SQLite + markdown/json exports + provider runs + decision records + completion fields).
- Can a run be terminally completed? **Yes** (`completed`/`deferred`; duplicate completion blocked with 409).

## Security and privacy assessment

Current posture is reasonable for local/private MVP usage:

- `.env` handling: keys are server-side, `.env` ignored, `.env.example` provided.
- Frontend key exposure: no API key fields or key transmission in frontend code.
- Provider confirmation policy: enforced for work-related/private/sensitive external fanout.
- CORS defaults: local-only (`127.0.0.1` + `localhost` for Vite); no wildcard by default.
- Public exposure risks: docs repeatedly warn no auth/no public exposure/no port-forwarding.

Remaining gaps:

- No authentication/authorization at all.
- No rate limiting/abuse controls.
- No audit trail for user identity (single-user local assumption).
- If bound to `0.0.0.0` on untrusted networks, data is exposed to network peers.

## Architecture assessment

- Provider abstraction: **Good for MVP** (clear adapter registry, mock + real capability metadata).
- Persistence model: **Good for MVP** (single SQLite DB, safe incremental migrations).
- Run lifecycle: **Strongly improved in Slice 8** (review + explicit terminal completion/defer).
- Frontend/backend separation: **Clean enough** (typed API layer, clear endpoints).
- Export/artifact design: **Useful and traceable** (artifacts + provider runs + decision records in exports).
- Overbuilt/underbuilt:
  - Overbuilt: none significant.
  - Underbuilt: auth and deployment hardening for any non-private usage.

## Missing pieces

### Required before real use

- Basic authentication for any VPS/public or multi-user deployment.
- HTTPS + secure deployment baseline if leaving private LAN/VPN context.
- Minimum operational hardening (access controls, backup/recovery documentation).

### Useful but not blocking

- Better run history UX (search/filter/status chips for larger run volumes).
- Explicit real-provider smoke-test UX in frontend (clear “ready to call” check).
- Download buttons for markdown/json exports.

### Later / not MVP

- Cost/latency analytics dashboard.
- Prompt template library.
- Reopen/revision workflow for closed runs.

## Recommended next slice

**Basic authentication for VPS/public hosting**

Why this is highest value now:

- The product workflow is already usable in local/private mode.
- The largest risk and blocker to broader real-world use is lack of auth.
- Existing docs already warn against public exposure; auth is the key enabling slice to move from private-only testing toward controlled deployment.
- This can be scoped narrowly (single-user password/session or minimal token gate) without changing provider architecture.

## Decision

Current system status:

- **Locally usable with mocks:** Yes.
- **Locally usable with real providers if configured:** Yes.
- **Ready for private phone testing:** Yes.
- **Ready for public deployment:** **No** (no auth; private-network assumptions).

Overall classification: **Ready for private MVP usage, not ready for public deployment.**

