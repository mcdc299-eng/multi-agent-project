# Work-sample validation record

## Revision and environment

- Validation date: 2026-12-26.
- Branch: `fix/conversation-privacy`.
- Base `HEAD`: `77a5a3cc945c0ee7ff0064ae4794fd8c040e2902` (`77a5a3c`). Changes in this report were present as uncommitted working-tree modifications; no validation commit was created.
- OS: Windows.
- Python environment: project `.venv`, Python 3.14.7; pytest 9.2.0.
- Frontend toolchain: Node.js 24.14.1, npm 11.11.0; Vite 5.4.21 from the checked-in lockfile.
- Browser check: local Vite UI in the integrated browser; backend bound to `127.0.0.1` and using a fresh SQLite file under the OS temporary directory.
- Real provider calls: none. Regression tests used fake SDK clients and synthetic text. The UI consent-gate check used only a dummy placeholder key; consent was left unchecked and no provider fanout or smoke-test request was made.

## Automated results

| Check | Result |
| --- | --- |
| Focused privacy, provider-policy, and fake-adapter tests | 17 passed, 0 failed, 0 skipped |
| Complete backend pytest suite | 93 passed, 0 failed, 0 skipped |
| `scripts/verify_backend.py`, explicit mock-only mode | 31 checks passed; optional live-provider smoke intentionally skipped |
| Frontend production build (`tsc -b && vite build`) | Passed |
| GitHub Actions workflow | Added, but not executed remotely during this local session |

## End-to-end checks

- Opened the UI, sent a synthetic message to the default three local mocks, read all three separate replies, and saw the joint recommendation.
- Sent a follow-up in the same conversation; the UI displayed the previous turn and the new turn together.
- Restarted the backend using the same temporary SQLite database. The recent chats, provider replies, and conversation turns were still available after reload.
- Enabled the OpenAI adapter only for the UI consent preview using a dummy placeholder (not a provider credential). A synthetic `sensitive` message showed the external-provider warning and an unchecked confirmation control. The browser stopped at the confirmation prompt; backend logs showed policy preview and reframe requests but no fanout request. No external call was attempted.
- Backend fake-provider regression tests separately verified that an unconfirmed sensitive lineage does not invoke the fake client, confirmed fanout does invoke only the fake client, strictest sensitivity is inherited over multiple follow-ups, and a new shareable conversation is isolated.

## Reproduction commands

PowerShell, from the repository root. Use separate terminals for the backend and frontend. These commands create a fresh temporary database and run the mock-only demonstration without API keys.

Backend terminal:

```powershell
cd execution-console\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:EXECUTION_CONSOLE_DB_PATH = Join-Path $env:TEMP "multi-agent-work-sample.db"
Remove-Item $env:EXECUTION_CONSOLE_DB_PATH -Force -ErrorAction SilentlyContinue
$env:ENABLE_REAL_PROVIDERS = "false"
Remove-Item Env:OPENAI_API_KEY, Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
python -m uvicorn app.main:app --reload
```

Frontend terminal:

```powershell
cd execution-console\frontend
npm ci
npm run dev
```

Open the Vite URL (normally `http://localhost:5173`), retain the default mock room, send a synthetic prompt, then send a follow-up. The app automatically builds the combined recommendation in the default room. Restart the backend without deleting the temporary database and reload the page to check persisted history.

## Not tested / known review items

- No live OpenAI or Anthropic requests, credentials, billing, or external provider outputs were used or validated.
- No GitHub-hosted Actions run was triggered from this local worktree; the workflow still needs a real PR/push run.
- No production deployment, public exposure, HTTPS/reverse-proxy operation, or multi-user load/security test was performed.
- Authentication, cross-device LAN/Tailscale access, and browser-specific/mobile behavior were not end-to-end tested.
- `npm audit --omit=dev` reported zero production dependency advisories. The full audit reported 9 development-tool advisories (1 low, 3 moderate, 4 high, 1 critical), including a critical Vite advisory. Dependency upgrades were not applied; review and update the frontend build toolchain before relying on it in an exposed CI environment.
- No project license was added. MIT and Apache-2.0 are permissive reuse options (Apache-2.0 includes express patent terms); a proprietary/source-available policy provides more control but restricts reuse. Maintainer approval is needed before choosing or adding a license.
