"""Approval lifecycle: founder decisions, and execution of each approved action exactly once in one transaction."""

from __future__ import annotations

import math

from sqlalchemy import update

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import settings
from app.db.models import ActivityLog, AgentDefinition, ApprovalRequest, KeyResult, Task, Workspace
from app.services.tools import sync_company_state_markdown, write_vault_document

# decision -> statuses it may be made from. "approved" additionally executes the action.
DECISION_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"approved", "rejected", "changes_requested"}),
    "changes_requested": frozenset({"approved", "rejected", "changes_requested"}),
}
DECIDABLE_STATUSES: tuple[str, ...] = tuple(DECISION_TRANSITIONS)


class ApprovalError(Exception):
    status_code = 400


class ApprovalNotFound(ApprovalError):
    status_code = 404


class ApprovalNotApproved(ApprovalError):
    status_code = 403


class ApprovalActionError(ApprovalError):
    """The action could not be applied or did not verify; nothing was committed."""

    status_code = 422


@dataclass(frozen=True)
class ActionSpec:
    # Captures the state verify compares against, before execute runs.
    capture: Callable[[Session, Workspace, dict[str, Any]], dict[str, Any]]
    # Applies the effect (no commit). Raises ApprovalActionError when it cannot.
    execute: Callable[[Session, Workspace, dict[str, Any]], dict[str, Any]]
    # Re-reads state from the database and checks the effect landed. Returns (ok, notes).
    verify: Callable[[Session, Workspace, dict[str, Any], dict[str, Any], dict[str, Any]], tuple[bool, str]]


@dataclass(frozen=True)
class ExecutionOutcome:
    approval: ApprovalRequest
    already_executed: bool


def _nothing(_db: Session, _ws: Workspace, _payload: dict[str, Any]) -> dict[str, Any]:
    return {}


def _workspace_column(db: Session, ws: Workspace, column: Any) -> Any:
    db.flush()
    return db.scalar(select(column).where(Workspace.id == ws.id))


# --- update_mission -----------------------------------------------------------

def _mission_execute(_db: Session, ws: Workspace, payload: dict[str, Any]) -> dict[str, Any]:
    mission = str(payload.get("mission", "")).strip()
    objective = str(payload.get("current_objective", "")).strip()
    if not mission and not objective:
        raise ApprovalActionError("update_mission payload sets neither 'mission' nor 'current_objective'.")
    if mission:
        ws.mission = mission
    if objective:
        ws.current_objective = objective
    return {"mission": ws.mission, "current_objective": ws.current_objective}


def _mission_verify(db: Session, ws: Workspace, payload: dict[str, Any], _before: dict[str, Any], _result: dict[str, Any]) -> tuple[bool, str]:
    for field, column in (("mission", Workspace.mission), ("current_objective", Workspace.current_objective)):
        expected = str(payload.get(field, "")).strip()
        if expected and _workspace_column(db, ws, column) != expected:
            return False, f"Workspace {field} does not match the approved payload."
    return True, "Verified the approved mission/objective is stored in Company Memory."


# --- update_okrs ----------------------------------------------------------------

_KR_FIELDS = ("title", "target", "current", "status")


def _okrs_execute(db: Session, ws: Workspace, payload: dict[str, Any]) -> dict[str, Any]:
    items = payload.get("key_results") or []
    if not items:
        raise ApprovalActionError("update_okrs payload has no key_results.")
    for item in items:
        kr = db.query(KeyResult).filter(KeyResult.workspace_id == ws.id, KeyResult.code == item.get("code")).first()
        if not kr:
            raise ApprovalActionError(f"Key result '{item.get('code')}' not found.")
        for field in _KR_FIELDS:
            if field in item:
                setattr(kr, field, item[field])
    return {"updated_krs": [i.get("code") for i in items]}


