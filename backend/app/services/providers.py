"""The provider seam: the three domain operations a CEO Run needs, and the LLM-backed adapter."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal, Protocol

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import ProviderConfig, Workspace
from app.services.llm_provider import (
    LOCAL_ENGINE,
    LOCAL_ENGINE_MODEL,
    PROVIDER_CATALOG,
    Completion,
    ProviderAuthError,
    ProviderConfigError,
    ProviderError,
    ProviderModelError,
    ProviderResponseError,
    ProviderSettings,
    Transport,
    Usage,
    build_transport,
    classify_exception,
    resolve_provider_settings,
)

ExecutionMode = Literal["external_ai", "local_fallback"]

SPECIALIST_AGENTS: tuple[str, ...] = ("product", "engineering", "ops", "finance", "growth")


@dataclass(frozen=True)
class RunBrief:
    objective: str
    mode: str
    workflow_name: str
    target_agents: tuple[str, ...] = ()


@dataclass(frozen=True)
class PlanStep:
    agent: str
    goal: str


@dataclass(frozen=True)
class Plan:
    rationale: str
    steps: tuple[PlanStep, ...]
    usage: Usage = Usage()


@dataclass(frozen=True)
class SpecialistReport:
    summary: str
    findings: list[str]
    recommendations: list[str]
    risks: list[str]
    recommended_task: dict[str, str] | None
    usage: Usage = Usage()

    def as_json(self) -> dict[str, Any]:
        return {
            "findings": self.findings,
            "recommendations": self.recommendations,
            "risks": self.risks,
            "summary": self.summary,
            "recommended_task": self.recommended_task,
        }


@dataclass(frozen=True)
class CEOSynthesis:
    """`fields` always has the keys produced by `normalize_ceo_synthesis`."""

    fields: dict[str, Any]
    usage: Usage = Usage()


class Provider(Protocol):
    key: str
    model: str
    execution_mode: ExecutionMode

    async def plan(self, brief: RunBrief, context: dict[str, Any]) -> Plan: ...

    async def synthesize_specialist(
        self,
        brief: RunBrief,
        context: dict[str, Any],
        agent_key: str,
        goal: str,
        tool_calls: list[dict[str, Any]],
    ) -> SpecialistReport: ...

    async def consolidate(
        self,
        brief: RunBrief,
        context: dict[str, Any],
        reports: list[dict[str, Any]],
        queued_approvals: list[dict[str, Any]],
    ) -> CEOSynthesis: ...


def format_elapsed(seconds: int | None) -> str:
    if seconds is None:
        return "First CEO session recorded"
    if seconds < 60:
        return f"{seconds}s since last session"
    if seconds < 3600:
        return f"{seconds // 60}m since last session"
    if seconds < 86400:
        return f"{seconds // 3600}h since last session"
    return f"{seconds // 86400}d since last session"


def _as_dict(val: Any) -> dict[str, Any]:
    if isinstance(val, dict):
        return val
    if isinstance(val, list) and val and isinstance(val[0], dict):
        return val[0]
    return {}


def _as_str_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x) for x in val if x is not None]
    if isinstance(val, str) and val.strip():
        return [val.strip()]
    return []


def _as_dict_list(val: Any) -> list[dict[str, Any]]:
    if isinstance(val, list):
        return [x for x in val if isinstance(x, dict)]
    if isinstance(val, dict):
        return [val]
    return []


def normalize_ceo_synthesis(raw: dict[str, Any]) -> dict[str, Any]:
    """Coerces a CEO consolidation (often list-shaped where dicts belong) into the fixed run-report shape."""
    rs_raw = raw.get("reality_summary")
    if isinstance(rs_raw, dict):
        reality_summary = {
            "working_well": _as_str_list(rs_raw.get("working_well")),
            "blocked": _as_str_list(rs_raw.get("blocked")),
            "attention_ranked": _as_str_list(rs_raw.get("attention_ranked")),
            "unfinished_prior": _as_str_list(rs_raw.get("unfinished_prior")),
        }
    else:
        reality_summary = {"working_well": _as_str_list(rs_raw), "blocked": [], "attention_ranked": [], "unfinished_prior": []}

    ast_raw = _as_dict(raw.get("assumption_stress_test"))
    th_raw = _as_dict(raw.get("time_horizon"))
    return {
        "reality_summary": reality_summary,
        "signals_vs_noise": [
            {"input": str(s.get("input", "Input")), "label": str(s.get("label", "Signal")), "rationale": str(s.get("rationale", ""))}
            for s in _as_dict_list(raw.get("signals_vs_noise"))
        ],
        "assumption_stress_test": {
            "assumption": str(ast_raw.get("assumption", "")),
            "disproving_evidence": str(ast_raw.get("disproving_evidence", "")),
            "findings": str(ast_raw.get("findings", "")),
        },
        "time_horizon": {
            "immediate": str(th_raw.get("immediate", "")),
            "medium": str(th_raw.get("medium", "")),
            "long": str(th_raw.get("long", "")),
            "mission_alignment": str(th_raw.get("mission_alignment", "")),
        },
        "okr_assessment": _as_dict_list(raw.get("okr_assessment")),
        "conflict_resolutions": _as_dict_list(raw.get("conflict_resolutions")),
        "decisions": [
            {
                "title": str(d.get("title", "Executive decision")),
                "type": str(d.get("type", "made")),
                "rationale": str(d.get("rationale", "")),
                "owner": str(d.get("owner", "ceo")),
                "cost_impact": str(d.get("cost_impact", "None")),
            }
            for d in _as_dict_list(raw.get("decisions"))
        ],
        "external_narrative": str(raw.get("external_narrative", "")),
        "consolidated_response": str(raw.get("consolidated_response", "")),
        "proactive_suggestions": _as_str_list(raw.get("proactive_suggestions")),
        "next_session_focus": _as_str_list(raw.get("next_session_focus")),
    }


def _normalize_recommended_task(raw: Any) -> dict[str, str] | None:
    if not isinstance(raw, dict) or not str(raw.get("title", "")).strip():
        return None
    return {
        "title": str(raw["title"]).strip(),
        "description": str(raw.get("description", "")),
        "priority": str(raw.get("priority", "medium")),
        "acceptance_criteria": str(raw.get("acceptance_criteria", "")),
    }


def _json(value: Any) -> str:
    return json.dumps(value, default=str, ensure_ascii=False)


class LLMProvider:
    """Builds prompts for one LLM vendor, calls its transport, and parses the replies into domain types."""

    execution_mode: ExecutionMode = "external_ai"

    def __init__(self, provider_settings: ProviderSettings, transport: Transport | None = None) -> None:
        self.settings = provider_settings
        self.key = provider_settings.key
        self.model = provider_settings.model
        self._transport = transport

    async def complete_json(self, system_prompt: str, user_prompt: str, max_attempts: int | None = None) -> Completion:
        error = self.settings.configuration_error()
        if error:
            raise error
        if self._transport is None:
            self._transport = build_transport(self.settings)

        attempts = max(1, max_attempts if max_attempts is not None else settings.max_retries_per_agent)
        last_err: ProviderError | None = None
        for attempt in range(attempts):
            try:
                return await self._transport(system_prompt, user_prompt)
            except Exception as exc:
                last_err = classify_exception(self.key, exc)
                if isinstance(last_err, (ProviderConfigError, ProviderAuthError, ProviderModelError)):
                    raise last_err from exc
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.9 * (attempt + 1))
        assert last_err is not None
        raise last_err

    async def plan(self, brief: RunBrief, context: dict[str, Any]) -> Plan:
        system_prompt = (
            "You are the CEO Agent of a startup operating system. "
            "Analyze the founder's objective using the provided company context. "
            f"Select up to {max(1, settings.max_agent_calls_per_run - 1)} relevant specialist agents from "
            f"[{', '.join(SPECIALIST_AGENTS)}]. When target agents are given, select exactly those. "
            "Return JSON with keys: rationale (string), steps (list of {agent: string, goal: string})."
        )
        user_prompt = (
            f"Objective ({brief.mode} / {brief.workflow_name}): {brief.objective}\n"
            f"Target agents: {list(brief.target_agents) or 'none (choose)'}\n"
            f"Company context: {_json(context)}"
        )
        completion = await self.complete_json(system_prompt, user_prompt)
        steps: list[PlanStep] = []
        for raw_step in _as_dict_list(completion.data.get("steps")):
            agent = str(raw_step.get("agent", "")).lower().strip()
            if agent in SPECIALIST_AGENTS and agent not in {s.agent for s in steps}:
                steps.append(PlanStep(agent, str(raw_step.get("goal") or brief.objective)))
        if not steps:
            raise ProviderResponseError(
                f"{self.key} returned no usable plan steps (expected agents from {', '.join(SPECIALIST_AGENTS)}).",
                self.key,
            )
        return Plan(str(completion.data.get("rationale", "")), tuple(steps), completion.usage)

    async def synthesize_specialist(
        self,
        brief: RunBrief,
        context: dict[str, Any],
        agent_key: str,
        goal: str,
        tool_calls: list[dict[str, Any]],
    ) -> SpecialistReport:
        system_prompt = (
            f"You are the {agent_key.upper()} Agent of {context.get('workspace_name') or 'the company'}. "
            "Synthesize concrete, evidence-backed findings from the provided tool outputs. "
            "Return JSON with: findings (list[str]), recommendations (list[str]), risks (list[str]), "
            "summary (str), recommended_task ({title, description, priority, acceptance_criteria} or null)."
        )
        user_prompt = (
            f"Goal: {goal}\nObjective: {brief.objective}\n"
            f"Company Context: {_json(context)}\nTool Outputs: {_json(tool_calls)}"
        )
        completion = await self.complete_json(system_prompt, user_prompt)
        data = completion.data
        findings = _as_str_list(data.get("findings"))
        summary = str(data.get("summary") or (findings[0] if findings else "Completed specialist analysis"))
        return SpecialistReport(
            summary=summary,
            findings=findings,
            recommendations=_as_str_list(data.get("recommendations")),
            risks=_as_str_list(data.get("risks")),
            recommended_task=_normalize_recommended_task(data.get("recommended_task")),
            usage=completion.usage,
        )

    async def consolidate(
        self,
        brief: RunBrief,
        context: dict[str, Any],
        reports: list[dict[str, Any]],
        queued_approvals: list[dict[str, Any]],
    ) -> CEOSynthesis:
        system_prompt = (
            "You are the CEO Agent consolidating department outputs into an executive session report. "
            "Bias toward reversible actions; require strong evidence for irreversible ones. "
            "Return JSON with keys: reality_summary ({working_well:list[str], blocked:list[str], attention_ranked:list[str], unfinished_prior:list[str]}), "
            "signals_vs_noise (list[{input, label, rationale}]), assumption_stress_test ({assumption, disproving_evidence, findings}), "
            "time_horizon ({immediate, medium, long, mission_alignment}), okr_assessment (list[{code, status, note}]), "
            "conflict_resolutions (list[{conflict, resolution, winner}]), decisions (list[{title, type, rationale, owner, cost_impact}]), "
            "external_narrative (str), consolidated_response (str), proactive_suggestions (list[str]), next_session_focus (list[str])."
        )
        user_prompt = (
            f"Objective: {brief.objective}\n"
            f"Elapsed: {format_elapsed(context.get('elapsed_since_last_sec'))}\n"
            f"Context: {_json(context)}\n"
            f"Specialist Reports: {_json(reports)}\n"
            f"Queued Approvals: {_json(queued_approvals)}"
        )
        completion = await self.complete_json(system_prompt, user_prompt)
        fields = normalize_ceo_synthesis(completion.data)
        if not fields["consolidated_response"].strip():
            raise ProviderResponseError(f"{self.key} returned a consolidation without a consolidated_response.", self.key)
        return CEOSynthesis(fields, completion.usage)


async def test_provider_connection(db: Session, workspace: Workspace, provider_key: str = "") -> dict[str, Any]:
    cfg = resolve_provider_settings(db, workspace, provider_key)
    now = datetime.now(timezone.utc)
    if cfg.key == LOCAL_ENGINE:
        _persist_provider_test(db, workspace.id, cfg.key, True, "", now)
        return {
            "ok": True,
            "provider": LOCAL_ENGINE,
            "model": LOCAL_ENGINE_MODEL,
            "latency_ms": 1,
            "message": "Deterministic local rule engine is ready (offline fallback mode; no external AI API calls).",
            "error_type": "",
            "tested_at": now,
        }

    t0 = time.perf_counter()
    try:
        await LLMProvider(cfg).complete_json(
            "You are a connectivity verification responder.",
            'Respond with {"status": "ok"}',
            max_attempts=1,
        )
    except ProviderError as exc:
        _persist_provider_test(db, workspace.id, cfg.key, False, str(exc), now)
        return {
            "ok": False,
            "provider": cfg.key,
            "model": cfg.model,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "message": str(exc),
            "error_type": exc.error_type,
            "tested_at": now,
        }
    latency = int((time.perf_counter() - t0) * 1000)
    _persist_provider_test(db, workspace.id, cfg.key, True, "", now)
    return {
        "ok": True,
        "provider": cfg.key,
        "model": cfg.model,
        "latency_ms": latency,
        "message": f"Verified live connectivity with {PROVIDER_CATALOG[cfg.key]['display_name']} ({cfg.model}) in {latency}ms.",
        "error_type": "",
        "tested_at": now,
    }


def _persist_provider_test(db: Session, workspace_id: int, provider_key: str, ok: bool, error_msg: str, tested_at: datetime) -> None:
    cfg = (
        db.query(ProviderConfig)
        .filter(ProviderConfig.workspace_id == workspace_id, ProviderConfig.provider_key == provider_key)
        .first()
    )
    if cfg:
        cfg.last_tested_at = tested_at
        cfg.last_test_ok = ok
        cfg.last_error = error_msg[:500]
        db.commit()
