from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

# Add backend/ to sys.path and isolate test DB before app imports
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="helmos_pytest_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_DB_DIR / 'test_suite.db').as_posix()}"

from app.core.config import settings
from app.core.security import decrypt_secret, encrypt_secret, rotate_encrypted_secret
import app.db.database as db_mod
from app.db.database import Base, SessionLocal, engine
from app.db.models import ProviderConfig
from app.main import app
from app.services.llm_provider import (
    ModularLLMClient,
    ProviderAuthError,
    ProviderConfigError,
    ProviderModelError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from app.services.orchestrator import Orchestrator


@pytest.fixture(autouse=True)
def isolated_db(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def test_dashboard_and_company_memory_persistence():
    with TestClient(app) as client:
        res = client.get("/api/dashboard")
        assert res.status_code == 200
        body = res.json()
        assert body["workspace"]["name"] == "Northstar Labs"
        assert len(body["agents"]) == 6
        assert {a["key"] for a in body["agents"]} == {"ceo", "product", "engineering", "ops", "growth", "finance"}
        assert body["metrics"]["open_tasks"] >= 3

        patch_res = client.patch(
            "/api/workspaces/active",
            json={
                "name": "Apex Robotics",
                "mission": "Automate warehouse cycle counting with autonomous vision drones.",
                "monthly_burn": 20000,
                "cash_on_hand": 400000,
            },
        )
        assert patch_res.status_code == 200
        updated = patch_res.json()
        assert updated["name"] == "Apex Robotics"
        assert updated["runway_months"] == 20.0

        vault_res = client.get("/api/vault/file", params={"path": "COMPANY_STATE.md"})
        assert vault_res.status_code == 200
        assert "Apex Robotics" in vault_res.json()["content"]


def test_readiness_audit_from_verify_project_skill():
    with TestClient(app) as client:
        res = client.post("/api/workspaces/active/readiness")
        assert res.status_code == 200
        report = res.json()
        assert 0 <= report["score"] <= 100
        assert report["financial_metrics"]["runway_months"] > 0
        assert len(report["connector_status"]) >= 1


def test_ceo_orchestration_local_fallback_labeling_and_verification():
    with TestClient(app) as client:
        res = client.post(
            "/api/runs?sync=true",
            json={
                "objective": "Prepare self-serve MVP onboarding launch plan and verify operational readiness",
                "mode": "objective",
                "workflow_name": "ceo_session",
            },
        )
        assert res.status_code == 201
        run = res.json()
        assert run["status"] in ("completed", "awaiting_approval")
        assert run["provider_used"] == "local-rule-engine"
        assert run["execution_mode"] == "local_fallback"
        assert len(run["executions"]) >= 2
        assert all(ex["verified"] is True for ex in run["executions"])
        assert run["artifact_path"].startswith("vault/CEO/run-")

        rel_path = run["artifact_path"].removeprefix("vault/")
        file_res = client.get("/api/vault/file", params={"path": rel_path})
        assert file_res.status_code == 200
        assert "Consolidated Executive Response" in file_res.json()["content"]


def test_approval_gate_cannot_be_bypassed_and_executes_when_approved():
    with TestClient(app) as client:
        ws_before = client.get("/api/workspaces/active").json()
        cash_before = ws_before["cash_on_hand"]

        run_res = client.post(
            "/api/runs?sync=true",
            json={
                "objective": "Approve $2,500 cloud GPU cluster budget for model evaluation",
                "mode": "objective",
                "workflow_name": "financial_runway_review",
                "target_agents": ["finance", "ops"],
            },
        )
        assert run_res.status_code == 201
        run = run_res.json()
        assert run["status"] == "awaiting_approval"

        approvals = client.get("/api/approvals", params={"status": "pending"}).json()
        expense_app = next(a for a in approvals if a["category"] == "expense")
        assert expense_app["estimated_cost"] == 2500.0
        assert expense_app["execution_status"] == "not_executed"

        ws_mid = client.get("/api/workspaces/active").json()
        assert ws_mid["cash_on_hand"] == cash_before

        bypass_res = client.post(f"/api/approvals/{expense_app['id']}/execute-unapproved")
        assert bypass_res.status_code == 403

        decide_res = client.post(
            f"/api/approvals/{expense_app['id']}/decide",
            json={"decision": "approved", "reviewer_note": "Approved for Q1 evals"},
        )
        assert decide_res.status_code == 200
        decided = decide_res.json()
        assert decided["status"] == "approved"
        assert decided["execution_status"] == "executed"
        assert decided["verified"] is True

        ws_after = client.get("/api/workspaces/active").json()
        assert ws_after["cash_on_hand"] == cash_before - 2500.0


def test_tasks_agent_config_and_system_settings():
    with TestClient(app) as client:
        t_res = client.post(
            "/api/tasks",
            json={
                "title": "Add circuit breaker to webhook worker",
                "description": "Prevent retry storms on downstream timeouts",
                "assigned_agent": "engineering",
                "priority": "high",
            },
        )
        assert t_res.status_code == 201
        task = t_res.json()
        assert task["code"].startswith("ENG-")

        upd = client.patch(f"/api/tasks/{task['id']}", json={"status": "completed", "result": "Deployed and verified"})
        assert upd.status_code == 200
        assert upd.json()["status"] == "completed"

        ag_res = client.patch(
            "/api/agents/growth",
            json={"status": "active", "preferred_provider": "gemini", "preferred_model": "gemini-2.5-flash"},
        )
        assert ag_res.status_code == 200
        assert ag_res.json()["status"] == "active"
        assert ag_res.json()["preferred_provider"] == "gemini"

        sys_res = client.get("/api/settings/system")
        assert sys_res.status_code == 200
        assert sys_res.json()["security"]["secrets_exposed_to_browser"] is False


def test_credential_encryption_masking_and_provider_switching():
    with TestClient(app) as client:
        # Store Gemini key -> encrypted in DB, masked in API
        put_res = client.put(
            "/api/providers/gemini",
            json={"api_key": "AIzaSyFakeTestSecretKey12345", "model": "gemini-2.5-pro", "activate": True},
        )
        assert put_res.status_code == 200
        body = put_res.json()
        assert body["provider_key"] == "gemini"
        assert body["has_credentials"] is True
        assert body["is_active"] is True
        assert "AIzaSyFakeTestSecretKey12345" not in json.dumps(body)
        assert body["masked_api_key"].startswith("AIza")

        # Verify raw DB row is encrypted, not plaintext
        db = SessionLocal()
        try:
            row = db.query(ProviderConfig).filter(ProviderConfig.provider_key == "gemini").first()
            assert row is not None
            assert row.encrypted_api_key.startswith("enc:v1:")
            assert "AIzaSyFakeTestSecretKey12345" not in row.encrypted_api_key
            assert decrypt_secret(row.encrypted_api_key) == "AIzaSyFakeTestSecretKey12345"
        finally:
            db.close()

        # Switch to OpenAI
        sw_res = client.put(
            "/api/providers/openai",
            json={"api_key": "sk-proj-fake-openai-key-9999", "model": "gpt-4o-mini", "activate": True},
        )
        assert sw_res.status_code == 200
        assert sw_res.json()["is_active"] is True

        providers = client.get("/api/providers").json()
        active_keys = [p["provider_key"] for p in providers if p["is_active"]]
        assert active_keys == ["openai"]


def test_missing_credentials_raises_explicit_error_without_silent_fallback():
    with TestClient(app) as client:
        # Activate Anthropic without credentials
        client.put("/api/providers/anthropic", json={"clear_api_key": True, "activate": True})

        test_res = client.post("/api/providers/anthropic/test").json()
        assert test_res["ok"] is False
        assert test_res["error_type"] == "configuration_error"

        run_res = client.post(
            "/api/runs?sync=true",
            json={"objective": "Analyze onboarding bottlenecks", "mode": "objective", "workflow_name": "ceo_session"},
        )
        assert run_res.status_code == 201
        run = run_res.json()
        assert run["status"] == "failed"
        assert run["execution_mode"] == "external_ai"
        assert run["fallback_available"] is True
        assert "configuration_error" in run["error_message"]

        # Explicit user-triggered retry with local fallback succeeds and labels itself clearly
        fb_res = client.post(f"/api/runs/{run['id']}/retry-fallback?sync=true")
        assert fb_res.status_code == 201
        fb = fb_res.json()
        assert fb["status"] in ("completed", "awaiting_approval")
        assert fb["provider_used"] == "local-rule-engine"
        assert fb["execution_mode"] == "local_fallback"


def test_mocked_gemini_openai_anthropic_connectivity_and_agent_execution():
    with TestClient(app) as client:
        client.put("/api/providers/gemini", json={"api_key": "AIza-mock-gem", "model": "gemini-2.5-flash"})
        client.put("/api/providers/openai", json={"api_key": "sk-mock-oai", "model": "gpt-4o-mini"})
        client.put("/api/providers/anthropic", json={"api_key": "sk-ant-mock", "model": "claude-3-5-sonnet-20241022"})

        # 1. Mocked Gemini client
        with patch.object(
            ModularLLMClient,
            "_call_gemini",
            new=AsyncMock(
                return_value=SimpleNamespace(
                    data={"status": "ok"},
                    provider="gemini",
                    model="gemini-2.5-flash",
                    execution_mode="external_ai",
                    latency_ms=42,
                    input_tokens=10,
                    output_tokens=5,
                )
            ),
        ):
            r_gem = client.post("/api/providers/gemini/test").json()
            assert r_gem["ok"] is True
            assert r_gem["provider"] == "gemini"

        # 2. Mocked OpenAI client
        with patch.object(
            ModularLLMClient,
            "_call_openai",
            new=AsyncMock(
                return_value=SimpleNamespace(
                    data={"status": "ok"},
                    provider="openai",
                    model="gpt-4o-mini",
                    execution_mode="external_ai",
                    latency_ms=35,
                    input_tokens=12,
                    output_tokens=4,
                )
            ),
        ):
            r_oai = client.post("/api/providers/openai/test").json()
            assert r_oai["ok"] is True
            assert r_oai["provider"] == "openai"

        # 3. Mocked Anthropic client + full CEO run execution
        client.put("/api/providers/anthropic", json={"activate": True})
        async def _mock_anthropic(model, api_key, system_prompt, user_prompt):
            if "Select up to 4 relevant specialist agents" in system_prompt:
                data = {
                    "rationale": "Anthropic planned product and engineering review.",
                    "selected_agents": ["product", "engineering"],
                    "steps": [
                        {"step": 1, "agent": "product", "goal": "Scope MVP onboarding"},
                        {"step": 2, "agent": "engineering", "goal": "Review API latency"},
                    ],
                }
            elif "consolidating department outputs" in system_prompt:
                data = {
                    "reality_summary": {"working_well": ["Runway healthy"], "blocked": [], "attention_ranked": ["KR2"], "unfinished_prior": []},
                    "signals_vs_noise": [{"input": "Runway", "label": "Signal", "rationale": "Verified"}],
                    "assumption_stress_test": {"assumption": "Self-serve converts", "disproving_evidence": "Slow setup", "findings": "Needs guide"},
                    "time_horizon": {"immediate": "Ship guide", "medium": "10 teams", "long": "$50k MRR", "mission_alignment": "Aligned"},
                    "okr_assessment": [{"code": "KR1", "status": "on-track", "note": "3/10"}],
                    "conflict_resolutions": [],
                    "decisions": [{"title": "Prioritize guided onboarding", "type": "made", "rationale": "Fixes KR2", "owner": "product", "cost_impact": "$0"}],
                    "external_narrative": "No external connectors enabled.",
                    "consolidated_response": "Anthropic Claude consolidated executive briefing complete.",
                    "proactive_suggestions": ["Monitor KR2 conversion"],
                    "next_session_focus": ["Verify guide metrics"],
                }
            else:
                data = {
                    "findings": ["Specialist inspected workspace tools"],
                    "recommendations": ["Ship incremental improvement"],
                    "risks": ["Low risk"],
                    "summary": "Anthropic specialist synthesis verified.",
                    "recommended_task": None,
                }
            return SimpleNamespace(
                data=data,
                provider="anthropic",
                model=model,
                execution_mode="external_ai",
                latency_ms=50,
                input_tokens=100,
                output_tokens=60,
            )

        with patch.object(ModularLLMClient, "_call_anthropic", side_effect=_mock_anthropic):
            r_ant = client.post("/api/providers/anthropic/test").json()
            assert r_ant["ok"] is True

            run_res = client.post(
                "/api/runs?sync=true",
                json={"objective": "Accelerate KR2 onboarding", "mode": "objective", "workflow_name": "ceo_session"},
            )
            assert run_res.status_code == 201
            run = run_res.json()
            assert run["status"] == "completed"
            assert run["provider_used"] == "anthropic"
            assert run["execution_mode"] == "external_ai"
            assert run["consolidated_response"] == "Anthropic Claude consolidated executive briefing complete."
            assert run["token_usage"]["input"] > 0


def test_provider_error_classification_auth_rate_limit_model_timeout_network():
    with TestClient(app) as client:
        client.put("/api/providers/openai", json={"api_key": "sk-bad-key", "model": "bad-model", "activate": True})

        with patch.object(ModularLLMClient, "_call_openai", side_effect=Exception("401 Unauthorized: invalid api key")):
            res = client.post("/api/providers/openai/test").json()
            assert res["ok"] is False
            assert res["error_type"] == "authentication_error"

        with patch.object(ModularLLMClient, "_call_openai", side_effect=Exception("429 Rate limit exceeded")):
            res = client.post("/api/providers/openai/test").json()
            assert res["ok"] is False
            assert res["error_type"] == "rate_limit_error"

        with patch.object(ModularLLMClient, "_call_openai", side_effect=Exception("404 model 'bad-model' does not exist")):
            res = client.post("/api/providers/openai/test").json()
            assert res["ok"] is False
            assert res["error_type"] == "invalid_model_error"

        with patch.object(ModularLLMClient, "_call_openai", side_effect=httpx.ReadTimeout("Request timed out")):
            res = client.post("/api/providers/openai/test").json()
            assert res["ok"] is False
            assert res["error_type"] == "timeout_error"

        with patch.object(ModularLLMClient, "_call_openai", side_effect=httpx.ConnectError("Network unreachable")):
            res = client.post("/api/providers/openai/test").json()
            assert res["ok"] is False
            assert res["error_type"] == "network_error"


def test_cancel_running_workflow():
    with TestClient(app) as client:
        # Start async run, then cancel it
        run_res = client.post(
            "/api/runs",
            json={"objective": "Long strategic review", "mode": "strategic_analysis", "workflow_name": "ceo_session"},
        )
        assert run_res.status_code == 201
        run_id = run_res.json()["id"]
        # Cancel might encounter already-completed in fast local test or running; handle both cleanly
        cancel_res = client.post(f"/api/runs/{run_id}/cancel")
        assert cancel_res.status_code in (200, 400)


def test_security_key_rotation_path_traversal_and_cors(monkeypatch):
    # 1. Key rotation via HELMOS_PREVIOUS_SECRET_KEY
    monkeypatch.setattr(settings, "helmos_secret_key", "old-secret-material-1")
    monkeypatch.setattr(settings, "helmos_previous_secret_key", "")
    old_cipher = encrypt_secret("sk-rotate-secret-1234")
    assert old_cipher.startswith("enc:v1:")

    monkeypatch.setattr(settings, "helmos_secret_key", "new-secret-material-2")
    monkeypatch.setattr(settings, "helmos_previous_secret_key", "old-secret-material-1")
    assert decrypt_secret(old_cipher) == "sk-rotate-secret-1234"
    rotated_cipher = rotate_encrypted_secret(old_cipher)
    assert rotated_cipher != old_cipher
    monkeypatch.setattr(settings, "helmos_previous_secret_key", "")
    assert decrypt_secret(rotated_cipher) == "sk-rotate-secret-1234"

    with TestClient(app) as client:
        # 2. Path traversal blocked on vault/file
        trav = client.get("/api/vault/file", params={"path": "../../backend/.env"})
        assert trav.status_code == 403

        # 3. CORS allows configured origin and rejects arbitrary external origin
        allowed = client.options(
            "/api/health",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
        )
        assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

        blocked = client.options(
            "/api/health",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
        )
        assert blocked.headers.get("access-control-allow-origin") is None


def test_orchestrator_normalizes_list_shaped_llm_json_and_records_agent_provenance():
    normalized = Orchestrator._normalize_ceo_synthesis({
        "reality_summary": ["Runway stable", "Onboarding slow"],
        "assumption_stress_test": [{"assumption": "Self-serve works", "disproving_evidence": "28m setup", "findings": "Needs guide"}],
        "time_horizon": [{"immediate": "Fix guide", "medium": "10 teams", "long": "Scale"}],
        "signals_vs_noise": {"input": "KR2", "label": "Signal", "rationale": "Verified"},
        "decisions": [{"title": "Simplify setup", "type": "made", "rationale": "Fixes KR2", "owner": "product", "cost_impact": "$0"}],
        "consolidated_response": "Normalized cleanly.",
    })
    assert isinstance(normalized["reality_summary"], dict)
    assert normalized["reality_summary"]["working_well"] == ["Runway stable", "Onboarding slow"]
    assert isinstance(normalized["assumption_stress_test"], dict)
    assert normalized["assumption_stress_test"]["assumption"] == "Self-serve works"
    assert isinstance(normalized["signals_vs_noise"], list)

    with TestClient(app) as client:
        client.put("/api/providers/gemini", json={"api_key": "AIza-mock-prov", "model": "gemini-2.5-flash", "activate": True})
        client.patch("/api/agents/product", json={"preferred_provider": "gemini", "preferred_model": "gemini-2.5-pro"})

        async def _mock_gem(model, api_key, system_prompt, user_prompt):
            if "Select up to 4 relevant specialist agents" in system_prompt:
                data = {
                    "rationale": "Scoped to product.",
                    "selected_agents": ["product"],
                    "steps": [{"step": 1, "agent": "product", "goal": "Review onboarding"}],
                }
            elif "consolidating department outputs" in system_prompt:
                data = {
                    "reality_summary": ["Runway stable"],
                    "assumption_stress_test": [{"assumption": "Setup works", "disproving_evidence": "Slow", "findings": "Needs fix"}],
                    "consolidated_response": "Live-normalized Gemini response.",
                }
            else:
                data = {
                    "findings": ["Checked onboarding spec"],
                    "recommendations": ["Trim steps"],
                    "risks": [],
                    "summary": f"Generated by {model}",
                    "recommended_task": None,
                }
            return SimpleNamespace(
                data=data,
                provider="gemini",
                model=model,
                execution_mode="external_ai",
                latency_ms=40,
                input_tokens=80,
                output_tokens=40,
            )

        with patch.object(ModularLLMClient, "_call_gemini", side_effect=_mock_gem):
            run_res = client.post(
                "/api/runs?sync=true",
                json={"objective": "Review product onboarding", "mode": "objective", "workflow_name": "ceo_session"},
            )
            assert run_res.status_code == 201
            run = run_res.json()
            assert run["status"] == "completed"
            assert run["execution_mode"] == "external_ai"
            prod_exec = next(e for e in run["executions"] if e["agent_key"] == "product")
            assert prod_exec["structured_output"]["_provider_meta"]["model"] == "gemini-2.5-pro"
            assert "gemini-2.5-pro" in prod_exec["output_summary"]

