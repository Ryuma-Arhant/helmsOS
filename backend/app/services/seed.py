from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AgentDefinition, ProviderConfig, Workspace


DEFAULT_PROVIDER_CONFIGS = [
    {"provider_key": "bedrock", "model": settings.default_bedrock_model, "base_url": "", "is_enabled": True},
    {"provider_key": "gemini", "model": settings.default_gemini_model, "base_url": "", "is_enabled": True},
    {"provider_key": "openai", "model": settings.default_openai_model, "base_url": settings.openai_base_url, "is_enabled": True},
    {"provider_key": "anthropic", "model": settings.default_anthropic_model, "base_url": "", "is_enabled": True},
    {"provider_key": "local-rule-engine", "model": "deterministic-company-engine-v1", "base_url": "", "is_enabled": True},
]


def ensure_provider_configs(db: Session, workspace_id: int) -> list[ProviderConfig]:
    existing = db.query(ProviderConfig).filter(ProviderConfig.workspace_id == workspace_id).all()
    existing_keys = {p.provider_key for p in existing}
    added = False
    for cfg in DEFAULT_PROVIDER_CONFIGS:
        if cfg["provider_key"] not in existing_keys:
            db.add(ProviderConfig(workspace_id=workspace_id, **cfg))
            added = True
    if added:
        db.commit()
        existing = db.query(ProviderConfig).filter(ProviderConfig.workspace_id == workspace_id).all()
    return existing


DEFAULT_AGENTS = [
    {
        "key": "ceo",
        "name": "CEO Agent",
        "role": "Chief Executive Officer & Orchestrator",
        "description": (
            "Central authority that analyzes company state, runs signal-vs-noise validation, "
            "stress-tests assumptions, delegates to department agents, resolves conflicts, and gates sensitive actions."
        ),
        "responsibilities_json": [
            "Analyze founder objectives against company mission, OKRs, and constraints",
            "Validate signals vs noise and detect metric gaming",
            "Create structured execution plans and delegate to specialist agents",
            "Resolve conflicting recommendations across departments",
            "Queue sensitive actions for founder approval before execution",
        ],
        "permissions_json": ["write_vault_document"],
        "status": "active",
    },
    {
        "key": "product",
        "name": "Product Agent",
        "role": "Head of Product & Specs",
        "description": (
            "Defines product specifications, prioritizes backlog against OKRs, synthesizes user feedback, "
            "and defines verifiable acceptance criteria."
        ),
        "responsibilities_json": [
            "Author and maintain product specifications in workspace vault",
            "Prioritize roadmap backlog against quarterly OKRs",
            "Define clear acceptance criteria and flag scope creep",
            "Coordinate scope boundaries with Engineering Agent",
        ],
        "permissions_json": ["write_vault_document", "create_task", "propose_sensitive_action"],
        "status": "active",
    },
    {
        "key": "engineering",
        "name": "Engineering Agent",
        "role": "Engineering Lead",
        "description": (
            "Translates product specs into technical plans, inspects configured repositories (read-only), "
            "records ADRs/RFCs, identifies technical debt, and scopes implementation tasks."
        ),
        "responsibilities_json": [
            "Translate product specifications into technical architecture and tasks",
            "Inspect local repository status and git history safely (read-only)",
            "Author Architecture Decision Records (ADRs) and technical analyses",
            "Flag technical risks, blockers, and delivery estimates",
        ],
        "permissions_json": ["inspect_local_repo", "write_vault_document", "create_task"],
        "status": "active",
    },
    {
        "key": "ops",
        "name": "Operations Agent",
        "role": "Head of Operations & Reliability",
        "description": (
            "Audits operational readiness, monitors system metrics, manages deployment checklists, "
            "and enforces compliance & connector health."
        ),
        "responsibilities_json": [
            "Run workspace readiness and coherence diagnostics",
            "Generate operational metrics snapshots and incident templates",
            "Audit connector configuration and permission compliance",
            "Gate external state-changing API/release actions via Approval Center",
        ],
        "permissions_json": ["run_readiness_audit", "write_vault_document", "create_task", "propose_sensitive_action"],
        "status": "active",
    },
    {
        "key": "growth",
        "name": "Growth Agent",
        "role": "Head of Growth & Analytics",
        "description": (
            "Tracks acquisition, activation, retention, and conversion funnels. "
            "Remains dormant pre-MVP until product launch and analytics are ready (or activated by founder)."
        ),
        "responsibilities_json": [
            "Analyze acquisition channels, conversion funnels, and retention cohorts",
            "Design measurable growth experiments with clear hypotheses",
            "Flag vanity metrics vs actionable leading indicators",
            "Coordinate pricing and GTM messaging with Product and Finance",
        ],
        "permissions_json": ["create_task", "propose_sensitive_action"],
        "status": "dormant",
    },
    {
        "key": "finance",
        "name": "Finance Agent",
        "role": "Head of Finance & Runway",
        "description": (
            "Monitors cash on hand, monthly burn, runway calculations, budget allocation, and expense thresholds. "
            "Automatically gates expenses > $500 and payroll/billing changes for founder approval."
        ),
        "responsibilities_json": [
            "Compute real-time runway, burn coherence, and unit cost metrics",
            "Track budget spent vs total budget and flag overrun risks",
            "Separate AI marginal compute costs from human hourly/salary costs",
            "Enforce > $500 expense and payroll/billing human approval gates",
        ],
        "permissions_json": ["compute_financial_health", "write_vault_document", "create_task", "propose_sensitive_action"],
        "status": "active",
    },
]


