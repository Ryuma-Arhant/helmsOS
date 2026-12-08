from __future__ import annotations

import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AgentDefinition, KeyResult, Task, Workspace
from app.services.policy import PolicyEngine, requires_human_approval

OPEN_TASK_STATUSES: tuple[str, ...] = ("assigned", "in_progress", "blocked")


class ToolPermissionError(PermissionError):
    """An agent called a tool its permissions_json does not list."""


def runway_months(cash_on_hand: float, monthly_burn: float) -> float | None:
    """Months of cash at the current burn; None means no burn (infinite runway)."""
    if monthly_burn <= 0:
        return None
    return round(max(cash_on_hand, 0.0) / monthly_burn, 1)


def format_runway(months: float | None) -> str:
    return "unlimited (no burn)" if months is None else f"{months}"


def get_vault_root(workspace_id: int) -> Path:
    root = settings.data_dir / "workspaces" / str(workspace_id) / "vault"
    for sub in ["CEO", "departments/product", "departments/engineering", "departments/ops", "departments/growth", "departments/finance", "specs", "metrics", "inbox", "releases", "adr"]:
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def write_vault_document(workspace_id: int, relative_path: str, content: str) -> str:
    root = get_vault_root(workspace_id).resolve()
    clean_rel = relative_path.lstrip("/\\").replace("\\", "/")
    target = (root / clean_rel).resolve()
    if root not in target.parents and target != root:
        raise ValueError("Path traversal blocked outside workspace vault.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return clean_rel


def sync_company_state_markdown(db: Session, workspace: Workspace) -> str:
    krs = db.query(KeyResult).filter(KeyResult.workspace_id == workspace.id).all()
    agents = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == workspace.id).all()
    runway = format_runway(runway_months(workspace.cash_on_hand, workspace.monthly_burn))

    lines = [
        f"# Company State — {workspace.name or '(company not configured)'}",
        "",
        f"> Last updated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "## Mission",
        workspace.mission or "(Not configured)",
        "",
        "## Vision",
        workspace.vision or "(Not configured)",
        "",
        f"## Stage & Stack",
        f"- Industry: {workspace.industry or 'Unspecified'}",
        f"- Stage: {workspace.stage}",
        f"- Tech stack: {workspace.tech_stack or 'Unspecified'}",
        "",
        "## Current Objective",
        workspace.current_objective or "(Not configured)",
        "",
        "## Key Results",
        "| ID | Key Result | Target | Current | Status |",
        "| --- | --- | --- | --- | --- |",
    ]
    for kr in krs:
        lines.append(f"| {kr.code} | {kr.title} | {kr.target} | {kr.current} | {kr.status} |")

    lines += [
        "",
        "## Human Team",
        "| Name | Role | Responsibilities | Contact |",
        "| --- | --- | --- | --- |",
    ]
    for member in workspace.team_json or []:
        lines.append(f"| {member.get('name','')} | {member.get('role','')} | {member.get('responsibilities','')} | {member.get('contact','')} |")

    lines += [
        "",
        "## Agents",
        "| Key | Role | Status |",
        "| --- | --- | --- |",
    ]
    for ag in agents:
        lines.append(f"| {ag.key} | {ag.role} | {ag.status} |")

    lines += [
        "",
        "## Budget Summary",
        f"- Total budget: ${workspace.budget_total:,.2f}",
        f"- Budget spent: ${workspace.budget_spent:,.2f}",
        f"- Monthly burn rate: ${workspace.monthly_burn:,.2f}",
        f"- Cash on hand: ${workspace.cash_on_hand:,.2f}",
        f"- Runway (months): {runway}",
        f"- Next payroll date: {workspace.next_payroll_date}",
    ]

    return write_vault_document(workspace.id, "COMPANY_STATE.md", "\n".join(lines) + "\n")


