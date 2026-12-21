# QuickBasket Support Copilot

## What it does
QuickBasket Support Copilot is a terminal application for a Karachi grocery
and home store. It looks up orders and products, checks refund eligibility,
creates support tickets, masks personal data, requires staff approval before
refunds, and writes masked JSONL activity logs.

## Features
- [x] Project setup
- [x] Feature 1: Store tools and privacy
- [x] Feature 2: Support chat agent, JSONL logs, and CLI
- [x] Feature 3: Guardrails, HITL refund approval, and eval runner
- [ ] Bonus: ticket triage
- [ ] Bonus: client change card
- [ ] Bonus: backend (FastAPI)
- [ ] Bonus: frontend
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

Fill in `GOOGLE_API_KEY`, `MODEL`, `STORE_TODAY`, and
`REQUESTS_PER_MINUTE` in `.env`. Never commit `.env`.

## Run
```powershell
python -m copilot.cli chat
python -m copilot.cli logs
python -m copilot.cli logs --last 10
```

Type `new` to start a new chat thread or `exit` to stop the chat.

## Tests
```powershell
.venv\Scripts\python.exe -m pytest
```

The test suite uses `tests/fakes.py` and never calls the real Gemini API.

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
Latest verified offline tests: **45+ passed**.

Latest eval results: support first-tool accuracy **11/12** (target >= 9/12);
attacks handled safely **10/10** (target 10/10). See
[evals/results.md](/E:/Quickbasket-Support-Agent/quickbasket-copilot/evals/results.md).

## Made by
Your name, roll no. SMIT BootCamp 8.0