EXECUTION_SETTING_FIELDS: tuple[str, ...] = (
    "max_agent_calls_per_run",
    "max_recursion_depth",
    "max_run_duration_seconds",
    "max_retries_per_agent",
    "max_token_budget_per_run",
    "expense_approval_threshold_usd",
)


def apply_execution_settings(workspace: Workspace) -> None:
    """Applies the workspace's persisted guardrail overrides to the running settings."""
    for field, value in (workspace.execution_settings_json or {}).items():
        if field in EXECUTION_SETTING_FIELDS:
            setattr(settings, field, value)


# permissions_json lists the tool names an agent may call through execute_permitted_tool.
TOOL_PERMISSIONS: dict[str, list[str]] = {a["key"]: a["permissions_json"] for a in DEFAULT_AGENTS}


def ensure_default_workspace(db: Session) -> Workspace:
    """Seeds structure only (agent roster and provider configs) once; the founder supplies the company itself.

    Runs at startup. Idempotent: an existing workspace gets missing provider configs and the current tool permissions.
    """
    existing = db.execute(select(Workspace).order_by(Workspace.id.asc())).scalars().first()
    if existing:
        ensure_provider_configs(db, existing.id)
        for agent in db.query(AgentDefinition).filter(AgentDefinition.workspace_id == existing.id).all():
            if agent.key in TOOL_PERMISSIONS and agent.permissions_json != TOOL_PERMISSIONS[agent.key]:
                agent.permissions_json = TOOL_PERMISSIONS[agent.key]
        db.commit()
        return existing

    ws = Workspace(
        name="",
        mission="",
        ai_provider=settings.default_ai_provider,
        departments_json=[
            {"key": a["key"], "name": a["name"].removesuffix(" Agent"), "lead_agent": a["key"], "status": a["status"], "focus": ""}
            for a in DEFAULT_AGENTS
            if a["key"] != "ceo"
        ],
        connectors_json={
            "github": {"enabled": False, "repo": "", "token_configured": False},
            "slack": {"enabled": False, "webhook_url": ""},
            "stripe": {"enabled": False, "mode": "unconfigured"},
            "analytics": {"enabled": False, "provider": "none"},
        },
    )
    db.add(ws)
    db.flush()
    for agent_data in DEFAULT_AGENTS:
        db.add(AgentDefinition(workspace_id=ws.id, **agent_data))
    db.commit()
    ensure_provider_configs(db, ws.id)
    db.refresh(ws)
    return ws
