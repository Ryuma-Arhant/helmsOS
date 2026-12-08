from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.core.config import BACKEND_DIR, settings
from app.core.security import encrypt_secret
from app.db.database import SessionLocal, get_db
from app.db.models import (
    ActivityLog,
    AgentDefinition,
    AgentExecution,
    ApprovalRequest,
    CEORun,
    Decision,
    KeyResult,
    ProviderConfig,
    Task,
    Workspace,
)
from app.schemas.domain import (
    ActivityLogOut,
    AgentExecutionOut,
    AgentOut,
    AgentStatusUpdate,
    ApprovalCreateIn,
    ApprovalDecisionIn,
    ApprovalOut,
    CEORunCreate,
    CEORunOut,
    DashboardSummaryOut,
    DecisionOut,
    ExecutionSettingsIn,
    KeyResultOut,
    ProviderInfoOut,
    ProviderTestOut,
    ProviderUpdateIn,
    ReadinessReportOut,
    TaskCreate,
    TaskOut,
    TaskUpdate,
    WorkspaceCreate,
    WorkspaceOut,
    WorkspaceUpdate,
)
from app.services.events import event_bus
from app.services.llm_provider import (
    PROVIDER_CATALOG,
    list_provider_statuses,
    resolve_provider,
    test_provider_connection,
)
from app.services.orchestrator import Orchestrator
from app.services.policy import PolicyEngine, requires_human_approval
from app.services.seed import DEFAULT_AGENTS, ensure_default_workspace
from app.services.tools import (
    compute_financial_health,
    create_task_for_agent,
    get_vault_root,
    run_readiness_audit,
    sync_company_state_markdown,
)
from app.services.verifier import VerificationService

router = APIRouter()
orchestrator = Orchestrator()


def _serialize_workspace(db: Session, ws: Workspace) -> WorkspaceOut:
    krs = db.query(KeyResult).filter(KeyResult.workspace_id == ws.id).order_by(KeyResult.id.asc()).all()
    fin = compute_financial_health(ws)
    resolved = resolve_provider(ws, db=db)
    return WorkspaceOut(
        id=ws.id,
        name=ws.name,
        mission=ws.mission,
        vision=ws.vision,
        industry=ws.industry,
        stage=ws.stage,
        tech_stack=ws.tech_stack,
        current_objective=ws.current_objective,
        budget_total=ws.budget_total,
        budget_spent=ws.budget_spent,
        monthly_burn=ws.monthly_burn,
        cash_on_hand=ws.cash_on_hand,
        runway_months=fin["runway_months"],
        next_payroll_date=ws.next_payroll_date,
        team=ws.team_json or [],
        departments=ws.departments_json or [],
        priorities=ws.priorities_json or [],
        constraints=ws.constraints_json or [],
        assumptions=ws.assumptions_json or [],
        local_repo_path=ws.local_repo_path,
        remote_repo_url=ws.remote_repo_url,
        connectors=ws.connectors_json or {},
        ai_provider=ws.ai_provider or resolved.provider,
        ai_model=ws.ai_model or resolved.model,
        ai_base_url=ws.ai_base_url,
        has_api_key=bool(resolved.api_key),
        notes=ws.notes,
        key_results=[KeyResultOut.model_validate(k) for k in krs],
        created_at=ws.created_at,
        updated_at=ws.updated_at,
    )


def _serialize_agent(ag: AgentDefinition) -> AgentOut:
    return AgentOut(
        id=ag.id,
        workspace_id=ag.workspace_id,
        key=ag.key,
        name=ag.name,
        role=ag.role,
        description=ag.description,
        responsibilities=ag.responsibilities_json or [],
        permissions=ag.permissions_json or [],
        status=ag.status,
        current_assignment=ag.current_assignment,
        preferred_provider=ag.preferred_provider or "",
        preferred_model=ag.preferred_model or "",
        last_active_at=ag.last_active_at,
        total_runs=ag.total_runs,
    )


def _serialize_task(t: Task) -> TaskOut:
    return TaskOut(
        id=t.id,
        workspace_id=t.workspace_id,
        code=t.code,
        title=t.title,
        description=t.description,
        assigned_agent=t.assigned_agent,
        priority=t.priority,
        status=t.status,
        dependencies=t.dependencies_json or [],
        acceptance_criteria=t.acceptance_criteria,
        due_date=t.due_date,
        spec_path=t.spec_path,
        result=t.result,
        ceo_run_id=t.ceo_run_id,
        created_at=t.created_at,
        completed_at=t.completed_at,
    )


