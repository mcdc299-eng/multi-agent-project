# MVP Scope

## North star: Multi-Agent Chat (current)

**Primary MVP:** A **Multi-Agent Chat** interface where the user can:

- Send a **single message** to **selected agents/providers**
- See **individual agent replies** in one place
- Choose a **chat mode** (ask individually vs confer / solve-together style flows)
- Get a **joint recommendation** when agents confer (maps to existing **synthesis**)
- Browse **recent chats** (maps to persisted **runs**)

**MVP success:** The user can **chat with multiple agents** and **receive a joint recommendation** when desired, with **external-provider safety** (sensitivity + confirmation) unchanged.

**Secondary:** **Execution utilities**—compression, implementation-task generation, formal **run completion** / **decision records**, **exports**—remain **advanced** capabilities in the product and in the UI (collapsible **Advanced** section). They are **not** the main UX.

---

## Historical phases (foundation through execution console)

The following phases describe how the repository grew; the **product direction** is now centered on **Multi-Agent Chat** above.

### MVP 0 - Foundation access from computer and phone

- Establish project structure and backend baseline.
- Define access options for desktop and mobile usage.
- Keep the system local/private-first during initial setup.

### MVP 1 - Prompt reframing and implementation handoff

- Transform raw asks into structured prompts.
- Produce implementation-task prompts for coding targets.
- **Now:** reframing still happens (often automatically on send); handoff lives under **Advanced**.

### MVP 2 - Provider fanout and side-by-side comparison

- Send prompts to multiple approved providers.
- Display responses side by side.
- **Now:** this is the **default chat thread** view.

### MVP 3 - Joint recommendation, decision records, and artifacts

- Generate **joint recommendation** (synthesis) and artifacts.
- Export reusable artifacts in markdown/json.
- **Now:** joint recommendation is **user-facing** language; exports/decision flow are **Advanced**.

### Slice 8 - Explicit run review and completion (advanced)

- Persist **decision records** per run and expose **run review** (`GET /runs/{id}/review`).
- **Complete** or **defer** runs via `POST /runs/{id}/complete` with required **reason**, **confidence**, and **next_action**.
- Exports include **decision_records** and **completion** metadata on the run.
- **Completion is terminal for MVP:** re-completing a closed run returns **409 Conflict**.
