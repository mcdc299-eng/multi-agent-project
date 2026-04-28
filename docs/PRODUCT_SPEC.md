# Product Spec — Multi-Agent Chat

## Purpose

Build a **local-first Multi-Agent Chat**: one place to talk to several AI models/providers in one room, see their individual replies side by side, optionally have them **confer**, and get a **joint recommendation**—without turning that into the main product story for day-to-day use.

## Primary experience (MVP)

1. The user sends **one chat message**.
2. The user selects **which models** (providers) respond.
3. Selected models answer **in one thread**.
4. The user can ask the system to **confer** (merge successful replies into a **joint recommendation**).
5. **Conversation history** is persisted as **runs** (each user turn is still a run). The **primary experience** is a **multi-model room**: the user selects which models/providers participate (e.g. Mock ChatGPT, Mock Claude, Mock Gemini, or enabled OpenAI/Anthropic adapters), asks once, reads each reply, and may **confer** into a joint recommendation. **Follow-up** messages link runs with `parent_run_id` and a shared `conversation_id` so the product feels like one chat while avoiding a full conversation-schema redesign for MVP.

**MVP success** means a user can chat with multiple models in one room and receive a **joint recommendation** when they want it, with **sensitivity-aware** rules for external providers.

## Secondary experience (advanced)

The codebase also includes **execution-oriented utilities** (compression, implementation-task handoff, formal **run completion** with **decision records**, Markdown/JSON **exports**). These remain **available in the UI under Advanced** and via the same API—they are **not** the primary product narrative.

## Non-negotiable principles

1. **Multi-model clarity:** Individual model outputs stay visible; merging must not hide disagreement.
2. **Safety before external calls:** Sensitive runs require explicit confirmation before content goes to external-network providers; mocks/local providers stay exempt from that gate.
3. **Honest labeling:** The merged view is a **joint recommendation** (confer), not a substitute for reading individual model replies when stakes are high.
4. **Local/private first:** Phone and LAN access are supported; **no** assumption of public hosting.
5. **No secrets in the browser:** API keys stay on the server only.
6. **Disagreement surfaced:** Joint recommendation includes **important disagreements** and **missing assumptions** where the backend provides them.

## Run model (MVP)

- Each **run** stores `raw_ask`, optional `reframed_prompt`, **provider runs**, optional **synthesis** artifact, **artifacts**, and **completion** metadata.
- **Continuity:** optional `parent_run_id` and `conversation_id` link turns. New chats get a fresh `conversation_id`; follow-ups share the parent’s conversation id. Fanout uses a **bounded** text summary of prior turns (prior user messages and truncated model replies)—not the internal reframe blob, and not run or provider identifiers in that user-facing prompt bundle.
- **Run completion (decision records)** remains an **advanced** closure step per run—not required for casual chat. Exports remain **per-run**; run JSON may include `conversation_id` for correlation.

Future slices may add first-class conversation tables and multi-turn export without changing the core “run as turn” persistence approach.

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

## Default mock models (placeholder quality)

Out of the box, **local mock providers** let anyone try the product without API keys. The default room uses **Mock ChatGPT**, **Mock Claude**, and **Mock Gemini** — deterministic stand-ins (not live vendor services) that respond in plain language tied to the user’s question. **Provider fanout** uses the user’s raw message, and for follow-ups a **Conversation so far** prefix built from prior turns; **deterministic keyword rules** infer topics (e.g. laptop shopping + ambiguous “which should I pick?”) so follow-ups stay grounded. **Internal ProviderRole** values support routing and policy in the API; they are **not** the primary user-facing identity (prefer model/provider labels in the UI). **Legacy provider IDs** (`mock_generalist`, `mock_critic`, `mock_recommender`) remain **compatibility aliases** only—they resolve to the same mocks as `mock_chatgpt`, `mock_claude`, and `mock_gemini`. The **reframed prompt** remains under **Advanced** only. Mocks do **not** browse the web or return live prices. Separate **development scaffold** mocks keep deterministic repo-style text for tests. Credible recommendations for real purchases or proprietary contexts still require **enabled real providers** (and, in future slices, optional search).
