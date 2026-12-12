# Design

## Case detail

The React app uses a hash route to open a case and calls `GET /api/cases/{id}` through Vite’s proxy. In FastAPI, `backend/main.py` handles the HTTP contract and creates a `Desk` for the request. `Desk.detail` reads the Case, batches the Account, Deal and first Task page, and follows remaining Task cursors. `backend/checklist.py` builds the eight ordered items from CRM records and a clock reading. It counts Chicago calendar days and selects the newest applicable non-canceled task by creation time.

The CRM client owns authentication, timeouts, cursors, and conditional writes. The application projects only fields used by its API or UI. SQLite stores the activity log. The CRM holds the cases, tasks, and other records.

## CRM calls per endpoint

`C` is the number of Case pages, `G` is the number of groups of up to 100 cases, and `T` is the number of Task pages after the first. The budgets include calls that fail.

| Route | CRM calls in order | Maximum used |
| --- | --- | ---: |
| `GET /api/health` | None | 0 |
| `GET /api/users` | List users and filter active staff | 1 |
| `GET /api/cases` | Resolve operator for Mine, list open Case pages, fetch open Task counts in groups | `C + G + 1` |
| `GET /api/cases/{id}` | Case, batch of sources, remaining Task pages | `2 + T` |
| `POST /api/cases/{id}/claim` | Batch of operator and Case, conditional Case PATCH when needed | 2 |
| `POST /api/cases/{id}/steps/{key}/complete` | Batch of operator and Case, batch of sources, remaining Task pages, conditional Task PATCH when needed | `3 + T` |
| `GET /api/activity` | SQLite query | 0 |
| `GET /api/agent/status` | Check local configuration | 0 |
| `POST /api/agent/message` | Open Case pages, optional case detail, optional operator check before issuing proposal | 10 |
| `POST /api/agent/confirm` | Same calls as manual writes | 10 |
| `POST /api/agent/cancel` | Remove proposal from memory | 0 |

## Failures and concurrent writes

A missing Case returns 404 and a failed Case read returns 503. Once the Case loads, a failed source is listed in `unavailable` and only its dependent checks become `UNKNOWN`. If a later Task page fails, the Task history is incomplete and the application discards it. A Case with no Deal has a tax step of `TODO` and ordering of `N/A`.

Claim and completion check the submitted version and send it in `If-Match`. A CRM 412 catches an edit after preflight and maps to the API's 409 with the editor and timestamp. Task completion also accepts the optional `taskId` sent by the browser and saved with an assistant proposal. It guards against a different matching Task taking the place of the one reviewed. A matching-version no-op returns 200. A timeout after dispatch returns `503 write_unconfirmed` and the UI offers to reload. Each valid write attempt is logged with its requested action, operator, timestamp, outcome, and available before and after state. The log records a failed attempt even if preflight cannot reach the CRM.

## Assistant

`POST /api/agent/message` takes `{message}` and returns `{answer, caseId?, proposal?}`. Gemini is the default provider and was used for the live demo. The selected provider receives the request text and a schema with a finite action list. There are no model tools. The server resolves the case, asks the operator to disambiguate multiple matches, and uses `Desk` to read the checklist or prepare a proposal. The model receives no CRM records, contact fields, raw tax text, or CRM credentials. The server screens request text for common pasted contact and tax details and configured secrets.

A proposal includes an opaque ID and a server-generated summary. The backend holds its operator, case, step, version, task ID, and five-minute expiry in memory. `POST /api/agent/confirm` or `/cancel` takes `{proposalId}` and the same operator header. The token is consumed before the first write call. Confirm uses the shared `Desk.write` path with the saved version. Cancel drops the token. The app uses the take-home's operator picker as its identity model.

The planner makes at most two model calls per message. The request-scoped CRM client charges each physical call, including failed reads and cursor reads, before sending it. The eleventh call is rejected. The recorded action and answer are produced by the server from validated intent and CRM results.

## With another day

I would verify uncertain writes with the same idempotency key within a separately documented budget. The UI currently reloads the affected case so the operator can see its current state. For a production service I would replace the operator picker with authenticated identity and make proposals available across workers.
