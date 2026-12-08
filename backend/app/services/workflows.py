from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Workflow:
    key: str
    label: str
    description: str
    # Specialists the local rule engine always runs for this workflow; empty means "choose from the objective".
    preset_agents: tuple[str, ...] = ()


WORKFLOWS: tuple[Workflow, ...] = (
    Workflow(
        "ceo_session",
        "Full CEO Session",
        "The CEO Agent reads company state, picks the specialists the objective needs, and consolidates their work.",
    ),
    Workflow(
        "project_readiness_audit",
        "Readiness & Coherence Audit",
        "Ops, Finance, Product and Engineering audit whether the company is ready to execute its current objective.",
        ("ops", "finance", "product", "engineering"),
    ),
    Workflow(
        "product_engineering_sync",
        "Product & Engineering Sync",
        "Product and Engineering align scope, specs and technical feasibility.",
        ("product", "engineering"),
    ),
    Workflow(
        "financial_runway_review",
        "Financial & Runway Review",
        "Finance and Ops review cash, burn, runway and pending spend.",
        ("finance", "ops"),
    ),
)

WORKFLOWS_BY_KEY: dict[str, Workflow] = {w.key: w for w in WORKFLOWS}
