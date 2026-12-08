"""Vendor layer: provider catalog, credentials, and one JSON-completion transport per LLM vendor."""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

import anthropic
import httpx
import httpx2
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_secret, mask_secret
from app.db.models import ProviderConfig, Workspace


LOCAL_ENGINE = "local-rule-engine"
LOCAL_ENGINE_MODEL = "deterministic-company-engine-v1"

# The only models HelmOS may call on Bedrock. Anything else is a configuration error.
BEDROCK_ALLOWED_MODELS: tuple[str, ...] = ("anthropic.claude-haiku-5-5",)

# Low-tier models only, on every provider. The single source of truth for which model may run where.
ALLOWED_MODELS: dict[str, tuple[str, ...]] = {
    "bedrock": BEDROCK_ALLOWED_MODELS,
    "anthropic": ("claude-haiku-5-5",),
    "openai": ("gpt-4o-mini",),
    "gemini": ("gemini-2.5-flash",),
}

REQUEST_TIMEOUT_SECONDS = 90.0
ANTHROPIC_MAX_TOKENS = 16000
JSON_INSTRUCTION = "\n\nRespond ONLY with valid JSON."

PROVIDER_CATALOG: dict[str, dict[str, Any]] = {
    "bedrock": {
        "display_name": "AWS Bedrock (Haiku-class)",
        "description": "Claude Haiku on AWS Bedrock via the Anthropic SDK. Only Haiku-class models are allowed.",
        "models": list(BEDROCK_ALLOWED_MODELS),
        "allowed_models": list(BEDROCK_ALLOWED_MODELS),
        "default_model": settings.default_bedrock_model,
    },
    "anthropic": {
        "display_name": "Anthropic Claude",
        "description": "Anthropic Claude models via the Anthropic SDK with JSON normalization.",
        "models": ["claude-haiku-5-5"],
        "allowed_models": list(ALLOWED_MODELS["anthropic"]),
        "default_model": settings.default_anthropic_model,
    },
    "openai": {
        "display_name": "OpenAI",
        "description": "OpenAI GPT / reasoning models or OpenAI-compatible custom endpoints.",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "o4-mini"],
        "allowed_models": list(ALLOWED_MODELS["openai"]),
        "default_model": settings.default_openai_model,
    },
    "gemini": {
        "display_name": "Google Gemini",
        "description": "Google Gemini models via google-genai SDK with structured JSON output.",
        "models": ["gemini-2.5-flash", "gemini-2.0-flash"],
        "allowed_models": list(ALLOWED_MODELS["gemini"]),
        "default_model": settings.default_gemini_model,
    },
    LOCAL_ENGINE: {
        "display_name": "Local Rule Engine (Fallback)",
        "description": "Deterministic offline analysis engine grounded in workspace database state and tools. No external LLM calls.",
        "models": [LOCAL_ENGINE_MODEL],
        "allowed_models": [],
        "default_model": LOCAL_ENGINE_MODEL,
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


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens)


@dataclass(frozen=True)
class Completion:
    data: dict[str, Any]
    usage: Usage
    stop_reason: str = ""


Transport = Callable[[str, str], Awaitable[Completion]]


def model_rejection(provider_key: str, model: str) -> str:
    """Why `model` may not run on `provider_key`, or "" when it may."""
    allowed = ALLOWED_MODELS.get(provider_key)
    if allowed is not None and model not in allowed:
        label = "Bedrock" if provider_key == "bedrock" else provider_key
        return (
            f"Only Haiku-class models are allowed on {label}: '{model}' is not permitted. "
            f"Allowed: {', '.join(allowed)}."
        )
    return ""


@dataclass(frozen=True)
class ProviderSettings:
    """Resolved configuration for one vendor: what a transport needs to make a call."""

    key: str
    model: str
    api_key: str
    base_url: str
    region: str
    credential_source: str  # database | environment | none

    def configuration_error(self) -> ProviderConfigError | None:
        if self.key not in PROVIDER_CATALOG or self.key == LOCAL_ENGINE:
            return ProviderConfigError(f"Provider '{self.key}' is not an LLM vendor.", self.key)
        if not self.model:
            return ProviderConfigError(f"No model selected for provider '{self.key}'.", self.key)
        rejection = model_rejection(self.key, self.model)
        if rejection:
            return ProviderConfigError(rejection, self.key)
        if self.key == "bedrock" and not self.api_key:
            return ProviderConfigError(
                "AWS Bedrock is selected but no Bedrock API key is configured. "
                "Set AWS_BEARER_TOKEN_BEDROCK in backend/.env or add the key in Settings -> AI Providers.",
                self.key,
            )
        if self.key == "bedrock" and not self.region:
            return ProviderConfigError("AWS Bedrock needs a region (AWS_REGION or Settings -> AI Providers).", self.key)
        if not self.api_key and not (self.key == "openai" and self.base_url):
            return ProviderConfigError(
                f"Provider '{self.key}' is selected, but no API key is configured. "
                f"Add credentials in Settings -> AI Providers or backend/.env.",
                self.key,
            )
        return None


