# Product Spec — Multi-Agent Chat

## Purpose

Build a **local-first Multi-Agent Chat**: one place to talk to several AI agents/providers, see their individual replies side by side, optionally have them **confer**, and get a **joint recommendation**—without turning that into the main product story for day-to-day use.

## Primary experience (MVP)

1. The user sends **one chat message**.
2. The user selects **which agents** (providers) respond.
3. Selected agents answer **in one thread**.
4. The user can ask the system to **confer** (merge successful replies into a **joint recommendation**).
5. **Conversation history** is persisted as **runs** (each message flow is a run; history is the list of runs).

**MVP success** means a user can chat with multiple agents and receive a **joint recommendation** when they want it, with **sensitivity-aware** rules for external providers.

## Secondary experience (advanced)

The codebase also includes **execution-oriented utilities** (compression, implementation-task handoff, formal **run completion** with **decision records**, Markdown/JSON **exports**). These remain **available in the UI under Advanced** and via the same API—they are **not** the primary product narrative.

## Non-negotiable principles

1. **Multi-agent clarity:** Individual agent outputs stay visible; merging must not hide disagreement.
2. **Safety before external calls:** Sensitive runs require explicit confirmation before content goes to external-network providers; mocks/local providers stay exempt from that gate.
3. **Honest labeling:** The merged view is a **joint recommendation** (confer), not a substitute for reading individual agent replies when stakes are high.
4. **Local/private first:** Phone and LAN access are supported; **no** assumption of public hosting.
5. **No secrets in the browser:** API keys stay on the server only.
6. **Disagreement surfaced:** Joint recommendation includes **important disagreements** and **missing assumptions** where the backend provides them.

## Run model (unchanged technically)

- Each **run** stores `raw_ask`, optional `reframed_prompt`, **provider runs**, optional **synthesis** artifact, **artifacts**, and **completion** metadata.
- **Run completion (decision records)** remains an **advanced** closure step for operators who want an explicit record—not required for casual chat.

## Run completion (advanced)

- Each run has **`completion_status`**: `open`, `completed`, or `deferred`.
- Operators may close the loop with **`POST /runs/{id}/complete`** and a **decision record**.
- **`GET /runs/{id}/review`** supports that advanced workflow without calling providers.

## Initial technical outcome

The backend continues to support:

- Reframing (used internally on send; editable under Advanced)
- Multi-provider fanout
- **Joint recommendation** via synthesis
- Persistence, auth, exports, and policy preview

The **frontend** presents the above as **chat first**, **advanced second**.

## Default mock agents (placeholder quality)

Out of the box, **local mock providers** let anyone try the product without API keys. The default trio (**Generalist**, **Critic**, **Recommender**) responds in plain language tied to the user’s question (e.g. product trade-offs, missing constraints, a decision framework). **Provider fanout uses the user’s raw message** so chat stays natural; the **reframed prompt** remains available under **Advanced** as a structured internal artifact, not as the default text sent to agents. They do **not** browse the web or return live prices. Separate **development scaffold** mocks keep deterministic repo-style text for tests. Credible recommendations for real purchases or proprietary contexts still require **enabled real providers** (and, in future slices, optional search).
