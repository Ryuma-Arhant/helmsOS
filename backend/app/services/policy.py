from __future__ import annotations

from typing import Any
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import ActivityLog, ApprovalRequest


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
    """Decides which agent actions need founder approval and queues them. Execution lives in app.services.approvals."""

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