def _okrs_verify(db: Session, ws: Workspace, payload: dict[str, Any], _before: dict[str, Any], _result: dict[str, Any]) -> tuple[bool, str]:
    db.flush()
    for item in payload.get("key_results") or []:
        row = db.execute(
            select(KeyResult.title, KeyResult.target, KeyResult.current, KeyResult.status)
            .where(KeyResult.workspace_id == ws.id, KeyResult.code == item.get("code"))
        ).first()
        if row is None:
            return False, f"Key result {item.get('code')} missing after update."
        stored = dict(zip(_KR_FIELDS, row))
        if any(field in item and stored[field] != item[field] for field in _KR_FIELDS):
            return False, f"Key result {item.get('code')} does not match the approved payload."
    return True, "Verified updated Key Results are stored."


# --- approve_expense / update_billing / update_payroll ----------------------------

def _money_capture(db: Session, ws: Workspace, _payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "cash_on_hand": _workspace_column(db, ws, Workspace.cash_on_hand),
        "budget_spent": _workspace_column(db, ws, Workspace.budget_spent),
    }


def _parse_money(payload: dict[str, Any], field: str, default: float = 0.0) -> float:
    raw = payload.get(field, default)
    try:
        value = float(raw if raw not in (None, "") else default)
    except (TypeError, ValueError):
        raise ApprovalActionError(f"'{field}' must be a number, got {raw!r}.") from None
    if not math.isfinite(value) or value < 0:
        raise ApprovalActionError(f"'{field}' must be a finite, non-negative number, got {raw!r}.")
    return value


def _money_execute(_db: Session, ws: Workspace, payload: dict[str, Any]) -> dict[str, Any]:
    amount = _parse_money(payload, "amount")
    if amount > ws.cash_on_hand:
        raise ApprovalActionError(f"Insufficient cash: ${amount:,.2f} requested, ${ws.cash_on_hand:,.2f} on hand.")
    ws.budget_spent = round(ws.budget_spent + amount, 2)
    ws.cash_on_hand = round(ws.cash_on_hand - amount, 2)
    if "monthly_burn" in payload:
        ws.monthly_burn = _parse_money(payload, "monthly_burn")
    if "next_payroll_date" in payload:
        ws.next_payroll_date = str(payload["next_payroll_date"])
    return {
        "amount_deducted": amount,
        "new_budget_spent": ws.budget_spent,
        "new_cash_on_hand": ws.cash_on_hand,
        "monthly_burn": ws.monthly_burn,
    }


def _money_verify(db: Session, ws: Workspace, payload: dict[str, Any], before: dict[str, Any], _result: dict[str, Any]) -> tuple[bool, str]:
    amount = _parse_money(payload, "amount")
    cash_after = _workspace_column(db, ws, Workspace.cash_on_hand)
    spent_after = _workspace_column(db, ws, Workspace.budget_spent)
    if abs(cash_after - (before["cash_on_hand"] - amount)) > 0.005:
        return False, f"Cash mismatch: expected ${before['cash_on_hand'] - amount:,.2f}, found ${cash_after:,.2f}."
    if abs(spent_after - (before["budget_spent"] + amount)) > 0.005:
        return False, "Budget spent did not increase by the approved amount."
    if "monthly_burn" in payload and _workspace_column(db, ws, Workspace.monthly_burn) != float(payload["monthly_burn"]):
        return False, "Monthly burn does not match the approved payload."
    return True, f"Verified ledger: cash ${before['cash_on_hand']:,.2f} -> ${cash_after:,.2f} (-${amount:,.2f})."


# --- activate_agent / hire_agent ----------------------------------------------------

def _activate_execute(db: Session, ws: Workspace, payload: dict[str, Any]) -> dict[str, Any]:
    agent_key = str(payload.get("agent_key", "")).strip()
    agent = db.query(AgentDefinition).filter(AgentDefinition.workspace_id == ws.id, AgentDefinition.key == agent_key).first()
    if not agent:
        raise ApprovalActionError(f"Agent '{agent_key}' not found.")
    agent.status = "active"
    for dept in ws.departments_json or []:
        if dept.get("key") == agent_key:
            dept["status"] = "active"
    flag_modified(ws, "departments_json")
    return {"agent_key": agent_key, "new_status": "active"}


