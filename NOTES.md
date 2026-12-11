# Notes

## How to run it

Start the CRM with `node mock-crm/server.mjs`. With `PORT`, `CRM_BASE_URL`, `CRM_TOKEN`, and optionally `APP_NOW` in the environment, start the backend with `.venv/bin/python -m backend`. Start the UI with `npm run dev --prefix frontend` and run the automated tests with `.venv/bin/python -m pytest -q`. See [README.md](README.md) for setup and PowerShell commands.

## What works

The seven API routes, checklist, versioned writes, SQLite activity log, case list and detail pages, and assistant proposal flow are implemented. I left the stretch features outside the submission. The assistant handles one message at a time and keeps unconfirmed proposals in the single backend process.

## Ambiguities

- The API returns oldest first. The UI groups unclaimed first and preserves age order within each group.
- When the supplied version is stale, a conflict takes precedence over an already-claimed or already-completed no-op. A matching version against the final state gives the 200 no-op. The specification emphasizes surfacing an intervening edit.
- For tasks with identical creation instants, the higher ID wins, which follows the CRM’s ordering. The browser includes the displayed Task ID in completion requests. A client that sends only the contract's version cannot distinguish two different matching Tasks with the same version.
- A task-backed step without an applicable Task returns `409 no_task`. A key outside the three task-backed steps returns `400 not_completable`.
- The audit log includes validated write requests and failed preflight, including CRM outages, and records matching-version no-ops as successes. Malformed request bodies are rejected before an audit entry can be formed.
- `APP_NOW` also freezes proposal expiration during reproducible runs. Without a fixed clock a proposal expires five minutes after creation.

## Assistant

The default OpenAI model is `gpt-6.1-terra`. The optional Gemini provider defaults to `gemini-3.1-flash-lite` so the mock demo can run with a free-tier API key. Both use structured JSON output to classify the request. A scripted model covered ambiguity, unsupported actions, privacy, malformed replies, cancellation, successful writes, and stale proposals. Both providers were exercised with an offline HTTP transport. In a live browser test with Gemini, the assistant proposed claiming Corner Bowl Sushi (#00100442) and the claim succeeded after confirmation. The assistant may misunderstand a request, so the UI displays exactly which case and action will be submitted before confirmation.

## How AI was used

Codex helped translate the brief into modules, implement the FastAPI and React code, and write and run tests. It checked the code against the brief and exercised the app in Chrome. The checks detected an audit ordering issue, a short phone format that bypassed the prompt guard, and a canceled task that lost its conflict metadata. Those cases now have regression tests. Review the code and add your own manual checks, changes, and demo observations before sharing these notes with the reviewers.

## Time

The implementation was built with Codex across two working sessions. Add your own active review, demo, and editing time after reviewing the submission.
