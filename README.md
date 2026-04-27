# Multi-Agent Project

This repository contains early slices of a **Multi-Agent Execution Console**.

Implemented in Slice 1, Slice 2, and Slice 3:

- prompt reframing (deterministic/template-based)
- implementation-task generation for coding assistants
- local-only run compression
- backend tests and verifier script
- minimal React/Vite frontend shell
- local SQLite persistence for runs/tasks/artifacts
- markdown/json export endpoints

Current scope intentionally excludes provider fanout, LibreChat/Open WebUI integration, browser automation, unofficial APIs, auth, and public exposure.

## Repository Layout

- `docs/`: product and architecture decisions for MVP direction
- `foundation/`: notes for evaluating existing open-source interfaces
- `execution-console/backend/`: FastAPI service, tests, verifier script
- `execution-console/frontend/`: React + Vite + TypeScript local UI shell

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

## API Endpoints (Current)

- `GET /health`
- `POST /prompts/reframe`
- `POST /implementation-task`
- `POST /runs/compress`
- `POST /runs`
- `GET /runs`
- `GET /runs/{run_id}`
- `POST /runs/{run_id}/reframe`
- `POST /runs/{run_id}/compress`
- `POST /runs/{run_id}/implementation-task`
- `POST /runs/{run_id}/artifacts`
- `GET /runs/{run_id}/artifacts`
- `GET /runs/{run_id}/export/markdown`
- `GET /runs/{run_id}/export/json`

## Export Examples (PowerShell)

```powershell
# Replace with a real run id
$runId = "RUN_ID_HERE"

Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/runs/$runId/export/markdown"
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/runs/$runId/export/json"
```

Provider fanout is still intentionally absent in this slice.

See `execution-console/README.md` for request/response examples.
