# Multi-Agent Project — technical work sample

A local-first chat application that sends one user message to selected provider adapters, shows their individual replies, and can create a combined recommendation. It also includes lightweight conversation history and advanced execution utilities.

## Architecture and stack

- **Frontend:** React, TypeScript, Vite.
- **Backend:** Python, FastAPI, Pydantic; SQLite persistence.
- **Provider layer:** installed Ollama models or a trusted local OpenAI-compatible server; explicit deterministic mock demo; optional hosted OpenAI/Anthropic adapters disabled by default.
- **Request flow:** browser → FastAPI run/policy endpoints → selected provider adapters → persisted replies → optional synthesis endpoint. Follow-up turns are linked to a parent run and include bounded prior context.

## Current capabilities

- Discover installed models, connect a local runtime, select models and roles, and send a message to multiple local models.
- Inspect separate replies, a chronological live activity panel, and an explicitly extractive combined response.
- Run an explicit offline mock demo when a local runtime is unavailable.
- Continue a conversation with bounded prior-turn context; start a separate conversation at any time.
- Preview external-provider policy. The strictest sensitivity in a conversation's parent lineage applies; each sensitive external send requires a fresh confirmation. Local model and mock providers remain usable without external-provider consent. Only connect a trusted runtime that does not redirect or proxy inference to the cloud.
- Optional real-provider adapters, disabled unless explicitly enabled on the backend with provider credentials.
- Advanced prompt reframing, compression, implementation handoff, run review, decision records, artifacts, and exports.

## Limitations and safety notes

- This is a prototype/work sample, **not production-ready**. Authentication is optional and off by default; do not expose it publicly or put real confidential data into it.
- Sensitivity is user-selected, not detected or redacted automatically. Confirmation is a UI/API gate, not a durable consent audit record. Review the exact data and provider before enabling real calls.
- Mock agents are deterministic local stand-ins, not live models, web search, or independent reasoning agents. The combined recommendation is an application-level synthesis step; it does not demonstrate true agent deliberation.
- Actual model weights and production deployment have not been validated in the automated synthetic tests. Local inference tests use fake loopback runtimes. Real calls may incur charges and require provider credentials.
- SQLite and the current single-user/local-network setup are intended for development and evaluation, not multi-user workloads or hardened deployment.

## Quick start: local models (no API keys)

1. Install Ollama on the same machine as the Python backend. Start it with local-only mode enabled (the Windows taskbar application may need to be restarted after setting the environment variable):

   ```powershell
   $env:OLLAMA_NO_CLOUD = "1"
   ollama serve
   ```

   If already running, configure local-only mode in that runtime instead of starting a second server. Install your chosen model yourself (for example `ollama pull qwen3:8b`), and check `ollama list`. Model downloads can be large and require a network connection. This application never downloads models or enables cloud mode.

2. Run the backend and frontend below. Keep `ENABLE_REAL_PROVIDERS=false`.
3. Open **Settings → Local models**. The app discovers installed Ollama models from `http://127.0.0.1:11434`. Use **Discover** to refresh; **Test** sends one synthetic message to the selected local model. Select the models and roles for your room and begin a chat.
4. The activity panel displays actual queued, running, succeeded, failed, and blocked lifecycle events, along with elapsed response time when recorded. Calls run sequentially to limit VRAM pressure. It never shows prompts or separate reasoning traces.

For another trusted local runtime (e.g. an OpenAI-compatible llama.cpp or LM Studio server), select **OpenAI-compatible**, enter its loopback URL and port, save and discover. The app uses `/v1/models` and `/v1/chat/completions`. Native Ollama uses `/api/tags` and `/api/chat`. Configuration and discovered model identities are stored in SQLite. Only explicit loopback HTTP addresses are accepted; no URL credentials, remote endpoints, redirects, or environment proxies. Known cloud model aliases and remote metadata are excluded, but the application cannot independently prove that an arbitrary local runtime is not forwarding work remotely. Use a trusted, local-only runtime; never point it at a cloud proxy. No API keys or model downloads are supported through this settings panel.

## Quick start: local backend and frontend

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

Open the local Vite URL (usually `http://localhost:5173`). If you do not have a runtime, explicitly choose the mock demo in the menu or Settings, send a synthetic message, inspect each reply, then request the combined recommendation. The demo is clearly labelled and does not use live models. Send a follow-up to see conversation context, or select **New chat** to begin an isolated history. No API keys are needed; keep `ENABLE_REAL_PROVIDERS=false` for this demonstration.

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
