# Multi-Agent Project

This repository contains early slices of a **Multi-Agent Execution Console**.

Implemented through Slice 4:

- prompt reframing (deterministic/template-based)
- implementation-task generation for coding assistants
- local-only run compression
- backend tests and verifier script
- React/Vite frontend
- local SQLite persistence for runs, tasks, artifacts, and **provider runs**
- markdown/json export endpoints (including provider runs)
- **Slice 4:** mock provider registry, deterministic mock fanout (`POST /runs/{run_id}/fanout`), persisted provider runs, and **local deterministic synthesis** (`POST /runs/{run_id}/synthesize`) with `synthesis_summary` artifacts — **no external AI APIs or API keys**

Current scope still excludes real external providers (OpenAI, Anthropic, Gemini, etc.), LibreChat/Open WebUI integration, browser automation, auth, and public exposure.

## Repository Layout

- `docs/`: product and architecture decisions for MVP direction
- `foundation/`: notes for evaluating existing open-source interfaces
- `execution-console/backend/`: FastAPI service, tests, verifier script
- `execution-console/frontend/`: React + Vite + TypeScript local UI

## Database Location

- SQLite file: `execution-console/backend/data/execution_console.db`
- For tests/verifier, set `EXECUTION_CONSOLE_DB_PATH` to an isolated temp path.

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

## Frontend Commands (PowerShell)

```powershell
cd execution-console\frontend
npm install
npm run dev
```

## API Endpoints (Slice 4)

- `GET /health`
- `GET /providers` — mock provider capabilities
- `POST /prompts/reframe`
- `POST /implementation-task`
- `POST /runs/compress`
- `POST /runs`
- `GET /runs`
- `GET /runs/{run_id}`
- `POST /runs/{run_id}/reframe`
- `POST /runs/{run_id}/compress`
- `POST /runs/{run_id}/fanout` — mock providers only; persists `provider_runs`
- `GET /runs/{run_id}/provider-runs`
- `POST /runs/{run_id}/synthesize` — deterministic local synthesis; creates `synthesis_summary` artifact
- `POST /runs/{run_id}/implementation-task`
- `POST /runs/{run_id}/artifacts`
- `GET /runs/{run_id}/artifacts`
- `GET /runs/{run_id}/export/markdown`
- `GET /runs/{run_id}/export/json`

## Fanout Example (PowerShell)

```powershell
$runId = "YOUR_RUN_ID"
$body = @{
  selected_providers = @("mock_architect", "mock_critic", "mock_implementer")
  provider_roles = @{
    mock_architect = "architect"
    mock_critic = "critic"
    mock_implementer = "implementer"
  }
} | ConvertTo-Json -Depth 5

Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs/$runId/fanout" -ContentType "application/json" -Body $body
```

## Synthesis Example (PowerShell)

```powershell
$runId = "YOUR_RUN_ID"
Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs/$runId/synthesize" -ContentType "application/json" -Body "{}"
```

Real external provider calls remain **intentionally absent**; Slice 4 uses deterministic mocks only.

See `execution-console/README.md` for more examples.
