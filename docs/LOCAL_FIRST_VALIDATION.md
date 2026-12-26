# Local-first workspace validation

Base: privacy and CI branch commit `e426e49198c9016044f3207aed726aa755363dc0`.
Changes: local Ollama / OpenAI-compatible adapters, discovered model registry with persisted configuration, chat-focused layout, settings, and recorded agent activity. Hosted adapters remain opt-in.

## Verification, December 26, 2026

- Complete backend pytest suite: 108 passed in a clean cloud checkout with no real API keys.
- Backend mock-only verifier: passed; real-provider smoke test intentionally skipped.
- Frontend TypeScript/Vite production build: passed.
- Synthetic loopback Ollama HTTP fixture: discovery excludes cloud alias; connection test and multi-model fanout succeeded; actual request lifecycle persisted; restart retained model configuration and provider replies. Additional tests cover OpenAI-compatible response handling, invalid endpoints, no redirect following, disconnected model failure without fallback, and observing a running task before its reply.
- Separate frontend implementation check: build passed; API-level mock and local inference protocol smoke passed.
- Real local model weights and GPU behavior have not been exercised. Browser preview could not be reached in the cloud browser, so the redesigned interface still needs a real browser walkthrough on the user's machine. No claim of production deployment or public-hosting readiness.

## Try on Windows

1. Start a trusted local-only Ollama server and check `ollama list`.
2. Start the backend and frontend using the root README commands; leave hosted adapters disabled.
3. Open Settings, discover the installed models, select one for **Test connection**, then select two models and roles if available.
4. Send a synthetic prompt, observe queued/running/succeeded events, inspect individual replies and the extractive summary, then send a follow-up.
5. Restart the app and confirm saved chats/model settings. Test missing/unavailable local runtime and explicitly select the mock demo only if desired.

No external service credentials, cloud calls, paid model usage or raw model thinking fields were used during validation.
