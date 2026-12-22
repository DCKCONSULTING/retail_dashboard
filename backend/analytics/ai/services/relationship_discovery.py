from __future__ import annotations

from collections import Counter
from typing import Any

from django.utils import timezone as dj_timezone

from analytics.ai.services.schema_inference import normalize_column_name
from analytics.models import DataRow, Dataset, DatasetColumn, DatasetRelationship

GENERIC_COLUMNS = {
    "",
    "name",
    "date",
    "description",
    "notes",
    "created_at",
    "updated_at",
    "timestamp",
    "status",
    "type",
    "category",
}


COMPATIBLE_TYPES = {
    ("integer", "integer"),
    ("integer", "float"),
    ("float", "integer"),
    ("float", "float"),
    ("string", "string"),
    ("boolean", "boolean"),
    ("datetime", "datetime"),
    ("datetime", "string"),
    ("string", "datetime"),
}


def _column_map(dataset: Dataset) -> dict[str, DatasetColumn]:
    return {c.normalized_name: c for c in dataset.columns.all() if c.normalized_name}


def _original_column_map(dataset: Dataset) -> dict[str, DatasetColumn]:
    return {c.original_name: c for c in dataset.columns.all() if c.original_name}


def _values_for_column(dataset: Dataset, original_name: str) -> list[Any]:
    values: list[Any] = []
    for row in DataRow.objects.filter(dataset=dataset).iterator(chunk_size=500):
        raw = row.data.get(original_name)
        if raw is None:
            for key, value in row.data.items():
                if str(key).lower() == original_name.lower():
                    raw = value
                    break
        values.append(raw)
    return values


def _stats(values: list[Any]) -> dict[str, Any]:
    total = len(values)
    non_null = [v for v in values if v is not None and v != ""]
    distinct = set(map(str, non_null))
    counts = Counter(map(str, non_null))
    unique = len(counts) == len(non_null) and len(non_null) > 0
    return {
        "total": total,
        "non_null_count": len(non_null),
        "null_pct": (1 - (len(non_null) / total)) if total else 1.0,
        "distinct_count": len(distinct),
        "is_unique": unique,
        "values": non_null,
        "distinct": distinct,
    }


def _types_compatible(a: str, b: str) -> bool:
    left = (a or "string").lower()
    right = (b or "string").lower()
    if left == right:
        return True
    return (left, right) in COMPATIBLE_TYPES


def _overlap_ratio(source_distinct: set[str], target_distinct: set[str]) -> float:
    if not source_distinct or not target_distinct:
        return 0.0
    inter = source_distinct & target_distinct
    denom = min(len(source_distinct), len(target_distinct))
    return len(inter) / denom if denom else 0.0


def _detect_cardinality(source_stats: dict, target_stats: dict, overlap: float) -> str:
    if overlap < 0.05:
        return DatasetRelationship.Cardinality.UNKNOWN
    if source_stats["is_unique"] and target_stats["is_unique"]:
        return DatasetRelationship.Cardinality.ONE_TO_ONE
    if source_stats["is_unique"] and not target_stats["is_unique"]:
        return DatasetRelationship.Cardinality.ONE_TO_MANY
    if not source_stats["is_unique"] and target_stats["is_unique"]:
        return DatasetRelationship.Cardinality.MANY_TO_ONE
    return DatasetRelationship.Cardinality.MANY_TO_MANY


