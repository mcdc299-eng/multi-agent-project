# Deployment Checklist (Slice 11, no deploy performed)

Purpose: prepare safe VPS/Coolify deployment **without** exposing the app yet.

## 1) Pre-flight decisions

- Keep scope to single-user MVP auth gate (already implemented).
- Decide deployment mode:
  - Private VPN/Tailscale only, or
  - Public domain behind HTTPS reverse proxy.
- Confirm this is not a multi-user production auth rollout.

## 2) Environment setup

- Copy `execution-console/backend/.env.production.example` to `execution-console/backend/.env` on server.
- Set all required auth values:
  - `EXECUTION_CONSOLE_AUTH_ENABLED=true`
  - `EXECUTION_CONSOLE_AUTH_USERNAME`
  - `EXECUTION_CONSOLE_AUTH_PASSWORD_HASH`
  - `EXECUTION_CONSOLE_SESSION_SECRET`
- Set cookie + CORS for HTTPS deployment:
  - `EXECUTION_CONSOLE_COOKIE_SECURE=true`
  - `EXECUTION_CONSOLE_CORS_ORIGINS=https://<your-domain>`
  - `EXECUTION_CONSOLE_CORS_ALLOW_CREDENTIALS=true`
- Keep provider keys blank unless intentionally needed.

## 3) Password hash generation

Run locally or server-side:

```powershell
cd execution-console\backend
python scripts\hash_password.py
```

Paste resulting hash into `EXECUTION_CONSOLE_AUTH_PASSWORD_HASH`.

## 4) Container/runtime preparation

- Backend container definition: `execution-console/backend/Dockerfile`
- Compose example: `execution-console/docker-compose.vps.example.yml`
- Persistent SQLite volume is required (`/app/data`).

## 5) Reverse proxy assumptions

- TLS/HTTPS terminates at platform proxy (Coolify/Nginx/Caddy/Traefik).
- Proxy forwards app traffic to backend on port `8000`.
- Domain routing should expose only HTTPS endpoint.
- Do not expose backend directly on raw public port without proxy.

## 6) Healthcheck review

- Health endpoint: `GET /health` is public by design.
- Preflight endpoint: `GET /ops/preflight` summarizes auth/cookie/CORS readiness.
- Compose healthcheck already probes `/health`.
- Verify health endpoint via proxy after deployment.

Run preflight locally:

```powershell
cd execution-console\backend
Invoke-RestMethod -Method GET -Uri "http://127.0.0.1:8000/ops/preflight"
```

## 7) SQLite backup and restore

Data path (container): `/app/data/execution_console.db`

Backup example:

```bash
sqlite3 /app/data/execution_console.db ".backup '/app/data/backups/execution_console_$(date +%Y%m%d_%H%M%S).db'"
```

Restore example (downtime recommended):

```bash
cp /app/data/backups/execution_console_YYYYMMDD_HHMMSS.db /app/data/execution_console.db
```

Also keep export-based backups for runs:

- `GET /runs/{id}/export/markdown`
- `GET /runs/{id}/export/json`

## 8) Security checks before exposure

- Auth enabled and working (`/auth/status` should report enabled).
- Secure cookies on HTTPS (`EXECUTION_CONSOLE_COOKIE_SECURE=true`).
- CORS restricted to exact frontend domain(s); no wildcard.
- No `.env` / secrets in git.
- No router port-forwarding to raw backend service.

## 9) Go/no-go criteria

Go only if all true:

- Tests pass (`pytest`)
- Verifier passes (`python scripts/verify_backend.py`)
- Frontend build passes (`npm run build`)
- Auth + HTTPS + CORS settings are configured
- Backup procedure tested at least once

## 10) Smoke and rollback runbook

Smoke check against running service:

```powershell
cd execution-console\backend
python scripts\deploy_smoke.py --base-url "https://your-domain.example" --username "owner" --password "YOUR_PASSWORD"
```

Rollback baseline:

1. Remove public route to backend in reverse proxy.
2. Restore previous `.env` values.
3. Restore latest verified SQLite backup.
4. Re-run smoke checks on private URL before re-opening traffic.

