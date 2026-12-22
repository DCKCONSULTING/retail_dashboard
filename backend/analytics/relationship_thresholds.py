from __future__ import annotations

import os
from dataclasses import dataclass


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class RelationshipValidationThresholds:
    min_auto_confirm_coverage: float = 0.95
    min_auto_confirm_overlap: float = 0.80
    min_auto_confirm_score: float = 0.82
    min_keep_suggested_overlap: float = 0.05
    min_keep_suggested_coverage: float = 0.10
    unique_ratio_threshold: float = 0.98
    shared_dimension_max_confirm_score: float = 0.70


def get_relationship_thresholds() -> RelationshipValidationThresholds:
    return RelationshipValidationThresholds(
        min_auto_confirm_coverage=_env_float(
            "REL_AUTO_CONFIRM_COVERAGE", 0.95
        ),
        min_auto_confirm_overlap=_env_float("REL_AUTO_CONFIRM_OVERLAP", 0.80),
        min_auto_confirm_score=_env_float("REL_AUTO_CONFIRM_SCORE", 0.82),
        min_keep_suggested_overlap=_env_float(
            "REL_KEEP_SUGGESTED_OVERLAP", 0.05
        ),
        min_keep_suggested_coverage=_env_float(
            "REL_KEEP_SUGGESTED_COVERAGE", 0.10
        ),
        unique_ratio_threshold=_env_float("REL_UNIQUE_RATIO", 0.98),
        shared_dimension_max_confirm_score=_env_float(
            "REL_SHARED_DIM_MAX_CONFIRM", 0.70
        ),
    )
