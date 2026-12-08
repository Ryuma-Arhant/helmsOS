from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    mission: Mapped[str] = mapped_column(Text, default="", nullable=False)
    vision: Mapped[str] = mapped_column(Text, default="", nullable=False)
    industry: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    stage: Mapped[str] = mapped_column(String(40), default="pre-mvp", nullable=False)  # pre-mvp | mvp | growth | scale
    tech_stack: Mapped[str] = mapped_column(Text, default="", nullable=False)
    current_objective: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Financials
    budget_total: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    budget_spent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    monthly_burn: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cash_on_hand: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    next_payroll_date: Mapped[str] = mapped_column(String(32), default="", nullable=False)

    # Structured Company Memory
    team_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    departments_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    priorities_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    constraints_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    assumptions_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    # Environment & Connector config
    local_repo_path: Mapped[str] = mapped_column(Text, default="", nullable=False)
    remote_repo_url: Mapped[str] = mapped_column(Text, default="", nullable=False)
    connectors_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    # Founder overrides of the execution guardrails (PATCH /settings/execution); applied to settings at startup.
    execution_settings_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # AI Provider Config
    ai_provider: Mapped[str] = mapped_column(String(40), default="", nullable=False)  # "" = settings.default_ai_provider
    ai_model: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    ai_base_url: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ai_api_key: Mapped[str] = mapped_column(Text, default="", nullable=False)

    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    key_results: Mapped[list["KeyResult"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")
    agents: Mapped[list["AgentDefinition"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")
    provider_configs: Mapped[list["ProviderConfig"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")
    tasks: Mapped[list["Task"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")
    decisions: Mapped[list["Decision"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")
    approvals: Mapped[list["ApprovalRequest"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")
    ceo_runs: Mapped[list["CEORun"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")


class ProviderConfig(Base):
    __tablename__ = "provider_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False)  # bedrock | anthropic | openai | gemini | local-rule-engine
    encrypted_api_key: Mapped[str] = mapped_column(Text, default="", nullable=False)
    model: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    base_url: Mapped[str] = mapped_column(Text, default="", nullable=False)
    region: Mapped[str] = mapped_column(String(40), default="", nullable=False)  # bedrock only; "" = settings.aws_region
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="provider_configs")


class KeyResult(Base):
    __tablename__ = "key_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    target: Mapped[str] = mapped_column(String(120), nullable=False)
    current: Mapped[str] = mapped_column(String(120), default="0", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="on-track", nullable=False)  # on-track | at-risk | done | blocked
    due_date: Mapped[str] = mapped_column(String(32), default="", nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="key_results")


class AgentDefinition(Base):
    __tablename__ = "agent_definitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    key: Mapped[str] = mapped_column(String(32), nullable=False)  # ceo | product | engineering | ops | growth | finance
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    role: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    responsibilities_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    permissions_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)  # active | dormant | busy | error
    current_assignment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    preferred_provider: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    preferred_model: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    last_active_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="agents")


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (Index("uq_tasks_workspace_code", "workspace_id", "code", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    assigned_agent: Mapped[str] = mapped_column(String(40), nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="medium", nullable=False)  # low | medium | high | critical
    status: Mapped[str] = mapped_column(String(24), default="assigned", nullable=False)  # assigned | in_progress | blocked | completed | cancelled
    dependencies_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="", nullable=False)
    due_date: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    spec_path: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    result: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ceo_run_id: Mapped[int | None] = mapped_column(ForeignKey("ceo_runs.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    workspace: Mapped["Workspace"] = relationship(back_populates="tasks")


class Decision(Base):
    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    ceo_run_id: Mapped[int | None] = mapped_column(ForeignKey("ceo_runs.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    decision_type: Mapped[str] = mapped_column(String(24), default="made", nullable=False)  # made | deferred
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    owner: Mapped[str] = mapped_column(String(80), default="ceo", nullable=False)
    cost_impact: Mapped[str] = mapped_column(String(160), default="None", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="decisions")


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    ceo_run_id: Mapped[int | None] = mapped_column(ForeignKey("ceo_runs.id", ondelete="SET NULL"), nullable=True)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True)
    requested_by_agent: Mapped[str] = mapped_column(String(40), default="ceo", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)  # payroll | billing | release | deletion | external-api | expense | mission-change | hiring
    description: Mapped[str] = mapped_column(Text, nullable=False)
    consequences: Mapped[str] = mapped_column(Text, default="", nullable=False)
    options_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    recommendation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    action_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)  # pending | approved | rejected | changes_requested
    reviewer_note: Mapped[str] = mapped_column(Text, default="", nullable=False)

    execution_status: Mapped[str] = mapped_column(String(32), default="not_executed", nullable=False)  # not_executed | executed | failed
    execution_result_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verification_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    workspace: Mapped["Workspace"] = relationship(back_populates="approvals")


class CEORun(Base):
    __tablename__ = "ceo_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str] = mapped_column(String(40), default="objective", nullable=False)  # objective | question | strategic_analysis | workflow
    workflow_name: Mapped[str] = mapped_column(String(80), default="ceo_session", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)  # running | completed | failed | awaiting_approval | cancelled
    provider_used: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    model_used: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)  # external_ai | local_fallback | pending
    fallback_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    elapsed_since_last_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)

    execution_plan_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    reality_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    signals_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    assumption_stress_test_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    time_horizon_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    okr_assessment_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    conflict_resolutions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    external_narrative: Mapped[str] = mapped_column(Text, default="", nullable=False)
    consolidated_response: Mapped[str] = mapped_column(Text, default="", nullable=False)
    proactive_suggestions_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    next_session_focus_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    artifact_path: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    token_usage_json: Mapped[dict[str, int]] = mapped_column(JSON, default=dict, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    workspace: Mapped["Workspace"] = relationship(back_populates="ceo_runs")
    executions: Mapped[list["AgentExecution"]] = relationship(back_populates="ceo_run", cascade="all, delete-orphan")


class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    ceo_run_id: Mapped[int | None] = mapped_column(ForeignKey("ceo_runs.id", ondelete="CASCADE"), nullable=True)
    agent_key: Mapped[str] = mapped_column(String(32), nullable=False)
    step_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True)

    input_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    output_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    structured_output_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    tool_calls_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)

    status: Mapped[str] = mapped_column(String(24), default="running", nullable=False)  # running | completed | failed | blocked
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verification_report_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    retries: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    token_usage_json: Mapped[dict[str, int]] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    ceo_run: Mapped["CEORun | None"] = relationship(back_populates="executions")


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