def _env_key_for(provider_key: str) -> str:
    if provider_key == "bedrock":
        return (settings.bedrock_api_key or os.environ.get("AWS_BEARER_TOKEN_BEDROCK", "")).strip()
    if provider_key == "gemini":
        return (settings.gemini_api_key or os.environ.get("GEMINI_API_KEY", "") or os.environ.get("GOOGLE_API_KEY", "")).strip()
    if provider_key == "openai":
        return (settings.openai_api_key or os.environ.get("OPENAI_API_KEY", "")).strip()
    if provider_key == "anthropic":
        return (settings.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY", "")).strip()
    return ""


def active_provider_key(workspace: Workspace) -> str:
    return workspace.ai_provider if workspace.ai_provider in PROVIDER_CATALOG else settings.default_ai_provider


def _provider_config(db: Session, workspace_id: int, provider_key: str) -> ProviderConfig | None:
    return (
        db.query(ProviderConfig)
        .filter(ProviderConfig.workspace_id == workspace_id, ProviderConfig.provider_key == provider_key)
        .first()
    )


def resolve_provider_settings(
    db: Session,
    workspace: Workspace,
    provider_key: str = "",
    model_override: str = "",
) -> ProviderSettings:
    key = (provider_key or active_provider_key(workspace)).lower().strip()
    if key == LOCAL_ENGINE:
        return ProviderSettings(LOCAL_ENGINE, LOCAL_ENGINE_MODEL, "", "", "", "none")

    cfg = _provider_config(db, workspace.id, key)
    is_workspace_provider = workspace.ai_provider == key
    db_key = decrypt_secret(cfg.encrypted_api_key) if cfg and cfg.encrypted_api_key else ""
    legacy_key = decrypt_secret(workspace.ai_api_key) if not db_key and is_workspace_provider and workspace.ai_api_key else ""
    env_key = _env_key_for(key)
    if db_key or legacy_key:
        api_key, source = db_key or legacy_key, "database"
    elif env_key:
        api_key, source = env_key, "environment"
    else:
        api_key, source = "", "none"

    default_model = PROVIDER_CATALOG[key]["default_model"] if key in PROVIDER_CATALOG else ""
    model = (
        model_override
        or (cfg.model if cfg and cfg.model else "")
        or (workspace.ai_model if is_workspace_provider and workspace.ai_model else "")
        or default_model
    )
    base_url = (
        (cfg.base_url if cfg and cfg.base_url else "")
        or (workspace.ai_base_url if is_workspace_provider and workspace.ai_base_url else "")
        or (settings.openai_base_url if key == "openai" else "")
    )
    region = ((cfg.region if cfg else "") or settings.aws_region) if key == "bedrock" else ""
    return ProviderSettings(key, model, api_key, base_url, region, source)


def list_provider_statuses(db: Session, workspace: Workspace) -> list[dict[str, Any]]:
    active = active_provider_key(workspace)
    out: list[dict[str, Any]] = []
    for key, meta in PROVIDER_CATALOG.items():
        cfg = _provider_config(db, workspace.id, key)
        resolved = resolve_provider_settings(db, workspace, key)
        has_creds = key == LOCAL_ENGINE or bool(resolved.api_key or (key == "openai" and resolved.base_url))
        out.append({
            "provider_key": key,
            "display_name": meta["display_name"],
            "description": meta["description"],
            "supported_models": meta["models"],
            "allowed_models": meta["allowed_models"],
            "active_model": resolved.model,
            "base_url": resolved.base_url,
            "region": resolved.region or None,
            "has_credentials": has_creds,
            "credential_source": resolved.credential_source,
            "masked_api_key": mask_secret(resolved.api_key) if resolved.api_key else "",
            "is_active": key == active,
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


def classify_exception(provider: str, exc: Exception) -> ProviderError:
    """Maps errors from the OpenAI and Gemini SDKs, which raise untyped failures, onto ProviderError."""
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

    if isinstance(exc, (json.JSONDecodeError, ValueError)) or "json" in low:
        return ProviderResponseError(f"{provider} returned non-JSON or malformed response: {msg}", provider)

    return ProviderError(f"{provider} API error: {msg}", provider, "api_error")


def _classify_anthropic_error(provider: str, model: str, exc: anthropic.APIError) -> ProviderError:
    """Maps the Anthropic SDK's typed exceptions (direct API and Bedrock) onto ProviderError, most specific first."""
    detail = getattr(exc, "message", "") or str(exc)
    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return ProviderAuthError(f"{provider} authentication failed ({exc.status_code}): verify the API key and model access. {detail}", provider)
    if isinstance(exc, anthropic.NotFoundError):
        return ProviderModelError(f"{provider} rejected model '{model}': {detail}", provider)
    if isinstance(exc, anthropic.RateLimitError):
        return ProviderRateLimitError(f"{provider} rate limit or quota exceeded: {detail}", provider)
    if isinstance(exc, anthropic.APITimeoutError):
        return ProviderTimeoutError(f"{provider} request timed out.", provider)
    if isinstance(exc, anthropic.APIConnectionError):
        return ProviderNetworkError(f"{provider} network connection error: {detail}", provider)
    if isinstance(exc, anthropic.APIStatusError):
        if exc.status_code >= 500:
            return ProviderServiceUnavailableError(f"{provider} service temporarily unavailable ({exc.status_code}): {detail}", provider)
        if "model" in detail.lower():
            return ProviderModelError(f"{provider} rejected model '{model}': {detail}", provider)
        return ProviderError(f"{provider} API error ({exc.status_code}): {detail}", provider, "api_error")
    return ProviderError(f"{provider} API error: {detail}", provider, "api_error")


async def _anthropic_messages(client: Any, provider: str, model: str, system_prompt: str, user_prompt: str) -> Completion:
    try:
        resp = await client.messages.create(
            model=model,
            max_tokens=ANTHROPIC_MAX_TOKENS,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt + JSON_INSTRUCTION}],
            output_config={"effort": "low"},
        )
    except anthropic.APIError as exc:
        raise _classify_anthropic_error(provider, model, exc) from exc

    if resp.stop_reason == "refusal":
        raise ProviderResponseError(f"{provider} model '{model}' refused the request.", provider)
    if resp.stop_reason == "max_tokens":
        raise ProviderResponseError(f"{provider} model '{model}' hit max_tokens before finishing its JSON answer.", provider)
    text = "".join(block.text for block in resp.content if block.type == "text")
    try:
        data = _extract_json_block(text)
    except ValueError as exc:
        raise ProviderResponseError(f"{provider} returned non-JSON or malformed response: {exc}", provider) from exc
    usage = Usage(int(resp.usage.input_tokens or 0), int(resp.usage.output_tokens or 0))
    return Completion(data=data, usage=usage, stop_reason=str(resp.stop_reason or ""))


async def _call_openai(model: str, api_key: str, base_url: str, system_prompt: str, user_prompt: str) -> Completion:
    from openai import AsyncOpenAI

    kwargs: dict[str, Any] = {"api_key": api_key, "timeout": 35.0, "max_retries": 0}
    if base_url:
        kwargs["base_url"] = base_url
    client = AsyncOpenAI(**kwargs)
    resp = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt + JSON_INSTRUCTION},
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )
    content = resp.choices[0].message.content or "{}"
    usage = resp.usage
    return Completion(
        data=_extract_json_block(content),
        usage=Usage(int(getattr(usage, "prompt_tokens", 0) or 0), int(getattr(usage, "completion_tokens", 0) or 0)),
        stop_reason=str(resp.choices[0].finish_reason or ""),
    )


