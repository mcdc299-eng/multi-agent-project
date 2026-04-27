# Multi-Agent Project

This repository contains early slices of a **Multi-Agent Execution Console**.

Implemented in Slice 1 and Slice 2:

- prompt reframing (deterministic/template-based)
- implementation-task generation for coding assistants
- local-only run compression
- backend tests and verifier script
- minimal React/Vite frontend shell

Current scope intentionally excludes provider fanout, LibreChat/Open WebUI integration, browser automation, unofficial APIs, database persistence, auth, and public exposure.

## Repository Layout

- `docs/`: product and architecture decisions for MVP direction
- `foundation/`: notes for evaluating existing open-source interfaces
- `execution-console/backend/`: FastAPI service, tests, verifier script
- `execution-console/frontend/`: React + Vite + TypeScript local UI shell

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

See `execution-console/README.md` for request/response examples.
