from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AgentDefinition, KeyResult, ProviderConfig, Task, Workspace


DEFAULT_PROVIDER_CONFIGS = [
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
        "permissions_json": [
            "read:company_memory",
            "read:tasks",
            "delegate:agents",
            "write:ceo_run_artifacts",
            "propose:human_approvals",
        ],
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
        "permissions_json": [
            "read:company_memory",
            "read:specs",
            "write:specs",
            "write:department_status",
            "create:tasks",
        ],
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
        "permissions_json": [
            "read:company_memory",
            "read:local_repo",
            "write:adrs",
            "write:department_status",
            "create:tasks",
        ],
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
        "permissions_json": [
            "read:company_memory",
            "run:readiness_audit",
            "write:metrics_snapshot",
            "write:department_status",
            "propose:release_approval",
        ],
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
        "permissions_json": [
            "read:company_memory",
            "read:metrics",
            "write:growth_experiments",
            "write:department_status",
            "propose:campaign_approval",
        ],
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
        "permissions_json": [
            "read:company_memory",
            "run:financial_health",
            "write:metrics_snapshot",
            "write:department_status",
            "propose:expense_approval",
        ],
        "status": "active",
    },
]


def ensure_default_workspace(db: Session) -> Workspace:
    existing = db.execute(select(Workspace).order_by(Workspace.id.asc())).scalars().first()
    if existing:
        ensure_provider_configs(db, existing.id)
        return existing

    ws = Workspace(
        name="Northstar Labs",
        mission="Help engineering-led B2B teams cut incident triage and release coordination time by 60%.",
        vision="Reach $50k MRR with 40 paying engineering teams within 12 months while maintaining >99.9% reliability.",
        industry="B2B Developer Tools / SaaS",
        stage="mvp",
        tech_stack="Python (FastAPI), TypeScript (React), PostgreSQL, Redis",
        current_objective="Launch paid self-serve MVP tier and onboard first 10 design partners into production.",
        budget_total=300000.0,
        budget_spent=60000.0,
        monthly_burn=18000.0,
        cash_on_hand=240000.0,
        next_payroll_date="2026-12-15",
        team_json=[
            {
                "name": "Tushar",
                "role": "Founder & Managing Operator",
                "responsibilities": "Product direction, customer discovery, final approvals, capital allocation",
                "contact": "founder@northstarlabs.local",
                "is_operator": True,
            },
            {
                "name": "Elena Vance",
                "role": "Founding Systems Engineer",
                "responsibilities": "Core API reliability, CI/CD, security posture",
                "contact": "elena@northstarlabs.local",
                "is_operator": False,
            },
        ],
        departments_json=[
            {"key": "product", "name": "Product", "lead_agent": "product", "status": "active", "focus": "MVP onboarding & self-serve specs"},
            {"key": "engineering", "name": "Engineering", "lead_agent": "engineering", "status": "active", "focus": "Core reliability & API delivery"},
            {"key": "ops", "name": "Operations", "lead_agent": "ops", "status": "active", "focus": "Readiness audits & release gates"},
            {"key": "finance", "name": "Finance", "lead_agent": "finance", "status": "active", "focus": "Runway discipline & spend approvals"},
            {"key": "growth", "name": "Growth", "lead_agent": "growth", "status": "dormant", "focus": "Activated post-MVP launch"},
        ],
        priorities_json=[
            "Ship reliable self-serve onboarding with zero manual intervention",
            "Keep monthly burn under $20,000 until 10 paying teams are live",
            "Maintain independent verification on all automated operational changes",
        ],
        constraints_json=[
            "Any expense above $500 requires explicit founder approval",
            "No public releases, billing changes, or external API mutations without approval",
            "Growth agent remains dormant until MVP self-serve billing is live unless founder activates",
        ],
        assumptions_json=[
            "Design partners will convert to $499/mo paid plans once automated incident summaries save >4 hrs/week",
            "Self-serve onboarding can run within existing 2-person engineering capacity without new full-time hires",
        ],
        local_repo_path="",
        remote_repo_url="",
        connectors_json={
            "github": {"enabled": False, "repo": "", "token_configured": False},
            "slack": {"enabled": False, "webhook_url": ""},
            "stripe": {"enabled": False, "mode": "unconfigured"},
            "analytics": {"enabled": False, "provider": "none"},
        },
        ai_provider="auto",
        ai_model="",
        ai_base_url="",
        ai_api_key="",
        notes="Workspace initialized from HelmOS Startup OS defaults. Customize Company Memory to match your startup.",
    )
    db.add(ws)
    db.flush()

    krs = [
        KeyResult(
            workspace_id=ws.id,
            code="KR1",
            title="Convert active design partners to paid Tier-1 plans",
            target="10 paying teams",
            current="3 paying teams",
            status="on-track",
            due_date="2027-02-28",
        ),
        KeyResult(
            workspace_id=ws.id,
            code="KR2",
            title="Reduce median onboarding time from signup to first verified workflow",
            target="< 15 minutes",
            current="28 minutes",
            status="at-risk",
            due_date="2027-01-31",
        ),
        KeyResult(
            workspace_id=ws.id,
            code="KR3",
            title="Maintain production API availability and zero unapproved spend",
            target="99.9% uptime",
            current="99.94% uptime",
            status="on-track",
            due_date="2027-03-31",
        ),
    ]
    db.add_all(krs)

    for agent_data in DEFAULT_AGENTS:
        db.add(AgentDefinition(workspace_id=ws.id, **agent_data))

    starter_tasks = [
        Task(
            workspace_id=ws.id,
            code="PRD-001",
            title="Finalize self-serve onboarding specification",
            description="Document acceptance criteria for guided workspace setup and initial readiness verification.",
            assigned_agent="product",
            priority="high",
            status="in_progress",
            dependencies_json=[],
            acceptance_criteria="Spec written to vault/specs/self-serve-onboarding.md with 5 testable criteria.",
            due_date="2026-12-20",
        ),
        Task(
            workspace_id=ws.id,
            code="ENG-001",
            title="Audit API latency and error budget before design partner rollout",
            description="Inspect backend endpoints and benchmark p95 response latency under concurrent load.",
            assigned_agent="engineering",
            priority="high",
            status="assigned",
            dependencies_json=["PRD-001"],
            acceptance_criteria="Latency baseline documented and p95 < 200ms confirmed.",
            due_date="2026-12-22",
        ),
        Task(
            workspace_id=ws.id,
            code="FIN-001",
            title="Validate Q1 cash runway and vendor SaaS spend cap",
            description="Review current $18k monthly burn against $240k cash on hand and enforce $500 approval threshold.",
            assigned_agent="finance",
            priority="medium",
            status="assigned",
            dependencies_json=[],
            acceptance_criteria="Runway model verified and non-essential SaaS spend flagged.",
            due_date="2026-12-18",
        ),
    ]
    db.add_all(starter_tasks)
    db.commit()
    ensure_provider_configs(db, ws.id)
    db.refresh(ws)
    return ws
