# Onboarding Desk

Onboarding Desk gives restaurant specialists a queue and an eight-step checklist over the supplied Pipeline CRM mock. The FastAPI backend owns the checklist rules, version checks, and SQLite activity log. The React frontend also includes an optional assistant that supports OpenAI or Gemini. The assignment and contracts are in [BRIEF.md](BRIEF.md), [openapi.yaml](openapi.yaml), and [mock-crm/API.md](mock-crm/API.md).

## Set up

Use Python 3.11+ and Node 22.12+ from the repository root. On macOS or Linux, create a virtual environment and install both sets of dependencies.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --prefix frontend
```

On Windows, use `py -3 -m venv .venv` and `.\.venv\Scripts\python.exe` for the Python commands. Use `npm.cmd` if PowerShell blocks the npm script shim.

## Run locally

Open three terminals at the repository root. Start the included CRM first. The fixed instant below is 9 p.m. on Nov 9 in Chicago.

```sh
node mock-crm/server.mjs --port 4010 --now 2026-11-10T03:00:00Z
```

Start the backend in the second terminal. With the evaluator's environment already set, the foreground command is simply `.venv/bin/python -m backend`.

```sh
PORT=8080 CRM_BASE_URL=http://127.0.0.1:4010 CRM_TOKEN=dev-crm-token-7f3a9c2e APP_NOW=2026-11-10T03:00:00Z .venv/bin/python -m backend
```

The PowerShell version is below.

```powershell
$env:PORT = '8080'
$env:CRM_BASE_URL = 'http://127.0.0.1:4010'
$env:CRM_TOKEN = 'dev-crm-token-7f3a9c2e'
$env:APP_NOW = '2026-11-10T03:00:00Z'
.\.venv\Scripts\python.exe -m backend
```

Start the frontend in the third terminal and open [the local app](http://127.0.0.1:5173). Select an operator to claim a case, complete a task, or use Mine.

```sh
npm run dev --prefix frontend
```

| Variable | Purpose |
| --- | --- |
| `PORT` | Backend port. Defaults to `8080`. |
| `CRM_BASE_URL` | Base URL of the running mock. Required. |
| `CRM_TOKEN` | CRM bearer token. Required on the backend. |
| `APP_NOW` | Optional fixed ISO instant with an offset. Omit it from both servers to use the current time. |
| `ACTIVITY_DB` | Optional SQLite path. Defaults to `activity.sqlite3` in the working directory. |
| `API_BASE_URL` | Optional backend URL for the Vite proxy. Set it in the frontend terminal when the backend uses a different port. |

To build the frontend for review, run `npm run build --prefix frontend`, then `npm run preview --prefix frontend` and use the local URL Vite prints. Both modes proxy `/api` to the running backend.

## Enable the assistant

The live demo used Gemini 3.1 Flash-Lite with a Google AI Studio free-tier key. Set the key in the backend environment before starting it.

| Provider | Environment | Optional model override |
| --- | --- | --- |
| Gemini (default) | `GEMINI_API_KEY` and optional `AGENT_PROVIDER=gemini` | `GEMINI_MODEL` defaults to `gemini-3.1-flash-lite`. |
| OpenAI | `AGENT_PROVIDER=openai` and `OPENAI_API_KEY` | `OPENAI_MODEL` defaults to `gpt-6.1-terra`. |

For a no-cost demo, create a key for a **Free Tier** project in [Google AI Studio](https://aistudio.google.com/api-keys) and leave billing disabled. The default Gemini model has a [free quota](https://aistudio.google.com/docs/pricing#gemini-3.1-flash-lite). Use the supplied mock data for demos. Google may use prompts from the free tier to improve its products.

Keep the key in the backend environment. Use a model with structured JSON output support if you override the default. A missing key for the chosen provider disables the assistant while the queue, checklist, and manual writes remain available.

Try “Which unclaimed case is the oldest?”, “What is blocking 00100442?”, or “Claim the oldest unclaimed case.” Confirm or cancel a proposal explicitly.

## Test

```sh
.venv/bin/python -m pytest -q
npm run build --prefix frontend
```

Pytest starts its own CRM processes on available ports with dedicated tokens, a fixed clock, and temporary databases. The test data includes 103 open cases and 203 tasks on one case. Assistant tests exercise proposal, confirmation, cancellation, limits, privacy, and conflicts with a scripted model. Offline HTTP transport tests verify both providers' request and response shapes.

See [DESIGN.md](DESIGN.md) for request flows and call counts and [NOTES.md](NOTES.md) for assumptions and verification.
