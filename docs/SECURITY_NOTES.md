# Security Notes

## Baseline Rules

- API keys stay **server-side only** (FastAPI backend). They are read from environment variables or a local `.env` file that is **never committed**.
- Provider keys **never** go to the frontend and are **not** included in `/providers` or export payloads.
- Do not expose the execution console publicly before auth, HTTPS, and a full security review.
- Do not use browser automation against third-party sites from this project without explicit policy.
- Do not use unofficial provider APIs or scraped endpoints.

## Slice 5–6: Real Providers (OpenAI / Anthropic) and External Confirmation

- Real outbound calls are **opt-in** via `ENABLE_REAL_PROVIDERS=true` **and** valid API keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`).
- With keys unset or `ENABLE_REAL_PROVIDERS=false`, fanout records **`provider_disabled:`** and **does not** call external APIs.
- The UI may show **enabled/disabled** and a **disabled_reason** string; it never receives secret values.

### Slice 6: Sensitivity and confirmation

External providers are those with **`requires_external_network: true`** in `/providers`. **Mock/local providers** never need external confirmation.

| Sensitivity       | External fanout without `external_provider_confirmation` |
|-------------------|------------------------------------------------------------|
| `shareable`       | Allowed                                                    |
| `project-related` | Allowed (policy may surface `info` warning in `/provider-policy`) |
| `work-related`    | Blocked → `external_provider_blocked:` on provider run     |
| `private`         | Blocked → `external_provider_blocked:`                     |
| `sensitive`       | Blocked → `external_provider_blocked:` (policy `warning_level: high`) |

The backend evaluates policy **per provider** during fanout. Disabled providers are handled **before** confirmation: **`provider_disabled:`** without network I/O.

Use **`POST /runs/{run_id}/provider-policy`** for a safe preview (no keys, no outbound calls).

### Readiness and smoke-test endpoints

- **`GET /providers/readiness`** exposes only non-secret capability fields for OpenAI and Anthropic adapters (same class of metadata as `/providers`). It does **not** return API keys or env values.
- **`POST /providers/smoke-test`** performs a **small, intentional** outbound call only when the caller sets **`external_provider_confirmation: true`** and selects **`openai_responses` / `anthropic_messages` only**. It does **not** write runs or artifacts; it reuses the same adapters as fanout. Treat it like any other external call: use on trusted networks, with keys only in backend environment.

## Sensitivity Levels

- `shareable` — external allowed without extra confirmation.
- `project-related` — external allowed without extra confirmation; informational policy note.
- `work-related` — external requires explicit confirmation on fanout.
- `private` — external requires explicit confirmation on fanout.
- `sensitive` — external requires explicit confirmation; strongest policy warning.

Classify requests appropriately before enabling real providers locally.

## Slice 7: Private LAN / Tailscale (no public exposure)

- The stack is intended for **local or private-network** use (e.g. Tailscale). It is **not** a hardened public service.
- **CORS:** defaults allow only `http://127.0.0.1:5173` and `http://localhost:5173`. For phone dev, set **`EXECUTION_CONSOLE_CORS_ORIGINS`** explicitly to those browser origins (comma-separated). **Do not** set `*` unless you fully understand the risk; defaults never use a wildcard.
- **Binding:** `uvicorn ... --host 0.0.0.0` listens on all interfaces—convenient for Tailscale/LAN and dangerous if the host is reachable from untrusted networks. **Do not** port-forward to the public internet.
- **Frontend:** `VITE_EXECUTION_CONSOLE_API_BASE_URL` points the browser at the API; it must not contain API keys (and does not).
- **Auth:** single-user gate exists (Slice 10) but is not enterprise identity. Treat deployments as constrained MVP environments with explicit risk acceptance.

## Slice 10: Single-user authentication gate

- Auth defaults to disabled for local development: `EXECUTION_CONSOLE_AUTH_ENABLED=false`.
- For private VPS/public-domain testing, enable auth and configure:
  - `EXECUTION_CONSOLE_AUTH_USERNAME`
  - `EXECUTION_CONSOLE_AUTH_PASSWORD_HASH` (passlib hash, not plaintext)
  - `EXECUTION_CONSOLE_SESSION_SECRET`
- Sessions are HttpOnly signed cookies; frontend never stores passwords or raw session tokens in localStorage.
- Cookie defaults: `HttpOnly=true`, `SameSite=lax`, `Secure` controlled by `EXECUTION_CONSOLE_COOKIE_SECURE`.
- For HTTPS deployments set `EXECUTION_CONSOLE_COOKIE_SECURE=true`.
- This is a **single-user MVP gate**, not enterprise auth (no OAuth, no multi-user identities, no RBAC).

## Repository Hygiene

- Copy `execution-console/backend/.env.example` to `.env` on your machine only.
- Copy `execution-console/frontend/.env.example` to `frontend/.env` when you need a non-default API URL.
- `.env` is gitignored; do not commit secrets or tokens.