def _serialize_approval(a: ApprovalRequest) -> ApprovalOut:
    return ApprovalOut(
        id=a.id,
        workspace_id=a.workspace_id,
        ceo_run_id=a.ceo_run_id,
        task_id=a.task_id,
        requested_by_agent=a.requested_by_agent,
        title=a.title,
        category=a.category,
        description=a.description,
        consequences=a.consequences,
        options=a.options_json or [],
        recommendation=a.recommendation,
        action_type=a.action_type,
        action_payload=a.action_payload_json or {},
        estimated_cost=a.estimated_cost,
        status=a.status,
        reviewer_note=a.reviewer_note,
        execution_status=a.execution_status,
        execution_result=a.execution_result_json or {},
        verified=a.verified,
        verification_notes=a.verification_notes,
        created_at=a.created_at,
        decided_at=a.decided_at,
        executed_at=a.executed_at,
    )


def _serialize_exec(e: AgentExecution) -> AgentExecutionOut:
    return AgentExecutionOut(
        id=e.id,
        workspace_id=e.workspace_id,
        ceo_run_id=e.ceo_run_id,
        agent_key=e.agent_key,
        step_index=e.step_index,
        task_id=e.task_id,
        input_summary=e.input_summary,
        output_summary=e.output_summary,
        structured_output=e.structured_output_json or {},
        tool_calls=e.tool_calls_json or [],
        status=e.status,
        verified=e.verified,
        verification_report=e.verification_report_json or {},
        retries=e.retries,
        duration_ms=e.duration_ms,
        token_usage=e.token_usage_json or {},
        error_message=e.error_message,
        created_at=e.created_at,
        completed_at=e.completed_at,
    )


def _as_dict(val: Any) -> dict[str, Any]:
    if isinstance(val, dict):
        return val
    if isinstance(val, list) and val and isinstance(val[0], dict):
        return val[0]
    return {}


def _as_list(val: Any) -> list[Any]:
    if isinstance(val, list):
        return val
    if isinstance(val, dict):
        return [val]
    return []


def _serialize_run(db: Session, r: CEORun, include_executions: bool = True) -> CEORunOut:
    execs: list[AgentExecutionOut] = []
    if include_executions:
        rows = (
            db.query(AgentExecution)
            .filter(AgentExecution.ceo_run_id == r.id)
            .order_by(AgentExecution.step_index.asc(), AgentExecution.id.asc())
            .all()
        )
        execs = [_serialize_exec(x) for x in rows]
    return CEORunOut(
        id=r.id,
        workspace_id=r.workspace_id,
        objective=r.objective,
        mode=r.mode,
        workflow_name=r.workflow_name,
        status=r.status,
        provider_used=r.provider_used,
        model_used=r.model_used,
        execution_mode=getattr(r, "execution_mode", "local_fallback") or "local_fallback",
        fallback_available=getattr(r, "fallback_available", True),
        elapsed_since_last_sec=r.elapsed_since_last_sec,
        execution_plan=_as_dict(r.execution_plan_json),
        reality_summary=_as_dict(r.reality_summary_json),
        signals=_as_list(r.signals_json),
        assumption_stress_test=_as_dict(r.assumption_stress_test_json),
        time_horizon=_as_dict(r.time_horizon_json),
        okr_assessment=_as_list(r.okr_assessment_json),
        conflict_resolutions=_as_list(r.conflict_resolutions_json),
        external_narrative=r.external_narrative or "",
        consolidated_response=r.consolidated_response or "",
        proactive_suggestions=_as_list(r.proactive_suggestions_json),
        next_session_focus=_as_list(r.next_session_focus_json),
        artifact_path=r.artifact_path or "",
        token_usage=_as_dict(r.token_usage_json),
        duration_ms=r.duration_ms,
        error_message=r.error_message or "",
        created_at=r.created_at,
        completed_at=r.completed_at,
        executions=execs,
    )


def _get_active_workspace(db: Session, workspace_id: int | None = None) -> Workspace:
    ensure_default_workspace(db)
    if workspace_id is not None:
        ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
        if not ws:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return ws
    return db.query(Workspace).order_by(Workspace.id.asc()).first()


# ---------------------------------------------------------------------------
# Health & Dashboard
# ---------------------------------------------------------------------------

@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    ws = _get_active_workspace(db)
    resolved = resolve_provider(ws, db=db)
    return {
        "status": "ok",
        "product": settings.app_name,
        "version": settings.app_version,
        "env": settings.app_env,
        "workspace_id": ws.id,
        "ai_provider": resolved.provider,
        "ai_model": resolved.model,
        "execution_mode": resolved.execution_mode,
        "external_llm_configured": bool(resolved.api_key) and resolved.provider != "local-rule-engine",
    }


