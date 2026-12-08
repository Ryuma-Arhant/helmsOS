from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_secret, mask_secret
from app.db.models import ProviderConfig, Workspace


PROVIDER_CATALOG: dict[str, dict[str, Any]] = {
    "gemini": {
        "display_name": "Google Gemini",
        "description": "Google Gemini models via google-genai SDK with structured JSON output.",
        "models": ["gemini-2.5-flash", "gemini-2.0-flash"],
        "default_model": settings.default_gemini_model,
    },
    "openai": {
        "display_name": "OpenAI",
        "description": "OpenAI GPT / reasoning models or OpenAI-compatible custom endpoints.",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "o4-mini"],
        "default_model": settings.default_openai_model,
    },
    "anthropic": {
        "display_name": "Anthropic Claude",
        "description": "Anthropic Claude models via Messages API with JSON normalization.",
        "models": ["claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022", "claude-3-7-sonnet-20250219"],
        "default_model": settings.default_anthropic_model,
    },
    "local-rule-engine": {
        "display_name": "Local Rule Engine (Fallback)",
        "description": "Deterministic offline analysis engine grounded in workspace database state and tools. No external LLM calls.",
        "models": ["deterministic-company-engine-v1"],
        "default_model": "deterministic-company-engine-v1",
    },
}


class ProviderError(RuntimeError):
    def __init__(self, message: str, provider: str, error_type: str = "provider_error") -> None:
        super().__init__(message)
        self.provider = provider
        self.error_type = error_type


class ProviderConfigError(ProviderError):
    def __init__(self, message: str, provider: str) -> None:
        super().__init__(message, provider, "configuration_error")


class ProviderAuthError(ProviderError):
    def __init__(self, message: str, provider: str) -> None:
        super().__init__(message, provider, "authentication_error")


class ProviderRateLimitError(ProviderError):
    def __init__(self, message: str, provider: str) -> None:
        super().__init__(message, provider, "rate_limit_error")


class ProviderModelError(ProviderError):
    def __init__(self, message: str, provider: str) -> None:
        super().__init__(message, provider, "invalid_model_error")


class ProviderTimeoutError(ProviderError):
    def __init__(self, message: str, provider: str) -> None:
        super().__init__(message, provider, "timeout_error")


class ProviderNetworkError(ProviderError):
    def __init__(self, message: str, provider: str) -> None:
        super().__init__(message, provider, "network_error")


class ProviderResponseError(ProviderError):
    def __init__(self, message: str, provider: str) -> None:
        super().__init__(message, provider, "response_parse_error")


class ProviderServiceUnavailableError(ProviderError):
    def __init__(self, message: str, provider: str) -> None:
        super().__init__(message, provider, "service_unavailable_error")


@dataclass
class ResolvedProvider:
    provider: str
    model: str
    api_key: str
    base_url: str
    credential_source: str  # database | environment | none
    execution_mode: str     # external_ai | local_fallback


@dataclass
class LLMResult:
    data: dict[str, Any]
    provider: str
    model: str
    execution_mode: str
    latency_ms: int
    input_tokens: int = 0
    output_tokens: int = 0


