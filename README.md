# HelmOS

HelmOS is an AI startup operating system. A founder describes their company once, then directs a **CEO agent** that plans work, delegates it to six department **specialists** (product, engineering, operations, growth, finance, plus the CEO itself), and stops at an **approval gate** before any sensitive change to company state. Every run is persisted, streamed live, and written to an inspectable Markdown **vault**.

AI calls run on **AWS Bedrock with Haiku-class models only**. A fresh install holds **no demo data**: the founder onboards their own company.

This README is written for an agent evaluating the repository. Read it top to bottom once. Section 3 names every behaviour that is meant to hold, and each one is testable.

---

## 1. Run it

Do these in order. Each step ends on a check.

1. **Backend dependencies.** From the repo root:
   ```bash
   cd backend
   python -m venv .venv
   .venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip install -r requirements.txt
   ```
   Done when `.venv/bin/python -c "import app.main"` (Windows: `.venv\Scripts\python`) exits 0.

2. **Configuration.** Copy `backend/.env.example` to `backend/.env`. `.env.example` is the authoritative list of variables, with comments. Only these matter for a live run:
   - `AWS_BEARER_TOKEN_BEDROCK`: a Bedrock API key. Without it the app still starts, and every CEO Run fails fast with an explicit `configuration_error`, which is itself testable behaviour.
   - `AWS_REGION`: the region where Claude Haiku 5.5 model access is enabled (default `us-east-1`).
   - `DATA_DIR`: where the SQLite database and the vault live. Point it at an empty directory to get a fresh, unconfigured workspace.

   Done when the file exists. No database setup is needed: SQLite is created at `$DATA_DIR/helmos.db` on first start.

3. **Start the API.**
   ```bash
   cd backend
   .venv/bin/python -m uvicorn app.main:app --port 8000
   ```
   Done when `curl -s localhost:8000/api/health` returns `"status":"ok"` and `"ai_provider":"bedrock"`. Without a key, `provider_configuration_error` explains what is missing.

4. **Frontend.**
   ```bash
   cd frontend
   npm install
   npm run dev          # http://localhost:5173, proxies /api to :8000
   ```
   Alternatively run `npm run build`, then restart the API: FastAPI serves the built dashboard at `http://localhost:8000`.
   Done when the page loads and, on a fresh `DATA_DIR`, shows the **onboarding** form, not a dashboard.

5. **Optional: prove Bedrock works.**
   ```bash
   cd backend && .venv/bin/python scripts/bedrock_smoke.py
   ```
   It makes one real Haiku call and prints the model, stop reason, token usage and a parsed JSON result, but never the key. It exits non-zero on failure.

Full request and response schemas are at `http://localhost:8000/docs` (FastAPI OpenAPI). Treat that as the source of truth for payload shapes.

---

## 2. Where things live

| Concept | Backend | Frontend |
|---|---|---|
| App entry, startup seeding, static dashboard | `backend/app/main.py` | `frontend/src/main.tsx`, `App.tsx` |
| HTTP routes (thin adapters over services) | `backend/app/api/routes.py` | `frontend/src/api/client.ts` |
| Data model (SQLAlchemy) / API schemas (Pydantic) | `backend/app/db/models.py` / `backend/app/schemas/domain.py` | `frontend/src/types/index.ts` |
| **Provider seam**: `Provider` interface, `LLMProvider`, `LocalRuleEngine` | `services/providers.py`, `services/local_engine.py` | — |
| Vendor transports (Bedrock, Anthropic, OpenAI, Gemini), Haiku allowlist, error classification | `services/llm_provider.py` | Settings → `pages/SettingsPage.tsx` |
| **CEO Run lifecycle**: start, retry, cancel, `finish_run`, terminal events | `services/runs.py` | `runs/runStream.ts`, `runs/useRunStream.ts` |
| Orchestration: context → plan → specialists → consolidation | `services/orchestrator.py`, `services/workflows.py` | `pages/CeoWorkspacePage.tsx` |
| Live event stream (SSE pub/sub, in-process) | `services/events.py` | `runs/useRunStream.ts` |
| **Approval lifecycle**: transitions, `ACTIONS` registry, execute + verify | `services/approvals.py` | `pages/ApprovalsPage.tsx` |
| Agent tools, permission check, vault writes, financial health, task codes | `services/tools.py` | `pages/TasksPage.tsx`, `pages/MemoryPage.tsx` |
| Tool-call verification | `services/verifier.py` | `pages/ReportsPage.tsx` |
| First-run seed (agent roster + provider configs only) | `services/seed.py` | `pages/OnboardingPage.tsx` |
| Credential encryption (Fernet) | `backend/app/core/security.py` | — |
| Server-state cache, query keys, invalidation, error surface | — | `api/queries.ts`, `components/QueryGate.tsx`, `components/Notices.tsx` |

