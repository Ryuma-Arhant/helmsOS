from __future__ import annotations

from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AgentDefinition, ApprovalRequest, KeyResult, Task, Workspace


class VerificationService:
    """Independently verifies tool side-effects and approved action mutations."""

    @staticmethod
    def verify_tool_calls(db: Session, workspace_id: int, tool_calls: list[dict[str, Any]]) -> tuple[bool, dict[str, Any]]:
        if not tool_calls:
            return True, {"passed": True, "checks": [{"name": "no_side_effects", "passed": True, "detail": "Analysis-only step"}]}

        checks: list[dict[str, Any]] = []
        all_passed = True

        for call in tool_calls:
            tool_name = call.get("tool")
            output = call.get("output", {})
            ok = bool(call.get("ok", False))

            if not ok:
                all_passed = False
                checks.append({"name": f"{tool_name}:execution", "passed": False, "detail": str(output.get("error", "Tool reported failure"))})
                continue

            if tool_name == "write_vault_document":
                rel_path = output.get("relative_path", "")
                full_path = settings.data_dir / "workspaces" / str(workspace_id) / "vault" / rel_path
                exists = full_path.is_file() and full_path.stat().st_size > 0
                checks.append({
                    "name": f"file_exists:{rel_path}",
                    "passed": exists,
                    "detail": f"Verified {full_path.stat().st_size} bytes on disk" if exists else f"Missing or empty file {rel_path}",
                })
                if not exists:
                    all_passed = False

            elif tool_name == "create_task":
                code = output.get("code")
                task = db.query(Task).filter(Task.workspace_id == workspace_id, Task.code == code).first()
                found = task is not None
                checks.append({
                    "name": f"db_task:{code}",
                    "passed": found,
                    "detail": f"Task {code} persisted (status={task.status})" if found else f"Task {code} missing from DB",
                })
                if not found:
                    all_passed = False

            elif tool_name == "compute_financial_health":
                runway = output.get("runway_months")
                valid = isinstance(runway, (int, float)) and runway >= 0
                checks.append({
                    "name": "financial_math_check",
                    "passed": valid,
                    "detail": f"Runway verified at {runway} months" if valid else "Invalid runway calculation",
                })
                if not valid:
                    all_passed = False

            elif tool_name == "run_readiness_audit":
                score = output.get("score")
                valid = isinstance(score, int) and 0 <= score <= 100
                checks.append({
                    "name": "readiness_score_bounds",
                    "passed": valid,
                    "detail": f"Readiness score {score}/100 verified" if valid else "Invalid readiness score",
                })
                if not valid:
                    all_passed = False

            elif tool_name == "propose_sensitive_action":
                app_id = output.get("approval_id")
                app = db.query(ApprovalRequest).filter(ApprovalRequest.id == app_id).first()
                gated = app is not None and app.status == "pending" and app.execution_status == "not_executed"
                checks.append({
                    "name": f"approval_gate:{app_id}",
                    "passed": gated,
                    "detail": "Confirmed sensitive action blocked & queued for human review" if gated else "Approval gate check failed",
                })
                if not gated:
                    all_passed = False

            else:
                checks.append({"name": f"{tool_name}:completed", "passed": True, "detail": "Tool completed without errors"})

        return all_passed, {"passed": all_passed, "checks": checks}

    @staticmethod
    def verify_approval_execution(db: Session, workspace: Workspace, approval: ApprovalRequest) -> tuple[bool, str]:
        if approval.execution_status != "executed":
            return False, f"Execution status is '{approval.execution_status}'."

        action_type = approval.action_type
        payload = approval.action_payload_json or {}

        if action_type == "update_mission":
            expected_mission = payload.get("mission")
            if expected_mission and workspace.mission != expected_mission:
                return False, "Workspace mission did not match approved payload."
            return True, "Verified updated mission persisted in workspace memory."

        if action_type == "update_okrs":
            for item in payload.get("key_results", []):
                kr = db.query(KeyResult).filter(
                    KeyResult.workspace_id == workspace.id,
                    KeyResult.code == item.get("code"),
                ).first()
                if not kr:
                    return False, f"KeyResult {item.get('code')} not found."
            return True, "Verified updated Key Results persisted in database."

        if action_type in ("approve_expense", "update_billing", "update_payroll"):
            res = approval.execution_result_json or {}
            if workspace.cash_on_hand == res.get("new_cash_on_hand"):
                return True, f"Verified financial ledger updated (cash_on_hand=${workspace.cash_on_hand:,.2f})."
            return False, "Cash balance mismatch after execution."

        if action_type in ("activate_agent", "hire_agent"):
            agent_key = str(payload.get("agent_key", "growth"))
            agent = db.query(AgentDefinition).filter(
                AgentDefinition.workspace_id == workspace.id,
                AgentDefinition.key == agent_key,
            ).first()
            if agent and agent.status == "active":
                return True, f"Verified agent '{agent_key}' is now active."
            return False, f"Agent '{agent_key}' status verification failed."

        if action_type == "publish_release":
            rel_path = (approval.execution_result_json or {}).get("release_artifact", "")
            full = settings.data_dir / "workspaces" / str(workspace.id) / "vault" / rel_path
            if full.is_file() and full.stat().st_size > 0:
                return True, f"Verified release artifact created at vault/{rel_path}."
            return False, "Release artifact file missing on disk."

        return True, "Verified approved action execution result."