def _env_key_for(provider_key: str) -> str:
    if provider_key == "gemini":
        return (settings.gemini_api_key or os.environ.get("GEMINI_API_KEY", "") or os.environ.get("GOOGLE_API_KEY", "")).strip()
    if provider_key == "openai":
        return (settings.openai_api_key or os.environ.get("OPENAI_API_KEY", "")).strip()
    if provider_key == "anthropic":
        return (settings.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY", "")).strip()
    return ""


def _default_model_for(provider_key: str) -> str:
    if provider_key == "gemini":
        return settings.default_gemini_model
    if provider_key == "openai":
        return settings.default_openai_model
    if provider_key == "anthropic":
        return settings.default_anthropic_model
    return "deterministic-company-engine-v1"


def get_provider_credentials(db: Session | None, workspace: Workspace, provider_key: str) -> tuple[str, str, str, str]:
    """Returns (api_key, model, base_url, credential_source) for a specific provider."""
    cfg: ProviderConfig | None = None
    if db is not None:
        cfg = (
            db.query(ProviderConfig)
            .filter(ProviderConfig.workspace_id == workspace.id, ProviderConfig.provider_key == provider_key)
            .first()
        )

    db_key = decrypt_secret(cfg.encrypted_api_key) if cfg and cfg.encrypted_api_key else ""
    legacy_key = ""
    if not db_key and workspace.ai_api_key and workspace.ai_provider == provider_key:
        legacy_key = decrypt_secret(workspace.ai_api_key)

    env_key = _env_key_for(provider_key)
    if db_key:
        api_key, source = db_key, "database"
    elif legacy_key:
        api_key, source = legacy_key, "database"
    elif env_key:
        api_key, source = env_key, "environment"
    else:
        api_key, source = "", "none"

    model = (
        (cfg.model if cfg and cfg.model else "")
        or (workspace.ai_model if workspace.ai_provider == provider_key and workspace.ai_model else "")
        or _default_model_for(provider_key)
    )
    base_url = (
        (cfg.base_url if cfg and cfg.base_url else "")
        or (workspace.ai_base_url if workspace.ai_provider == provider_key and workspace.ai_base_url else "")
        or (settings.openai_base_url if provider_key == "openai" else "")
    )
    return api_key, model, base_url, source


def resolve_provider(
    workspace: Workspace,
    db: Session | None = None,
    override_provider: str = "",
    override_model: str = "",
) -> ResolvedProvider:
    """
    Resolves active provider & credentials.
    If an explicit external provider is selected (gemini/openai/anthropic) without credentials,
    returns it with credential_source='none' so callers raise ProviderConfigError rather than silently falling back.
    """
    pref = (override_provider or workspace.ai_provider or settings.default_ai_provider or "auto").lower().strip()

    if pref == "local-rule-engine":
        return ResolvedProvider(
            provider="local-rule-engine",
            model="deterministic-company-engine-v1",
            api_key="",
            base_url="",
            credential_source="none",
            execution_mode="local_fallback",
        )

    if pref in ("gemini", "openai", "anthropic"):
        api_key, model, base_url, source = get_provider_credentials(db, workspace, pref)
        return ResolvedProvider(
            provider=pref,
            model=override_model or model,
            api_key=api_key,
            base_url=base_url,
            credential_source=source,
            execution_mode="external_ai",
        )

    # Auto mode: choose first configured external provider, otherwise transparent local-rule-engine
    for candidate in ("gemini", "openai", "anthropic"):
        api_key, model, base_url, source = get_provider_credentials(db, workspace, candidate)
        if api_key or (candidate == "openai" and base_url):
            return ResolvedProvider(
                provider=candidate,
                model=override_model or model,
                api_key=api_key,
                base_url=base_url,
                credential_source=source,
                execution_mode="external_ai",
            )

    return ResolvedProvider(
        provider="local-rule-engine",
        model="deterministic-company-engine-v1",
        api_key="",
        base_url="",
        credential_source="none",
        execution_mode="local_fallback",
    )


def list_provider_statuses(db: Session, workspace: Workspace) -> list[dict[str, Any]]:
    resolved = resolve_provider(workspace, db=db)
    out: list[dict[str, Any]] = []
    for key, meta in PROVIDER_CATALOG.items():
        cfg = (
            db.query(ProviderConfig)
            .filter(ProviderConfig.workspace_id == workspace.id, ProviderConfig.provider_key == key)
            .first()
        )
        api_key, model, base_url, source = get_provider_credentials(db, workspace, key)
        has_creds = True if key == "local-rule-engine" else bool(api_key or (key == "openai" and base_url))
        is_active = (workspace.ai_provider == key) or (workspace.ai_provider == "auto" and resolved.provider == key)
        out.append({
            "provider_key": key,
            "display_name": meta["display_name"],
            "description": meta["description"],
            "supported_models": meta["models"],
            "active_model": model,
            "base_url": base_url,
            "has_credentials": has_creds,
            "credential_source": source,
            "masked_api_key": mask_secret(api_key) if api_key else "",
            "is_active": is_active,
            "is_enabled": cfg.is_enabled if cfg else True,
            "last_tested_at": cfg.last_tested_at if cfg else None,
            "last_test_ok": cfg.last_test_ok if cfg else None,
            "last_error": cfg.last_error if cfg else "",
        })
    return out


def _extract_json_block(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        lines = raw.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        raw = raw[start : end + 1]
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("Model returned JSON that is not an object.")
    return parsed


def _classify_exception(provider: str, exc: Exception) -> ProviderError:
    if isinstance(exc, ProviderError):
        return exc

    msg = str(exc) or exc.__class__.__name__
    low = msg.lower()
    cls_name = exc.__class__.__name__.lower()

    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException)) or "timeout" in low or "timed out" in low:
        return ProviderTimeoutError(f"{provider} request timed out: {msg}", provider)

    if isinstance(exc, (httpx.ConnectError, httpx.NetworkError)) or "connection" in cls_name or "network" in low or "dns" in low:
        return ProviderNetworkError(f"{provider} network connection error: {msg}", provider)

    if "authentication" in cls_name or "401" in low or "403" in low or "invalid api key" in low or "api_key_invalid" in low or "permission_denied" in low or "unauthorized" in low:
        return ProviderAuthError(f"{provider} authentication failed: verify your API key.", provider)

    if "ratelimit" in cls_name or "429" in low or "rate limit" in low or "quota" in low or "resource_exhausted" in low:
        return ProviderRateLimitError(f"{provider} rate limit or quota exceeded: {msg}", provider)

    if "notfound" in cls_name or "404" in low or "model" in low and ("not found" in low or "invalid" in low or "does not exist" in low or "unsupported" in low):
        return ProviderModelError(f"{provider} rejected model identifier: {msg}", provider)

    if "503" in low or "unavailable" in low or "overloaded" in low or "502" in low or "504" in low:
        return ProviderServiceUnavailableError(f"{provider} service temporarily unavailable: {msg}", provider)

    if isinstance(exc, json.JSONDecodeError) or "json" in low:
        return ProviderResponseError(f"{provider} returned non-JSON or malformed response: {msg}", provider)

    return ProviderError(f"{provider} API error: {msg}", provider, "api_error")


