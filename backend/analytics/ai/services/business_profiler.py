from __future__ import annotations

from pathlib import Path

from analytics.ai.providers import AIProvider, get_ai_provider
from analytics.ai.schemas.discovery_schema import (
    BUSINESS_CONTEXT_JSON_SCHEMA,
    BusinessContextSchema,
)

PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "v1_business_profiler.txt"


def analyze_business_profile(
    profile_payload: dict,
    provider: AIProvider | None = None,
) -> dict:
    provider = provider or get_ai_provider()
    template = PROMPT_PATH.read_text(encoding="utf-8")
    prompt = template.format(profile_json=profile_payload)
    raw = provider.generate_json(
        prompt=prompt,
        schema=BUSINESS_CONTEXT_JSON_SCHEMA,
        system_instruction=(
            "Produce business understanding suggestions only. "
            "Do not invent datasets or claim data exists."
        ),
    )
    validated = BusinessContextSchema.model_validate(raw)
    return validated.model_dump()
