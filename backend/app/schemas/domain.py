from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Workspace & Company Memory Schemas
# ---------------------------------------------------------------------------

class TeamMember(BaseModel):
    name: str
    role: str
    responsibilities: str
    contact: str = ""
    is_operator: bool = False


class DepartmentInfo(BaseModel):
    key: str
    name: str
    lead_agent: str
    status: str = "active"
    focus: str = ""


class KeyResultIn(BaseModel):
    id: int | None = None
    code: str
    title: str
    target: str
    current: str = "0"
    status: Literal["on-track", "at-risk", "done", "blocked"] = "on-track"
    due_date: str = ""


class KeyResultOut(KeyResultIn):
    id: int
    workspace_id: int

    model_config = {"from_attributes": True}


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    mission: str = ""
    vision: str = ""
    industry: str = ""
    stage: Literal["pre-mvp", "mvp", "growth", "scale"] = "pre-mvp"
    tech_stack: str = ""
    current_objective: str = ""
    budget_total: float = 250000.0
    budget_spent: float = 0.0
    monthly_burn: float = 12000.0
    cash_on_hand: float = 250000.0
    next_payroll_date: str = "2026-12-15"
    team: list[TeamMember] = Field(default_factory=list)
    priorities: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    local_repo_path: str = ""
    remote_repo_url: str = ""
    notes: str = ""


class WorkspaceUpdate(BaseModel):
    name: str | None = None
    mission: str | None = None
    vision: str | None = None
    industry: str | None = None
    stage: Literal["pre-mvp", "mvp", "growth", "scale"] | None = None
    tech_stack: str | None = None
    current_objective: str | None = None
    budget_total: float | None = None
    budget_spent: float | None = None
    monthly_burn: float | None = None
    cash_on_hand: float | None = None
    next_payroll_date: str | None = None
    team: list[TeamMember] | None = None
    departments: list[DepartmentInfo] | None = None
    priorities: list[str] | None = None
    constraints: list[str] | None = None
    assumptions: list[str] | None = None
    local_repo_path: str | None = None
    remote_repo_url: str | None = None
    connectors: dict[str, Any] | None = None
    ai_provider: str | None = None
    ai_model: str | None = None
    ai_base_url: str | None = None
    ai_api_key: str | None = None
    notes: str | None = None
    key_results: list[KeyResultIn] | None = None


class WorkspaceOut(BaseModel):
    id: int
    name: str
    mission: str
    vision: str
    industry: str
    stage: str
    tech_stack: str
    current_objective: str
    budget_total: float
    budget_spent: float
    monthly_burn: float
    cash_on_hand: float
    runway_months: float | None  # None when monthly burn is 0 (infinite runway)
    next_payroll_date: str
    team: list[TeamMember]
    departments: list[DepartmentInfo]
    priorities: list[str]
    constraints: list[str]
    assumptions: list[str]
    local_repo_path: str
    remote_repo_url: str
    connectors: dict[str, Any]
    ai_provider: str
    ai_model: str
    ai_base_url: str
    has_api_key: bool
    notes: str
    key_results: list[KeyResultOut]
    is_configured: bool  # true once name and mission are set
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

class AgentOut(BaseModel):
    id: int
    workspace_id: int
    key: str
    name: str
    role: str
    description: str
    responsibilities: list[str]
    permissions: list[str]
    status: str
    current_assignment: str
    preferred_provider: str = ""
    preferred_model: str = ""
    last_active_at: datetime | None
    total_runs: int


class AgentStatusUpdate(BaseModel):
    status: Literal["active", "dormant"] | None = None
    role: str | None = None
    description: str | None = None
    responsibilities: list[str] | None = None
    preferred_provider: str | None = None
    preferred_model: str | None = None


class ProviderInfoOut(BaseModel):
    provider_key: str
    display_name: str
    description: str
    supported_models: list[str]
    allowed_models: list[str]  # non-empty means the model must be one of these (bedrock: Haiku-class only)
    active_model: str
    base_url: str
    region: str | None  # bedrock only
    has_credentials: bool
    credential_source: str  # database | environment | none
    masked_api_key: str
    is_active: bool
    is_enabled: bool
    last_tested_at: datetime | None
    last_test_ok: bool | None
    last_error: str


class ProviderUpdateIn(BaseModel):
    api_key: str | None = None
    clear_api_key: bool = False
    model: str | None = None
    base_url: str | None = None
    region: str | None = None
    is_enabled: bool | None = None
    activate: bool = False


class ProviderTestOut(BaseModel):
    ok: bool
    provider: str
    model: str
    latency_ms: int
    message: str
    error_type: str = ""
    tested_at: datetime


class ExecutionSettingsIn(BaseModel):
    max_agent_calls_per_run: int | None = Field(default=None, ge=1, le=12)
    max_recursion_depth: int | None = Field(default=None, ge=1, le=3)
    max_run_duration_seconds: int | None = Field(default=None, ge=10, le=600)
    max_retries_per_agent: int | None = Field(default=None, ge=0, le=5)
    max_token_budget_per_run: int | None = Field(default=None, ge=1000, le=200000)
    expense_approval_threshold_usd: float | None = Field(default=None, ge=0.0)


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    assigned_agent: Literal["ceo", "product", "engineering", "ops", "growth", "finance", "founder"] = "engineering"
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    dependencies: list[str] = Field(default_factory=list)
    acceptance_criteria: str = ""
    due_date: str = ""
    spec_path: str = ""


class TaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    assigned_agent: str | None = None
    priority: Literal["low", "medium", "high", "critical"] | None = None
    status: Literal["assigned", "in_progress", "blocked", "completed", "cancelled"] | None = None
    dependencies: list[str] | None = None
    acceptance_criteria: str | None = None
    due_date: str | None = None
    result: str | None = None


class TaskOut(BaseModel):
    id: int
    workspace_id: int
    code: str
    title: str
    description: str
    assigned_agent: str
    priority: str
    status: str
    dependencies: list[str]
    acceptance_criteria: str
    due_date: str
    spec_path: str
    result: str
    ceo_run_id: int | None
    created_at: datetime
    completed_at: datetime | None


# ---------------------------------------------------------------------------
# Approvals
# ---------------------------------------------------------------------------

class ApprovalDecisionIn(BaseModel):
    decision: Literal["approved", "rejected", "changes_requested"]
    reviewer_note: str = ""
    modified_payload: dict[str, Any] | None = None


class ApprovalCreateIn(BaseModel):
    title: str
    category: Literal["payroll", "billing", "release", "deletion", "external-api", "expense", "mission-change", "hiring"]
    description: str
    consequences: str = ""
    options: list[str] = Field(default_factory=list)
    recommendation: str = ""
    action_type: str
    action_payload: dict[str, Any] = Field(default_factory=dict)
    estimated_cost: float = 0.0
    requested_by_agent: str = "founder"


class ApprovalOut(BaseModel):
    id: int
    workspace_id: int
    ceo_run_id: int | None
    task_id: int | None
    requested_by_agent: str
    title: str
    category: str
    description: str
    consequences: str
    options: list[str]
    recommendation: str
    action_type: str
    action_payload: dict[str, Any]
    estimated_cost: float
    status: str
    reviewer_note: str
    execution_status: str
    execution_result: dict[str, Any]
    verified: bool
    verification_notes: str
    created_at: datetime
    decided_at: datetime | None
    executed_at: datetime | None


# ---------------------------------------------------------------------------
# CEO Runs & Executions
# ---------------------------------------------------------------------------

class CEORunCreate(BaseModel):
    objective: str = Field(min_length=1, max_length=4000)
    mode: Literal["objective", "question", "strategic_analysis", "workflow"] = "objective"
    workflow_name: str = "ceo_session"
    target_agents: list[str] | None = None


class AgentExecutionOut(BaseModel):
    id: int
    workspace_id: int
    ceo_run_id: int | None
    agent_key: str
    step_index: int
    task_id: int | None
    input_summary: str
    output_summary: str
    structured_output: dict[str, Any]
    tool_calls: list[dict[str, Any]]
    status: str
    verified: bool
    verification_report: dict[str, Any]
    retries: int
    duration_ms: int
    token_usage: dict[str, int]
    error_message: str
    created_at: datetime
    completed_at: datetime | None


class CEORunOut(BaseModel):
    id: int
    workspace_id: int
    objective: str
    mode: str
    workflow_name: str
    status: str
    provider_used: str
    model_used: str
    execution_mode: str = "local_fallback"
    fallback_available: bool = True
    elapsed_since_last_sec: int | None
    execution_plan: dict[str, Any]
    reality_summary: dict[str, Any]
    signals: list[dict[str, Any]]
    assumption_stress_test: dict[str, Any]
    time_horizon: dict[str, Any]
    okr_assessment: list[dict[str, Any]]
    conflict_resolutions: list[dict[str, Any]]
    external_narrative: str
    consolidated_response: str
    proactive_suggestions: list[str]
    next_session_focus: list[str]
    artifact_path: str
    token_usage: dict[str, int]
    duration_ms: int
    error_message: str
    created_at: datetime
    completed_at: datetime | None
    executions: list[AgentExecutionOut] = Field(default_factory=list)


class DecisionOut(BaseModel):
    id: int
    workspace_id: int
    ceo_run_id: int | None
    title: str
    decision_type: str
    rationale: str
    owner: str
    cost_impact: str
    status: str
    created_at: datetime


class ActivityLogOut(BaseModel):
    id: int
    workspace_id: int
    event_type: str
    actor: str
    summary: str
    details: dict[str, Any]
    created_at: datetime


class ReadinessReportOut(BaseModel):
    score: int
    status: Literal["ready", "warnings", "critical"]
    critical_issues: list[dict[str, str]]
    warnings: list[dict[str, str]]
    passed_checks: list[str]
    recommendations: list[str]
    financial_metrics: dict[str, Any]
    connector_status: list[dict[str, Any]]
    checked_at: datetime


class DashboardMetricsOut(BaseModel):
    active_agents: int
    total_agents: int
    running_workflows: int
    pending_approvals: int  # status pending or changes_requested: awaiting the founder
    open_tasks: int  # status assigned, in_progress or blocked
    completed_tasks: int
    runway_months: float | None  # None when monthly burn is 0
    monthly_burn: float
    total_runs: int


class WorkflowOut(BaseModel):
    key: str
    label: str
    description: str


class DashboardSummaryOut(BaseModel):
    workspace: WorkspaceOut
    metrics: DashboardMetricsOut
    agents: list[AgentOut]
    recent_decisions: list[DecisionOut]
    recent_activity: list[ActivityLogOut]
    pending_approvals: list[ApprovalOut]
    recent_runs: list[CEORunOut]
    open_tasks: list[TaskOut]
