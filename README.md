# Multi-Agent Project

This repository is the first slice of a **Multi-Agent Execution Console**. It sets up documentation and a minimal FastAPI backend for:

- prompt reframing (deterministic/template-based)
- implementation-task generation for coding assistants

This slice intentionally excludes provider fanout, LibreChat/Open WebUI integration, browser automation, unofficial APIs, frontend UI, database, and production hosting/auth.

## Repository Layout

- `docs/`: product and architecture decisions for MVP direction
- `foundation/`: notes for evaluating existing open-source interfaces
- `execution-console/backend/`: minimal FastAPI service

## Quick Start (Backend)

1. Open a terminal in `execution-console/backend`
2. Create and activate a virtual environment
3. Install dependencies
4. Run FastAPI with Uvicorn

### PowerShell

```powershell
cd execution-console\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## API Endpoints

- `GET /health`
- `POST /prompts/reframe`
- `POST /implementation-task`

See `execution-console/README.md` for request/response examples.
