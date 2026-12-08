from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    ActivityLog,
    AgentDefinition,
    AgentExecution,
    ApprovalRequest,
    CEORun,
    Decision,
    KeyResult,
    Task,
    Workspace,
)
from app.services.events import event_bus
from app.services.llm_provider import ProviderError
from app.services.providers import Provider, RunBrief, format_elapsed
from app.services.tools import (
    OPEN_TASK_STATUSES,
    compute_financial_health,
    format_runway,
    execute_permitted_tool,
    run_readiness_audit,
    sync_company_state_markdown,
    write_vault_document,
)
from app.services.verifier import VerificationService

from app.services.runs import RunCancelled, RunProviders, RunStatus, current_status, finish_run


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Orchestrator:
    """
    Central CEO Agent orchestration engine implementing the full workflow:
    context retrieval -> plan -> bounded specialist delegation -> real tool execution ->
    independent verification -> conflict resolution -> policy-gated approvals -> run artifact.
    """

    def _build_context_snapshot(self, db: Session, workspace: Workspace, current_run_id: int) -> dict[str, Any]:
        krs = db.query(KeyResult).filter(KeyResult.workspace_id == workspace.id).all()
        agents = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == workspace.id).all()
        tasks = db.query(Task).filter(Task.workspace_id == workspace.id).order_by(desc(Task.created_at)).limit(25).all()
        pending_approvals = (
            db.query(ApprovalRequest)
            .filter(ApprovalRequest.workspace_id == workspace.id, ApprovalRequest.status.in_(("pending", "changes_requested")))
            .all()
        )
        prev_run = (
            db.query(CEORun)
            .filter(CEORun.workspace_id == workspace.id, CEORun.id != current_run_id)
            .order_by(desc(CEORun.created_at))
            .first()
        )
        elapsed_sec: int | None = None
        if prev_run and prev_run.created_at:
            created = prev_run.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            elapsed_sec = max(0, int((_utc_now() - created).total_seconds()))

        fin = compute_financial_health(workspace)
        connectors = workspace.connectors_json or {}
        return {
            "workspace_name": workspace.name,
            "mission": workspace.mission,
            "vision": workspace.vision,
            "stage": workspace.stage,
            "industry": workspace.industry,
            "tech_stack": workspace.tech_stack,
            "current_objective": workspace.current_objective,
            "priorities": workspace.priorities_json,
            "constraints": workspace.constraints_json,
            "assumptions": workspace.assumptions_json,
            "financials": fin,
            "key_results": [
                {"code": kr.code, "title": kr.title, "target": kr.target, "current": kr.current, "status": kr.status}
                for kr in krs
            ],
            "agents": {a.key: {"name": a.name, "status": a.status, "role": a.role} for a in agents},
            "open_tasks": [
                {"code": t.code, "title": t.title, "agent": t.assigned_agent, "priority": t.priority, "status": t.status}
                for t in tasks
                if t.status in OPEN_TASK_STATUSES
            ],
            "blocked_tasks": [
                {"code": t.code, "title": t.title, "agent": t.assigned_agent}
                for t in tasks
                if t.status == "blocked"
            ],
            "connectors_enabled": any(isinstance(c, dict) and c.get("enabled") for c in connectors.values()),
            "pending_approvals_count": len(pending_approvals),
            "elapsed_since_last_sec": elapsed_sec,
            "previous_run_summary": prev_run.consolidated_response[:400] if prev_run else None,
        }

    async def _run_specialist(
        self,
        db: Session,
        workspace: Workspace,
        run: CEORun,
        step_index: int,
        step: dict[str, Any],
        brief: RunBrief,
        context: dict[str, Any],
        provider: Provider,
    ) -> tuple[AgentExecution, list[dict[str, Any]]]:
        """Executes a single specialist agent with real tools + independent verification."""
        agent_key = step["agent"]
        goal = step["goal"]
        objective = brief.objective
        agent_def = db.query(AgentDefinition).filter(
            AgentDefinition.workspace_id == workspace.id,
            AgentDefinition.key == agent_key,
        ).first()

        exec_row = AgentExecution(
            workspace_id=workspace.id,
            ceo_run_id=run.id,
            agent_key=agent_key,
            step_index=step_index,
            input_summary=goal,
            status="running",
        )
        db.add(exec_row)
        if agent_def:
            agent_def.status = "busy" if agent_def.status != "dormant" else "dormant"
            agent_def.current_assignment = goal[:200]
        db.commit()
        db.refresh(exec_row)

        await event_bus.publish(run.id, "agent_started", {"agent": agent_key, "goal": goal, "step": step_index})

        t0 = time.perf_counter()
        tool_calls: list[dict[str, Any]] = []
        proposed_sensitive: list[dict[str, Any]] = []
        structured: dict[str, Any] = {}
        in_tok = 0
        out_tok = 0

        try:
            # Handle dormant agent (e.g. Growth pre-MVP or explicit activation request)
            if agent_def and agent_def.status == "dormant":
                if any(w in objective.lower() for w in ("activate growth", "growth agent", "marketing", "campaign", "growth")):
                    call = execute_permitted_tool(
                        db,
                        workspace,
                        agent_key,
                        "propose_sensitive_action",
                        {
                            "action_type": "activate_agent",
                            "category": "hiring",
                            "title": "Activate Growth Agent for post-MVP acquisition",
                            "description": f"Founder objective ('{objective[:120]}') requires Growth Agent capabilities, currently dormant in {workspace.stage} stage.",
                            "consequences": "Changes Growth Agent status from dormant to active and enables marketing experiment workflows.",
                            "options": ["Approve activation", "Keep dormant until MVP billing is live"],
                            "recommendation": "Approve only if product MVP and analytics tracking are ready.",
                            "action_payload": {"agent_key": "growth"},
                            "estimated_cost": 0.0,
                        },
                        ceo_run_id=run.id,
                    )
                    tool_calls.append(call)
                    proposed_sensitive.append(call["output"])
                structured = {
                    "agent": agent_key,
                    "status_note": "dormant",
                    "findings": [f"Growth Agent is currently dormant (company stage: {workspace.stage})."],
                    "recommendations": ["Activate Growth Agent via Approval Center once MVP and analytics are live."],
                    "risks": ["Premature growth spend before onboarding conversion stabilizes wastes runway."],
                }
                output_summary = f"Growth Agent is dormant in '{workspace.stage}' stage; activation gated for founder approval."
            else:
                # Execute domain-specific real tools first!
                if agent_key == "ops":
                    audit_call = execute_permitted_tool(db, workspace, agent_key, "run_readiness_audit", {}, ceo_run_id=run.id)
                    tool_calls.append(audit_call)
                    audit = audit_call["output"]

                    metrics_md = (
                        f"# Operational Snapshot — {_utc_now().strftime('%Y-%m-%d %H:%M UTC')}\n\n"
                        f"- Readiness Score: {audit['score']}/100 ({audit['status']})\n"
                        f"- Critical Issues: {len(audit['critical_issues'])}\n"
                        f"- Warnings: {len(audit['warnings'])}\n"
                        f"- Runway: {audit['financial_metrics']['runway_months']} months\n"
                    )
                    tool_calls.append(execute_permitted_tool(
                        db, workspace, agent_key, "write_vault_document",
                        {"relative_path": f"metrics/{_utc_now().strftime('%Y-%m-%d')}.md", "content": metrics_md},
                        ceo_run_id=run.id,
                    ))

                elif agent_key == "finance":
                    fin_call = execute_permitted_tool(db, workspace, agent_key, "compute_financial_health", {}, ceo_run_id=run.id)
                    tool_calls.append(fin_call)
                    fin = fin_call["output"]
                    fin_md = (
                        f"## REPORT: {_utc_now().strftime('%Y-%m-%d %H:%M')}\n\n"
                        f"- Cash on hand: ${fin['cash_on_hand']:,.2f}\n"
                        f"- Monthly burn: ${fin['monthly_burn']:,.2f}\n"
                        f"- Effective runway: {fin['runway_months']} months\n"
                        f"- Burn per team member: ${fin['burn_per_person']:,.2f}/mo\n"
                        f"- Alerts: {', '.join(fin['alerts']) or 'None'}\n"
                    )
                    tool_calls.append(execute_permitted_tool(
                        db, workspace, agent_key, "write_vault_document",
                        {"relative_path": "departments/finance/STATUS.md", "content": fin_md},
                        ceo_run_id=run.id,
                    ))

                elif agent_key == "engineering":
                    repo_call = execute_permitted_tool(db, workspace, agent_key, "inspect_local_repo", {}, ceo_run_id=run.id)
                    tool_calls.append(repo_call)
                    repo_info = repo_call["output"]
                    eng_md = (
                        f"## REPORT: {_utc_now().strftime('%Y-%m-%d %H:%M')}\n\n"
                        f"- Objective: {objective}\n"
                        f"- Tech stack: {workspace.tech_stack}\n"
                        f"- Repo configured: {repo_info.get('configured', False)}\n"
                        f"- Repo details: {repo_info}\n"
                    )
                    tool_calls.append(execute_permitted_tool(
                        db, workspace, agent_key, "write_vault_document",
                        {"relative_path": "departments/engineering/STATUS.md", "content": eng_md},
                        ceo_run_id=run.id,
                    ))

                elif agent_key == "product":
                    slug = _utc_now().strftime("%Y%m%d-%H%M")
                    spec_md = (
                        f"# SPEC: {objective[:100]}\n\n"
                        f"## Status\ndraft\n\n"
                        f"## Owner\nProduct Agent\n\n"
                        f"## Context\nAligned with objective: {workspace.current_objective}\n\n"
                        f"## Acceptance Criteria\n"
                        f"- [ ] Aligns with company mission and active KRs\n"
                        f"- [ ] Technical scope reviewed by Engineering Agent\n"
                        f"- [ ] Budget impact verified by Finance Agent\n"
                    )
                    tool_calls.append(execute_permitted_tool(
                        db, workspace, agent_key, "write_vault_document",
                        {"relative_path": f"specs/spec-{slug}.md", "content": spec_md},
                        ceo_run_id=run.id,
                    ))

                # Detect sensitive actions implied by objective and route through PolicyEngine!
                sensitive_actions = self._detect_sensitive_proposals(agent_key, objective, context)
                for prop in sensitive_actions:
                    prop_call = execute_permitted_tool(db, workspace, agent_key, "propose_sensitive_action", prop, ceo_run_id=run.id)
                    tool_calls.append(prop_call)
                    proposed_sensitive.append(prop_call["output"])

                for tc in tool_calls:
                    await event_bus.publish(run.id, "tool_executed", {"agent": agent_key, "tool": tc["tool"], "ok": tc["ok"]})

                t_synth = time.perf_counter()
                report = await provider.synthesize_specialist(brief, context, agent_key, goal, tool_calls)
                structured = report.as_json()
                structured["_provider_meta"] = {
                    "provider": provider.key,
                    "model": provider.model,
                    "execution_mode": provider.execution_mode,
                    "latency_ms": int((time.perf_counter() - t_synth) * 1000),
                }
                output_summary = report.summary
                in_tok, out_tok = report.usage.input_tokens, report.usage.output_tokens

                # Create one concrete actionable task for the department if in objective/workflow mode
                if run.mode in ("objective", "workflow") and structured.get("recommended_task"):
                    t_cfg = structured["recommended_task"]
                    task_call = execute_permitted_tool(
                        db,
                        workspace,
                        agent_key,
                        "create_task",
                        {
                            "title": t_cfg["title"],
                            "description": t_cfg["description"],
                            "assigned_agent": agent_key,
                            "priority": t_cfg.get("priority", "medium"),
                            "acceptance_criteria": t_cfg.get("acceptance_criteria", ""),
                        },
                        ceo_run_id=run.id,
                    )
                    tool_calls.append(task_call)
                    await event_bus.publish(run.id, "tool_executed", {"agent": agent_key, "tool": "create_task", "ok": task_call["ok"]})

            # Independent verification of every tool call
            verified, verification_report = VerificationService.verify_tool_calls(db, workspace.id, tool_calls)
            await event_bus.publish(run.id, "agent_verified", {"agent": agent_key, "verified": verified, "checks": verification_report["checks"]})

            exec_row.status = "completed"
            exec_row.output_summary = output_summary
            exec_row.structured_output_json = structured
            exec_row.tool_calls_json = tool_calls
            exec_row.verified = verified
            exec_row.verification_report_json = verification_report
            exec_row.duration_ms = int((time.perf_counter() - t0) * 1000)
            exec_row.token_usage_json = {"input": in_tok, "output": out_tok}
            exec_row.completed_at = _utc_now()

            if agent_def:
                if agent_def.status == "busy":
                    agent_def.status = "active"
                agent_def.last_active_at = _utc_now()
                agent_def.total_runs += 1
                agent_def.current_assignment = ""

            db.commit()
            db.refresh(exec_row)
            await event_bus.publish(run.id, "agent_completed", {"agent": agent_key, "summary": output_summary, "verified": verified})
            return exec_row, proposed_sensitive

        except ProviderError as exc:
            exec_row.status = "failed"
            exec_row.error_message = str(exc)
            exec_row.duration_ms = int((time.perf_counter() - t0) * 1000)
            exec_row.completed_at = _utc_now()
            if agent_def and agent_def.status == "busy":
                agent_def.status = "active"
                agent_def.current_assignment = ""
            db.commit()
            db.refresh(exec_row)
            raise

        except Exception as exc:
            exec_row.status = "failed"
            exec_row.error_message = str(exc)
            exec_row.duration_ms = int((time.perf_counter() - t0) * 1000)
            exec_row.completed_at = _utc_now()
            if agent_def and agent_def.status == "busy":
                agent_def.status = "active"
                agent_def.current_assignment = ""
            db.commit()
            db.refresh(exec_row)
            return exec_row, proposed_sensitive

    def _detect_sensitive_proposals(self, agent_key: str, objective: str, context: dict[str, Any]) -> list[dict[str, Any]]:
        obj_l = objective.lower()
        proposals: list[dict[str, Any]] = []

        if agent_key == "finance":
            # Detect dollar spend amounts > $500
            import re
            amounts = [float(m.replace(",", "")) for m in re.findall(r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)", objective)]
            over_cap = [a for a in amounts if a > settings.expense_approval_threshold_usd]
            if over_cap:
                amt = max(over_cap)
                proposals.append({
                    "action_type": "approve_expense",
                    "category": "expense",
                    "title": f"Approve proposed ${amt:,.0f} expenditure",
                    "description": f"Objective references a ${amt:,.0f} spend exceeding the ${settings.expense_approval_threshold_usd:,.0f} autonomous limit.",
                    "consequences": f"Reduces cash on hand from ${context['financials']['cash_on_hand']:,.0f} to ${max(0, context['financials']['cash_on_hand'] - amt):,.0f}.",
                    "options": ["Approve expense", "Reject expense", "Request lower-cost alternative"],
                    "recommendation": "Verify ROI against current KRs before approving.",
                    "action_payload": {"amount": amt, "reason": objective[:160]},
                    "estimated_cost": amt,
                })
            elif any(w in obj_l for w in ("payroll", "salary", "raise", "billing", "pricing tier")):
                proposals.append({
                    "action_type": "update_billing",
                    "category": "billing",
                    "title": "Review billing / payroll adjustment proposal",
                    "description": f"Objective touches billing or payroll policy: {objective[:180]}",
                    "consequences": "Changes recurring revenue or payroll run-rate.",
                    "options": ["Approve change", "Reject change"],
                    "recommendation": "Confirm unit economics before applying.",
                    "action_payload": {"note": objective[:160], "amount": 0},
                    "estimated_cost": 0.0,
                })

        if agent_key == "ops" and any(w in obj_l for w in ("public release", "ship to prod", "release", "launch publicly", "announce")):
            proposals.append({
                "action_type": "publish_release",
                "category": "release",
                "title": "Authorize public release / launch",
                "description": f"Public release requested in objective: {objective[:180]}",
                "consequences": "Creates official release artifact and authorizes public launch communication.",
                "options": ["Approve release", "Hold for additional QA"],
                "recommendation": "Ensure Ops readiness checks pass first.",
                "action_payload": {"version": "next", "release_notes": objective[:300]},
                "estimated_cost": 0.0,
            })

        if agent_key == "product" and any(w in obj_l for w in ("change mission", "pivot", "update okr", "rewrite mission")):
            proposals.append({
                "action_type": "update_mission",
                "category": "mission-change",
                "title": "Approve mission / strategic objective revision",
                "description": f"Requested strategic direction change: {objective[:180]}",
                "consequences": "Updates canonical company mission and aligns all agents to the revised direction.",
                "options": ["Approve strategic revision", "Keep current mission"],
                "recommendation": "Confirm customer evidence supports the shift.",
                "action_payload": {"current_objective": objective[:300]},
                "estimated_cost": 0.0,
            })

        return proposals

    async def execute_run(
        self,
        db: Session,
        workspace_id: int,
        run_id: int,
        providers: RunProviders,
        target_agents: list[str] | None = None,
    ) -> CEORun:
        """Runs one CEO session. Every exit path, including cancel and errors, ends in exactly one finish_run call."""
        t_start = time.perf_counter()
        workspace = db.query(Workspace).filter(Workspace.id == workspace_id).first()
        run = db.query(CEORun).filter(CEORun.id == run_id).first()
        if not workspace or not run:
            raise ValueError("Workspace or CEORun not found.")

        ceo_agent = db.query(AgentDefinition).filter(
            AgentDefinition.workspace_id == workspace.id,
            AgentDefinition.key == "ceo",
        ).first()
        if ceo_agent:
            ceo_agent.status = "busy"
            ceo_agent.current_assignment = run.objective[:200]
            db.commit()

        final_status = RunStatus.FAILED
        error_message = "Run ended unexpectedly."
        terminal_data: dict[str, Any] = {}
        try:
            await event_bus.publish(run.id, "run_started", {"objective": run.objective, "mode": run.mode})
            context = self._build_context_snapshot(db, workspace, run.id)
            run.elapsed_since_last_sec = context["elapsed_since_last_sec"]
            await event_bus.publish(run.id, "context_loaded", {
                "elapsed": format_elapsed(run.elapsed_since_last_sec),
                "open_tasks": len(context["open_tasks"]),
                "pending_approvals": context["pending_approvals_count"],
            })

            brief = RunBrief(run.objective, run.mode, run.workflow_name, tuple(target_agents or ()))
            planned = await providers.ceo.plan(brief, context)
            plan = {
                "mode": run.mode,
                "workflow_name": run.workflow_name,
                "rationale": planned.rationale,
                "selected_agents": [],
                "steps": [],
                "guardrails": {
                    "max_agent_calls": settings.max_agent_calls_per_run,
                    "max_recursion_depth": settings.max_recursion_depth,
                    "expense_threshold_usd": settings.expense_approval_threshold_usd,
                },
            }
            for idx, plan_step in enumerate(planned.steps[: max(1, settings.max_agent_calls_per_run - 1)], start=1):
                plan["selected_agents"].append(plan_step.agent)
                plan["steps"].append({
                    "step": idx,
                    "agent": plan_step.agent,
                    "goal": plan_step.goal,
                    "dormant": context["agents"].get(plan_step.agent, {}).get("status") == "dormant",
                })
            run.execution_plan_json = plan
            db.commit()
            await event_bus.publish(run.id, "plan_created", plan)

            total_in = planned.usage.input_tokens
            total_out = planned.usage.output_tokens
            executions: list[AgentExecution] = []
            all_queued_approvals: list[dict[str, Any]] = []

            for step in plan.get("steps", []):
                if current_status(db, run.id) == RunStatus.CANCELLED:
                    raise RunCancelled()
                # Enforce run duration & token budget guardrails
                if (time.perf_counter() - t_start) > settings.max_run_duration_seconds:
                    break
                if (total_in + total_out) > settings.max_token_budget_per_run:
                    break

                ex, queued = await self._run_specialist(
                    db, workspace, run, step["step"], step, brief, context, providers.for_agent(step["agent"])
                )
                executions.append(ex)
                all_queued_approvals.extend(queued)
                total_in += ex.token_usage_json.get("input", 0)
                total_out += ex.token_usage_json.get("output", 0)

            if current_status(db, run.id) == RunStatus.CANCELLED:
                raise RunCancelled()

            # Reconcile conflicts across agents & generate CEO session outputs (SKILL.md steps 1.5 - 6)
            reports = [
                {"agent": e.agent_key, "summary": e.output_summary, "verified": e.verified, "structured": e.structured_output_json}
                for e in executions
            ]
            synthesis = await providers.ceo.consolidate(brief, context, reports, all_queued_approvals)
            ceo_synthesis = synthesis.fields
            total_in += synthesis.usage.input_tokens
            total_out += synthesis.usage.output_tokens

            run.reality_summary_json = ceo_synthesis["reality_summary"]
            run.signals_json = ceo_synthesis["signals_vs_noise"]
            run.assumption_stress_test_json = ceo_synthesis["assumption_stress_test"]
            run.time_horizon_json = ceo_synthesis["time_horizon"]
            run.okr_assessment_json = ceo_synthesis["okr_assessment"]
            run.conflict_resolutions_json = ceo_synthesis["conflict_resolutions"]
            run.external_narrative = ceo_synthesis["external_narrative"]
            run.consolidated_response = ceo_synthesis["consolidated_response"]
            run.proactive_suggestions_json = ceo_synthesis["proactive_suggestions"]
            run.next_session_focus_json = ceo_synthesis["next_session_focus"]
            run.token_usage_json = {"input": total_in, "output": total_out}

            for c in ceo_synthesis["conflict_resolutions"]:
                await event_bus.publish(run.id, "conflict_resolved", c)

            # Persist CEO decisions (made + deferred)
            for dec in ceo_synthesis.get("decisions", []):
                db.add(Decision(
                    workspace_id=workspace.id,
                    ceo_run_id=run.id,
                    title=str(dec.get("title", "Executive decision"))[:200],
                    decision_type=dec.get("type", "made") if dec.get("type") in ("made", "deferred") else "made",
                    rationale=str(dec.get("rationale", "")),
                    owner=str(dec.get("owner", "ceo")),
                    cost_impact=str(dec.get("cost_impact", "None")),
                ))

            # Write inspectable Markdown CEO run artifact (SKILL.md step 6)
            artifact_name = f"CEO/run-{_utc_now().strftime('%Y-%m-%d-%H%M%S')}.md"
            artifact_md = self._render_ceo_run_markdown(workspace, run, executions, ceo_synthesis, all_queued_approvals)
            artifact_call = execute_permitted_tool(
                db, workspace, "ceo", "write_vault_document",
                {"relative_path": artifact_name, "content": artifact_md}, ceo_run_id=run.id,
            )
            rel_artifact = artifact_call["output"]["relative_path"]
            sync_company_state_markdown(db, workspace)

            run.artifact_path = f"vault/{rel_artifact}"
            final_status = RunStatus.AWAITING_APPROVAL if all_queued_approvals else RunStatus.COMPLETED
            error_message = ""
            terminal_data = {"artifact_path": run.artifact_path, "approvals_queued": len(all_queued_approvals)}
            db.add(ActivityLog(
                workspace_id=workspace.id,
                event_type="ceo_run_completed",
                actor="ceo",
                summary=f"CEO session #{run.id} finished ({final_status.value}) via {run.provider_used}",
                details_json={"run_id": run.id, "agents": [e.agent_key for e in executions], "approvals_queued": len(all_queued_approvals)},
            ))
            db.commit()
        except RunCancelled:
            final_status, error_message = RunStatus.CANCELLED, "Workflow cancelled by founder."
        except ProviderError as exc:
            db.rollback()
            final_status, error_message = RunStatus.FAILED, f"[{exc.error_type}] {exc}"
            terminal_data = {"error_type": exc.error_type, "provider": exc.provider, "fallback_available": run.fallback_available}
        except Exception as exc:
            db.rollback()
            final_status, error_message = RunStatus.FAILED, str(exc) or exc.__class__.__name__
        finally:
            await finish_run(db, run, final_status, error_message=error_message, data=terminal_data)
        db.refresh(run)
        return run

    def _render_ceo_run_markdown(
        self,
        workspace: Workspace,
        run: CEORun,
        executions: list[AgentExecution],
        synth: dict[str, Any],
        queued_approvals: list[dict[str, Any]],
    ) -> str:
        rs = synth.get("reality_summary") or {}
        ast = synth.get("assumption_stress_test") or {}
        lines = [
            f"# CEO Session #{run.id} — {workspace.name}",
            f"- Timestamp: {_utc_now().strftime('%Y-%m-%d %H:%M UTC')}",
            f"- Provider: {run.provider_used} ({run.model_used}) [{run.execution_mode}]",
            f"- Mode: {run.mode} / {run.workflow_name}",
            f"- Objective: {run.objective}",
            "",
            "## 1. Reality Summary",
            "### Working Well",
            *[f"- {w}" for w in rs.get("working_well", [])],
            "### Blocked",
            *[f"- {b}" for b in rs.get("blocked", [])],
            "",
            "## 2. Signals vs. Noise",
            "| Input | Label | Rationale |",
            "| --- | --- | --- |",
            *[f"| {s.get('input','')} | {s.get('label','')} | {s.get('rationale','')} |" for s in synth.get("signals_vs_noise", [])],
            "",
            "## 3. Strategic Assumption Stress-Test",
            f"- Assumption: {ast.get('assumption', '')}",
            f"- Disproving evidence sought: {ast.get('disproving_evidence', '')}",
            f"- Findings: {ast.get('findings', '')}",
            "",
            "## 4. Department Executions",
            *[f"- **{e.agent_key}** ({e.status}, verified={e.verified}): {e.output_summary}" for e in executions],
            "",
            "## 5. Human Review / Approvals Queued",
            *([f"- Approval #{a['approval_id']} ({a['category']}): {a['status']}" for a in queued_approvals] or ["- None"]),
            "",
            "## 6. Consolidated Executive Response",
            synth.get("consolidated_response", ""),
        ]
        return "\n".join(lines) + "\n"
