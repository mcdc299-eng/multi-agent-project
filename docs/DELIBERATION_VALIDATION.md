# Deliberation release validation

Base: local model and chat branch commit `71925d60e0d9f7b03e01aa10b22573d2fa622d84`.

December 26, 2026; Python/FastAPI backend and React/Vite frontend in cloud development checkout.

- Full backend pytest suite: 114 passed (baseline 108 plus new orchestration regressions); no real API keys.
- Backend mock-only verifier: passed; optional real hosted smoke skipped.
- Frontend TypeScript/Vite production build: passed.
- Actual loopback HTTP fixture: two local model responses, two peer reviews, one synthesis (five calls), verified synthesis prompt contained independent answers and critiques; provider-reported fixture metrics aggregated 60 input and 45 output tokens. Storage and runtime health passed, all calls retained after backend restart. Fixture values are synthetic; no actual model performance claim.
- Tests verify independent/manual synthesis, one automatic peer round, subsequent bounded rounds, automatic consensus, maximum concurrency, timeout, cancellation of active and queued work, fresh external consent for sensitive ancestry, and follow-up context.
- Local launcher independently exercised with pinned dependencies already installed: frontend built and served 200, backend health and hosted-provider opt-out verified, mock discussion/synthesis and monitoring completed, persistence on restart and clean SIGINT/SIGTERM exit. Fresh install and Windows launcher not run here.
- Browser rendering, screenshot capture and real local model quality/throughput are not verified in this environment. The available Chromium wrapper did not have a runnable executable; no screenshot was fabricated. Capture the actual interface using the reviewer demo on the user's local machine before relying on visual evidence.

Use `python -m pytest -q` and `python scripts/verify_backend.py` from the backend folder, and `npm ci && npm run build` from the frontend folder. See [reviewer demo](REVIEWER_DEMO.md) for the complete local workflow.

Cancellation stops application-side waiting and queued dispatch; an inference server may not stop generation immediately. No hidden reasoning is shown. Hosted rates and local energy use are not estimated.

## Windows feedback and chat refinements (2026-12-26)

The operator reported one Windows session with successful local llama3.2:3b and deepseek-r1:8b replies, followed by successful llama3.2 synthesis. The supplied activity record also showed immediate failures using all-minilm:latest, an embedding-only model. This is operator-reported evidence, not an independently reproduced model-quality evaluation.

The follow-up excludes known embeddings from stored and refreshed model choices, checks Ollama capability metadata, renders model Markdown without raw HTML or automatic external image loads, and moves manual deliberation controls next to the activity panel. Historical failed calls remain visible and are excluded from further discussion and synthesis.

Cloud regression checks: 116 backend tests, mock-only backend verification, three frontend tests, and production frontend build passed. The frontend tests cover Markdown structure, unsafe HTML and URL handling, and exclusion of failed/removed participants from previous turns. The revised layout and model discovery still need a Windows browser/runtime check. Actual screenshots have not been captured here.

## Concurrent dispatch by default (2026-12-26)

After the operator observed three model calls waiting for application-side slots, the default was changed to eight concurrent calls (the maximum room size). Users may still reduce the limit. Inference remains separately scheduled by the model runtime; local GPU and memory capacity determine whether models actually run together. Independent responses persist as each finishes; a review stage needs two successful replies and synthesis can use a successful available respondent if the configured synthesizer failed. Runtime failures now display bounded HTTP status and recognized failure categories without echoing response bodies.

Validation: a three-call synchronization barrier verified that every requested model is dispatched before any completes; a simulated memory failure did not stop two remaining replies, their peer review, or synthesis. A real loopback HTTP fixture returned an error and verified that the UI-facing activity and saved errors omitted private runtime text. 118 backend tests, three frontend tests, mock backend verification and production build passed. Actual simultaneous model execution on the operator's GPU is not yet verified.

## Panel and composer refinements (2026-12-26)

The operator supplied a Windows screenshot showing the composer textarea overflowing the card. The follow-up makes its width include padding and border, wraps long input and room summaries, and bounds vertical resizing. Chats, Room & activity, and Settings have Expand/Restore and narrow-screen alternatives; light/dark appearance and expansion choices are stored locally in the browser. Four frontend tests (including preference parsing and persistence defaults) and the production build passed. Actual browser layout, panel sizing and contrast still need the operator's visual check; the cloud Chromium executable was unavailable.

## Drag-to-resize correction (2026-12-26)

The operator clarified that panel width should be continuously adjustable with the cursor rather than fixed Expand/Restore choices. Those controls are replaced by visible vertical splitters for Chats, Room & activity, and Settings. Pointer capture allows continuous dragging, keyboard arrows and Home/End offer an accessible alternative, and double-click resets the default. Custom widths persist across reloads; prior preferences migrate. Fitting keeps the adjacent chat usable when the browser width changes, and small mobile drawers remain full width. Six frontend tests and the production build passed, including direction, clamping, responsive width-fitting, preference migration and accessible separator markup. Actual browser pointer/visual validation remains pending.

## Named conversational discussion (2026-12-26)

Discussion now supplies a shared frozen transcript to each participating model, labeled by recognizable model names rather than internal provider IDs. The prompt encourages addressed conversational replies, answering questions, challenging claims, and acknowledging revisions. Every parallel round sees completed original replies and earlier successful discussion turns, plus the latest prior synthesis; long messages are excerpted within a bounded prompt and the full outputs remain persisted. Synthesis reads the same named transcript. The legacy extractive summary generation button is available under Workflow & export tools instead of occupying every chat.

Verified with a two-model fixture using llama3.2:3b and deepseek-r1:8b names: three discussion rounds replayed the same previous messages to both models, no known internal provider IDs were in the outgoing discussion/synthesis prompts, previous synthesis was included, and original saved replies were unchanged. This validates message routing and context, not the real models' independent accuracy or quality of responses. 119 backend tests, six frontend tests and frontend production build passed.

## Event-driven discussion and conversation controls (2026-12-26)

In response to Windows feedback, Discussion and Consensus now dispatch concurrent initial replies and schedule additional replies when other models finish messages, subject to a shared concurrency limit and one in-flight request per model. No whole-round barrier is required. Each trigger targets ten successful additional model messages, with at most ten plus the participant count attempts, no automatic retries of a failed participant within a batch, and early stop when too few available peers remain or the operator cancels. The next Discuss again action starts another bounded batch; previous messages are preserved and recent discussion context is relayed by model name. The interface displays live request placeholders and batch progress, not hidden model reasoning.

Chat history now has individual and Select all checkboxes, an export button for full chronological Markdown, and a confirmation-gated permanent delete button. API deletion is atomic per conversation, refuses any active descendant, and removes only that conversation's saved runs and dependent data; export includes visible model replies and synthesis without diagnostic metadata.

Test evidence: 128 backend tests and eight frontend tests plus production build passed in the cloud checkout. Fixtures prove a model can respond before a slow third model's initial answer and another can respond while a peer remains in flight, 10-message batch/continuation limits, failure/cancellation behavior, named history, safe export, unrelated-chat isolation and rollback. No actual user chat was deleted. Real model performance and Windows visual interaction remain for operator verification.
