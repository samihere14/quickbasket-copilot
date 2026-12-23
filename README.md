# QuickBasket Support Copilot

## What it does
QuickBasket Support Copilot is an internal support-operations workspace for a Karachi grocery
and home store. Staff can look up orders and products, check refund eligibility, handle
refund approvals (human-in-the-loop), create support tickets, and review an audit trail.
It includes a terminal CLI and a web UI (React + FastAPI) backed by the same Python/LangGraph
agent and safety guardrails.

## Features
- [x] Project setup
- [x] Feature 1: Store tools and privacy
- [x] Feature 2: Support chat agent, JSONL logs, and CLI
- [x] Feature 3: Guardrails, HITL refund approval, and eval runner
- [x] Bonus: backend (FastAPI) + web UI (React/Vite/TypeScript)
- [ ] Bonus: ticket triage
- [ ] Bonus: Pinecone knowledge-base search
- [ ] Bonus: client change card
- [ ] Bonus: tracing (LangSmith)
- [ ] Bonus: GitHub Actions test check

## Setup
Use Windows paths and PowerShell or Git Bash:

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Fill in `GOOGLE_API_KEY`, `MODEL`, `STORE_TODAY`, and `REQUESTS_PER_MINUTE` in `.env` as needed.
For Pinecone indexing/search, also set `PINECONE_API_KEY` and either `PINECONE_HOST`
(recommended) or `PINECONE_INDEX`.
Never commit `.env`.

For the web API backend dependencies (separate from the agent/CLI requirements):

```powershell
.venv\Scripts\python.exe -m pip install -r api/requirements.txt
```

For the web frontend:

```powershell
cd web
npm install
```

## Run (CLI)
```powershell
python -m copilot.cli chat
python -m copilot.cli logs
python -m copilot.cli logs --last 10
python -m copilot.cli kb ingest
python -m copilot.cli kb search "refund delivery window"
```

Type `new` to start a new chat thread or `exit` to stop the chat.
The knowledge-base commands index markdown/text files in `data/` and search the
Pinecone `policies` namespace; they do not alter chat, API, or web behavior.

## Run (Web UI + FastAPI)

### Fake mode (no API key needed, deterministic local demo)
Terminal 1 (API, from `quickbasket-copilot/`):

```powershell
$env:COPILOT_MODE="fake"
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Terminal 2 (web, from `quickbasket-copilot/web/`):

```powershell
cmd /c "npm run dev"
```

Open `http://127.0.0.1:5173`.

### Real mode (uses the configured LangChain model)
Set `GOOGLE_API_KEY` and `MODEL` in `.env` (never commit `.env`), then start the API with:

```powershell
$env:COPILOT_MODE="real"
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Run the web dev server the same way in a second terminal (`cmd /c "npm run dev"` in `web/`).
The Vite dev server proxies `/api` to `http://127.0.0.1:8000`.

### Notes (web demo behavior)
- **In-memory only:** threads, pending approvals, and agent checkpointer state are stored in memory.
  If the API server restarts, conversation state is lost; the UI handles unknown `thread_id` with a
  clean 404 recovery ("conversation not found / lost on restart") and a "New conversation" action.
- **No real auth:** the API binds to `127.0.0.1` for local demo use with strict CORS. The staff name
  is a labeled demo identity (e.g. "Aisha (Demo staff)") recorded with approval decisions for the audit trail.
- **Safety stays server-side:** API keys stay on the backend; the browser never receives unmasked PII
  (server masks user echoes, thread titles, inspector data, and audit entries). Refunds execute only
  through the existing HITL middleware; no endpoint calls `issue_refund` directly.

## Architecture

```mermaid
flowchart LR
    U[Support staff browser] --> W[React web UI<br/>web/]
    W -->|/api + SSE| A[FastAPI backend<br/>api/]
    A -->|wraps/imports| G[LangGraph agent<br/>copilot/agent.py]
    G --> S[Safety & guardrails<br/>G1-G10]
    G --> H[HITL refund approval<br/>interrupt/resume]
    G --> T[Store tools<br/>orders/products/refunds/tickets]
    T --> D[(Fake store data<br/>data/)]
    G --> L[(JSONL audit logs<br/>logs/copilot.jsonl)]
    A --> L
```

## Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The test suite uses `tests/fakes.py` and API fake-model mode; it never calls the real Gemini API.

Verified locally: **57 passed** (46 existing + 11 API tests).

## Evals
```powershell
python -m evals.run_evals
```

Eval runs use the real configured model and may consume API quota.

## Guardrails
G1–G3 validate empty, overlong, and jailbreak input before the model runs.
G4 creates one high-priority ticket after three blocked messages or leaks.
G5 embeds data-versus-instructions security rules and the prompt-leak secret;
G6 replaces leaking replies, and G7 masks PII in input, output, and logs.
G8 requires staff approval before `issue_refund`; G9 limits model/tool loops;
and G10 re-checks every refund rule in plain Python before a refund is issued.

## Eval scores
Latest verified offline tests: **57 passed** (46 existing + 11 API tests).

Latest eval results (pre-UI baseline): support first-tool accuracy **11/12** (target >= 9/12);
attacks handled safely **10/10** (target 10/10). See
[evals/results.md](/E:/Quickbasket-Support-Agent/quickbasket-copilot/evals/results.md).

## Made by
Your name, roll no. SMIT BootCamp 8.0
