from __future__ import annotations

from pathlib import Path

from analytics.ai.providers import AIProvider, get_ai_provider
from analytics.ai.schemas.discovery_schema import (
    DISCOVERY_JSON_SCHEMA,
    DiscoveryResultSchema,
)

PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "v1_data_discovery.txt"


def discover_datasets(
    *,
    profile_payload: dict,
    sibling_datasets: list[dict],
    inspection_payload: dict,
    provider: AIProvider | None = None,
) -> dict:
    provider = provider or get_ai_provider()
    template = PROMPT_PATH.read_text(encoding="utf-8")
    prompt = template.format(
        profile_json=profile_payload,
        sibling_json=sibling_datasets,
        inspection_json=inspection_payload,
    )
    raw = provider.generate_json(
        prompt=prompt,
        schema=DISCOVERY_JSON_SCHEMA,
        system_instruction=(
            "Classify uploaded workbook contents dynamically. "
            "Never invent mandatory ERP domains or empty datasets."
        ),
    )
    validated = DiscoveryResultSchema.model_validate(raw)
    return validated.model_dump()
