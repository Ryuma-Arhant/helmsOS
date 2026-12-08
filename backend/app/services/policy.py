from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import ActivityLog, AgentDefinition, ApprovalRequest, KeyResult, Task, Workspace


SENSITIVE_ACTION_CATEGORIES: dict[str, str] = {
    "update_mission": "mission-change",
    "update_okrs": "mission-change",
    "update_payroll": "payroll",
    "update_billing": "billing",
    "approve_expense": "expense",
    "publish_release": "release",
    "delete_resource": "deletion",
    "external_api_mutation": "external-api",
    "activate_agent": "hiring",
    "hire_agent": "hiring",
}


def requires_human_approval(action_type: str, payload: dict[str, Any] | None = None) -> tuple[bool, str]:
    """
    Non-bypassable backend policy check.
    Returns (requires_approval, category).
    """
    payload = payload or {}
    if action_type in SENSITIVE_ACTION_CATEGORIES:
        category = SENSITIVE_ACTION_CATEGORIES[action_type]
        if action_type == "approve_expense":
            amount = float(payload.get("amount", 0) or 0)
            if amount <= settings.expense_approval_threshold_usd:
                return False, "expense"
        return True, category

    amount = float(payload.get("estimated_cost", payload.get("amount", 0)) or 0)
    if amount > settings.expense_approval_threshold_usd:
        return True, "expense"

    return False, "routine"