def _activate_verify(db: Session, ws: Workspace, payload: dict[str, Any], _before: dict[str, Any], _result: dict[str, Any]) -> tuple[bool, str]:
    db.flush()
    agent_key = str(payload.get("agent_key", "")).strip()
    status = db.scalar(select(AgentDefinition.status).where(AgentDefinition.workspace_id == ws.id, AgentDefinition.key == agent_key))
    return (True, f"Verified agent '{agent_key}' is active.") if status == "active" else (False, f"Agent '{agent_key}' is '{status}', not active.")


# --- delete_resource ----------------------------------------------------------------

def _delete_execute(db: Session, ws: Workspace, payload: dict[str, Any]) -> dict[str, Any]:
    task_code = str(payload.get("task_code", "")).strip()
    task = db.query(Task).filter(Task.workspace_id == ws.id, Task.code == task_code).first() if task_code else None
    if not task:
        raise ApprovalActionError(f"Task '{task_code}' not found (delete_resource needs a task_code).")
    task.status = "cancelled"
    return {"cancelled_task": task_code}


def _delete_verify(db: Session, ws: Workspace, payload: dict[str, Any], _before: dict[str, Any], _result: dict[str, Any]) -> tuple[bool, str]:
    db.flush()
    code = str(payload.get("task_code", "")).strip()
    status = db.scalar(select(Task.status).where(Task.workspace_id == ws.id, Task.code == code))
    return (True, f"Verified task {code} is cancelled.") if status == "cancelled" else (False, f"Task {code} is '{status}'.")


# --- publish_release ----------------------------------------------------------------

def _release_execute(_db: Session, ws: Workspace, payload: dict[str, Any]) -> dict[str, Any]:
    version = str(payload.get("version", "")).strip() or "next"
    notes = str(payload.get("release_notes", ""))
    rel_path = write_vault_document(
        ws.id,
        f"releases/{version}.md",
        f"# Release {version}\n\nApproved by founder on {datetime.now(timezone.utc).isoformat()}\n\n{notes}\n",
    )
    return {"release_artifact": rel_path, "version": version}


def _release_verify(_db: Session, ws: Workspace, _payload: dict[str, Any], _before: dict[str, Any], result: dict[str, Any]) -> tuple[bool, str]:
    full = settings.data_dir / "workspaces" / str(ws.id) / "vault" / result["release_artifact"]
    if full.is_file() and full.stat().st_size > 0:
        return True, f"Verified release artifact at vault/{result['release_artifact']}."
    return False, "Release artifact file missing on disk."


# --- external_api_mutation ----------------------------------------------------------

def _external_execute(_db: Session, ws: Workspace, payload: dict[str, Any]) -> dict[str, Any]:
    target = str(payload.get("connector", "webhook"))
    conn_cfg = (ws.connectors_json or {}).get(target, {})
    if not isinstance(conn_cfg, dict) or not conn_cfg.get("enabled"):
        raise ApprovalActionError(f"External connector '{target}' is not enabled or configured in Company Memory.")
    raise ApprovalActionError(f"Connector '{target}' dispatch is not implemented; nothing was sent.")


def _never_verified(*_args: Any) -> tuple[bool, str]:
    return False, "Not verifiable."


_MONEY = ActionSpec(_money_capture, _money_execute, _money_verify)
_ACTIVATE = ActionSpec(_nothing, _activate_execute, _activate_verify)

ACTIONS: dict[str, ActionSpec] = {
    "update_mission": ActionSpec(_nothing, _mission_execute, _mission_verify),
    "update_okrs": ActionSpec(_nothing, _okrs_execute, _okrs_verify),
    "approve_expense": _MONEY,
    "update_billing": _MONEY,
    "update_payroll": _MONEY,
    "activate_agent": _ACTIVATE,
    "hire_agent": _ACTIVATE,
    "delete_resource": ActionSpec(_nothing, _delete_execute, _delete_verify),
    "publish_release": ActionSpec(_nothing, _release_execute, _release_verify),
    "external_api_mutation": ActionSpec(_nothing, _external_execute, _never_verified),
}


