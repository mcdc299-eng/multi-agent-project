# Security Notes

## Baseline Rules

- API keys stay **server-side only** (FastAPI backend). They are read from environment variables or a local `.env` file that is **never committed**.
- Provider keys **never** go to the frontend and are **not** included in `/providers` or export payloads.
- Do not expose the execution console publicly before auth, HTTPS, and a full security review.
- Do not use browser automation against third-party sites from this project without explicit policy.
- Do not use unofficial provider APIs or scraped endpoints.

## Slice 5: Real Providers (OpenAI / Anthropic)

- Real outbound calls are **opt-in** via `ENABLE_REAL_PROVIDERS=true` **and** valid API keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`).
- With keys unset or `ENABLE_REAL_PROVIDERS=false`, adapters return a structured **disabled** error result and **do not** call external APIs.
- The UI may show **enabled/disabled** and a **disabled_reason** string; it never receives secret values.
- **Sensitive** or **work-related** prompts should receive explicit operator confirmation before external fanout in a future slice; today the console does not enforce that gate automatically.

## Sensitivity Levels

- `shareable`
- `project-related`
- `work-related`
- `private`
- `sensitive`

Classify requests appropriately before enabling real providers locally.

## Repository Hygiene

- Copy `execution-console/backend/.env.example` to `.env` on your machine only.
- `.env` is gitignored; do not commit secrets or tokens.