class PolicyEngine:
    """Enforces permission boundaries and executes ONLY founder-approved sensitive actions."""

    @staticmethod
    def assert_agent_can_execute(agent_key: str, action_type: str, payload: dict[str, Any] | None = None) -> None:
        must_approve, category = requires_human_approval(action_type, payload)
        if must_approve:
            raise PermissionError(
                f"Policy block: agent '{agent_key}' cannot execute sensitive action '{action_type}' "
                f"(category={category}) without explicit founder approval."
            )

    @staticmethod
    def queue_approval(
        db: Session,
        workspace_id: int,
        requested_by_agent: str,
        title: str,
        category: str,
        description: str,
        consequences: str,
        options: list[str],
        recommendation: str,
        action_type: str,
        action_payload: dict[str, Any],
        estimated_cost: float = 0.0,
        ceo_run_id: int | None = None,
        task_id: int | None = None,
    ) -> ApprovalRequest:
        req = ApprovalRequest(
            workspace_id=workspace_id,
            ceo_run_id=ceo_run_id,
            task_id=task_id,
            requested_by_agent=requested_by_agent,
            title=title[:200],
            category=category,
            description=description,
            consequences=consequences,
            options_json=options,
            recommendation=recommendation,
            action_type=action_type,
            action_payload_json=action_payload,
            estimated_cost=float(estimated_cost or 0.0),
            status="pending",
            execution_status="not_executed",
            verified=False,
        )
        db.add(req)
        db.flush()

        db.add(
            ActivityLog(
                workspace_id=workspace_id,
                event_type="approval_queued",
                actor=requested_by_agent,
                summary=f"Queued '{title}' ({category}) for founder approval",
                details_json={"approval_id": req.id, "action_type": action_type, "estimated_cost": req.estimated_cost},
            )
        )
        db.commit()
        db.refresh(req)
        return req

    @staticmethod
    def execute_approved_action(db: Session, workspace: Workspace, approval: ApprovalRequest) -> dict[str, Any]:
        """
        Executes a founder-approved action on backend state or configured connectors.
        Refuses to execute if status != 'approved'.
        """
        if approval.status != "approved":
            raise PermissionError(f"Cannot execute approval #{approval.id} with status '{approval.status}'.")

        action_type = approval.action_type
        payload = dict(approval.action_payload_json or {})
        result: dict[str, Any] = {"action_type": action_type, "applied": False}

        if action_type == "update_mission":
            new_mission = str(payload.get("mission", "")).strip()
            new_objective = str(payload.get("current_objective", "")).strip()
            if new_mission:
                workspace.mission = new_mission
            if new_objective:
                workspace.current_objective = new_objective
            result = {"action_type": action_type, "applied": True, "mission": workspace.mission, "current_objective": workspace.current_objective}

        elif action_type == "update_okrs":
            updates = payload.get("key_results", [])
            updated_codes = []
            for item in updates:
                code = item.get("code")
                kr = db.query(KeyResult).filter(KeyResult.workspace_id == workspace.id, KeyResult.code == code).first()
                if kr:
                    if "title" in item:
                        kr.title = item["title"]
                    if "target" in item:
                        kr.target = item["target"]
                    if "current" in item:
                        kr.current = item["current"]
                    if "status" in item:
                        kr.status = item["status"]
                    updated_codes.append(code)
            result = {"action_type": action_type, "applied": True, "updated_krs": updated_codes}

        elif action_type in ("approve_expense", "update_billing", "update_payroll"):
            amount = float(payload.get("amount", approval.estimated_cost) or 0.0)
            if amount > 0:
                workspace.budget_spent = round(workspace.budget_spent + amount, 2)
                workspace.cash_on_hand = round(max(0.0, workspace.cash_on_hand - amount), 2)
            if "monthly_burn" in payload:
                workspace.monthly_burn = float(payload["monthly_burn"])
            if "next_payroll_date" in payload:
                workspace.next_payroll_date = str(payload["next_payroll_date"])
            result = {
                "action_type": action_type,
                "applied": True,
                "amount_deducted": amount,
                "new_budget_spent": workspace.budget_spent,
                "new_cash_on_hand": workspace.cash_on_hand,
                "monthly_burn": workspace.monthly_burn,
            }

        elif action_type in ("activate_agent", "hire_agent"):
            agent_key = str(payload.get("agent_key", "growth"))
            agent = db.query(AgentDefinition).filter(
                AgentDefinition.workspace_id == workspace.id,
                AgentDefinition.key == agent_key,
            ).first()
            if agent:
                agent.status = "active"
                for dept in workspace.departments_json:
                    if dept.get("key") == agent_key:
                        dept["status"] = "active"
                from sqlalchemy.orm.attributes import flag_modified
                flag_modified(workspace, "departments_json")
                result = {"action_type": action_type, "applied": True, "agent_key": agent_key, "new_status": "active"}
            else:
                result = {"action_type": action_type, "applied": False, "reason": f"Agent '{agent_key}' not found"}

        elif action_type == "delete_resource":
            task_code = payload.get("task_code")
            if task_code:
                task = db.query(Task).filter(Task.workspace_id == workspace.id, Task.code == task_code).first()
                if task:
                    task.status = "cancelled"
                    result = {"action_type": action_type, "applied": True, "cancelled_task": task_code}
                else:
                    result = {"action_type": action_type, "applied": False, "reason": f"Task '{task_code}' not found"}
            else:
                result = {"action_type": action_type, "applied": True, "note": "Deletion policy acknowledged"}

        elif action_type == "publish_release":
            from app.services.tools import write_vault_document
            version = str(payload.get("version", "v0.1.0"))
            notes = str(payload.get("release_notes", approval.description))
            rel_path = write_vault_document(
                workspace.id,
                f"releases/{version}.md",
                f"# Release {version}\n\nApproved by founder on {datetime.now(timezone.utc).isoformat()}\n\n{notes}\n",
            )
            result = {"action_type": action_type, "applied": True, "release_artifact": rel_path, "version": version}

        elif action_type == "external_api_mutation":
            connectors = workspace.connectors_json or {}
            target = str(payload.get("connector", "webhook"))
            conn_cfg = connectors.get(target, {})
            if not conn_cfg or not conn_cfg.get("enabled"):
                result = {
                    "action_type": action_type,
                    "applied": False,
                    "error": f"External connector '{target}' is not enabled or configured in Company Memory.",
                }
            else:
                result = {
                    "action_type": action_type,
                    "applied": False,
                    "error": f"Connector '{target}' dispatch requires live credentials; payload queued for external webhook.",
                }
        else:
            result = {"action_type": action_type, "applied": True, "payload": payload}

        approval.executed_at = datetime.now(timezone.utc)
        approval.execution_result_json = result
        approval.execution_status = "executed" if result.get("applied") else "failed"

        db.add(
            ActivityLog(
                workspace_id=workspace.id,
                event_type="approval_executed",
                actor="policy_engine",
                summary=f"Approval #{approval.id} ({approval.title}) execution: {approval.execution_status}",
                details_json=result,
            )
        )
        db.commit()
        db.refresh(approval)
        return result