def score_column_pair(
    *,
    source: Dataset,
    target: Dataset,
    source_col: DatasetColumn,
    target_col: DatasetColumn,
) -> dict[str, Any] | None:
    # Case-sensitive exact equality drives auto-confirm; normalized is inferred only.
    exact_name = source_col.original_name == target_col.original_name
    normalized_match = (
        source_col.normalized_name
        and source_col.normalized_name == target_col.normalized_name
    )
    if not exact_name and not normalized_match:
        return None
    if source_col.normalized_name in GENERIC_COLUMNS and not exact_name:
        return None

    type_ok = _types_compatible(source_col.inferred_type, target_col.inferred_type)
    source_values = _values_for_column(source, source_col.original_name)
    target_values = _values_for_column(target, target_col.original_name)
    source_stats = _stats(source_values)
    target_stats = _stats(target_values)
    overlap = _overlap_ratio(source_stats["distinct"], target_stats["distinct"])
    cardinality = _detect_cardinality(source_stats, target_stats, overlap)

    score = 0.18
    evidence: dict[str, Any] = {
        "exact_name_match": exact_name,
        "normalized_name_match": normalized_match,
        "source_type": source_col.inferred_type,
        "target_type": target_col.inferred_type,
        "types_compatible": type_ok,
        "source_distinct_count": source_stats["distinct_count"],
        "target_distinct_count": target_stats["distinct_count"],
        "source_null_pct": round(source_stats["null_pct"], 4),
        "target_null_pct": round(target_stats["null_pct"], 4),
        "value_overlap": round(overlap, 4),
        "target_unique": target_stats["is_unique"],
        "source_unique": source_stats["is_unique"],
        "possible_pk_fk": bool(target_stats["is_unique"] and overlap >= 0.4),
        "warnings": [],
    }

    if exact_name:
        score = 1.0
        if overlap < 1.0:
            evidence["warnings"].append(
                "Confirmed by exact column name. Data validation detected "
                "incomplete value overlap."
            )
    elif normalized_match:
        score += 0.18

    if type_ok:
        score += 0.0 if exact_name else 0.12
    else:
        if not exact_name:
            score -= 0.25
        evidence["warnings"].append("Incompatible inferred data types.")

    if not exact_name:
        score += min(0.28, overlap * 0.28)

    if target_stats["is_unique"]:
        if not exact_name:
            score += 0.12
    else:
        evidence["warnings"].append("Target column has duplicate keys.")

    if source_stats["null_pct"] > 0.35 or target_stats["null_pct"] > 0.35:
        if not exact_name:
            score -= 0.08
        evidence["warnings"].append("High null percentage on join columns.")

    if overlap < 0.15 and not exact_name:
        score -= 0.1
        evidence["warnings"].append("Low matching-value coverage.")

    relationship_type = DatasetRelationship.RelationshipType.POSSIBLE_JOIN
    if source_col.normalized_name in {"category", "region", "status", "type"}:
        relationship_type = DatasetRelationship.RelationshipType.SHARED_DIMENSION
        if not exact_name:
            score = min(score, 0.62)
        evidence["warnings"].append(
            "Column looks like a shared dimension rather than a strict foreign key."
        )
    elif evidence["possible_pk_fk"] and type_ok and overlap >= 0.5:
        relationship_type = DatasetRelationship.RelationshipType.FOREIGN_KEY

    if exact_name:
        confidence = 1.0
    else:
        confidence = max(0.0, min(0.98, score))
        if confidence < 0.35:
            return None

    return {
        "source_column": source_col.original_name,
        "target_column": target_col.original_name,
        "confidence": confidence,
        "relationship_type": relationship_type,
        "cardinality": cardinality,
        "discovery_evidence": evidence,
        "exact_name_match": exact_name,
        "column_pairs": [
            {
                "source_column": source_col.original_name,
                "target_column": target_col.original_name,
            }
        ],
    }


