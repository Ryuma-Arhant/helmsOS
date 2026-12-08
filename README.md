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
  - `Settings & AI` (Google Gemini, OpenAI, Anthropic Claude, Local Rule Engine, guardrails, security)
- **Backend (`backend/`)**: Python + FastAPI + SQLAlchemy (SQLite) + Server-Sent Events (SSE).
- **Persistent Memory & Vault (`data/`)**: Structured SQLite persistence (`data/helmos.db`) synchronized with inspectable Markdown artifacts (`data/workspaces/<id>/vault/`).

## Environment & AI Provider Setup

1. Copy the template if needed (`backend/.env` is pre-generated for local development with a random `HELMOS_SECRET_KEY` and empty API key placeholders):
   ```bash
   cp backend/.env.example backend/.env
   ```
2. Add credentials in `backend/.env` (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) **or** configure and test providers directly in **Settings & AI** in the web dashboard.
3. Stored dashboard credentials are encrypted at rest with Fernet (`cryptography`) using `HELMOS_SECRET_KEY` (or external `data/.helmos.key` outside SQLite) and are always masked in API responses and UI.
4. When an external provider fails or lacks credentials, HelmOS surfaces the exact error rather than silently switching to the local rule engine; founders can explicitly choose to re-run with `local-rule-engine` (offline fallback).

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