@router.get("/dashboard", response_model=DashboardSummaryOut)
def get_dashboard(workspace_id: int | None = None, db: Session = Depends(get_db)) -> DashboardSummaryOut:
    ws = _get_active_workspace(db, workspace_id)
    agents = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == ws.id).all()
    tasks = db.query(Task).filter(Task.workspace_id == ws.id).order_by(desc(Task.created_at)).all()
    approvals = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.workspace_id == ws.id, ApprovalRequest.status == "pending")
        .order_by(desc(ApprovalRequest.created_at))
        .all()
    )
    decisions = (
        db.query(Decision)
        .filter(Decision.workspace_id == ws.id)
        .order_by(desc(Decision.created_at))
        .limit(8)
        .all()
    )
    activities = (
        db.query(ActivityLog)
        .filter(ActivityLog.workspace_id == ws.id)
        .order_by(desc(ActivityLog.created_at))
        .limit(12)
        .all()
    )
    runs = (
        db.query(CEORun)
        .filter(CEORun.workspace_id == ws.id)
        .order_by(desc(CEORun.created_at))
        .limit(5)
        .all()
    )

    active_agent_count = sum(1 for a in agents if a.status in ("active", "busy"))
    running_workflows = db.query(CEORun).filter(CEORun.workspace_id == ws.id, CEORun.status == "running").count()
    open_tasks = [t for t in tasks if t.status in ("assigned", "in_progress", "blocked")]
    completed_tasks = [t for t in tasks if t.status == "completed"]
    fin = compute_financial_health(ws)

    return DashboardSummaryOut(
        workspace=_serialize_workspace(db, ws),
        metrics={
            "active_agents": active_agent_count,
            "total_agents": len(agents),
            "running_workflows": running_workflows,
            "pending_approvals": len(approvals),
            "open_tasks": len(open_tasks),
            "completed_tasks": len(completed_tasks),
            "runway_months": fin["runway_months"],
            "monthly_burn": fin["monthly_burn"],
            "total_runs": db.query(CEORun).filter(CEORun.workspace_id == ws.id).count(),
        },
        agents=[_serialize_agent(a) for a in agents],
        recent_decisions=[
            DecisionOut(
                id=d.id, workspace_id=d.workspace_id, ceo_run_id=d.ceo_run_id,
                title=d.title, decision_type=d.decision_type, rationale=d.rationale,
                owner=d.owner, cost_impact=d.cost_impact, status=d.status, created_at=d.created_at,
            )
            for d in decisions
        ],
        recent_activity=[
            ActivityLogOut(
                id=act.id, workspace_id=act.workspace_id, event_type=act.event_type,
                actor=act.actor, summary=act.summary, details=act.details_json or {}, created_at=act.created_at,
            )
            for act in activities
        ],
        pending_approvals=[_serialize_approval(a) for a in approvals],
        recent_runs=[_serialize_run(db, r, include_executions=True) for r in runs],
        open_tasks=[_serialize_task(t) for t in open_tasks[:10]],
    )


# ---------------------------------------------------------------------------
# Workspaces & Company Memory
# ---------------------------------------------------------------------------

@router.get("/workspaces", response_model=list[WorkspaceOut])
def list_workspaces(db: Session = Depends(get_db)) -> list[WorkspaceOut]:
    ensure_default_workspace(db)
    rows = db.query(Workspace).order_by(Workspace.id.asc()).all()
    return [_serialize_workspace(db, w) for w in rows]


@router.post("/workspaces", response_model=WorkspaceOut, status_code=201)
def create_workspace(payload: WorkspaceCreate, db: Session = Depends(get_db)) -> WorkspaceOut:
    ws = Workspace(
        name=payload.name,
        mission=payload.mission,
        vision=payload.vision,
        industry=payload.industry,
        stage=payload.stage,
        tech_stack=payload.tech_stack,
        current_objective=payload.current_objective,
        budget_total=payload.budget_total,
        budget_spent=payload.budget_spent,
        monthly_burn=payload.monthly_burn,
        cash_on_hand=payload.cash_on_hand,
        next_payroll_date=payload.next_payroll_date,
        team_json=[m.model_dump() for m in payload.team],
        priorities_json=payload.priorities,
        constraints_json=payload.constraints,
        assumptions_json=payload.assumptions,
        local_repo_path=payload.local_repo_path,
        remote_repo_url=payload.remote_repo_url,
        notes=payload.notes,
    )
    db.add(ws)
    db.flush()
    for ag in DEFAULT_AGENTS:
        db.add(AgentDefinition(workspace_id=ws.id, **ag))
    db.commit()
    db.refresh(ws)
    sync_company_state_markdown(db, ws)
    return _serialize_workspace(db, ws)


@router.get("/workspaces/active", response_model=WorkspaceOut)
def get_active_workspace(workspace_id: int | None = None, db: Session = Depends(get_db)) -> WorkspaceOut:
    ws = _get_active_workspace(db, workspace_id)
    return _serialize_workspace(db, ws)


