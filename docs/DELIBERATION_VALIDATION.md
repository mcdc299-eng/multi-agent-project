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
