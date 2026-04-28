# Provider Strategy

## Provider Categories

### Chat/Reasoning Providers

General-purpose conversational and reasoning models used for ideation, decomposition, and drafting.

### Research Providers

Systems focused on retrieval, grounding, and source-backed investigation.

### Implementation Targets

Tools that execute coding tasks from structured handoff prompts:

- Cursor
- GitHub Copilot
- Claude Code
- Codex CLI

### Local/Private Providers

Self-hosted or locally run models for privacy-sensitive use cases and controlled data boundaries.

## Why This Split Matters

Different provider types serve different jobs in the execution pipeline; they should be selected intentionally instead of treated as interchangeable chats.

## External provider policy (Slice 6)

- **Mocks** (`provider_type: mock`, no external network): always safe for offline tests; no confirmation gate.
- **Real SDK adapters** (`requires_external_network: true`): gated by **global** `ENABLE_REAL_PROVIDERS` + **per-key** configuration, then by **run sensitivity** and **`external_provider_confirmation`** on `POST /runs/{run_id}/fanout`.
- **Preview:** `POST /runs/{run_id}/provider-policy` returns `ProviderPolicyDecision` rows (`allowed`, `requires_confirmation`, `warning_level`) without calling providers.
- **Errors** (prefixes for UI/tests): `external_provider_blocked:`, `provider_disabled:`, `provider_error:`, `unknown_provider:` (HTTP 400 on fanout for unknown ids).

There is **no** streaming, browser automation, or unofficial APIs in this slice; keys stay server-side only.

## Real-provider readiness and smoke test (UI + API)

- **`GET /providers/readiness`** — returns only **real** external entries (`openai_responses`, `anthropic_messages`): `configured`, `enabled`, `disabled_reason`, plus `real_providers_enabled` (global `ENABLE_REAL_PROVIDERS`), `can_run_real_smoke` (at least one real adapter enabled), and user-facing **`notes`** (no secrets, no key values).
- **`POST /providers/smoke-test`** — **stateless** check: sends a short fixed prompt through selected real adapters only. **Mocks are rejected** (HTTP 400). **`external_provider_confirmation` must be `true`** or the request is rejected (400). Disabled providers return an **`error`** row with `provider_disabled`-style messaging **without** opening a network connection. Does **not** create runs or persist provider runs.
- **Frontend:** the **Agent room** includes a **Real providers** section: readiness summary, setup help (`.env` + restart), optional **Test real providers** with the same confirmation pattern as fanout policy. Passing smoke does **not** auto-select real models in the room; mocks remain the default until the user enables and selects cloud providers manually.