def compute_financial_health(workspace: Workspace) -> dict[str, Any]:
    remaining_budget = max(0.0, workspace.budget_total - workspace.budget_spent)
    effective_runway = runway_months(workspace.cash_on_hand, workspace.monthly_burn)
    runway_budget = runway_months(remaining_budget, workspace.monthly_burn)
    team_count = max(1, len(workspace.team_json or []))
    burn_per_person = round(workspace.monthly_burn / team_count, 2)

    alerts: list[str] = []
    if effective_runway is None:
        pass
    elif effective_runway < 6:
        alerts.append(f"CRITICAL: Cash runway is {effective_runway} months (< 6 months).")
    elif effective_runway < 12:
        alerts.append(f"WARNING: Cash runway is {effective_runway} months (< 12 months).")
    if workspace.budget_spent > workspace.budget_total:
        alerts.append("CRITICAL: Budget spent exceeds total allocated budget.")
    if team_count <= 2 and workspace.monthly_burn > 40000:
        alerts.append(f"WARNING: Burn per team member (${burn_per_person:,.0f}/mo) is high for a {team_count}-person team.")

    return {
        "budget_total": workspace.budget_total,
        "budget_spent": workspace.budget_spent,
        "remaining_budget": round(remaining_budget, 2),
        "cash_on_hand": workspace.cash_on_hand,
        "monthly_burn": workspace.monthly_burn,
        "runway_months": effective_runway,
        "budget_runway_months": runway_budget,
        "team_size": team_count,
        "burn_per_person": burn_per_person,
        "next_payroll_date": workspace.next_payroll_date,
        "expense_approval_threshold_usd": settings.expense_approval_threshold_usd,
        "alerts": alerts,
    }


def run_readiness_audit(db: Session, workspace: Workspace) -> dict[str, Any]:
    """
    Implements the verification logic from verify-project/SKILL.md and verify-project-automated.sh
    against real persisted company memory, OKRs, financials, agents, and connectors.
    """
    score = 100
    critical: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    passed: list[str] = []
    recommendations: list[str] = []

    placeholder_tokens = ("YOUR_ORG", "YOUR_REPO", "YOUR_COMPANY", "PLACEHOLDER", "TBD", "my-startup", "test-project")

    # 1. Mission & Vision
    if not workspace.mission or len(workspace.mission.strip()) < 15 or any(p in workspace.mission for p in placeholder_tokens):
        score -= 10
        critical.append({"area": "Mission", "detail": "Company mission is missing, too brief, or contains placeholder text."})
    else:
        passed.append("Mission statement is specific and configured.")

    if not workspace.vision or len(workspace.vision.strip()) < 15:
        score -= 5
        warnings.append({"area": "Vision", "detail": "Vision statement should specify a measurable 12-month target."})
    else:
        passed.append("Vision statement configured.")

    # 2. Team & Operator check
    team = workspace.team_json or []
    if not team:
        score -= 10
        critical.append({"area": "Team", "detail": "At least one human founder/operator must be listed in Company Memory."})
    else:
        passed.append(f"Human team configured ({len(team)} member(s)).")

    # 3. Financial Coherence
    fin = compute_financial_health(workspace)
    if workspace.monthly_burn <= 0 or workspace.cash_on_hand <= 0:
        score -= 10
        critical.append({"area": "Budget", "detail": "Monthly burn and cash on hand must be positive numbers."})
    elif fin["runway_months"] is not None and fin["runway_months"] < 3:
        score -= 10
        critical.append({"area": "Runway", "detail": f"Runway critically low ({fin['runway_months']} months)."})
    else:
        passed.append(f"Runway math coherent ({format_runway(fin['runway_months'])} months at ${workspace.monthly_burn:,.0f}/mo burn).")

    for alert in fin["alerts"]:
        if alert.startswith("WARNING"):
            score -= 2
            warnings.append({"area": "Finance", "detail": alert})

    # 4. OKRs
    krs = db.query(KeyResult).filter(KeyResult.workspace_id == workspace.id).all()
    if len(krs) < 2:
        score -= 5
        warnings.append({"area": "OKRs", "detail": "Define at least 2 measurable Key Results for the current objective."})
    else:
        passed.append(f"{len(krs)} measurable Key Results defined.")

    # 5. Operational Coherence (Growth dormant pre-MVP)
    growth_agent = db.query(AgentDefinition).filter(
        AgentDefinition.workspace_id == workspace.id,
        AgentDefinition.key == "growth",
    ).first()
    if workspace.stage == "pre-mvp" and growth_agent and growth_agent.status == "active":
        score -= 2
        warnings.append({
            "area": "Operations",
            "detail": "Growth agent is active during pre-MVP stage; consider keeping Growth dormant until MVP launch.",
        })
    else:
        passed.append("Department activation aligns with company stage.")

    # 6. Tech stack & Repo check
    if not workspace.tech_stack or "TBD" in workspace.tech_stack.upper():
        score -= 3
        warnings.append({"area": "Engineering", "detail": "Tech stack is unspecified or marked TBD."})
    else:
        passed.append("Tech stack specified.")

    if workspace.local_repo_path:
        repo_path = Path(workspace.local_repo_path)
        if not repo_path.exists():
            score -= 5
            warnings.append({"area": "Repository", "detail": f"Configured local_repo_path does not exist: {workspace.local_repo_path}"})
        else:
            passed.append(f"Local repository path verified: {workspace.local_repo_path}")
    else:
        recommendations.append("Configure a local repository path in Company Memory to enable read-only Engineering Agent git inspections.")

    # 7. Connectors status (honest reporting)
    connectors = workspace.connectors_json or {}
    connector_status: list[dict[str, Any]] = []
    any_connector_enabled = False
    for name, cfg in connectors.items():
        enabled = bool(cfg.get("enabled")) if isinstance(cfg, dict) else False
        if enabled:
            any_connector_enabled = True
        connector_status.append({
            "name": name,
            "enabled": enabled,
            "status": "configured" if enabled else "not_configured",
        })
    if not any_connector_enabled:
        recommendations.append("External connectors (GitHub, Slack, Stripe, Analytics) are unconfigured; agents operate on local workspace memory and tools.")

    # 8. AI Provider check
    from app.services.llm_provider import LOCAL_ENGINE, resolve_provider_settings

    provider_cfg = resolve_provider_settings(db, workspace)
    if provider_cfg.key == LOCAL_ENGINE:
        recommendations.append("CEO sessions run on the deterministic local rule engine; activate AWS Bedrock in Settings for model-backed sessions.")
    elif provider_cfg.configuration_error():
        recommendations.append(str(provider_cfg.configuration_error()))

    score = max(0, min(100, score))
    status = "critical" if critical else ("warnings" if warnings else "ready")

    return {
        "score": score,
        "status": status,
        "critical_issues": critical,
        "warnings": warnings,
        "passed_checks": passed,
        "recommendations": recommendations,
        "financial_metrics": fin,
        "connector_status": connector_status,
        "checked_at": datetime.now(timezone.utc),
    }


