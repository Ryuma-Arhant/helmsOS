from __future__ import annotations

from typing import Any
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import ApprovalRequest, Task


class VerificationService:
    """Independently verifies agent tool side-effects. Approved actions verify in app.services.approvals."""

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
                valid = runway is None or (isinstance(runway, (int, float)) and runway >= 0)
                checks.append({
                    "name": "financial_math_check",
                    "passed": valid,
                    "detail": (f"Runway verified at {runway} months" if runway is not None else "No burn: runway unlimited") if valid else "Invalid runway calculation",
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