def _load(db: Session, approval_id: int) -> tuple[ApprovalRequest, Workspace]:
    approval = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not approval:
        raise ApprovalNotFound(f"Approval request #{approval_id} not found.")
    workspace = db.query(Workspace).filter(Workspace.id == approval.workspace_id).one()
    return approval, workspace


def _apply_action(db: Session, workspace: Workspace, approval: ApprovalRequest) -> None:
    """Runs the action and its verification inside the caller's open transaction. Raises ApprovalActionError on failure."""
    spec = ACTIONS.get(approval.action_type)
    if spec is None:
        raise ApprovalActionError(f"No executor for action type '{approval.action_type}'.")
    payload = dict(approval.action_payload_json or {})
    before = spec.capture(db, workspace, payload)
    result = spec.execute(db, workspace, payload)
    verified, notes = spec.verify(db, workspace, payload, before, result)
    if not verified:
        raise ApprovalActionError(f"Verification failed: {notes}")
    approval.execution_status = "executed"
    approval.execution_result_json = {"action_type": approval.action_type, "applied": True, **result}
    approval.verified = True
    approval.verification_notes = notes
    approval.executed_at = datetime.now(timezone.utc)
    db.add(ActivityLog(
        workspace_id=workspace.id,
        event_type="approval_executed",
        actor="policy_engine",
        summary=f"Approval #{approval.id} ({approval.title}) executed and verified",
        details_json={"approval_id": approval.id, **approval.execution_result_json},
    ))


def decide(
    db: Session,
    approval_id: int,
    decision: str,
    note: str = "",
    payload_replacement: dict[str, Any] | None = None,
) -> ApprovalRequest:
    """Records the founder's decision. Approving also executes and verifies the action; all of it commits together or not at all."""
    approval, workspace = _load(db, approval_id)
    if decision not in DECISION_TRANSITIONS.get(approval.status, frozenset()):
        raise ApprovalError(f"Approval #{approval_id} is '{approval.status}' and cannot be marked '{decision}'.")
    claimed = db.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.id == approval_id, ApprovalRequest.status == approval.status)
        .values(status=decision)
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        db.rollback()
        raise ApprovalError(f"Approval #{approval_id} was already decided by another request.")
    try:
        if payload_replacement is not None:
            approval.action_payload_json = payload_replacement
        approval.status = decision
        approval.reviewer_note = note
        approval.decided_at = datetime.now(timezone.utc)
        if decision == "approved":
            _apply_action(db, workspace, approval)
        else:
            db.add(ActivityLog(
                workspace_id=workspace.id,
                event_type=f"approval_{decision}",
                actor="founder",
                summary=f"Founder marked '{approval.title}' as {decision}",
                details_json={"approval_id": approval.id, "note": note},
            ))
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(approval)
    if decision == "approved":
        sync_company_state_markdown(db, workspace)
    return approval


def execute_approval(db: Session, approval_id: int) -> ExecutionOutcome:
    """Executes an approved action. Idempotent: an executed approval is returned unchanged."""
    approval, workspace = _load(db, approval_id)
    if approval.status != "approved":
        raise ApprovalNotApproved(f"Authorization denied: approval #{approval_id} has status '{approval.status}' and cannot be executed.")
    if approval.execution_status == "executed":
        return ExecutionOutcome(approval, already_executed=True)
    claimed = db.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.id == approval_id, ApprovalRequest.execution_status != "executed")
        .values(execution_status="executed")
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        db.rollback()
        db.refresh(approval)
        return ExecutionOutcome(approval, already_executed=True)
    try:
        _apply_action(db, workspace, approval)
        db.commit()
    except ApprovalActionError as exc:
        db.rollback()
        approval.execution_status = "failed"
        approval.execution_result_json = {"action_type": approval.action_type, "applied": False, "error": str(exc)}
        db.commit()
        raise
    except Exception:
        db.rollback()
        raise
    db.refresh(approval)
    sync_company_state_markdown(db, workspace)
    return ExecutionOutcome(approval, already_executed=False)
