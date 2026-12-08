"""Deterministic provider: plans and synthesizes from company state and tool outputs, with no LLM calls."""

from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.services.llm_provider import LOCAL_ENGINE, LOCAL_ENGINE_MODEL
from app.services.providers import (
    CEOSynthesis,
    ExecutionMode,
    Plan,
    PlanStep,
    RunBrief,
    SpecialistReport,
    format_elapsed,
)
from app.services.workflows import WORKFLOWS_BY_KEY

_KEYWORD_AGENTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("product", ("product", "spec", "user", "feature", "onboarding", "mvp", "roadmap", "customer", "launch")),
    ("engineering", ("code", "api", "build", "repo", "tech", "bug", "latency", "deploy", "architect", "mvp", "launch")),
    ("ops", ("ops", "deploy", "uptime", "readiness", "audit", "infra", "security", "release", "launch", "monitor")),
    ("finance", ("budget", "burn", "runway", "cost", "spend", "hire", "payroll", "price", "revenue", "$", "finance", "launch")),
    ("growth", ("growth", "marketing", "conversion", "funnel", "acquisition", "seo", "campaign", "growth agent")),
)


def _runway_text(runway: float | None) -> str:
    return "unlimited (no burn)" if runway is None else f"{runway} months"


def _specialist_goal(agent_key: str, objective: str, context: dict[str, Any]) -> str:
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