class ModularLLMClient:
    """Provider-agnostic structured JSON completion client with explicit error typing and zero silent masking."""

    async def complete_json(
        self,
        workspace: Workspace,
        system_prompt: str,
        user_prompt: str,
        db: Session | None = None,
        override_provider: str = "",
        override_model: str = "",
        max_retries: int | None = None,
    ) -> LLMResult | None:
        resolved = resolve_provider(workspace, db=db, override_provider=override_provider, override_model=override_model)
        if resolved.provider == "local-rule-engine":
            return None

        if not resolved.api_key and not (resolved.provider == "openai" and resolved.base_url):
            raise ProviderConfigError(
                f"Provider '{resolved.provider}' is selected, but no API key is configured. "
                f"Add credentials in Settings -> AI Providers or backend/.env.",
                resolved.provider,
            )

        if not resolved.model:
            raise ProviderModelError(f"No model selected for provider '{resolved.provider}'.", resolved.provider)

        retries = max(1, max_retries if max_retries is not None else settings.max_retries_per_agent)
        last_err: ProviderError | None = None

        for attempt in range(retries):
            t0 = time.perf_counter()
            try:
                if resolved.provider == "openai":
                    res = await self._call_openai(resolved.model, resolved.api_key or "local", resolved.base_url, system_prompt, user_prompt)
                elif resolved.provider == "gemini":
                    res = await self._call_gemini(resolved.model, resolved.api_key, system_prompt, user_prompt)
                elif resolved.provider == "anthropic":
                    res = await self._call_anthropic(resolved.model, resolved.api_key, system_prompt, user_prompt)
                else:
                    raise ProviderConfigError(f"Unsupported provider '{resolved.provider}'.", resolved.provider)
                res.latency_ms = int((time.perf_counter() - t0) * 1000)
                return res
            except Exception as exc:
                last_err = _classify_exception(resolved.provider, exc)
                # Do not retry permanent configuration, auth, or invalid model errors
                if isinstance(last_err, (ProviderConfigError, ProviderAuthError, ProviderModelError)):
                    raise last_err
                if attempt + 1 < retries:
                    await asyncio.sleep(0.9 * (attempt + 1))

        assert last_err is not None
        raise last_err

    async def _call_openai(
        self,
        model: str,
        api_key: str,
        base_url: str,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResult:
        from openai import AsyncOpenAI

        kwargs: dict[str, Any] = {"api_key": api_key, "timeout": 35.0, "max_retries": 0}
        if base_url:
            kwargs["base_url"] = base_url
        client = AsyncOpenAI(**kwargs)
        resp = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt + "\n\nRespond ONLY with valid JSON."},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        content = resp.choices[0].message.content or "{}"
        usage = resp.usage
        return LLMResult(
            data=_extract_json_block(content),
            provider="openai",
            model=model,
            execution_mode="external_ai",
            latency_ms=0,
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        )

    async def _call_gemini(
        self,
        model: str,
        api_key: str,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResult:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        resp = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=model,
                contents=f"{system_prompt}\n\n{user_prompt}\n\nRespond ONLY with valid JSON.",
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            ),
            timeout=35.0,
        )
        content = resp.text or "{}"
        meta = getattr(resp, "usage_metadata", None)
        return LLMResult(
            data=_extract_json_block(content),
            provider="gemini",
            model=model,
            execution_mode="external_ai",
            latency_ms=0,
            input_tokens=int(getattr(meta, "prompt_token_count", 0) or 0),
            output_tokens=int(getattr(meta, "candidates_token_count", 0) or 0),
        )

    async def _call_anthropic(
        self,
        model: str,
        api_key: str,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResult:
        async with httpx.AsyncClient(timeout=35.0) as client:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": model,
                    "max_tokens": 2500,
                    "temperature": 0.2,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt + "\n\nRespond ONLY with valid JSON."}],
                },
            )
            if resp.status_code in (401, 403):
                raise ProviderAuthError(f"anthropic authentication failed ({resp.status_code}).", "anthropic")
            if resp.status_code == 429:
                raise ProviderRateLimitError("anthropic rate limit exceeded (429).", "anthropic")
            if resp.status_code in (400, 404):
                err_msg = resp.text[:200]
                if "model" in err_msg.lower():
                    raise ProviderModelError(f"anthropic rejected model '{model}': {err_msg}", "anthropic")
            resp.raise_for_status()
            body = resp.json()
            text = "".join(block.get("text", "") for block in body.get("content", []) if block.get("type") == "text")
            usage = body.get("usage", {})
            return LLMResult(
                data=_extract_json_block(text),
                provider="anthropic",
                model=model,
                execution_mode="external_ai",
                latency_ms=0,
                input_tokens=int(usage.get("input_tokens", 0) or 0),
                output_tokens=int(usage.get("output_tokens", 0) or 0),
            )


