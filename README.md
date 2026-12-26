# Multi-Agent Project — technical work sample

A local-first chat application that sends one user message to selected provider adapters, shows their individual replies, and can create a combined recommendation. It also includes lightweight conversation history and advanced execution utilities.

## Architecture and stack

- **Frontend:** React, TypeScript, Vite.
- **Backend:** Python, FastAPI, Pydantic; SQLite persistence.
- **Provider layer:** deterministic local mock adapters by default; opt-in OpenAI Responses and Anthropic Messages adapters using their official SDKs.
- **Request flow:** browser → FastAPI run/policy endpoints → selected provider adapters → persisted replies → optional synthesis endpoint. Follow-up turns are linked to a parent run and include bounded prior context.

## Current capabilities

- Send messages to multiple local mock agents, inspect separate replies, and generate a combined recommendation.
- Continue a conversation with bounded prior-turn context; start a separate conversation at any time.
- Preview external-provider policy. The strictest sensitivity in a conversation's parent lineage applies; each sensitive external send requires a fresh confirmation. Local mock providers remain usable without consent.
- Optional real-provider adapters, disabled unless explicitly enabled on the backend with provider credentials.
- Advanced prompt reframing, compression, implementation handoff, run review, decision records, artifacts, and exports.

## Limitations and safety notes

- This is a prototype/work sample, **not production-ready**. Authentication is optional and off by default; do not expose it publicly or put real confidential data into it.
- Sensitivity is user-selected, not detected or redacted automatically. Confirmation is a UI/API gate, not a durable consent audit record. Review the exact data and provider before enabling real calls.
- Mock agents are deterministic local stand-ins, not live models, web search, or independent reasoning agents. The combined recommendation is an application-level synthesis step; it does not demonstrate true agent deliberation.
- Real provider calls and production deployment have not been validated as part of the mock-only quick start. Real calls may incur charges and require provider credentials.
- SQLite and the current single-user/local-network setup are intended for development and evaluation, not multi-user workloads or hardened deployment.

## Quick start: mock-only demo (no API keys)

Prerequisites: Python 3.12+ and Node.js 22+.

In a PowerShell terminal, from the repository root, start the backend:

```powershell
cd execution-console\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:ENABLE_REAL_PROVIDERS = "false"
Remove-Item Env:OPENAI_API_KEY, Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
python -m uvicorn app.main:app --reload
```

In a second terminal, start the frontend:

```powershell
cd execution-console\frontend
npm ci
npm run dev
```

Open the local Vite URL (usually `http://localhost:5173`). Leave the default local mock agents selected, send a synthetic message, inspect each reply, then request the joint recommendation. Send a follow-up to see conversation context, or select **New chat** to begin an isolated history. No API keys are needed; keep `ENABLE_REAL_PROVIDERS=false` for this demonstration.

For backend-only validation, from `execution-console\backend` run:

```powershell
python -m pytest -q
python scripts\verify_backend.py
```

For the frontend production build, from `execution-console\frontend` run:

```powershell
npm ci
npm run build
```

GitHub Actions runs backend tests and the mock-only backend verifier, plus the frontend production build, on pushes and pull requests.

## Repository map

- `execution-console/backend/` — API, SQLite models/services, provider adapters, tests, and verification script.
- `execution-console/frontend/` — chat UI and API client.
- `docs/` — product scope, architecture decisions, security notes, and deployment audits.
- `foundation/` — evaluation notes for LibreChat and Open WebUI.

See [execution-console/README.md](execution-console/README.md) for API examples and environment configuration, [docs/PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md) for product scope, and [docs/WORK_SAMPLE_VALIDATION.md](docs/WORK_SAMPLE_VALIDATION.md) for the dated validation record.

## Licensing decision pending

No license has been selected. A permissive license such as MIT or Apache-2.0 would allow broad reuse (Apache-2.0 also includes express patent terms); a source-available/proprietary approach would retain stronger control but restrict reuse. Please choose explicitly before adding a license file or making a public distribution claim. Third-party dependencies retain their own licenses.
