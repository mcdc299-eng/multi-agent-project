# Multi-Agent Project — technical work sample

A local-first, model-agnostic group chat for comparing AI model responses, coordinating asynchronous model-to-model discussion, and synthesizing recommendations. It includes a persistent conversation history, a live activity panel and user-controlled model access.

## Architecture and stack

- **Frontend:** React, TypeScript, Vite.
- **Backend:** Python, FastAPI, Pydantic; SQLite persistence.
- **Provider layer:** installed Ollama models or a trusted local OpenAI-compatible server; explicit deterministic mock demo; optional hosted OpenAI/Anthropic adapters disabled by default.
- **Request flow:** browser → FastAPI run/policy endpoints → selected provider adapters → persisted replies → optional reactive discussion batch or model-mediated synthesis. Follow-up turns are linked to a parent run and include bounded prior context.

```mermaid
flowchart LR
    UI["One chat + settings"] --> API["Loopback FastAPI"]
    API --> ROOM["Bounded room execution + privacy policy"]
    ROOM --> A["Selected agent A"]
    ROOM --> B["Selected agent B"]
    A --> SAVED["Saved replies"]
    B --> SAVED
    SAVED --> REVIEW["Reactive discussion: up to 10 messages"]
    REVIEW --> SAVED
    SAVED --> SYNTH["Optional synthesis"]
    SYNTH --> UI
    SAVED --> UI
    ROOM --> ACTIVITY["Lifecycle activity + metrics"]
    ACTIVITY --> UI
```

The diagram describes the request flow; it is not a screenshot or a validated performance measurement.

## Current capabilities

- Discover installed models, connect a local runtime, select models and roles, and send a message to multiple local models.
- Use one chat with **Independent** (separate recommendations), **Discussion** (agents converse by name using the completed shared transcript), or **Consensus** (combined recommendation). Initial replies launch concurrently. As each accepted peer message arrives, another available model can respond without waiting for an entire round. Discussion starts a bounded batch targeting ten additional successful model messages; Discuss again starts another batch of ten using the shared conversation. Failures, cancellation or insufficient available peers can end a batch early. Long or older responses may be excerpted or omitted from model context while full responses remain saved.
- Inspect separate replies with Markdown headings, tables, lists, and code blocks, alongside a chronological live activity panel. Raw HTML and automatic image loading are disabled. Model-mediated synthesis requests a new model response grounded in available agent replies; distinguish this from the deterministic demo and extractive fallback.
- Dispatch all selected models concurrently by default (up to eight); configure 1–8 concurrent calls, a 10–300 second per-call timeout, and a ten-message discussion budget per trigger; stop active work and inspect recorded response times, token usage when reported by the provider, and failures.
- Start the local application with a single launcher and inspect backend health, storage/runtime readiness and provider metrics.
- Run an explicit offline mock demo when a local runtime is unavailable.
- Continue a conversation with bounded prior-turn context; start a separate conversation at any time. Select individual chats or all chats with checkboxes; export the selected complete conversations as Markdown, or confirm permanent deletion of their saved run data (active conversations must be stopped first).
- Preview external-provider policy. The strictest sensitivity in a conversation's parent lineage applies; each sensitive external send requires a fresh confirmation. Local model and mock providers remain usable without external-provider consent. Only connect a trusted runtime that does not redirect or proxy inference to the cloud.
- Optional real-provider adapters, disabled unless explicitly enabled on the backend with provider credentials.
- Drag the vertical edge of the Chats, Room & activity, and Settings panels to resize them, toggle light/dark appearance, and use a wrapping, vertically resizable message composer. Theme and panel widths are saved in your browser.
- Advanced prompt reframing, compression, implementation handoff, run review, decision records, artifacts, exports, and the optional legacy deterministic template summary (distinct from model synthesis).

## Limitations and safety notes

- This is a prototype/work sample, **not production-ready**. Authentication is optional and off by default; do not expose it publicly or put real confidential data into it.
- Sensitivity is user-selected, not detected or redacted automatically. Confirmation is a UI/API gate, not a durable consent audit record. Review the exact data and provider before enabling real calls.
- Mock agents are deterministic local stand-ins, not live models, web search, or independent reasoning agents. A mock discussion demonstrates the workflow, not actual model deliberation or consensus quality. Real model review and synthesis need separate validation.
- Actual model weights and production deployment have not been validated in the automated synthetic tests. Local inference tests use fake loopback runtimes. Real calls may incur charges and require provider credentials.
- SQLite and the current single-user/local-network setup are intended for development and evaluation, not multi-user workloads or hardened deployment. Stop/cancel ends the application’s wait and prevents queued work; a model server or hosted SDK may continue generation after its client disconnects. Provider fee estimates are zero for local/mock success, unknown for hosted work unless a fee is actually available. Local hardware and electricity are not included. Token totals cover only provider-reported usage, and failure rates include blocked, cancelled, and timed-out attempts.

## Quick start: local models (no API keys)

1. Install Ollama on the same machine as the Python backend. Start it with local-only mode enabled (the Windows taskbar application may need to be restarted after setting the environment variable):

   ```powershell
   $env:OLLAMA_NO_CLOUD = "1"
   ollama serve
   ```

   If already running, configure local-only mode in that runtime instead of starting a second server. Install your chosen model yourself (for example `ollama pull qwen3:8b`), and check `ollama list`. Model downloads can be large and require a network connection. This application never downloads models or enables cloud mode.

