# Auth Setup (Slice 10)

This project now includes a **single-user authentication gate** for private VPS/public-domain testing.

It is intentionally minimal and not an enterprise auth system.

## What it is

- Single username/password login.
- Password stored as a **passlib password hash** (never plaintext).
- Session via signed, expiring **HttpOnly cookie**.
- Protected endpoints require auth when enabled.

## What it is not

- No OAuth.
- No multi-user accounts.
- No signup or password reset.
- No roles/permissions.

## Default behavior

By default, auth is disabled for local development:

`EXECUTION_CONSOLE_AUTH_ENABLED=false`

When disabled, existing local workflows are unchanged.

## Required backend env values when enabling auth

Set in `execution-console/backend/.env`:

- `EXECUTION_CONSOLE_AUTH_ENABLED=true`
- `EXECUTION_CONSOLE_AUTH_USERNAME=<your username>`
- `EXECUTION_CONSOLE_AUTH_PASSWORD_HASH=<passlib hash>`
- `EXECUTION_CONSOLE_SESSION_SECRET=<long random secret>`

Recommended/session settings:

- `EXECUTION_CONSOLE_SESSION_COOKIE_NAME=execution_console_session`
- `EXECUTION_CONSOLE_SESSION_TTL_HOURS=24`
- `EXECUTION_CONSOLE_COOKIE_SECURE=false` for local HTTP
- `EXECUTION_CONSOLE_COOKIE_SECURE=true` for HTTPS deployments

If frontend and backend are on different origins and you need cookies across origins, also set:

- `EXECUTION_CONSOLE_CORS_ALLOW_CREDENTIALS=true`
- Ensure `EXECUTION_CONSOLE_CORS_ORIGINS` explicitly includes the frontend origin(s)

## Generate password hash

```powershell
cd execution-console\backend
python scripts\hash_password.py
```

The script prompts twice and only prints the hash.

## Auth endpoints

- `GET /auth/status`
- `POST /auth/login`
- `POST /auth/logout`

All other API endpoints are protected when auth is enabled, except:

- `GET /health`
- `GET /auth/status`
- `POST /auth/login`
- `POST /auth/logout`

## Security reminder

This gate is for MVP protection before public exposure. For production-grade deployments, prefer stronger controls (e.g. OAuth/reverse-proxy auth, TLS hardening, monitoring, and operational security baselines).

