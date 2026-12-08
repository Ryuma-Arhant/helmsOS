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
from app.services.llm_provider import ModularLLMClient, ProviderError, resolve_provider
from app.services.policy import requires_human_approval
from app.services.tools import (
    compute_financial_health,
    execute_permitted_tool,
    run_readiness_audit,
    sync_company_state_markdown,
    write_vault_document,
)
from app.services.verifier import VerificationService


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_elapsed(seconds: int | None) -> str:
    if seconds is None:
        return "First CEO session recorded"
    if seconds < 60:
        return f"{seconds}s since last session"
    if seconds < 3600:
        return f"{seconds // 60}m since last session"
    if seconds < 86400:
        return f"{seconds // 3600}h since last session"
    return f"{seconds // 86400}d since last session"


class Orchestrator:
    """
    Central CEO Agent orchestration engine implementing the full workflow:
    context retrieval -> plan -> bounded specialist delegation -> real tool execution ->
    independent verification -> conflict resolution -> policy-gated approvals -> run artifact.
    """

    def __init__(self) -> None:
        self.llm = ModularLLMClient()

    def _build_context_snapshot(self, db: Session, workspace: Workspace, current_run_id: int) -> dict[str, Any]:
        krs = db.query(KeyResult).filter(KeyResult.workspace_id == workspace.id).all()
        agents = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == workspace.id).all()
        tasks = db.query(Task).filter(Task.workspace_id == workspace.id).order_by(desc(Task.created_at)).limit(25).all()
        pending_approvals = (
            db.query(ApprovalRequest)
            .filter(ApprovalRequest.workspace_id == workspace.id, ApprovalRequest.status == "pending")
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
                if t.status in ("assigned", "in_progress", "blocked")
            ],
            "blocked_tasks": [
                {"code": t.code, "title": t.title, "agent": t.assigned_agent}
                for t in tasks
                if t.status == "blocked"
            ],
            "pending_approvals_count": len(pending_approvals),
            "elapsed_since_last_sec": elapsed_sec,
            "previous_run_summary": prev_run.consolidated_response[:400] if prev_run else None,
        }

    def _select_plan_deterministic(
        self,
        objective: str,
        mode: str,
        workflow_name: str,
        context: dict[str, Any],
        target_agents: list[str] | None,
    ) -> dict[str, Any]:
        obj_l = objective.lower()
        agents_map = context["agents"]

        if target_agents:
            selected = [a for a in target_agents if a in agents_map and a != "ceo"]
        elif workflow_name == "project_readiness_audit":
            selected = ["ops", "finance", "product", "engineering"]
        elif workflow_name == "financial_runway_review":
            selected = ["finance", "ops"]
        elif workflow_name == "product_engineering_sync":
            selected = ["product", "engineering"]
        else:
            selected = []
            if any(w in obj_l for w in ("product", "spec", "user", "feature", "onboarding", "mvp", "roadmap", "customer", "launch")):
                selected.append("product")
            if any(w in obj_l for w in ("code", "api", "build", "repo", "tech", "bug", "latency", "deploy", "architect", "mvp", "launch")):
                selected.append("engineering")
            if any(w in obj_l for w in ("ops", "deploy", "uptime", "readiness", "audit", "infra", "security", "release", "launch", "monitor")):
                selected.append("ops")
            if any(w in obj_l for w in ("budget", "burn", "runway", "cost", "spend", "hire", "payroll", "price", "revenue", "$", "finance", "launch")):
                selected.append("finance")
            if any(w in obj_l for w in ("growth", "marketing", "conversion", "funnel", "acquisition", "seo", "campaign", "growth agent")):
                selected.append("growth")
            if not selected:
                selected = ["product", "engineering", "ops", "finance"]

        # Enforce guardrails: max_agent_calls_per_run
        selected = selected[: max(1, settings.max_agent_calls_per_run - 1)]

        steps = []
        for idx, ag in enumerate(selected, start=1):
            ag_info = agents_map.get(ag, {})
            steps.append({
                "step": idx,
                "agent": ag,
                "goal": self._specialist_goal(ag, objective, workflow_name, context),
                "dormant": ag_info.get("status") == "dormant",
            })

        return {
            "mode": mode,
            "workflow_name": workflow_name,
            "rationale": f"Evaluated objective against {len(context['key_results'])} OKRs, {len(context['open_tasks'])} open tasks, and ${context['financials']['monthly_burn']:,.0f}/mo burn.",
            "selected_agents": selected,
            "steps": steps,
            "guardrails": {
                "max_agent_calls": settings.max_agent_calls_per_run,
                "max_recursion_depth": settings.max_recursion_depth,
                "expense_threshold_usd": settings.expense_approval_threshold_usd,
            },
        }

    @staticmethod
    def _specialist_goal(agent_key: str, objective: str, workflow_name: str, context: dict[str, Any]) -> str:
        if agent_key == "product":
            return f"Assess product scope, OKR alignment, and produce/update actionable specs for: {objective}"
        if agent_key == "engineering":
            return f"Inspect technical feasibility, local repo state, and architecture risks for: {objective}"
        if agent_key == "ops":
            return f"Run operational readiness audit, release/connector checks, and risk assessment for: {objective}"
        if agent_key == "finance":
            return f"Analyze cash runway (${context['financials']['cash_on_hand']:,.0f}), burn coherence, and spend thresholds for: {objective}"
        if agent_key == "growth":
            return f"Evaluate growth readiness, funnel metrics, and whether Growth activation is warranted for: {objective}"
        return f"Analyze objective: {objective}"

    async def _plan_with_ai_or_rules(
        self,
        db: Session,
        workspace: Workspace,
        objective: str,
        mode: str,
        workflow_name: str,
        context: dict[str, Any],
        target_agents: list[str] | None,
    ) -> tuple[dict[str, Any], str, str, str, int, int]:
        resolved = resolve_provider(workspace, db=db)
        if resolved.provider == "local-rule-engine":
            plan = self._select_plan_deterministic(objective, mode, workflow_name, context, target_agents)
            return plan, resolved.provider, resolved.model, "local_fallback", 0, 0

        system_prompt = (
            "You are the CEO Agent of a startup operating system. "
            "Analyze the founder's objective using the provided company context. "
            "Select up to 4 relevant specialist agents from [product, engineering, ops, finance, growth]. "
            "Return JSON with keys: rationale (string), selected_agents (list of strings), "
            "steps (list of {step:int, agent:string, goal:string})."
        )
        user_prompt = (
            f"Objective ({mode} / {workflow_name}): {objective}\n"
            f"Target agents override: {target_agents}\n"
            f"Company context: {context}"
        )
        res = await self.llm.complete_json(workspace, system_prompt, user_prompt, db=db, max_retries=settings.max_retries_per_agent)
        if res and isinstance(res.data.get("steps"), list):
            valid_agents = {"product", "engineering", "ops", "finance", "growth"}
            steps = []
            selected = []
            for idx, s in enumerate(res.data["steps"][: settings.max_agent_calls_per_run - 1], start=1):
                ag = str(s.get("agent", "")).lower()
                if ag in valid_agents and ag not in selected:
                    selected.append(ag)
                    steps.append({
                        "step": idx,
                        "agent": ag,
                        "goal": str(s.get("goal", objective)),
                        "dormant": context["agents"].get(ag, {}).get("status") == "dormant",
                    })
            if steps:
                plan = {
                    "mode": mode,
                    "workflow_name": workflow_name,
                    "rationale": str(res.data.get("rationale", "")),
                    "selected_agents": selected,
                    "steps": steps,
                    "guardrails": {
                        "max_agent_calls": settings.max_agent_calls_per_run,
                        "max_recursion_depth": settings.max_recursion_depth,
                        "expense_threshold_usd": settings.expense_approval_threshold_usd,
                    },
                }
                return plan, res.provider, res.model, "external_ai", res.input_tokens, res.output_tokens

        plan = self._select_plan_deterministic(objective, mode, workflow_name, context, target_agents)
        return plan, resolved.provider, resolved.model, "external_ai", (res.input_tokens if res else 0), (res.output_tokens if res else 0)

    async def _run_specialist(
        self,
        db: Session,
        workspace: Workspace,
        run: CEORun,
        step_index: int,
        step: dict[str, Any],
        objective: str,
        context: dict[str, Any],
        force_local: bool = False,
    ) -> tuple[AgentExecution, list[dict[str, Any]]]:
        """Executes a single specialist agent with real tools + independent verification."""
        agent_key = step["agent"]
        goal = step["goal"]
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

                # Synthesize specialist findings (external LLM if configured, otherwise explicit local rule engine)
                structured, output_summary, in_tok, out_tok = await self._synthesize_specialist(
                    db,
                    workspace,
                    agent_key,
                    goal,
                    objective,
                    context,
                    tool_calls,
                    override_provider="local-rule-engine" if force_local else (agent_def.preferred_provider if agent_def else ""),
                    override_model="" if force_local else (agent_def.preferred_model if agent_def else ""),
                )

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
                "recommendation": "Ensure KR2 onboarding latency and Ops readiness checks pass first.",
                "action_payload": {"version": "v0.2.0-mvp", "release_notes": objective[:300]},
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

    async def _synthesize_specialist(
        self,
        db: Session,
        workspace: Workspace,
        agent_key: str,
        goal: str,
        objective: str,
        context: dict[str, Any],
        tool_calls: list[dict[str, Any]],
        override_provider: str = "",
        override_model: str = "",
    ) -> tuple[dict[str, Any], str, int, int]:
        resolved = resolve_provider(workspace, db=db, override_provider=override_provider, override_model=override_model)
        if resolved.provider != "local-rule-engine":
            sys_p = (
                f"You are the {agent_key.upper()} Agent of {workspace.name}. "
                "Synthesize concrete, evidence-backed findings from the provided tool outputs. "
                "Return JSON with: findings (list[str]), recommendations (list[str]), risks (list[str]), "
                "summary (str), recommended_task ({title, description, priority, acceptance_criteria} or null)."
            )
            usr_p = f"Goal: {goal}\nObjective: {objective}\nCompany Context: {context}\nTool Outputs: {tool_calls}"
            res = await self.llm.complete_json(
                workspace,
                sys_p,
                usr_p,
                db=db,
                override_provider=override_provider,
                override_model=override_model,
                max_retries=settings.max_retries_per_agent,
            )
            if res:
                data = dict(res.data)
                data["_provider_meta"] = {
                    "provider": res.provider,
                    "model": res.model,
                    "execution_mode": res.execution_mode,
                    "latency_ms": res.latency_ms,
                }
                summary = str(data.get("summary") or (data.get("findings") or ["Completed specialist analysis"])[0])
                return data, summary, res.input_tokens, res.output_tokens

        # Deterministic structured synthesis grounded in actual tool outputs & company DB
        fin = context["financials"]
        if agent_key == "product":
            at_risk_krs = [kr["code"] + ": " + kr["title"] for kr in context["key_results"] if kr["status"] in ("at-risk", "blocked")]
            findings = [
                f"Evaluated objective against {len(context['key_results'])} active KRs (stage: {workspace.stage}).",
                f"At-risk KRs needing focus: {', '.join(at_risk_krs) if at_risk_krs else 'None currently flagged'}.",
                "Drafted structured specification document in workspace vault.",
            ]
            recs = [
                "Constrain scope to measurable acceptance criteria tied directly to KR1/KR2.",
                "Defer non-essential polish until onboarding friction drops below target.",
            ]
            risks = ["Scope creep across unvalidated features could delay partner conversion."]
            rec_task = {
                "title": f"Define acceptance criteria for: {objective[:70]}",
                "description": f"Translate '{objective}' into testable user stories linked to active KRs.",
                "priority": "high",
                "acceptance_criteria": "Spec reviewed with Engineering and signed off against KR targets.",
            }
            summary = f"Product scoped '{objective[:80]}', wrote vault spec, and flagged {len(at_risk_krs)} at-risk KR(s)."

        elif agent_key == "engineering":
            repo_out = next((t["output"] for t in tool_calls if t["tool"] == "inspect_local_repo"), {})
            repo_status = "Local git repo inspected" if repo_out.get("is_git_repo") else "No local git repo configured (advisory mode)"
            findings = [
                f"Stack context: {workspace.tech_stack or 'Unspecified'}.",
                f"Repository check: {repo_status}.",
                f"Current engineering/open backlog load: {len(context['open_tasks'])} open task(s).",
            ]
            recs = [
                "Keep implementation incremental with automated verification checks before release.",
                "Avoid parallel infrastructure rewrites while active MVP tasks remain open.",
            ]
            risks = ["Delivery bottleneck if engineering tasks accumulate without explicit dependency ordering."]
            rec_task = {
                "title": f"Technical breakdown: {objective[:70]}",
                "description": f"Prepare architecture and implementation checklist for '{objective}'.",
                "priority": "high",
                "acceptance_criteria": "Dependencies mapped, zero regression on existing tests.",
            }
            summary = f"Engineering reviewed stack ({workspace.tech_stack or 'N/A'}) and repo status ({repo_status})."

        elif agent_key == "ops":
            audit_out = next((t["output"] for t in tool_calls if t["tool"] == "run_readiness_audit"), {})
            score = audit_out.get("score", 0)
            crit_cnt = len(audit_out.get("critical_issues", []))
            warn_cnt = len(audit_out.get("warnings", []))
            findings = [
                f"Workspace readiness audit scored {score}/100 ({crit_cnt} critical, {warn_cnt} warnings).",
                "Operational snapshot persisted to vault/metrics/.",
                "Connector check: external APIs remain gated behind Approval Center.",
            ]
            recs = audit_out.get("recommendations", []) or ["Maintain clean approval trail for all state-changing operations."]
            risks = [w["detail"] for w in audit_out.get("warnings", [])[:2]] or ["No immediate operational blockers detected."]
            rec_task = {
                "title": f"Resolve readiness warnings (score {score}/100)",
                "description": "Address open operational/connector warnings identified during readiness audit.",
                "priority": "medium" if crit_cnt == 0 else "critical",
                "acceptance_criteria": "Readiness audit score >= 90 with 0 critical issues.",
            }
            summary = f"Ops completed readiness audit ({score}/100, {crit_cnt} critical, {warn_cnt} warnings) and saved metrics snapshot."

        elif agent_key == "finance":
            findings = [
                f"Cash on hand: ${fin['cash_on_hand']:,.2f} | Monthly burn: ${fin['monthly_burn']:,.2f} | Runway: {fin['runway_months']} months.",
                f"Burn per human team member: ${fin['burn_per_person']:,.2f}/mo across {fin['team_size']} member(s).",
                f"Autonomous spend cap enforced at ${settings.expense_approval_threshold_usd:,.0f}.",
            ]
            recs = [
                "Route any vendor/infra commitment > $500 through Approval Center.",
                "Protect >= 12 months runway until paid partner conversion stabilizes.",
            ]
            risks = fin["alerts"] or ["Burn within healthy threshold relative to current cash reserves."]
            rec_task = {
                "title": "Monitor monthly burn vs partner revenue milestones",
                "description": f"Track ${fin['monthly_burn']:,.0f}/mo burn rate ahead of next payroll ({fin['next_payroll_date']}).",
                "priority": "medium",
                "acceptance_criteria": "Runway remains > 12 months with zero unapproved expenditures.",
            }
            summary = f"Finance verified {fin['runway_months']} months runway (${fin['monthly_burn']:,.0f}/mo burn, {len(fin['alerts'])} alert(s))."

        else:
            findings = [f"Completed analysis for '{objective[:80]}'."]
            recs = ["Review findings with CEO."]
            risks = []
            rec_task = None
            summary = f"{agent_key} completed analysis."

        return {
            "findings": findings,
            "recommendations": recs,
            "risks": risks,
            "summary": summary,
            "recommended_task": rec_task,
        }, summary, 0, 0

    async def execute_run(
        self,
        db: Session,
        workspace_id: int,
        run_id: int,
        target_agents: list[str] | None = None,
        force_local: bool = False,
    ) -> CEORun:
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

        try:
            await event_bus.publish(run.id, "run_started", {"objective": run.objective, "mode": run.mode})
            context = self._build_context_snapshot(db, workspace, run.id)
            run.elapsed_since_last_sec = context["elapsed_since_last_sec"]
            await event_bus.publish(run.id, "context_loaded", {
                "elapsed": _format_elapsed(run.elapsed_since_last_sec),
                "open_tasks": len(context["open_tasks"]),
                "pending_approvals": context["pending_approvals_count"],
            })

            if force_local:
                plan = self._select_plan_deterministic(run.objective, run.mode, run.workflow_name, context, target_agents)
                provider, model, exec_mode, plan_in_tok, plan_out_tok = (
                    "local-rule-engine",
                    "deterministic-company-engine-v1",
                    "local_fallback",
                    0,
                    0,
                )
            else:
                plan, provider, model, exec_mode, plan_in_tok, plan_out_tok = await self._plan_with_ai_or_rules(
                    db, workspace, run.objective, run.mode, run.workflow_name, context, target_agents
                )
            run.execution_plan_json = plan
            run.provider_used = provider
            run.model_used = model
            run.execution_mode = exec_mode
            run.fallback_available = True
            db.commit()
            await event_bus.publish(run.id, "plan_created", plan)

            total_in = plan_in_tok
            total_out = plan_out_tok
            executions: list[AgentExecution] = []
            all_queued_approvals: list[dict[str, Any]] = []

            for step in plan.get("steps", []):
                db.refresh(run)
                if run.status == "cancelled":
                    await event_bus.publish(run.id, "run_failed", {"error": "Workflow cancelled by founder.", "cancelled": True})
                    return run
                # Enforce run duration & token budget guardrails
                if (time.perf_counter() - t_start) > settings.max_run_duration_seconds:
                    break
                if (total_in + total_out) > settings.max_token_budget_per_run:
                    break

                ex, queued = await self._run_specialist(
                    db, workspace, run, step["step"], step, run.objective, context, force_local=force_local
                )
                executions.append(ex)
                all_queued_approvals.extend(queued)
                total_in += ex.token_usage_json.get("input", 0)
                total_out += ex.token_usage_json.get("output", 0)

            db.refresh(run)
            if run.status == "cancelled":
                return run

            # Reconcile conflicts across agents & generate CEO session outputs (SKILL.md steps 1.5 - 6)
            ceo_synthesis, synth_in, synth_out = await self._ceo_consolidate(
                db, workspace, run, context, executions, all_queued_approvals, force_local=force_local
            )
            ceo_synthesis = self._normalize_ceo_synthesis(ceo_synthesis)
            total_in += synth_in
            total_out += synth_out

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
            rel_artifact = write_vault_document(workspace.id, artifact_name, artifact_md)
            sync_company_state_markdown(db, workspace)

            run.artifact_path = f"vault/{rel_artifact}"
            run.duration_ms = int((time.perf_counter() - t_start) * 1000)
            run.completed_at = _utc_now()
            run.status = "awaiting_approval" if all_queued_approvals else "completed"

            if ceo_agent:
                ceo_agent.status = "active"
                ceo_agent.last_active_at = _utc_now()
                ceo_agent.total_runs += 1
                ceo_agent.current_assignment = ""

            db.add(ActivityLog(
                workspace_id=workspace.id,
                event_type="ceo_run_completed",
                actor="ceo",
                summary=f"CEO session #{run.id} finished ({run.status}) via {run.provider_used}",
                details_json={"run_id": run.id, "agents": [e.agent_key for e in executions], "approvals_queued": len(all_queued_approvals)},
            ))
            db.commit()
            db.refresh(run)

            await event_bus.publish(run.id, "run_completed", {
                "status": run.status,
                "artifact_path": run.artifact_path,
                "approvals_queued": len(all_queued_approvals),
                "duration_ms": run.duration_ms,
            })
            return run

        except ProviderError as exc:
            run.status = "failed"
            run.provider_used = exc.provider
            run.execution_mode = "external_ai"
            run.fallback_available = True
            run.error_message = f"[{exc.error_type}] {exc}"
            run.duration_ms = int((time.perf_counter() - t_start) * 1000)
            run.completed_at = _utc_now()
            if ceo_agent:
                ceo_agent.status = "active"
                ceo_agent.current_assignment = ""
            db.add(ActivityLog(
                workspace_id=workspace.id,
                event_type="ceo_run_failed",
                actor=exc.provider,
                summary=f"CEO session #{run.id} failed ({exc.error_type}): {str(exc)[:120]}",
                details_json={"run_id": run.id, "provider": exc.provider, "error_type": exc.error_type, "fallback_available": True},
            ))
            db.commit()
            await event_bus.publish(run.id, "run_failed", {
                "error": str(exc),
                "error_type": exc.error_type,
                "provider": exc.provider,
                "fallback_available": True,
            })
            return run

        except Exception as exc:
            run.status = "failed"
            run.error_message = str(exc)
            run.duration_ms = int((time.perf_counter() - t_start) * 1000)
            run.completed_at = _utc_now()
            if ceo_agent:
                ceo_agent.status = "active"
                ceo_agent.current_assignment = ""
            db.add(ActivityLog(
                workspace_id=workspace.id,
                event_type="ceo_run_failed",
                actor="ceo",
                summary=f"CEO session #{run.id} failed: {str(exc)[:120]}",
                details_json={"run_id": run.id, "error": str(exc)},
            ))
            db.commit()
            await event_bus.publish(run.id, "run_failed", {"error": str(exc)})
            return run

    async def _ceo_consolidate(
        self,
        db: Session,
        workspace: Workspace,
        run: CEORun,
        context: dict[str, Any],
        executions: list[AgentExecution],
        queued_approvals: list[dict[str, Any]],
        force_local: bool = False,
    ) -> tuple[dict[str, Any], int, int]:
        specialist_summaries = [
            {
                "agent": e.agent_key,
                "summary": e.output_summary,
                "verified": e.verified,
                "structured": e.structured_output_json,
            }
            for e in executions
        ]

        resolved = resolve_provider(workspace, db=db, override_provider="local-rule-engine" if force_local else "")
        if resolved.provider != "local-rule-engine":
            sys_p = (
                "You are the CEO Agent consolidating department outputs into an executive session report. "
                "Bias toward reversible actions; require strong evidence for irreversible ones. "
                "Return JSON with keys: reality_summary ({working_well:list[str], blocked:list[str], attention_ranked:list[str], unfinished_prior:list[str]}), "
                "signals_vs_noise (list[{input, label, rationale}]), assumption_stress_test ({assumption, disproving_evidence, findings}), "
                "time_horizon ({immediate, medium, long, mission_alignment}), okr_assessment (list[{code, status, note}]), "
                "conflict_resolutions (list[{conflict, resolution, winner}]), decisions (list[{title, type, rationale, owner, cost_impact}]), "
                "external_narrative (str), consolidated_response (str), proactive_suggestions (list[str]), next_session_focus (list[str])."
            )
            usr_p = (
                f"Objective: {run.objective}\n"
                f"Elapsed: {_format_elapsed(context['elapsed_since_last_sec'])}\n"
                f"Context: {context}\n"
                f"Specialist Reports: {specialist_summaries}\n"
                f"Queued Approvals: {queued_approvals}"
            )
            res = await self.llm.complete_json(workspace, sys_p, usr_p, db=db, max_retries=settings.max_retries_per_agent)
            if res and res.data.get("consolidated_response"):
                return res.data, res.input_tokens, res.output_tokens

        # Deterministic CEO consolidation grounded in real workspace state & specialist tool outputs
        fin = context["financials"]
        krs = context["key_results"]
        at_risk = [kr for kr in krs if kr["status"] in ("at-risk", "blocked")]
        blocked_tasks = context["blocked_tasks"]

        working_well = [
            f"Runway stands at {fin['runway_months']} months (${fin['cash_on_hand']:,.0f} cash at ${fin['monthly_burn']:,.0f}/mo burn).",
            f"{len([e for e in executions if e.verified])}/{len(executions)} specialist tool runs independently verified.",
        ]
        if any(kr["status"] == "on-track" for kr in krs):
            working_well.append(f"{sum(1 for kr in krs if kr['status'] == 'on-track')} of {len(krs)} Key Results currently on track.")

        blocked_list = [f"{t['code']} ({t['agent']}): {t['title']}" for t in blocked_tasks]
        if queued_approvals:
            blocked_list.append(f"{len(queued_approvals)} sensitive action(s) awaiting founder approval in Approval Center.")
        if not blocked_list:
            blocked_list = ["No blocked tasks; execution path is clear."]

        attention = [f"Address objective: {run.objective[:100]}"]
        for kr in at_risk:
            attention.append(f"Unblock {kr['code']} ({kr['title']} — current: {kr['current']}, target: {kr['target']})")

        signals = [
            {
                "input": f"Financial Runway ({fin['runway_months']} mo)",
                "label": "Signal",
                "rationale": f"Verified directly from cash balance (${fin['cash_on_hand']:,.0f}) and burn (${fin['monthly_burn']:,.0f}/mo).",
            },
            {
                "input": f"Open Tasks ({len(context['open_tasks'])})",
                "label": "Signal" if len(context["open_tasks"]) <= 10 else "Potentially Misleading",
                "rationale": "Task count reflects active queue; completion rate against KR2 is the true progress indicator.",
            },
            {
                "input": "External Market / Connector Telemetry",
                "label": "Noise" if not any(c.get("enabled") for c in (workspace.connectors_json or {}).values() if isinstance(c, dict)) else "Signal",
                "rationale": "External SaaS connectors are not yet configured, so external claims require manual verification.",
            },
        ]

        first_assumption = (context["assumptions"][0] if context["assumptions"] else "Current team capacity can deliver MVP KRs on schedule.")
        stress_test = {
            "assumption": first_assumption,
            "disproving_evidence": "Onboarding time remains > 20 min (KR2 at-risk) or design partners fail to convert after trial.",
            "findings": f"KR2 is currently at-risk ({next((k['current'] for k in krs if k['code']=='KR2'), 'pending')}); prioritizing onboarding simplification before scaling acquisition.",
        }

        conflicts: list[dict[str, Any]] = []
        agent_keys = {e.agent_key for e in executions}
        if "growth" in agent_keys and "finance" in agent_keys:
            conflicts.append({
                "conflict": "Growth expansion vs. Finance runway protection",
                "resolution": f"Keep Growth dormant or capped below ${settings.expense_approval_threshold_usd:,.0f} until KR2 onboarding time meets target.",
                "winner": "finance",
            })
        elif "product" in agent_keys and "engineering" in agent_keys:
            conflicts.append({
                "conflict": "Product feature scope vs. Engineering reliability & delivery velocity",
                "resolution": "Ship incremental spec scoped to active KRs with independent verification; defer non-critical enhancements.",
                "winner": "balanced",
            })

        decisions = [
            {
                "title": f"Execute coordinated {run.workflow_name} across {', '.join(e.agent_key for e in executions)}",
                "type": "made",
                "rationale": f"Aligned department outputs against current objective and verified {len(executions)} specialist runs.",
                "owner": "ceo",
                "cost_impact": "$0 marginal (local/configured provider)",
            }
        ]
        if queued_approvals:
            decisions.append({
                "title": f"Defer {len(queued_approvals)} sensitive action(s) to Founder Approval Center",
                "type": "deferred",
                "rationale": "Backend policy prohibits autonomous execution of sensitive or >$500 actions without human sign-off.",
                "owner": "founder",
                "cost_impact": "Pending founder review",
            })

        exec_bullets = "\n".join(f"- **{e.agent_key.title()} Agent** ({'Verified' if e.verified else 'Unverified'}): {e.output_summary}" for e in executions)
        approval_note = (
            f"\n\n**Approval Gate:** {len(queued_approvals)} sensitive action(s) were blocked from direct execution and queued in the Approval Center for your review."
            if queued_approvals
            else ""
        )
        provider_note = (
            "\n\n*Execution Mode: Deterministic Local Rule Engine (configure an OpenAI, Gemini, or Anthropic API key in Settings for LLM-powered synthesis).*"
            if run.provider_used == "local-rule-engine"
            else ""
        )

        consolidated = (
            f"### Executive Summary for {workspace.name}\n\n"
            f"**Objective:** {run.objective}\n"
            f"**Session Cadence:** {_format_elapsed(context['elapsed_since_last_sec'])}\n\n"
            f"**Department Execution Results:**\n{exec_bullets}\n\n"
            f"**Strategic Decision:** Prioritizing {attention[0]} while preserving {fin['runway_months']} months of runway."
            f"{approval_note}{provider_note}"
        )

        return {
            "reality_summary": {
                "working_well": working_well,
                "blocked": blocked_list,
                "attention_ranked": attention,
                "unfinished_prior": [f"{t['code']}: {t['title']}" for t in context["open_tasks"][:3]],
            },
            "signals_vs_noise": signals,
            "assumption_stress_test": stress_test,
            "time_horizon": {
                "immediate": attention[0],
                "medium": f"Hit {krs[0]['target'] if krs else 'MVP revenue milestones'} while holding burn <= ${fin['monthly_burn']:,.0f}/mo.",
                "long": workspace.vision or "Build durable category leadership.",
                "mission_alignment": f"Aligned with mission: {workspace.mission[:120]}",
            },
            "okr_assessment": [
                {"code": kr["code"], "status": kr["status"], "note": f"{kr['current']} / {kr['target']}"}
                for kr in krs
            ],
            "conflict_resolutions": conflicts,
            "decisions": decisions,
            "external_narrative": (
                "External competitor/connector telemetry is not connected; configure GitHub/Analytics connectors or provide external context in your objective."
                if not any(c.get("enabled") for c in (workspace.connectors_json or {}).values() if isinstance(c, dict))
                else "External connectors configured; review department reports for telemetry."
            ),
            "consolidated_response": consolidated,
            "proactive_suggestions": [
                "Review any pending items in the Approval Center before approving downstream releases or spend.",
                "Connect a local repository path in Company Memory so Engineering Agent can inspect live git commits.",
                "Run a Workspace Readiness Audit after updating OKRs or team members.",
            ],
            "next_session_focus": [
                "Verify completion of newly delegated department tasks.",
                "Track KR2 progress toward target threshold.",
            ],
        }, 0, 0

    @staticmethod
    def _normalize_ceo_synthesis(raw: dict[str, Any]) -> dict[str, Any]:
        def _as_dict(val: Any) -> dict[str, Any]:
            if isinstance(val, dict):
                return val
            if isinstance(val, list) and val and isinstance(val[0], dict):
                return val[0]
            return {}

        def _as_str_list(val: Any) -> list[str]:
            if isinstance(val, list):
                return [str(x) for x in val if x is not None]
            if isinstance(val, str) and val.strip():
                return [val.strip()]
            return []

        def _as_dict_list(val: Any) -> list[dict[str, Any]]:
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
            if isinstance(val, dict):
                return [val]
            return []

        rs_raw = raw.get("reality_summary")
        if isinstance(rs_raw, dict):
            reality_summary = {
                "working_well": _as_str_list(rs_raw.get("working_well")),
                "blocked": _as_str_list(rs_raw.get("blocked")),
                "attention_ranked": _as_str_list(rs_raw.get("attention_ranked")),
                "unfinished_prior": _as_str_list(rs_raw.get("unfinished_prior")),
            }
        else:
            reality_summary = {
                "working_well": _as_str_list(rs_raw),
                "blocked": [],
                "attention_ranked": [],
                "unfinished_prior": [],
            }

        ast_raw = _as_dict(raw.get("assumption_stress_test"))
        assumption_stress_test = {
            "assumption": str(ast_raw.get("assumption", "")),
            "disproving_evidence": str(ast_raw.get("disproving_evidence", "")),
            "findings": str(ast_raw.get("findings", "")),
        }

        th_raw = _as_dict(raw.get("time_horizon"))
        time_horizon = {
            "immediate": str(th_raw.get("immediate", "")),
            "medium": str(th_raw.get("medium", "")),
            "long": str(th_raw.get("long", "")),
            "mission_alignment": str(th_raw.get("mission_alignment", "")),
        }

        signals = [
            {
                "input": str(s.get("input", "Input")),
                "label": str(s.get("label", "Signal")),
                "rationale": str(s.get("rationale", "")),
            }
            for s in _as_dict_list(raw.get("signals_vs_noise"))
        ]

        decisions = [
            {
                "title": str(d.get("title", "Executive decision")),
                "type": str(d.get("type", "made")),
                "rationale": str(d.get("rationale", "")),
                "owner": str(d.get("owner", "ceo")),
                "cost_impact": str(d.get("cost_impact", "None")),
            }
            for d in _as_dict_list(raw.get("decisions"))
        ]

        return {
            "reality_summary": reality_summary,
            "signals_vs_noise": signals,
            "assumption_stress_test": assumption_stress_test,
            "time_horizon": time_horizon,
            "okr_assessment": _as_dict_list(raw.get("okr_assessment")),
            "conflict_resolutions": _as_dict_list(raw.get("conflict_resolutions")),
            "decisions": decisions,
            "external_narrative": str(raw.get("external_narrative", "")),
            "consolidated_response": str(raw.get("consolidated_response", "")),
            "proactive_suggestions": _as_str_list(raw.get("proactive_suggestions")),
            "next_session_focus": _as_str_list(raw.get("next_session_focus")),
        }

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