class LocalRuleEngine:
    key = LOCAL_ENGINE
    model = LOCAL_ENGINE_MODEL
    execution_mode: ExecutionMode = "local_fallback"

    async def plan(self, brief: RunBrief, context: dict[str, Any]) -> Plan:
        agents_map = context["agents"]
        workflow = WORKFLOWS_BY_KEY.get(brief.workflow_name)
        if brief.target_agents:
            selected = [a for a in brief.target_agents if a in agents_map and a != "ceo"]
        elif workflow and workflow.preset_agents:
            selected = list(workflow.preset_agents)
        else:
            obj_l = brief.objective.lower()
            selected = [agent for agent, words in _KEYWORD_AGENTS if any(w in obj_l for w in words)]
            if not selected:
                selected = ["product", "engineering", "ops", "finance"]

        rationale = (
            f"Evaluated objective against {len(context['key_results'])} OKRs, {len(context['open_tasks'])} open tasks, "
            f"and ${context['financials']['monthly_burn']:,.0f}/mo burn."
        )
        steps = tuple(PlanStep(agent, _specialist_goal(agent, brief.objective, context)) for agent in selected)
        return Plan(rationale, steps)

    async def synthesize_specialist(
        self,
        brief: RunBrief,
        context: dict[str, Any],
        agent_key: str,
        goal: str,
        tool_calls: list[dict[str, Any]],
    ) -> SpecialistReport:
        objective = brief.objective
        fin = context["financials"]
        threshold = settings.expense_approval_threshold_usd
        rec_task: dict[str, str] | None

        if agent_key == "product":
            at_risk_krs = [kr["code"] + ": " + kr["title"] for kr in context["key_results"] if kr["status"] in ("at-risk", "blocked")]
            findings = [
                f"Evaluated objective against {len(context['key_results'])} active KRs (stage: {context['stage']}).",
                f"At-risk KRs needing focus: {', '.join(at_risk_krs) if at_risk_krs else 'None currently flagged'}.",
                "Drafted structured specification document in workspace vault.",
            ]
            recs = [
                "Constrain scope to measurable acceptance criteria tied directly to active key results.",
                "Defer non-essential polish until the current objective's key results are on track.",
            ]
            risks = ["Scope creep across unvalidated features could delay the current objective."]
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
                f"Stack context: {context['tech_stack'] or 'Unspecified'}.",
                f"Repository check: {repo_status}.",
                f"Current engineering/open backlog load: {len(context['open_tasks'])} open task(s).",
            ]
            recs = [
                "Keep implementation incremental with automated verification checks before release.",
                "Avoid parallel infrastructure rewrites while active tasks remain open.",
            ]
            risks = ["Delivery bottleneck if engineering tasks accumulate without explicit dependency ordering."]
            rec_task = {
                "title": f"Technical breakdown: {objective[:70]}",
                "description": f"Prepare architecture and implementation checklist for '{objective}'.",
                "priority": "high",
                "acceptance_criteria": "Dependencies mapped, zero regression on existing tests.",
            }
            summary = f"Engineering reviewed stack ({context['tech_stack'] or 'N/A'}) and repo status ({repo_status})."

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
            runway = _runway_text(fin["runway_months"])
            findings = [
                f"Cash on hand: ${fin['cash_on_hand']:,.2f} | Monthly burn: ${fin['monthly_burn']:,.2f} | Runway: {runway}.",
                f"Burn per human team member: ${fin['burn_per_person']:,.2f}/mo across {fin['team_size']} member(s).",
                f"Autonomous spend cap enforced at ${threshold:,.0f}.",
            ]
            recs = [
                f"Route any vendor/infra commitment > ${threshold:,.0f} through Approval Center.",
                "Protect at least 12 months of runway until revenue covers burn.",
            ]
            risks = fin["alerts"] or ["Burn within healthy threshold relative to current cash reserves."]
            rec_task = {
                "title": "Monitor monthly burn against runway targets",
                "description": f"Track ${fin['monthly_burn']:,.0f}/mo burn rate ahead of next payroll ({fin['next_payroll_date'] or 'not set'}).",
                "priority": "medium",
                "acceptance_criteria": "Runway remains > 12 months with zero unapproved expenditures.",
            }
            summary = f"Finance verified {runway} runway (${fin['monthly_burn']:,.0f}/mo burn, {len(fin['alerts'])} alert(s))."

        else:
            findings = [f"Completed analysis for '{objective[:80]}'."]
            recs = ["Review findings with CEO."]
            risks = []
            rec_task = None
            summary = f"{agent_key} completed analysis."

        return SpecialistReport(summary, findings, recs, risks, rec_task)

    async def consolidate(
        self,
        brief: RunBrief,
        context: dict[str, Any],
        reports: list[dict[str, Any]],
        queued_approvals: list[dict[str, Any]],
    ) -> CEOSynthesis:
        fin = context["financials"]
        krs = context["key_results"]
        at_risk = [kr for kr in krs if kr["status"] in ("at-risk", "blocked")]
        threshold = settings.expense_approval_threshold_usd
        runway = _runway_text(fin["runway_months"])
        connectors_enabled = context["connectors_enabled"]

        working_well = [
            f"Runway stands at {runway} (${fin['cash_on_hand']:,.0f} cash at ${fin['monthly_burn']:,.0f}/mo burn).",
            f"{len([r for r in reports if r['verified']])}/{len(reports)} specialist tool runs independently verified.",
        ]
        if any(kr["status"] == "on-track" for kr in krs):
            working_well.append(f"{sum(1 for kr in krs if kr['status'] == 'on-track')} of {len(krs)} Key Results currently on track.")

        blocked_list = [f"{t['code']} ({t['agent']}): {t['title']}" for t in context["blocked_tasks"]]
        if queued_approvals:
            blocked_list.append(f"{len(queued_approvals)} sensitive action(s) awaiting founder approval in Approval Center.")
        if not blocked_list:
            blocked_list = ["No blocked tasks; execution path is clear."]

        attention = [f"Address objective: {brief.objective[:100]}"]
        for kr in at_risk:
            attention.append(f"Unblock {kr['code']} ({kr['title']} — current: {kr['current']}, target: {kr['target']})")

        signals = [
            {
                "input": f"Financial Runway ({runway})",
                "label": "Signal",
                "rationale": f"Verified directly from cash balance (${fin['cash_on_hand']:,.0f}) and burn (${fin['monthly_burn']:,.0f}/mo).",
            },
            {
                "input": f"Open Tasks ({len(context['open_tasks'])})",
                "label": "Signal" if len(context["open_tasks"]) <= 10 else "Potentially Misleading",
                "rationale": "Task count reflects the active queue; progress against key results is the true indicator.",
            },
            {
                "input": "External Market / Connector Telemetry",
                "label": "Signal" if connectors_enabled else "Noise",
                "rationale": "External SaaS connectors are not yet configured, so external claims require manual verification.",
            },
        ]

        stress_test = {
            "assumption": context["assumptions"][0] if context["assumptions"] else "Current team capacity can deliver the current objective on schedule.",
            "disproving_evidence": "Key results that stay at risk or blocked, or tasks that stay open past their due dates.",
            "findings": f"{len(at_risk)} key result(s) currently at risk or blocked.",
        }

        conflicts: list[dict[str, Any]] = []
        agent_keys = {r["agent"] for r in reports}
        if "growth" in agent_keys and "finance" in agent_keys:
            conflicts.append({
                "conflict": "Growth expansion vs. Finance runway protection",
                "resolution": f"Keep Growth dormant or capped below ${threshold:,.0f} until the current objective's key results are on track.",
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
                "title": f"Execute coordinated {brief.workflow_name} across {', '.join(r['agent'] for r in reports)}",
                "type": "made",
                "rationale": f"Aligned department outputs against current objective and verified {len(reports)} specialist runs.",
                "owner": "ceo",
                "cost_impact": "$0 marginal (local rule engine)",
            }
        ]
        if queued_approvals:
            decisions.append({
                "title": f"Defer {len(queued_approvals)} sensitive action(s) to Founder Approval Center",
                "type": "deferred",
                "rationale": f"Backend policy prohibits autonomous execution of sensitive or >${threshold:,.0f} actions without human sign-off.",
                "owner": "founder",
                "cost_impact": "Pending founder review",
            })

        exec_bullets = "\n".join(
            f"- **{r['agent'].title()} Agent** ({'Verified' if r['verified'] else 'Unverified'}): {r['summary']}" for r in reports
        )
        approval_note = (
            f"\n\n**Approval Gate:** {len(queued_approvals)} sensitive action(s) were blocked from direct execution and queued in the Approval Center for your review."
            if queued_approvals
            else ""
        )
        consolidated = (
            f"### Executive Summary for {context['workspace_name'] or 'your company'}\n\n"
            f"**Objective:** {brief.objective}\n"
            f"**Session Cadence:** {format_elapsed(context['elapsed_since_last_sec'])}\n\n"
            f"**Department Execution Results:**\n{exec_bullets}\n\n"
            f"**Strategic Decision:** Prioritizing {attention[0]} while preserving {runway} of runway."
            f"{approval_note}"
            "\n\n*Execution Mode: Deterministic Local Rule Engine (no LLM calls were made for this session).*"
        )

        fields = {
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
                "medium": f"Hit {krs[0]['target'] if krs else 'the current objective'} while holding burn <= ${fin['monthly_burn']:,.0f}/mo.",
                "long": context["vision"] or "Build durable category leadership.",
                "mission_alignment": f"Aligned with mission: {context['mission'][:120]}",
            },
            "okr_assessment": [{"code": kr["code"], "status": kr["status"], "note": f"{kr['current']} / {kr['target']}"} for kr in krs],
            "conflict_resolutions": conflicts,
            "decisions": decisions,
            "external_narrative": (
                "External connectors configured; review department reports for telemetry."
                if connectors_enabled
                else "External competitor/connector telemetry is not connected; configure GitHub/Analytics connectors or provide external context in your objective."
            ),
            "consolidated_response": consolidated,
            "proactive_suggestions": [
                "Review any pending items in the Approval Center before approving downstream releases or spend.",
                "Connect a local repository path in Company Memory so Engineering Agent can inspect live git commits.",
                "Run a Workspace Readiness Audit after updating OKRs or team members.",
            ],
            "next_session_focus": [
                "Verify completion of newly delegated department tasks.",
                "Track progress of at-risk key results.",
            ],
        }
        return CEOSynthesis(fields)