Service paths are under `backend/app/`. Frontend paths are under `frontend/src/`.

---

## 3. Behaviour that must hold

Each invariant names where it is enforced. These are the claims to test.

### Real data
1. A fresh `DATA_DIR` seeds only the agent roster and provider configs. `GET /api/dashboard` shows an empty workspace name and mission, zero money, `is_configured: false`, and no tasks, approvals, runs or decisions.
2. `PATCH /api/workspaces/active` with a name and mission sets `is_configured: true`. The UI then leaves onboarding.

### Models and providers
3. Bedrock is the default provider. `BEDROCK_ALLOWED_MODELS` in `llm_provider.py` is the single source of truth for the Haiku-only rule (today `anthropic.claude-haiku-5-5`).
4. Saving a non-allowlisted Bedrock model returns HTTP 400. This applies to `PUT /api/providers/bedrock`, `PATCH /api/workspaces/active` and `PATCH /api/agents/{key}` (`preferred_model`). Running with one fails the run with `configuration_error`.
5. **No silent fallback.** A missing key, a disallowed model, an unusable LLM plan, or a provider error fails the CEO Run with an explicit error type. Only `POST /api/runs/{id}/retry-fallback`, a founder action, runs the deterministic `local-rule-engine`.
6. Bedrock calls send `max_tokens=16000` and `output_config.effort="low"`. A `refusal` or `max_tokens` stop reason is an error, never a partial success.

### CEO Run lifecycle
7. Run statuses form a closed set: `running → completed | awaiting_approval | failed | cancelled`.
8. Every run publishes **exactly one** terminal SSE event, on every exit path:
   - `run_completed` for `completed` and `awaiting_approval`
   - `run_failed` for `failed`
   - `run_cancelled` for `cancelled`

   The CEO agent and the specialists return to idle on every path.
9. `GET /api/runs/{id}/stream` sends events shaped `{type, run_id, timestamp, data}`, where the SSE event name equals `type`. It replays history to late subscribers, sends `heartbeat` every 15 s while the run is live, and closes after the terminal event.
10. Cancel is cooperative. `POST /api/runs/{id}/cancel` takes effect between specialist steps, so an in-flight model call finishes first.
11. On startup, runs left `running` by a crash are marked `failed`.

### Approvals
12. Decisions follow `DECISION_TRANSITIONS` in `approvals.py`:
    - `pending` can move to `approved`, `rejected` or `changes_requested`.
    - `changes_requested` can move to `approved`, `rejected` or `changes_requested` again.
    - Any other decision is rejected.
13. Approving executes the action **at most once**. The decision, the effect, the verification and the activity log commit in one transaction. If execution fails, nothing is committed and the approval stays decidable.
14. `POST /api/approvals/{id}/execute` is idempotent. Repeating it returns `already_executed: true` and changes nothing. It returns 403 unless the approval is approved.
15. `modified_payload` on decide **replaces** the payload rather than merging into it.
16. Action types are the keys of `ACTIONS`:
    - `update_mission`, `update_okrs`
    - `approve_expense`, `update_billing`, `update_payroll`
    - `activate_agent`, `hire_agent`
    - `delete_resource`, `publish_release`, `external_api_mutation`

    Each one pairs `execute` with a `verify` that reads state back from the database. `POST /api/approvals` rejects unknown types.