def _upsert_scored_relationship(
    user,
    source: Dataset,
    target: Dataset,
    scored: dict[str, Any],
) -> DatasetRelationship | None:
    existing = DatasetRelationship.objects.filter(
        user=user,
        source_dataset=source,
        source_column=scored["source_column"],
        target_dataset=target,
        target_column=scored["target_column"],
    ).first()

    if existing is None:
        existing = DatasetRelationship.objects.filter(
            user=user,
            source_dataset=target,
            source_column=scored["target_column"],
            target_dataset=source,
            target_column=scored["source_column"],
        ).first()

    exact = bool(scored.get("exact_name_match"))

    if existing is None:
        return DatasetRelationship.objects.create(
            user=user,
            source_dataset=source,
            source_column=scored["source_column"],
            target_dataset=target,
            target_column=scored["target_column"],
            column_pairs=scored["column_pairs"],
            relationship_type=scored["relationship_type"],
            cardinality=scored["cardinality"],
            join_type=DatasetRelationship.JoinType.LEFT,
            confidence=1.0 if exact else scored["confidence"],
            ai_confidence=scored["confidence"],
            discovery_method=(
                DatasetRelationship.DiscoveryMethod.EXACT_NAME_MATCH
                if exact
                else DatasetRelationship.DiscoveryMethod.HEURISTIC
            ),
            discovery_evidence=scored["discovery_evidence"],
            validation_status=(
                DatasetRelationship.ValidationStatus.CONFIRMED
                if exact
                else DatasetRelationship.ValidationStatus.SUGGESTED
            ),
            validation_method=(
                DatasetRelationship.DiscoveryMethod.EXACT_NAME_MATCH if exact else ""
            ),
            validation_timestamp=dj_timezone.now() if exact else None,
            auto_confirmed=exact,
            confirmation_source="exact_column_name_match" if exact else "",
            review_reason=(
                "Auto-confirmed by exact column name match." if exact else ""
            ),
            enabled=True,
            manually_modified=False,
        )

    # Never destroy user modifications / confirmations / rejections.
    if existing.manually_modified or existing.validation_status in {
        DatasetRelationship.ValidationStatus.REJECTED,
        DatasetRelationship.ValidationStatus.DISABLED,
        DatasetRelationship.ValidationStatus.MANUALLY_CREATED,
    }:
        existing.discovery_evidence = {
            **(existing.discovery_evidence or {}),
            "latest_discovery": scored["discovery_evidence"],
        }
        existing.ai_confidence = scored["confidence"]
        existing.save(
            update_fields=["discovery_evidence", "ai_confidence", "updated_at"]
        )
        return existing

    existing.discovery_evidence = {
        **(existing.discovery_evidence or {}),
        "latest_discovery": scored["discovery_evidence"],
    }
    existing.ai_confidence = scored["confidence"]
    existing.cardinality = scored["cardinality"]
    existing.relationship_type = scored["relationship_type"]
    existing.column_pairs = scored["column_pairs"]

    if exact:
        existing.confidence = 1.0
        existing.discovery_method = (
            DatasetRelationship.DiscoveryMethod.EXACT_NAME_MATCH
        )
        existing.validation_status = DatasetRelationship.ValidationStatus.CONFIRMED
        existing.validation_method = (
            DatasetRelationship.DiscoveryMethod.EXACT_NAME_MATCH
        )
        existing.validation_timestamp = dj_timezone.now()
        existing.auto_confirmed = True
        existing.confirmation_source = "exact_column_name_match"
        existing.review_reason = "Auto-confirmed by exact column name match."
        existing.enabled = True
    elif existing.validation_status in {
        DatasetRelationship.ValidationStatus.SUGGESTED,
        DatasetRelationship.ValidationStatus.INFERRED,
    }:
        existing.confidence = scored["confidence"]
        existing.discovery_method = DatasetRelationship.DiscoveryMethod.HEURISTIC
        existing.validation_status = DatasetRelationship.ValidationStatus.SUGGESTED
        existing.auto_confirmed = False

    existing.save()
    return existing


def discover_heuristic_relationships(user) -> list[DatasetRelationship]:
    """Score column pairs across datasets and upsert suggestions/exact confirms."""
    datasets = list(Dataset.objects.filter(user=user).prefetch_related("columns"))
    upserted: list[DatasetRelationship] = []
    seen_pairs: set[tuple[int, str, int, str]] = set()

    for i, source in enumerate(datasets):
        source_exact = _original_column_map(source)
        source_norm = _column_map(source)
        for target in datasets[i + 1 :]:
            target_exact = _original_column_map(target)
            target_norm = _column_map(target)

            # Path 1: exact original column names → auto-confirm.
            for name in set(source_exact) & set(target_exact):
                key = (source.id, name, target.id, name)
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)
                scored = score_column_pair(
                    source=source,
                    target=target,
                    source_col=source_exact[name],
                    target_col=target_exact[name],
                )
                if not scored:
                    continue
                obj = _upsert_scored_relationship(user, source, target, scored)
                if obj:
                    upserted.append(obj)

            # Path 2: inferred normalized matches (not exact original names).
            shared = set(source_norm) & set(target_norm)
            for key_name in shared:
                source_col = source_norm[key_name]
                target_col = target_norm[key_name]
                if source_col.original_name == target_col.original_name:
                    continue
                pair_key = (
                    source.id,
                    source_col.original_name,
                    target.id,
                    target_col.original_name,
                )
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)
                scored = score_column_pair(
                    source=source,
                    target=target,
                    source_col=source_col,
                    target_col=target_col,
                )
                if not scored:
                    continue
                obj = _upsert_scored_relationship(user, source, target, scored)
                if obj:
                    upserted.append(obj)

    return upserted


def normalize_pair_name(name: str) -> str:
    return normalize_column_name(name)
