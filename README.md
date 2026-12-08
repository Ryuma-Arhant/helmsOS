# HelmOS — AI-Powered Startup Operating System

HelmOS is a standalone, interactive AI Startup Operating System where founders direct a central CEO Agent, coordinate six specialized department agents, manage persistent company memory, enforce backend approval gates on sensitive operations, and inspect independently verified execution trails.

## Core Architecture

- **Frontend (`frontend/`)**: Monochrome editorial landing page and startup dashboard built with React 18, TypeScript, Vite, and Tailwind CSS across 8 dedicated views:
  - `Command Center` (executive overview + real-data cash runway & task throughput charts)
  - `CEO Workspace` (live SSE orchestration pipeline, workflow cancellation, explicit error/fallback controls)
  - `Agent Management` (`CEO`, `Product`, `Engineering`, `Operations`, `Growth`, `Finance`)
  - `Tasks & Projects` (table & dependency graph views, search, filters, CRUD)
  - `Approval Center` (backend-enforced PolicyEngine gates, payload inspection/editing, verification)
  - `Company Memory` (mission, vision, stage, OKRs, financials, team, departments, policies, repo)
  - `Reports & History` (CEO runs, agent executions, verified actions, failures, decisions, Vault viewer)
  - `Settings & AI` (AWS Bedrock Haiku (default), Anthropic Claude, OpenAI, Google Gemini, Local Rule Engine, guardrails, security)
- **Backend (`backend/`)**: Python + FastAPI + SQLAlchemy (SQLite) + Server-Sent Events (SSE).
- **Persistent Memory & Vault (`data/`)**: Structured SQLite persistence (`data/helmos.db`) synchronized with inspectable Markdown artifacts (`data/workspaces/<id>/vault/`).

## Environment & AI Provider Setup

HelmOS starts with no company data. A fresh database holds only the agent roster and provider settings; the founder fills in company name, mission, stage, objective and finances on first launch (`is_configured` turns true once name and mission are set).

AI calls run on **AWS Bedrock with Haiku-class models only** by default.

1. Copy the template if needed: `cp backend/.env.example backend/.env`.
2. Put your Bedrock API key in `backend/.env` as `AWS_BEARER_TOKEN_BEDROCK=...` and set `AWS_REGION` (default `us-east-1`). You can also store the key, region and model in **Settings & AI**; dashboard-stored keys are encrypted at rest with Fernet using `HELMOS_SECRET_KEY` (or `data/.helmos.key`) and always masked in API responses.
3. The only allowed Bedrock model is listed in `BEDROCK_ALLOWED_MODELS` in `backend/app/services/llm_provider.py` (today `anthropic.claude-haiku-5-5`). Saving or running any other Bedrock model is rejected with HTTP 400 / a configuration error. Calls use `max_tokens=16000` and `effort: low`.
4. Check the key with one real Haiku call (prints model, stop reason, token usage and parsed JSON; never prints the key):
   ```bash
   cd backend && .venv/Scripts/python.exe scripts/bedrock_smoke.py
   ```
5. Other providers (`anthropic`, `openai`, `gemini`) remain available in Settings. `local-rule-engine` is a deterministic offline engine.
6. No silent fallback: a missing key, a disallowed model, or a provider error fails the CEO Run with an explicit error type. The founder can then choose **Retry with local engine** (`POST /api/runs/{id}/retry-fallback`).

## Local Setup & Run Commands

### 1. Backend Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 2. Frontend Dependencies & Production Build

```bash
cd frontend
npm install
npm run build
```

### 3. Launch HelmOS

**Single-server mode** (FastAPI serves both `/api/*` and the built React dashboard):

```bash
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

**Development hot-reload mode** (two terminals):

Terminal 1:
```bash
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

Terminal 2:
```bash
cd frontend
npm run dev
```

Open `http://localhost:5173`.

### 4. Run Automated Tests

```bash
python -m pytest backend/tests/test_helmos_backend.py -v
```
