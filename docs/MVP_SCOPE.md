# MVP Scope

## MVP 0 - Foundation access from computer and phone

- Establish project structure and backend baseline.
- Define access options for desktop and mobile usage.
- Keep the system local/private-first during initial setup.

## MVP 1 - Prompt reframing and implementation handoff

- Transform raw asks into structured, execution-ready prompts.
- Produce implementation-task prompts for coding targets.
- Keep logic deterministic/template-based first.

## MVP 2 - Provider fanout and side-by-side comparison

- Send prompts to multiple approved providers.
- Display responses side by side.
- Highlight differences and quality signals.

## MVP 3 - Synthesis, decision records, and artifacts

- Generate synthesis summaries and decision records.
- Export reusable artifacts in markdown/json.
- Support repeatable execution workflows.

## Slice 8 - Explicit run review and completion

- Persist **decision records** per run and expose **run review** (`GET /runs/{id}/review`).
- **Complete** or **defer** runs via `POST /runs/{id}/complete` with required **reason**, **confidence**, and **next_action**.
- Exports include **decision_records** and **completion** metadata on the run.
