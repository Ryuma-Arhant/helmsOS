# HelmOS

HelmOS is an AI startup operating system. A founder describes their company once, then directs a **CEO agent** that plans work, delegates it to six department **specialists** (product, engineering, operations, growth, finance, plus the CEO itself), and stops at an **approval gate** before any sensitive change to company state. Every run is persisted, streamed live, and written to an inspectable Markdown **vault**.

AI calls run on **AWS Bedrock with Haiku-class models only**. A fresh install holds **no demo data**: the founder onboards their own company.

This README is written for an agent evaluating the repository. Read it top to bottom once. Section 2 walks through the app as a founder uses it. Section 4 names every behaviour that is meant to hold, and section 6 gives a runner that tests them.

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

## 2. How to use the app

Open the dashboard (`http://localhost:5173` in dev, or `http://localhost:8000` after `npm run build`). The sidebar has eight tabs. Their ids live in `frontend/src/navigation.ts` and appear in the URL as `#dashboard/<id>`. A founder's first session runs in this order:

1. **Add the AI key: Settings & AI** (`#dashboard/settings`). Settings opens even before onboarding.
   - On the **AWS Bedrock (Haiku-class)** card, enter the Bedrock API key, check the region, and leave the model on `anthropic.claude-haiku-5-5`. It is the only option offered.
   - Press **Test** to make one real call. The card then shows its credential source as `database` (saved here) or `environment` (from `backend/.env`).
   - The same page holds the guardrails: agent calls per run, token budget, run duration, and the expense approval threshold.
2. **Describe the company: onboarding.** Any other tab shows the onboarding form until the workspace is configured. Enter the company name, mission, stage, current objective, cash on hand, monthly burn and total budget, then save. The app lands on **Command Center**.
3. **Read the state: Command Center** (`overview`). KPIs come from the backend: runway (∞ when burn is 0), pending approvals, open tasks and recent runs. Use the readiness audit button to score the workspace.
4. **Direct the CEO: CEO Workspace** (`ceo-workspace`).
   - Pick a workflow (CEO session, project readiness audit, product + engineering sync, financial runway review) and optionally the target agents.
   - Type an objective, for example "Plan how we reach 10 paying customers in 30 days", and start the run.
   - The live pipeline streams each step: context, plan, each specialist's tools and verification, then the CEO's consolidated answer. **Cancel** stops it between steps.
   - If the provider fails, a banner shows the exact error and offers **Retry with local engine**. That is the only path to the offline engine.
5. **Decide: Approval Center** (`approvals`). Sensitive proposals wait here: expenses over the threshold, mission and OKR changes, releases, billing, payroll, deletions and external API calls. Each one can be inspected, its JSON payload edited, and then **approved**, **rejected** or sent back with **changes requested**. Approving executes the action once and shows the verification result.
6. **Run the work: Tasks & Projects** (`tasks`). Specialists create tasks with codes such as `ENG-001`. Tasks can also be added, edited, filtered and moved through `assigned → in_progress → blocked/done` by hand.
7. **Tune the team: Agent Management** (`agents`). Inspect each agent's responsibilities, permissions and execution history, switch it dormant or active, and set a preferred model (Haiku-class only).
8. **Keep memory current: Company Memory** (`memory`). Edit the mission, vision, stage, OKRs, finances, team and departments. Unsaved edits survive background refreshes.
9. **Audit: Reports & History** (`reports`). Review CEO runs, agent executions, verified and failed actions, decisions and approval history, and open any vault Markdown file, such as `COMPANY_STATE.md` or a run report.

Errors appear as toasts that stay until dismissed, and a failed refresh shows a banner above the page. When the expected result of a step does not appear, look for one of those messages first.

---

## 3. Where things live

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

## 4. Behaviour that must hold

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

## 5. Domain terms

- **Workspace**: one company: mission, objective, stage, finances, OKRs (key results), team, departments. Also called Company Memory.
- **CEO Run**: one founder objective processed end to end. It has a plan, specialist executions, a consolidated CEO synthesis, decisions, and a vault artifact.
- **Specialist / agent execution**: one department agent's work inside a run. It records tool calls, a verification result and token usage.
- **Approval**: a queued sensitive action awaiting the founder, with `status` and `execution_status` (`not_executed | executed | failed`).
- **Vault**: Markdown files under `$DATA_DIR/workspaces/<id>/vault/`, mirroring company state (`COMPANY_STATE.md`) and run artifacts. Readable through `GET /api/vault/file`, which is guarded against path traversal.
- **Provider**: where model calls go: `bedrock` (default), `anthropic`, `openai`, `gemini`, or `local-rule-engine` (deterministic, offline, explicit opt-in only).

---

## 6. Test tasks and known limitations

### Run every test task

```bash
cd backend
.venv/bin/python scripts/run_test_tasks.py              # 20 offline tasks, no model calls
.venv/bin/python scripts/run_test_tasks.py --live       # adds real Bedrock Haiku tasks (key in backend/.env)
.venv/bin/python scripts/run_test_tasks.py --only T12   # one task
```

The runner starts its own server on a free port with a fresh temporary `DATA_DIR`, so it never touches the real database. It prints `PASS` or `FAIL` per task, followed by `N/N tasks passed`, and exits 0 only when all pass. Each task is a function in `backend/scripts/run_test_tasks.py`. Read one to see its exact requests and assertions.

| Task | Proves (section 4 invariant) |
|---|---|
| T01 | API up; Bedrock is the default provider (3) |
| T02 | Fresh install has no demo data (1) |
| T03 | Onboarding sets `is_configured` (2) |
| T04 | Bedrock refuses non-Haiku models (4) |
| T05 | Anthropic, OpenAI and Gemini refuse high-tier models (4) |
| T06 | Bedrock region must be a real AWS region code |
| T07 | A run with no key fails with `configuration_error`, no silent fallback (5) |
| T08 | Retry with local engine is explicit and completes (5) |
| T09 | A run's stream ends on exactly one terminal event and closes (8, 9) |
| T10 | The CEO agent is freed after a run (8) |
| T11 | Workflows come from the backend |
| T12 | 403 before approval; approving executes once; `/execute` is idempotent (13, 14) |
| T13 | Non-numeric, infinite, negative and overdraft amounts return 422 |
| T14 | Six simultaneous approvals produce one execution (13) |
| T15 | `changes_requested` counts as pending; an edited payload replaces the original (12, 15, 20) |
| T16 | Runway is `null` (∞) at zero burn (20) |
| T17 | Task codes never repeat after a delete (19) |
| T18 | Execution guardrails save and reject invalid values (17) |
| T19 | Vault blocks path traversal |
| T20 | Reports serve run, execution, approval and decision history |
| L01 | `--live`: one real Haiku call through Bedrock |
| L02 | `--live`: a full CEO run on Bedrock Haiku completes |

### Known limitations

The repository is honest about its own gaps. Confirm or refute each item.

- **The legacy pytest file is out of date.** `backend/tests/test_helmos_backend.py` fails at import: it references `ModularLLMClient`, which the provider seam replaced, and it asserts the old demo company. Use the task runner above instead. The frontend has no test runner.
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
