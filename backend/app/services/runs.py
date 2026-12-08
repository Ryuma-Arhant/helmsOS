"""CEO Run lifecycle: which providers a run uses, the closed status set, and the single terminal transition."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ActivityLog, AgentDefinition, CEORun, Workspace
from app.services.events import event_bus
from app.services.llm_provider import LOCAL_ENGINE, resolve_provider_settings
from app.services.local_engine import LocalRuleEngine
from app.services.providers import LLMProvider, Provider


class RunStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    AWAITING_APPROVAL = "awaiting_approval"
    FAILED = "failed"
    CANCELLED = "cancelled"


# The one terminal event each terminal status publishes.
TERMINAL_EVENT: dict[RunStatus, str] = {
    RunStatus.COMPLETED: "run_completed",
    RunStatus.AWAITING_APPROVAL: "run_completed",
    RunStatus.FAILED: "run_failed",
    RunStatus.CANCELLED: "run_cancelled",
}
TERMINAL_STATUSES: frozenset[RunStatus] = frozenset(TERMINAL_EVENT)
TERMINAL_EVENT_TYPES: frozenset[str] = frozenset(TERMINAL_EVENT.values())


class RunCancelled(Exception):
    """Raised inside a run when the founder cancelled it."""


@dataclass(frozen=True)
class RunProviders:
    """The providers one CEO Run uses: the CEO's, plus per-agent overrides from agent preferences."""

    ceo: Provider
    specialists: Mapping[str, Provider] = field(default_factory=dict)

    def for_agent(self, agent_key: str) -> Provider:
        return self.specialists.get(agent_key, self.ceo)


def build_provider(db: Session, workspace: Workspace, provider_key: str = "", model: str = "") -> Provider:
    cfg = resolve_provider_settings(db, workspace, provider_key, model)
    return LocalRuleEngine() if cfg.key == LOCAL_ENGINE else LLMProvider(cfg)


def resolve_run_providers(db: Session, workspace: Workspace, *, local_only: bool = False) -> RunProviders:
    if local_only:
        return RunProviders(LocalRuleEngine())
    agents = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == workspace.id).all()
    specialists = {
        a.key: build_provider(db, workspace, a.preferred_provider, a.preferred_model)
        for a in agents
        if a.preferred_provider or a.preferred_model
    }
    return RunProviders(build_provider(db, workspace), specialists)


def current_status(db: Session, run_id: int) -> RunStatus:
    return RunStatus(db.scalar(select(CEORun.status).where(CEORun.id == run_id)))


def create_run(db: Session, workspace: Workspace, *, objective: str, mode: str, workflow_name: str, providers: RunProviders) -> CEORun:
    ceo = providers.ceo
    run = CEORun(
        workspace_id=workspace.id,
        objective=objective.strip(),
        mode=mode,
        workflow_name=workflow_name,
        status=RunStatus.RUNNING,
        provider_used=ceo.key,
        model_used=ceo.model,
        execution_mode=ceo.execution_mode,
        fallback_available=ceo.execution_mode == "external_ai",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def cancel_run(db: Session, run: CEORun) -> CEORun:
    """Requests cancellation. The running orchestrator observes it and calls finish_run, which publishes run_cancelled."""
    run.status = RunStatus.CANCELLED
    run.error_message = "Workflow cancelled by founder."
    db.add(ActivityLog(
        workspace_id=run.workspace_id,
        event_type="ceo_run_cancelled",
        actor="founder",
        summary=f"Founder cancelled running CEO session #{run.id}",
        details_json={"run_id": run.id},
    ))
    db.commit()
    db.refresh(run)
    return run


def _free_ceo_agent(db: Session, workspace_id: int, completed: bool) -> None:
    ceo = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == workspace_id, AgentDefinition.key == "ceo").first()
    if not ceo:
        return
    if ceo.status == "busy":
        ceo.status = "active"
    ceo.current_assignment = ""
    ceo.last_active_at = datetime.now(timezone.utc)
    if completed:
        ceo.total_runs += 1


async def finish_run(
    db: Session,
    run: CEORun,
    status: RunStatus,
    *,
    error_message: str = "",
    data: dict[str, Any] | None = None,
) -> None:
    """The single terminal transition: sets the final status, frees the CEO agent, and publishes exactly one terminal event.

    A founder's cancel request wins over whatever outcome the run reached.
    """
    if current_status(db, run.id) == RunStatus.CANCELLED:
        status = RunStatus.CANCELLED
        error_message = error_message or "Workflow cancelled by founder."
    now = datetime.now(timezone.utc)
    created = run.created_at if run.created_at.tzinfo else run.created_at.replace(tzinfo=timezone.utc)
    run.status = status
    run.completed_at = now
    run.duration_ms = int((now - created).total_seconds() * 1000)
    if error_message:
        run.error_message = error_message
    _free_ceo_agent(db, run.workspace_id, completed=status in (RunStatus.COMPLETED, RunStatus.AWAITING_APPROVAL))
    if status in (RunStatus.FAILED, RunStatus.CANCELLED):
        db.add(ActivityLog(
            workspace_id=run.workspace_id,
            event_type=f"ceo_run_{status.value}",
            actor="ceo",
            summary=f"CEO session #{run.id} {status.value}: {error_message[:120]}",
            details_json={"run_id": run.id, **(data or {})},
        ))
    db.commit()
    await event_bus.publish(run.id, TERMINAL_EVENT[status], {
        "status": status.value,
        "error": run.error_message if status != RunStatus.COMPLETED else "",
        "duration_ms": run.duration_ms,
        **(data or {}),
    })


def reconcile_interrupted_runs(db: Session) -> int:
    """At startup, a run still marked running lost its process. Mark it failed and free busy agents."""
    stale = db.query(CEORun).filter(CEORun.status == RunStatus.RUNNING).all()
    for run in stale:
        run.status = RunStatus.FAILED
        run.error_message = "Interrupted by a server restart."
        run.completed_at = datetime.now(timezone.utc)
    for agent in db.query(AgentDefinition).filter(AgentDefinition.status == "busy").all():
        agent.status = "active"
        agent.current_assignment = ""
    db.commit()
    return len(stale)