2. Start the single-command local launcher below; it explicitly disables hosted inference.
3. Open **Settings → Local models**. The app discovers installed Ollama chat models from `http://127.0.0.1:11434`. Use **Discover** to refresh; **Test** sends one synthetic message to the selected local model. Select the models and roles for your room and begin a chat.
4. The activity panel displays actual queued, running, succeeded, failed, and blocked lifecycle events, along with elapsed response time when recorded. The app dispatches all selected requests together unless you lower the concurrency setting. The runtime may still queue requests or reject a model if memory is insufficient. Start with smaller models or reduce concurrency when using a shared GPU. The activity panel reports dispatch and safe error categories rather than implying actual simultaneous GPU execution. It never shows prompts or separate reasoning traces.

For another trusted local runtime (e.g. an OpenAI-compatible llama.cpp or LM Studio server), select **OpenAI-compatible**, enter its loopback URL and port, save and discover. The app uses `/v1/models` and `/v1/chat/completions`. Native Ollama uses `/api/tags`, `/api/show` (capability discovery), and `/api/chat`. Embedding-only models such as all-minilm are excluded from chat, peer review, and synthesis; keep them installed for semantic search in other applications. OpenAI-compatible servers may omit capability metadata, so the connection test remains useful. Configuration and discovered model identities are stored in SQLite. Only explicit loopback HTTP addresses are accepted; no URL credentials, remote endpoints, redirects, or environment proxies. Known cloud model aliases and remote metadata are excluded, but the application cannot independently prove that an arbitrary local runtime is not forwarding work remotely. Use a trusted, local-only runtime; never point it at a cloud proxy. No API keys or model downloads are supported through this settings panel.

## Quick start: one-command local demo

Prerequisites: Python 3.12+ and Node.js 22+ (including npm). Clone this repository and run from its root:

```sh
git clone https://github.com/mcdc299-eng/multi-agent-project.git
cd multi-agent-project
```

**Windows PowerShell**

```powershell
python execution-console/scripts/launch_local.py
```

**Linux/macOS**

```sh
python3 execution-console/scripts/launch_local.py
```

The launcher creates (or reuses) the backend virtual environment, installs pinned Python dependencies and locked npm dependencies, builds the frontend with the correct API origin, and starts both servers on loopback. First setup uses package registries. It never installs or downloads models, uses paid APIs, starts Ollama, or opens a public listener. If dependencies are already installed, append `--skip-install` to rebuild and launch without reinstalling. Change busy ports with `--api-port 8001 --ui-port 5174`.

Open **http://127.0.0.1:5173** (or the URL logged by the launcher). To try it without any model runtime, select the explicit **mock demo** in Settings. Send this synthetic prompt:

> Our fictional library has 100 repair credits and three small proposals: improve signage (30), add accessible workstations (50), and pilot a help desk (40). Compare trade-offs and recommend a plan.

Review the individual responses, ask for synthesis, and switch to Discussion to examine the reactive conversation workflow. Mock responses are deterministic, not genuine AI reasoning. For actual local deliberation, follow the Ollama setup above and choose installed models. Use **New chat** for an isolated conversation. Keep the launcher terminal open; Ctrl+C stops only the backend and frontend it started.

The launcher keeps its own local SQLite history in `execution-console/backend/data/local-launch.db`, separate from the earlier development database. It intentionally disables authentication for loopback use only. Do not use it for confidential information, shared-machine access control or public hosting.

See [Reviewer demo](docs/REVIEWER_DEMO.md) for the step-by-step workflow, screenshot capture procedure, and how to interpret monitoring metrics. See [deliberation validation](docs/DELIBERATION_VALIDATION.md) for the latest test results. When neither a model runtime nor the network needed for dependency installation is available, previously installed dependencies and the mock demo can still be used.

For backend-only validation, from `execution-console\backend` run:

```powershell
python -m pytest -q
python scripts\verify_backend.py
```

For frontend tests and the production build, from `execution-console\frontend` run:

```powershell
npm ci
npm test
npm run build
```

GitHub Actions runs backend tests and the mock-only backend verifier, plus frontend tests and the production build, on pushes and pull requests.

**Verified release evidence (December 26, 2026):** 128 backend tests, eight frontend tests, mock-only backend verification, and a production frontend build passed on [main commit `fed1e80`](https://github.com/mcdc299-eng/multi-agent-project/actions/runs/52026304806). Synthetic runtime fixtures test reactive discussion, cancellation, privacy, conversation export and deletion. Local-model use was also exercised on Windows by the project owner; this is not an independently replicated model-quality benchmark.

## Repository map

- `execution-console/backend/` — API, SQLite models/services, provider adapters, tests, and verification script.
- `execution-console/frontend/` — chat UI and API client.
- `docs/` — product scope, architecture decisions, security notes, and deployment audits.
- `foundation/` — evaluation notes for LibreChat and Open WebUI.

See [execution-console/README.md](execution-console/README.md) for API examples and environment configuration, [docs/PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md) for product scope, and [docs/WORK_SAMPLE_VALIDATION.md](docs/WORK_SAMPLE_VALIDATION.md) for the dated validation record.

## Compatibility and development utilities

The legacy template summary lives under Workflow & export tools; it is not used for model deliberation. Historical mock aliases, evaluation fixtures, and optional hosted adapters are retained for backward compatibility and reproducible tests. The primary demo does not need them or paid API credentials.

## Licensing decision pending

No license has been selected. A permissive license such as MIT or Apache-2.0 would allow broad reuse (Apache-2.0 also includes express patent terms); a source-available/proprietary approach would retain stronger control but restrict reuse. Please choose explicitly before adding a license file or making a public distribution claim. Third-party dependencies retain their own licenses.