async def test_provider_connection(
    workspace: Workspace,
    db: Session | None = None,
    provider_key: str | None = None,
) -> dict[str, Any]:
    target = (provider_key or "").lower().strip()
    if not target:
        resolved = resolve_provider(workspace, db=db)
        target = resolved.provider
        model = resolved.model
    else:
        _, model, _, _ = get_provider_credentials(db, workspace, target)

    now = datetime.now(timezone.utc)
    if target == "local-rule-engine":
        result = {
            "ok": True,
            "provider": "local-rule-engine",
            "model": "deterministic-company-engine-v1",
            "latency_ms": 1,
            "message": "Deterministic local rule engine is ready (offline fallback mode; no external AI API calls).",
            "error_type": "",
            "tested_at": now,
        }
        _persist_provider_test(db, workspace.id, target, True, "", now)
        return result

    client = ModularLLMClient()
    t0 = time.perf_counter()
    try:
        res = await client.complete_json(
            workspace,
            "You are a connectivity verification responder.",
            'Respond with {"status": "ok"}',
            db=db,
            override_provider=target,
            override_model=model,
            max_retries=1,
        )
        latency = res.latency_ms if res else int((time.perf_counter() - t0) * 1000)
        _persist_provider_test(db, workspace.id, target, True, "", now)
        return {
            "ok": True,
            "provider": target,
            "model": res.model if res else model,
            "latency_ms": latency,
            "message": f"Verified live connectivity with {PROVIDER_CATALOG[target]['display_name']} ({model}) in {latency}ms.",
            "error_type": "",
            "tested_at": now,
        }
    except ProviderError as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        _persist_provider_test(db, workspace.id, target, False, str(exc), now)
        return {
            "ok": False,
            "provider": target,
            "model": model,
            "latency_ms": latency,
            "message": str(exc),
            "error_type": exc.error_type,
            "tested_at": now,
        }
    except Exception as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        classified = _classify_exception(target, exc)
        _persist_provider_test(db, workspace.id, target, False, str(classified), now)
        return {
            "ok": False,
            "provider": target,
            "model": model,
            "latency_ms": latency,
            "message": str(classified),
            "error_type": classified.error_type,
            "tested_at": now,
        }


def _persist_provider_test(
    db: Session | None,
    workspace_id: int,
    provider_key: str,
    ok: bool,
    error_msg: str,
    tested_at: datetime,
) -> None:
    if db is None:
        return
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