@router.patch("/workspaces/active", response_model=WorkspaceOut)
def update_active_workspace(
    payload: WorkspaceUpdate,
    workspace_id: int | None = None,
    db: Session = Depends(get_db),
) -> WorkspaceOut:
    ws = _get_active_workspace(db, workspace_id)

    scalar_fields = [
        "name", "mission", "vision", "industry", "stage", "tech_stack",
        "current_objective", "budget_total", "budget_spent", "monthly_burn",
        "cash_on_hand", "next_payroll_date", "local_repo_path", "remote_repo_url",
        "ai_provider", "ai_model", "ai_base_url", "notes",
    ]
    for field in scalar_fields:
        val = getattr(payload, field)
        if val is not None:
            setattr(ws, field, val)

    if payload.ai_api_key is not None and payload.ai_api_key != "***" and not payload.ai_api_key.startswith("•"):
        ws.ai_api_key = encrypt_secret(payload.ai_api_key)
    if payload.team is not None:
        ws.team_json = [m.model_dump() for m in payload.team]
    if payload.departments is not None:
        ws.departments_json = [d.model_dump() for d in payload.departments]
    if payload.priorities is not None:
        ws.priorities_json = payload.priorities
    if payload.constraints is not None:
        ws.constraints_json = payload.constraints
    if payload.assumptions is not None:
        ws.assumptions_json = payload.assumptions
    if payload.connectors is not None:
        ws.connectors_json = payload.connectors

    if payload.key_results is not None:
        db.query(KeyResult).filter(KeyResult.workspace_id == ws.id).delete()
        for kr in payload.key_results:
            db.add(KeyResult(
                workspace_id=ws.id,
                code=kr.code,
                title=kr.title,
                target=kr.target,
                current=kr.current,
                status=kr.status,
                due_date=kr.due_date,
            ))

    db.add(ActivityLog(
        workspace_id=ws.id,
        event_type="company_memory_updated",
        actor="founder",
        summary=f"Founder updated Company Memory for {ws.name}",
        details_json={},
    ))
    db.commit()
    db.refresh(ws)
    sync_company_state_markdown(db, ws)
    return _serialize_workspace(db, ws)


