"""One real Claude Haiku call on AWS Bedrock through HelmOS's own transport.

Usage (from backend/):  .venv/Scripts/python.exe scripts/bedrock_smoke.py
Reads AWS_BEARER_TOKEN_BEDROCK and AWS_REGION from the environment or backend/.env.
Prints model, stop reason, token usage and the parsed JSON. Never prints the key. Exits 1 on failure.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.services.llm_provider import ProviderError, ProviderSettings, build_transport  # noqa: E402


async def main() -> int:
    cfg = ProviderSettings(
        key="bedrock",
        model=settings.default_bedrock_model,
        api_key=settings.bedrock_api_key.strip(),
        base_url="",
        region=settings.aws_region,
        credential_source="environment" if settings.bedrock_api_key else "none",
    )
    print(f"provider: bedrock  region: {cfg.region}  model: {cfg.model}  key present: {bool(cfg.api_key)}")
    error = cfg.configuration_error()
    if error:
        print(f"FAIL [{error.error_type}] {error}")
        return 1
    try:
        completion = await build_transport(cfg)(
            "You are a connectivity check. Reply with a JSON object only.",
            'Return {"status": "ok", "model_family": "<your model family>"}.',
        )
    except ProviderError as exc:
        print(f"FAIL [{exc.error_type}] {exc}")
        return 1
    print(f"stop_reason: {completion.stop_reason}")
    print(f"usage: input_tokens={completion.usage.input_tokens} output_tokens={completion.usage.output_tokens}")
    print(f"json: {json.dumps(completion.data)}")
    ok = completion.data.get("status") == "ok"
    print("PASS" if ok else "FAIL: response JSON lacks status=ok")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
