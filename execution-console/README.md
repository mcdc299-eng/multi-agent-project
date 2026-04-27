# Execution Console

Slice 4 adds **mock provider fanout** and **deterministic local synthesis** on top of Slice 3:

- FastAPI backend with deterministic local-only endpoints (no external AI calls, no API keys)
- Mock provider registry (`GET /providers`) and adapters (`mock_architect`, `mock_critic`, `mock_implementer`, plus `mock_faulty` for error-path tests)
- `POST /runs/{run_id}/fanout` persists rows in `provider_runs`
- `POST /runs/{run_id}/synthesize` merges successful provider outputs locally and creates a `synthesis_summary` artifact
- SQLite persistence for runs, implementation tasks, artifacts, and provider runs
- Markdown/JSON exports include provider runs (and synthesis content under **Synthesis artifacts** in Markdown)
- React/Vite frontend: provider checkboxes, fanout, provider cards, synthesis panel
- `pytest` + `scripts/verify_backend.py`

**Real** cloud model providers are still intentionally absent; only deterministic mocks are wired.

## Database

- Default SQLite DB path: `backend/data/execution_console.db`
- Test isolation path override: `EXECUTION_CONSOLE_DB_PATH`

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

Server URL: `http://127.0.0.1:8000`

## Frontend Commands (PowerShell)

```powershell
cd frontend
npm install
npm run dev
```

## Endpoints

### Health

```powershell
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/health"
```

### List mock providers

```powershell
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/providers"
```

### Prompt Reframe (stateless)

```powershell
$body = @{
  raw_ask = "Help me ship a small FastAPI endpoint with tests"
  run_type = "implementation"
  sensitivity = "project-related"
} | ConvertTo-Json

Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/prompts/reframe" -ContentType "application/json" -Body $body
```

### Create Persisted Run → Reframe → Fanout → Synthesize

```powershell
$create = @{
  raw_ask = "Build a small feature with tests and export."
  run_type = "implementation"
  sensitivity = "project-related"
} | ConvertTo-Json

$run = Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs" -ContentType "application/json" -Body $create
$runId = $run.id

Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs/$runId/reframe" -ContentType "application/json" -Body "{}"

$fan = @{
  selected_providers = @("mock_architect", "mock_critic", "mock_implementer")
  provider_roles = @{
    mock_architect = "architect"
    mock_critic = "critic"
    mock_implementer = "implementer"
  }
} | ConvertTo-Json -Depth 5

Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs/$runId/fanout" -ContentType "application/json" -Body $fan

Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/runs/$runId/provider-runs"

Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs/$runId/synthesize" -ContentType "application/json" -Body "{}"
```

### Export Persisted Run

```powershell
$runId = "RUN_ID_HERE"

Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/runs/$runId/export/markdown"
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/runs/$runId/export/json"
```

JSON export `content` includes `run`, `implementation_tasks`, `artifacts`, and `provider_runs`.