@router.post("/workspaces/active/test-provider")
async def test_ai_provider(
    provider_key: str | None = None,
    workspace_id: int | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ws = _get_active_workspace(db, workspace_id)
    return await test_provider_connection(ws, db=db, provider_key=provider_key)


# ---------------------------------------------------------------------------
# Provider Management & System Settings
# ---------------------------------------------------------------------------

@router.get("/providers", response_model=list[ProviderInfoOut])
def get_providers(workspace_id: int | None = None, db: Session = Depends(get_db)) -> list[ProviderInfoOut]:
    ws = _get_active_workspace(db, workspace_id)
    return [ProviderInfoOut(**p) for p in list_provider_statuses(db, ws)]


@router.put("/providers/{provider_key}", response_model=ProviderInfoOut)
def update_provider_config(
    provider_key: str,
    payload: ProviderUpdateIn,
    workspace_id: int | None = None,
    db: Session = Depends(get_db),
) -> ProviderInfoOut:
    key_norm = provider_key.lower().strip()
    if key_norm not in PROVIDER_CATALOG:
        raise HTTPException(status_code=404, detail=f"Unsupported provider '{provider_key}'")

    ws = _get_active_workspace(db, workspace_id)
    cfg = (
        db.query(ProviderConfig)
        .filter(ProviderConfig.workspace_id == ws.id, ProviderConfig.provider_key == key_norm)
        .first()
    )
    if not cfg:
        cfg = ProviderConfig(workspace_id=ws.id, provider_key=key_norm)
        db.add(cfg)

    if payload.clear_api_key:
        cfg.encrypted_api_key = ""
        if ws.ai_provider == key_norm:
            ws.ai_api_key = ""
    elif payload.api_key is not None and payload.api_key.strip() and "•" not in payload.api_key:
        cfg.encrypted_api_key = encrypt_secret(payload.api_key.strip())

    if payload.model is not None:
        cfg.model = payload.model.strip()
        if ws.ai_provider == key_norm:
            ws.ai_model = cfg.model
    if payload.base_url is not None:
        cfg.base_url = payload.base_url.strip()
        if ws.ai_provider == key_norm:
            ws.ai_base_url = cfg.base_url
    if payload.is_enabled is not None:
        cfg.is_enabled = payload.is_enabled

    if payload.activate:
        ws.ai_provider = key_norm
        ws.ai_model = cfg.model or PROVIDER_CATALOG[key_norm]["default_model"]
        ws.ai_base_url = cfg.base_url

    db.add(ActivityLog(
        workspace_id=ws.id,
        event_type="provider_config_updated",
        actor="founder",
        summary=f"Updated {PROVIDER_CATALOG[key_norm]['display_name']} settings" + (" (activated)" if payload.activate else ""),
        details_json={"provider": key_norm, "model": cfg.model, "activated": payload.activate},
    ))
    db.commit()

    statuses = {p["provider_key"]: p for p in list_provider_statuses(db, ws)}
    return ProviderInfoOut(**statuses[key_norm])


@router.post("/providers/{provider_key}/test", response_model=ProviderTestOut)
async def test_specific_provider(
    provider_key: str,
    workspace_id: int | None = None,
    db: Session = Depends(get_db),
) -> ProviderTestOut:
    key_norm = provider_key.lower().strip()
    if key_norm not in PROVIDER_CATALOG:
        raise HTTPException(status_code=404, detail=f"Unsupported provider '{provider_key}'")
    ws = _get_active_workspace(db, workspace_id)
    res = await test_provider_connection(ws, db=db, provider_key=key_norm)
    return ProviderTestOut(**res)


@router.get("/settings/system")
def get_system_settings(workspace_id: int | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    ws = _get_active_workspace(db, workspace_id)
    resolved = resolve_provider(ws, db=db)
    env_file_exists = (BACKEND_DIR / ".env").is_file()
    key_file_exists = (settings.data_dir / ".helmos.key").is_file()
    return {
        "application": {
            "app_name": settings.app_name,
            "app_version": settings.app_version,
            "app_env": settings.app_env,
            "debug": settings.debug,
            "host": settings.host,
            "port": settings.port,
            "database_backend": "sqlite" if settings.database_url.startswith("sqlite") else "external",
        },
        "active_provider": {
            "configured_preference": ws.ai_provider,
            "resolved_provider": resolved.provider,
            "resolved_model": resolved.model,
            "execution_mode": resolved.execution_mode,
            "credential_source": resolved.credential_source,
        },
        "execution_limits": {
            "max_agent_calls_per_run": settings.max_agent_calls_per_run,
            "max_recursion_depth": settings.max_recursion_depth,
            "max_run_duration_seconds": settings.max_run_duration_seconds,
            "max_retries_per_agent": settings.max_retries_per_agent,
            "max_token_budget_per_run": settings.max_token_budget_per_run,
            "expense_approval_threshold_usd": settings.expense_approval_threshold_usd,
        },
        "security": {
            "backend_env_present": env_file_exists,
            "credential_encryption": "Fernet (AES-128-CBC + HMAC-SHA256)",
            "secret_key_configured": bool(settings.helmos_secret_key) or key_file_exists,
            "secrets_exposed_to_browser": False,
            "cors_origins": settings.cors_origins,
        },
    }


@router.patch("/settings/execution")
def update_execution_settings(payload: ExecutionSettingsIn, workspace_id: int | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    ws = _get_active_workspace(db, workspace_id)
    for field in (
        "max_agent_calls_per_run",
        "max_recursion_depth",
        "max_run_duration_seconds",
        "max_retries_per_agent",
        "max_token_budget_per_run",
        "expense_approval_threshold_usd",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(settings, field, val)
    db.add(ActivityLog(
        workspace_id=ws.id,
        event_type="execution_limits_updated",
        actor="founder",
        summary="Updated runtime execution guardrails and spend threshold",
        details_json=payload.model_dump(exclude_none=True),
    ))
    db.commit()
    return {
        "max_agent_calls_per_run": settings.max_agent_calls_per_run,
        "max_recursion_depth": settings.max_recursion_depth,
        "max_run_duration_seconds": settings.max_run_duration_seconds,
        "max_retries_per_agent": settings.max_retries_per_agent,
        "max_token_budget_per_run": settings.max_token_budget_per_run,
        "expense_approval_threshold_usd": settings.expense_approval_threshold_usd,
    }


@router.post("/workspaces/active/readiness", response_model=ReadinessReportOut)
def run_workspace_readiness(workspace_id: int | None = None, db: Session = Depends(get_db)) -> ReadinessReportOut:
    ws = _get_active_workspace(db, workspace_id)
    report = run_readiness_audit(db, ws)
    db.add(ActivityLog(
        workspace_id=ws.id,
        event_type="readiness_audit",
        actor="ops",
        summary=f"Workspace readiness audit scored {report['score']}/100 ({report['status']})",
        details_json={"score": report["score"], "critical": len(report["critical_issues"]), "warnings": len(report["warnings"])},
    ))
    db.commit()
    return ReadinessReportOut(**report)


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

@router.get("/agents", response_model=list[AgentOut])
def list_agents(workspace_id: int | None = None, db: Session = Depends(get_db)) -> list[AgentOut]:
    ws = _get_active_workspace(db, workspace_id)
    rows = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == ws.id).order_by(AgentDefinition.id.asc()).all()
    return [_serialize_agent(a) for a in rows]


@router.get("/agents/{agent_key}")
def get_agent_detail(agent_key: str, workspace_id: int | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    ws = _get_active_workspace(db, workspace_id)
    ag = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == ws.id, AgentDefinition.key == agent_key).first()
    if not ag:
        raise HTTPException(status_code=404, detail="Agent not found")
    execs = (
        db.query(AgentExecution)
        .filter(AgentExecution.workspace_id == ws.id, AgentExecution.agent_key == agent_key)
        .order_by(desc(AgentExecution.created_at))
        .limit(20)
        .all()
    )
    tasks = (
        db.query(Task)
        .filter(Task.workspace_id == ws.id, Task.assigned_agent == agent_key)
        .order_by(desc(Task.created_at))
        .limit(20)
        .all()
    )
    return {
        "agent": _serialize_agent(ag),
        "executions": [_serialize_exec(e) for e in execs],
        "tasks": [_serialize_task(t) for t in tasks],
    }


@router.patch("/agents/{agent_key}", response_model=AgentOut)
def update_agent_status(
    agent_key: str,
    payload: AgentStatusUpdate,
    workspace_id: int | None = None,
    db: Session = Depends(get_db),
) -> AgentOut:
    ws = _get_active_workspace(db, workspace_id)
    ag = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == ws.id, AgentDefinition.key == agent_key).first()
    if not ag:
        raise HTTPException(status_code=404, detail="Agent not found")
    if payload.status is not None:
        ag.status = payload.status
        for dept in ws.departments_json or []:
            if dept.get("key") == agent_key:
                dept["status"] = payload.status
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(ws, "departments_json")
    if payload.role is not None:
        ag.role = payload.role.strip()
    if payload.description is not None:
        ag.description = payload.description.strip()
    if payload.responsibilities is not None:
        ag.responsibilities_json = payload.responsibilities
    if payload.preferred_provider is not None:
        ag.preferred_provider = payload.preferred_provider.strip()
    if payload.preferred_model is not None:
        ag.preferred_model = payload.preferred_model.strip()

    db.add(ActivityLog(
        workspace_id=ws.id,
        event_type="agent_config_updated",
        actor="founder",
        summary=f"Founder updated configuration for {ag.name}",
        details_json={"agent": agent_key, "status": ag.status, "preferred_provider": ag.preferred_provider},
    ))
    db.commit()
    db.refresh(ag)
    return _serialize_agent(ag)


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(
    workspace_id: int | None = None,
    status: str | None = None,
    agent: str | None = None,
    db: Session = Depends(get_db),
) -> list[TaskOut]:
    ws = _get_active_workspace(db, workspace_id)
    q = db.query(Task).filter(Task.workspace_id == ws.id)
    if status:
        q = q.filter(Task.status == status)
    if agent:
        q = q.filter(Task.assigned_agent == agent)
    rows = q.order_by(desc(Task.created_at)).all()
    return [_serialize_task(t) for t in rows]


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(payload: TaskCreate, workspace_id: int | None = None, db: Session = Depends(get_db)) -> TaskOut:
    ws = _get_active_workspace(db, workspace_id)
    task = create_task_for_agent(
        db=db,
        workspace_id=ws.id,
        title=payload.title,
        description=payload.description,
        assigned_agent=payload.assigned_agent,
        priority=payload.priority,
        acceptance_criteria=payload.acceptance_criteria,
        due_date=payload.due_date,
        dependencies=payload.dependencies,
        spec_path=payload.spec_path,
    )
    db.add(ActivityLog(
        workspace_id=ws.id,
        event_type="task_created",
        actor="founder",
        summary=f"Created task {task.code}: {task.title} -> {task.assigned_agent}",
        details_json={"task_id": task.id, "code": task.code},
    ))
    db.commit()
    return _serialize_task(task)


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, payload: TaskUpdate, db: Session = Depends(get_db)) -> TaskOut:
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    for f in ("title", "description", "assigned_agent", "priority", "status", "acceptance_criteria", "due_date", "result"):
        v = getattr(payload, f)
        if v is not None:
            setattr(task, f, v)
    if payload.dependencies is not None:
        task.dependencies_json = payload.dependencies
    if payload.status == "completed" and task.completed_at is None:
        task.completed_at = datetime.now(timezone.utc)
    elif payload.status and payload.status != "completed":
        task.completed_at = None
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    db.delete(task)
    db.commit()
    return {"deleted": True, "task_id": task_id}


# ---------------------------------------------------------------------------
# Approvals & Policy Enforcement
# ---------------------------------------------------------------------------

@router.get("/approvals", response_model=list[ApprovalOut])
def list_approvals(
    workspace_id: int | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
) -> list[ApprovalOut]:
    ws = _get_active_workspace(db, workspace_id)
    q = db.query(ApprovalRequest).filter(ApprovalRequest.workspace_id == ws.id)
    if status:
        q = q.filter(ApprovalRequest.status == status)
    rows = q.order_by(desc(ApprovalRequest.created_at)).all()
    return [_serialize_approval(a) for a in rows]


@router.post("/approvals", response_model=ApprovalOut, status_code=201)
def create_approval_request(
    payload: ApprovalCreateIn,
    workspace_id: int | None = None,
    db: Session = Depends(get_db),
) -> ApprovalOut:
    ws = _get_active_workspace(db, workspace_id)
    req = PolicyEngine.queue_approval(
        db=db,
        workspace_id=ws.id,
        requested_by_agent=payload.requested_by_agent,
        title=payload.title,
        category=payload.category,
        description=payload.description,
        consequences=payload.consequences,
        options=payload.options or ["Approve and execute", "Reject"],
        recommendation=payload.recommendation,
        action_type=payload.action_type,
        action_payload=payload.action_payload,
        estimated_cost=payload.estimated_cost,
    )
    return _serialize_approval(req)


@router.post("/approvals/{approval_id}/execute-unapproved")
def guard_unapproved_execution(approval_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Explicit backend authorization boundary: rejects any attempt to execute without approval."""
    app = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if app.status != "approved":
        raise HTTPException(
            status_code=403,
            detail=f"Authorization denied: approval #{approval_id} has status '{app.status}' and cannot be executed.",
        )
    ws = _get_active_workspace(db, app.workspace_id)
    res = PolicyEngine.execute_approved_action(db, ws, app)
    verified, notes = VerificationService.verify_approval_execution(db, ws, app)
    app.verified = verified
    app.verification_notes = notes
    db.commit()
    return {"executed": True, "result": res, "verified": verified, "verification_notes": notes}


@router.post("/approvals/{approval_id}/decide", response_model=ApprovalOut)
def decide_approval(approval_id: int, payload: ApprovalDecisionIn, db: Session = Depends(get_db)) -> ApprovalOut:
    app = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if app.status not in ("pending", "changes_requested"):
        raise HTTPException(status_code=400, detail=f"Approval #{approval_id} already finalized as '{app.status}'.")

    ws = _get_active_workspace(db, app.workspace_id)
    if payload.modified_payload is not None:
        merged = dict(app.action_payload_json or {})
        merged.update(payload.modified_payload)
        app.action_payload_json = merged

    app.status = payload.decision
    app.reviewer_note = payload.reviewer_note
    app.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(app)

    if payload.decision == "approved":
        PolicyEngine.execute_approved_action(db, ws, app)
        verified, notes = VerificationService.verify_approval_execution(db, ws, app)
        app.verified = verified
        app.verification_notes = notes
        sync_company_state_markdown(db, ws)
    else:
        db.add(ActivityLog(
            workspace_id=ws.id,
            event_type=f"approval_{payload.decision}",
            actor="founder",
            summary=f"Founder marked '{app.title}' as {payload.decision}",
            details_json={"approval_id": app.id, "note": payload.reviewer_note},
        ))

    db.commit()
    db.refresh(app)
    return _serialize_approval(app)


# ---------------------------------------------------------------------------
# CEO Runs & Live SSE Streaming
# ---------------------------------------------------------------------------

async def _run_orchestrator_task(workspace_id: int, run_id: int, target_agents: list[str] | None) -> None:
    db = SessionLocal()
    try:
        await orchestrator.execute_run(db, workspace_id, run_id, target_agents=target_agents)
    finally:
        db.close()


@router.get("/runs", response_model=list[CEORunOut])
def list_runs(workspace_id: int | None = None, db: Session = Depends(get_db)) -> list[CEORunOut]:
    ws = _get_active_workspace(db, workspace_id)
    rows = db.query(CEORun).filter(CEORun.workspace_id == ws.id).order_by(desc(CEORun.created_at)).limit(30).all()
    return [_serialize_run(db, r, include_executions=True) for r in rows]


@router.post("/runs", response_model=CEORunOut, status_code=201)
async def start_ceo_run(
    payload: CEORunCreate,
    background_tasks: BackgroundTasks,
    workspace_id: int | None = None,
    sync: bool = Query(default=False, description="Run synchronously when true (useful for deterministic tests)"),
    db: Session = Depends(get_db),
) -> CEORunOut:
    ws = _get_active_workspace(db, workspace_id)
    resolved = resolve_provider(ws, db=db)
    run = CEORun(
        workspace_id=ws.id,
        objective=payload.objective.strip(),
        mode=payload.mode,
        workflow_name=payload.workflow_name,
        status="running",
        provider_used=resolved.provider,
        model_used=resolved.model,
        execution_mode=resolved.execution_mode,
        fallback_available=True,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    if sync:
        completed = await orchestrator.execute_run(db, ws.id, run.id, target_agents=payload.target_agents)
        return _serialize_run(db, completed, include_executions=True)

    background_tasks.add_task(_run_orchestrator_task, ws.id, run.id, payload.target_agents)
    return _serialize_run(db, run, include_executions=True)


@router.post("/runs/{run_id}/cancel", response_model=CEORunOut)
def cancel_run(run_id: int, db: Session = Depends(get_db)) -> CEORunOut:
    run = db.query(CEORun).filter(CEORun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="CEO run not found")
    if run.status != "running":
        raise HTTPException(status_code=400, detail=f"Only running workflows can be cancelled (current status: {run.status}).")
    run.status = "cancelled"
    run.error_message = "Workflow cancelled by founder."
    run.completed_at = datetime.now(timezone.utc)
    db.add(ActivityLog(
        workspace_id=run.workspace_id,
        event_type="ceo_run_cancelled",
        actor="founder",
        summary=f"Founder cancelled running CEO session #{run.id}",
        details_json={"run_id": run.id},
    ))
    db.commit()
    db.refresh(run)
    return _serialize_run(db, run, include_executions=True)


@router.post("/runs/{run_id}/retry-fallback", response_model=CEORunOut, status_code=201)
async def retry_run_with_fallback(
    run_id: int,
    background_tasks: BackgroundTasks,
    sync: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> CEORunOut:
    """Explicitly re-runs a failed session using the deterministic local-rule-engine fallback."""
    orig = db.query(CEORun).filter(CEORun.id == run_id).first()
    if not orig:
        raise HTTPException(status_code=404, detail="CEO run not found")
    ws = _get_active_workspace(db, orig.workspace_id)
    run = CEORun(
        workspace_id=ws.id,
        objective=orig.objective,
        mode=orig.mode,
        workflow_name=orig.workflow_name,
        status="running",
        provider_used="local-rule-engine",
        model_used="deterministic-company-engine-v1",
        execution_mode="local_fallback",
        fallback_available=True,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    if sync:
        completed = await orchestrator.execute_run(db, ws.id, run.id, force_local=True)
        return _serialize_run(db, completed, include_executions=True)

    async def _run_local():
        db2 = SessionLocal()
        try:
            await orchestrator.execute_run(db2, ws.id, run.id, force_local=True)
        finally:
            db2.close()

    background_tasks.add_task(_run_local)
    return _serialize_run(db, run, include_executions=True)


@router.get("/runs/{run_id}", response_model=CEORunOut)
def get_run(run_id: int, db: Session = Depends(get_db)) -> CEORunOut:
    run = db.query(CEORun).filter(CEORun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="CEO run not found")
    return _serialize_run(db, run, include_executions=True)


@router.get("/runs/{run_id}/stream")
async def stream_run(run_id: int, db: Session = Depends(get_db)):
    run = db.query(CEORun).filter(CEORun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="CEO run not found")

    q = event_bus.subscribe(run_id)

    async def event_generator():
        try:
            # If already finished and no events in queue, send terminal state
            if run.status in ("completed", "failed", "awaiting_approval", "cancelled") and q.empty():
                yield {
                    "event": "run_completed" if run.status != "failed" else "run_failed",
                    "data": json.dumps({"run_id": run.id, "status": run.status}),
                }
                return

            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=20.0)
                    yield {"event": ev["type"], "data": json.dumps(ev)}
                    if ev["type"] in ("run_completed", "run_failed"):
                        break
                except asyncio.TimeoutError:
                    yield {"event": "heartbeat", "data": json.dumps({"run_id": run_id})}
        finally:
            event_bus.unsubscribe(run_id, q)

    return EventSourceResponse(event_generator())


# ---------------------------------------------------------------------------
# Reports, History & Vault Files
# ---------------------------------------------------------------------------

@router.get("/reports")
def get_reports(workspace_id: int | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    ws = _get_active_workspace(db, workspace_id)
    runs = db.query(CEORun).filter(CEORun.workspace_id == ws.id).order_by(desc(CEORun.created_at)).limit(30).all()
    executions = (
        db.query(AgentExecution)
        .filter(AgentExecution.workspace_id == ws.id)
        .order_by(desc(AgentExecution.created_at))
        .limit(50)
        .all()
    )
    decisions = db.query(Decision).filter(Decision.workspace_id == ws.id).order_by(desc(Decision.created_at)).limit(50).all()
    tasks = db.query(Task).filter(Task.workspace_id == ws.id).order_by(desc(Task.created_at)).limit(50).all()
    approvals = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.workspace_id == ws.id)
        .order_by(desc(ApprovalRequest.created_at))
        .limit(50)
        .all()
    )
    failed_executions = [e for e in executions if e.status == "failed" or not e.verified]

    vault_root = get_vault_root(ws.id)
    vault_files: list[dict[str, Any]] = []
    for p in sorted(vault_root.rglob("*.md")):
        rel = p.relative_to(vault_root).as_posix()
        vault_files.append({"path": rel, "size": p.stat().st_size, "modified_at": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat()})

    return {
        "ceo_runs": [_serialize_run(db, r, include_executions=True) for r in runs],
        "agent_executions": [_serialize_exec(e) for e in executions],
        "failed_or_unverified": [_serialize_exec(e) for e in failed_executions],
        "decisions": [
            {
                "id": d.id, "ceo_run_id": d.ceo_run_id, "title": d.title,
                "decision_type": d.decision_type, "rationale": d.rationale,
                "owner": d.owner, "cost_impact": d.cost_impact, "created_at": d.created_at.isoformat(),
            }
            for d in decisions
        ],
        "task_history": [_serialize_task(t) for t in tasks],
        "approval_history": [_serialize_approval(a) for a in approvals],
        "vault_files": vault_files,
    }


@router.get("/vault/file")
def read_vault_file(path: str, workspace_id: int | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    ws = _get_active_workspace(db, workspace_id)
    root = get_vault_root(ws.id).resolve()
    target = (root / path.lstrip("/\\")).resolve()
    if root not in target.parents and target != root:
        raise HTTPException(status_code=403, detail="Invalid vault path")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Vault file not found")
    return {"path": path, "content": target.read_text(encoding="utf-8")}