async def _call_gemini(model: str, api_key: str, system_prompt: str, user_prompt: str) -> Completion:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    resp = await asyncio.wait_for(
        client.aio.models.generate_content(
            model=model,
            contents=f"{system_prompt}\n\n{user_prompt}{JSON_INSTRUCTION}",
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.2,
            ),
        ),
        timeout=35.0,
    )
    content = resp.text or "{}"
    meta = getattr(resp, "usage_metadata", None)
    return Completion(
        data=_extract_json_block(content),
        usage=Usage(int(getattr(meta, "prompt_token_count", 0) or 0), int(getattr(meta, "candidates_token_count", 0) or 0)),
    )


def build_transport(cfg: ProviderSettings, http_client: httpx2.AsyncClient | None = None) -> Transport:
    """Builds the vendor's SDK client once; the returned transport reuses it for every call.

    `http_client` lets tests drive the Anthropic-family SDKs against a mock transport.
    """
    if cfg.key == "bedrock":
        client = anthropic.AsyncAnthropicBedrockMantle(
            api_key=cfg.api_key,
            aws_region=cfg.region,
            timeout=REQUEST_TIMEOUT_SECONDS,
            max_retries=0,
            http_client=http_client,
        )
        return partial(_anthropic_messages, client, "bedrock", cfg.model)
    if cfg.key == "anthropic":
        client = anthropic.AsyncAnthropic(
            api_key=cfg.api_key,
            timeout=REQUEST_TIMEOUT_SECONDS,
            max_retries=0,
            http_client=http_client,
        )
        return partial(_anthropic_messages, client, "anthropic", cfg.model)
    if cfg.key == "openai":
        return partial(_call_openai, cfg.model, cfg.api_key or "local", cfg.base_url)
    if cfg.key == "gemini":
        return partial(_call_gemini, cfg.model, cfg.api_key)
    raise ProviderConfigError(f"Unsupported provider '{cfg.key}'.", cfg.key)
