# Execution Console

Minimal backend service for the first project slice.

## Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Server URL: `http://127.0.0.1:8000`

## Endpoints

### Health

```powershell
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/health"
```

### Prompt Reframe

```powershell
$body = @{
  raw_ask = "Help me ship a small FastAPI endpoint with tests"
  run_type = "implementation"
  sensitivity = "project-related"
} | ConvertTo-Json

Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/prompts/reframe" -ContentType "application/json" -Body $body
```

### Implementation Task

```powershell
$body = @{
  reframed_prompt = "Create a FastAPI health endpoint and validate with curl."
  target = "cursor"
} | ConvertTo-Json

Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/implementation-task" -ContentType "application/json" -Body $body
```