17. An expense above `expense_approval_threshold_usd` (default 500, editable via `PATCH /api/settings/execution` and persisted per workspace) is queued as an approval, never applied directly.

### Agents, tasks, metrics
18. An agent can call a tool only if the tool name is in its `permissions_json`. Otherwise the call fails explicitly.
19. Task codes are `<PREFIX>-NNN`, max + 1 per prefix, under a unique index. Deleting a task never causes a duplicate code.
20. Dashboard metrics are computed once, in the backend, and the UI only renders them:
    - `metrics.pending_approvals` counts `pending` + `changes_requested`. The sidebar badge and the Overview KPI both read it.
    - `runway_months` is `null` when monthly burn is 0, and the UI shows ∞.
    - Open tasks are `assigned | in_progress | blocked`.

### Frontend
21. Every failed mutation surfaces as a persistent toast. A failed background refresh shows a banner and keeps the page mounted.
22. Form drafts (Company Memory, provider settings, agent config) survive a background refetch. They reset only when the entity changes or after a successful save.
23. The active tab lives in the URL hash (`#dashboard/<tab>`), so reload and Back preserve it.
24. `useRunStream` owns one `EventSource` per run. It closes it on a terminal event, on unmount, on cancel, and before a retry.

---

## 4. Domain terms

- **Workspace**: one company: mission, objective, stage, finances, OKRs (key results), team, departments. Also called Company Memory.
- **CEO Run**: one founder objective processed end to end. It has a plan, specialist executions, a consolidated CEO synthesis, decisions, and a vault artifact.
- **Specialist / agent execution**: one department agent's work inside a run. It records tool calls, a verification result and token usage.
- **Approval**: a queued sensitive action awaiting the founder, with `status` and `execution_status` (`not_executed | executed | failed`).
- **Vault**: Markdown files under `$DATA_DIR/workspaces/<id>/vault/`, mirroring company state (`COMPANY_STATE.md`) and run artifacts. Readable through `GET /api/vault/file`, which is guarded against path traversal.
- **Provider**: where model calls go: `bedrock` (default), `anthropic`, `openai`, `gemini`, or `local-rule-engine` (deterministic, offline, explicit opt-in only).

---

## 5. Tests and known limitations

The repository is honest about its own gaps. Confirm or refute each item.

- **The automated test suite is out of date.** `backend/tests/test_helmos_backend.py` fails at import: it references `ModularLLMClient`, which was removed when the provider seam replaced it. It also asserts the old demo company. The frontend has no test runner. The behaviour in section 3 was checked manually against a live server on a fresh database, without a real Bedrock key.
- **Cancel is cooperative and lets the in-flight specialist finish its side effects.** A task or vault file can still appear just after `POST /runs/{id}/cancel`.
- **On LLM providers the chosen workflow's preset agents and `target_agents` steer only the local engine.** The model picks specialists itself.
- **Approvals whose payload changes nothing** (for example `update_billing` without an amount) are still reported as executed and verified.
- **Concurrent `POST /tasks` for the same agent prefix** can return 500 on a task-code collision.
- **Workspace money fields accept negative values**, and `POST /runs` is allowed before onboarding completes.
- **An existing pre-upgrade database keeps its old company data.** Point `DATA_DIR` at a new directory for a clean start.
- **The live-run reducer deduplicates events on `(type, timestamp)`**, so events published in the same clock tick can be hidden in the UI. They are still persisted and replayed.
- **A token or duration budget can stop planned specialists** without an explicit event.
- **Execution limits are applied to process-global settings.** With several workspaces, the last one applied wins.
- **The event stream is in-process.** SSE history lives in memory, so run streams do not survive a restart or span several API processes. Runs themselves are persisted.
