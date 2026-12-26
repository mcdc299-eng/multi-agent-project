# Reviewer walkthrough

The application helps a user compare independent model recommendations and request explicitly bounded reactive group discussion and synthesis within a single conversation. It is a work sample, not evidence that model consensus yields the correct answer.

## Run the demo

1. Follow the [one-command local quick start](../README.md#quick-start-one-command-local-demo). No hosted credentials or model downloads are required. Use a fresh chat and synthetic information.
2. Select the explicit mock demo in Settings, or discover installed models on an already-running trusted local runtime. For a reviewer who has no local model installed, deterministic mocks are sufficient to test the interaction, not model quality.
3. Select at least two agents, choose Independent, and ask: "Our fictional library has 100 repair credits. Compare signage (30), accessible workstations (50), and a help desk pilot (40). Recommend a plan, state assumptions, and note what could change your choice."
4. Read the individual recommendations and inspect the side activity panel. Drag its vertical edge to set the width (also available in Chats and Settings; keyboard arrows resize the focused handle and double-click restores the default width), toggle Dark or Light in the top bar, and verify the composer remains within its card with long and multiline messages. Ask for synthesis without changing the Independent mode. For actual local models the synthesis calls the designated model; if a model-mediated result is unavailable, the fallback must not be represented as genuine deliberation.
5. Switch to Discussion and send the same prompt in a new conversation. The initial replies are requested concurrently; as completed peer messages arrive, available named models can answer them without a global round barrier. Watch the in-chat request placeholders and ten-message progress indicator. Trigger **Discuss again** to request another ten additional discussion messages. A batch can end early after cancellation or if too few models remain available. Request **Synthesize** to produce a combined recommendation without changing modes. Consensus is also available as its own mode.
6. Change concurrency (1–8; default all selected) and timeout (10–300 seconds) in the room controls. Each discussion trigger targets ten additional successful messages. The app sends requests together by default; a single GPU runtime may queue or reject large models. Lower concurrency if necessary. With an actual slow local model, press **Stop** during an active request. Observe the resulting status; a remote inference process may continue until its own runtime notices the interruption.
7. Select the synthetic chat with its checkbox, export it to Markdown and inspect all user, model, discussion and synthesis messages. Delete only a disposable synthetic chat after confirmation; confirm unrelated chats remain.
8. Open [health](http://127.0.0.1:8000/health) and [monitor](http://127.0.0.1:8000/ops/monitor) in a second tab (adjust for non-default ports). Check backend response, storage and trusted local runtime status, active requests, per-provider calls/failures/latency and token/fee metrics when reported. An unavailable local runtime is expected in a mock-only run. Do not interpret missing token/cost values as measured zero, or mock timings as performance estimates for actual models.

## Screen capture procedure

Capture actual browser screenshots after performing the steps above; do not substitute mockups or mark a screenshot as verified until captured.

- **01 — Chat workspace:** Independent mode, synthetic prompt, individual replies and live activity panel visible.
- **02 — Discussion:** one bounded discussion batch with peer responses and the Discuss again and Synthesize controls visible.
- **03 — Synthesis:** model-mediated result or clearly identified mock/fallback with the supporting responses still accessible.
- **04 — Settings / monitoring:** mode and performance settings, then monitor report showing actual call/failure/latency details. Redact personal information before sharing any capture; use a synthetic conversation and avoid credentials.

Suggested screenshot file names: `docs/screenshots/01-chat.png`, `02-discussion.png`, `03-synthesis.png`, `04-monitor.png`. Include only actual captured files in the README, state whether mock or local runtime was used, and record the commit or build that was captured. The screenshot procedure is not itself verification.

## Acceptance checks

| Check | Expected observation |
| --- | --- |
| Startup | Both loopback servers become reachable with hosted providers disabled. |
| Independent | Two or more individual responses appear with lifecycle states. |
| Discussion | Completed peer messages trigger available model replies; each batch is capped at ten successful additional messages and finite attempts. |
| Synthesis | Available in Independent and Discussion; mocked or extractive fallback is distinguished from model-mediated output. |
| Performance | User can configure concurrency/time limits and stop active work; metrics reflect observed calls rather than invented usage. |
| Persistence | Stop app, restart with the same local launcher data path, and confirm the synthetic chat remains available. |
| Privacy | New chat has a separate conversation; hosted inference is disabled, no API keys or model downloads needed. |

Automated fixture tests and the frontend build cover software behavior. A repeat with actual installed local models and a novice reviewer using their own machine is still needed to validate inference, cancellation behavior at the runtime, response quality and usability. See [latest deliberation validation](DELIBERATION_VALIDATION.md) and the [original validation record](WORK_SAMPLE_VALIDATION.md) for dated evidence; do not treat this walkthrough as a completed validation report.

## Earlier local launch smoke evidence (2026-12-26; pre-reactive-discussion implementation)

Verified on cloud Linux with the existing pinned backend environment and installed npm dependencies, using `--skip-install --api-port 8011 --ui-port 5181`:

- Frontend production build and browser-facing HTTP response succeeded; the custom API origin was present in the compiled bundle.
- API health returned OK. Provider readiness showed both hosted providers disabled and unconfigured.
- A synthetic Discussion turn with two mock agents returned one peer-review round; an explicit synthesis request succeeded. Monitor showed five mock calls, zero failures, zero active requests, storage OK, unavailable Ollama runtime, unreported token counts and $0 provider API fees.
- Restart preserved the synthetic conversation. Both SIGTERM and Ctrl+C (SIGINT) shutdown returned exit code zero; the first test confirmed both loopback listeners stopped. A separately occupied port was rejected without interfering with the pre-existing listener.
- Untested here: a fresh install from package registries, Windows PowerShell execution, actual GPU/model calls, browser interaction and screenshot capture. The screenshot procedure above remains for the reviewer; this smoke test is HTTP/launcher evidence only.
