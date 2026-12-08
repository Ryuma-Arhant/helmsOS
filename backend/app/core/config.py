from __future__ import annotations

import os
from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]  # D:\Skill\ceo-agent-workflow\backend
BASE_DIR = BACKEND_DIR.parent                      # D:\Skill\ceo-agent-workflow
DEFAULT_DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "HelmOS"
    app_version: str = "2.0.0"
    app_env: str = "development"  # development | production | test
    debug: bool = True
    host: str = "127.0.0.1"
    port: int = 8000
    api_prefix: str = "/api"

    # Storage & Database (an empty database_url means data_dir/helmos.db)
    data_dir: Path = DEFAULT_DATA_DIR
    database_url: str = ""

    # AI Provider Selection: bedrock | anthropic | openai | gemini | local-rule-engine
    default_ai_provider: str = "bedrock"

    # AWS Bedrock (Haiku-class models only; see BEDROCK_ALLOWED_MODELS)
    bedrock_api_key: str = Field(default="", validation_alias=AliasChoices("AWS_BEARER_TOKEN_BEDROCK", "BEDROCK_API_KEY"))
    aws_region: str = Field(default="us-east-1", validation_alias=AliasChoices("AWS_REGION", "AWS_DEFAULT_REGION"))
    default_bedrock_model: str = "anthropic.claude-haiku-5-5"

    # Google Gemini
    gemini_api_key: str = ""
    default_gemini_model: str = "gemini-2.5-flash"

    # OpenAI / Compatible
    openai_api_key: str = ""
    default_openai_model: str = "gpt-4o-mini"
    openai_base_url: str = ""

    # Anthropic Claude
    anthropic_api_key: str = ""
    default_anthropic_model: str = "claude-haiku-5-5"

    # Orchestration Guardrails
    max_agent_calls_per_run: int = 6
    max_recursion_depth: int = 1
    max_run_duration_seconds: int = 120
    max_retries_per_agent: int = 2
    max_token_budget_per_run: int = 24000
    expense_approval_threshold_usd: float = 500.0

    # Security
    helmos_secret_key: str = ""
    helmos_previous_secret_key: str = ""
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    @field_validator("default_ai_provider")
    @classmethod
    def _no_auto_provider(cls, value: str) -> str:
        # "auto" picked whichever provider had a key, falling back silently; it is gone.
        value = value.strip().lower()
        return "bedrock" if value in ("", "auto") else value


settings = Settings()
os.makedirs(settings.data_dir, exist_ok=True)
if not settings.database_url:
    settings.database_url = f"sqlite:///{(settings.data_dir / 'helmos.db').as_posix()}"