def inspect_local_repo(repo_path_str: str) -> dict[str, Any]:
    if not repo_path_str or not repo_path_str.strip():
        return {"configured": False, "detail": "No local repository path configured in Company Memory."}

    repo_path = Path(repo_path_str.strip())
    if not repo_path.exists() or not repo_path.is_dir():
        return {"configured": True, "exists": False, "error": f"Path not found: {repo_path}"}

    result: dict[str, Any] = {"configured": True, "exists": True, "path": str(repo_path)}
    try:
        status_proc = subprocess.run(
            ["git", "-C", str(repo_path), "status", "--short"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        log_proc = subprocess.run(
            ["git", "-C", str(repo_path), "log", "-n", "5", "--oneline"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if status_proc.returncode == 0:
            result["is_git_repo"] = True
            result["git_status"] = status_proc.stdout.strip().splitlines()[:20]
            result["recent_commits"] = log_proc.stdout.strip().splitlines()
        else:
            result["is_git_repo"] = False
            result["files_sample"] = [p.name for p in list(repo_path.iterdir())[:20]]
    except Exception as exc:
        result["error"] = str(exc)
    return result


def create_task_for_agent(
    db: Session,
    workspace_id: int,
    title: str,
    description: str,
    assigned_agent: str,
    priority: str = "medium",
    acceptance_criteria: str = "",
    due_date: str = "",
    dependencies: list[str] | None = None,
    ceo_run_id: int | None = None,
    spec_path: str = "",
) -> Task:
    prefix_map = {
        "ceo": "CEO",
        "product": "PRD",
        "engineering": "ENG",
        "ops": "OPS",
        "growth": "GRW",
        "finance": "FIN",
        "founder": "FND",
    }
    prefix = prefix_map.get(assigned_agent, "TSK")
    existing = db.query(Task.code).filter(Task.workspace_id == workspace_id, Task.code.like(f"{prefix}-%")).all()
    numbers = [int(c.split("-", 1)[1]) for (c,) in existing if c.split("-", 1)[1].isdigit()]
    code = f"{prefix}-{max(numbers, default=0) + 1:03d}"

    task = Task(
        workspace_id=workspace_id,
        code=code,
        title=title[:200],
        description=description,
        assigned_agent=assigned_agent,
        priority=priority if priority in ("low", "medium", "high", "critical") else "medium",
        status="assigned",
        dependencies_json=dependencies or [],
        acceptance_criteria=acceptance_criteria,
        due_date=due_date,
        spec_path=spec_path,
        ceo_run_id=ceo_run_id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def execute_permitted_tool(
    db: Session,
    workspace: Workspace,
    agent_key: str,
    tool_name: str,
    args: dict[str, Any],
    ceo_run_id: int | None = None,
) -> dict[str, Any]:
    """Centralized tool dispatcher enforcing agent permissions and backend authorization policies."""
    agent = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == workspace.id, AgentDefinition.key == agent_key).first()
    if agent is None or tool_name not in (agent.permissions_json or []):
        raise ToolPermissionError(f"Permission denied: agent '{agent_key}' is not allowed to use tool '{tool_name}'.")

    if tool_name == "write_vault_document":
        rel = write_vault_document(workspace.id, str(args.get("relative_path", "notes.md")), str(args.get("content", "")))
        return {"tool": tool_name, "ok": True, "output": {"relative_path": rel}}

    if tool_name == "compute_financial_health":
        return {"tool": tool_name, "ok": True, "output": compute_financial_health(workspace)}

    if tool_name == "run_readiness_audit":
        report = run_readiness_audit(db, workspace)
        report["checked_at"] = report["checked_at"].isoformat()
        return {"tool": tool_name, "ok": True, "output": report}

    if tool_name == "inspect_local_repo":
        return {"tool": tool_name, "ok": True, "output": inspect_local_repo(workspace.local_repo_path)}

    if tool_name == "create_task":
        task = create_task_for_agent(
            db=db,
            workspace_id=workspace.id,
            title=str(args.get("title", "Follow-up task")),
            description=str(args.get("description", "")),
            assigned_agent=str(args.get("assigned_agent", agent_key)),
            priority=str(args.get("priority", "medium")),
            acceptance_criteria=str(args.get("acceptance_criteria", "")),
            due_date=str(args.get("due_date", "")),
            dependencies=list(args.get("dependencies", [])),
            ceo_run_id=ceo_run_id,
            spec_path=str(args.get("spec_path", "")),
        )
        return {"tool": tool_name, "ok": True, "output": {"task_id": task.id, "code": task.code, "title": task.title}}

    if tool_name == "propose_sensitive_action":
        action_type = str(args.get("action_type", "external_api_mutation"))
        payload = dict(args.get("action_payload", {}))
        must_approve, default_category = requires_human_approval(action_type, payload)
        category = str(args.get("category", default_category))
        approval = PolicyEngine.queue_approval(
            db=db,
            workspace_id=workspace.id,
            requested_by_agent=agent_key,
            title=str(args.get("title", f"Proposed {action_type}")),
            category=category,
            description=str(args.get("description", "")),
            consequences=str(args.get("consequences", "Modifies governed company state or external system.")),
            options=list(args.get("options", ["Approve and execute", "Reject"])),
            recommendation=str(args.get("recommendation", "Review consequences before approving.")),
            action_type=action_type,
            action_payload=payload,
            estimated_cost=float(args.get("estimated_cost", payload.get("amount", 0.0)) or 0.0),
            ceo_run_id=ceo_run_id,
        )
        return {
            "tool": tool_name,
            "ok": True,
            "output": {
                "approval_id": approval.id,
                "status": approval.status,
                "category": approval.category,
                "blocked_direct_execution": must_approve,
            },
        }

    # Check if caller tried to bypass policy via an unapproved action tool
    must_approve, cat = requires_human_approval(tool_name, args)
    if must_approve:
        PolicyEngine.assert_agent_can_execute(agent_key, tool_name, args)

    return {"tool": tool_name, "ok": False, "output": {"error": f"Unknown tool '{tool_name}'"}}
