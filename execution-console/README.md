# Execution Console

Slice 2 includes:

- FastAPI backend with deterministic local-only endpoints
- backend pytest tests and verifier script
- minimal React/Vite frontend shell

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

### Compress Run

```powershell
$body = @{
  run_type = "implementation"
  input_text = "Implement the endpoint and validate with deterministic tests."
} | ConvertTo-Json

Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8000/runs/compress" -ContentType "application/json" -Body $body
```

## Frontend Commands (PowerShell)

```powershell
cd frontend
npm install
npm run dev
```
