from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from django.db import transaction
from django.utils import timezone as dj_timezone

from analytics.models import DataRow, Dataset, DatasetColumn, DatasetRelationship
from analytics.relationship_thresholds import get_relationship_thresholds

IDENTIFIER_RE = re.compile(
    r"(^id$|_id$|id_|uuid|guid|sku|code$|_code$|customer_id|product_id|sale_id)",
    re.I,
)
SHARED_DIM_RE = re.compile(
    r"(category|city|outlet|color|size|material|region|status|type|brand)",
    re.I,
)
ATTRIBUTE_RE = re.compile(
    r"(price|cost|amount|total|profit|revenue|qty|quantity|stock|level)",
    re.I,
)


def _normalize_value(raw: Any, *, as_identifier: bool) -> str | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return "true" if raw else "false"
    if isinstance(raw, (int, float)) and not as_identifier:
        # Normalize numeric representations without destroying identifier zeros.
        if isinstance(raw, float) and raw.is_integer():
            return str(int(raw))
        text = ("%s" % raw).strip()
        if re.fullmatch(r"-?\d+(\.0+)?", text):
            return str(int(float(text)))
        return text
    text = str(raw).strip()
    if text == "":
        return None
    if as_identifier:
        # Keep leading zeros; only trim and case-fold for comparison.
        return text.casefold()
    # Non-identifier text: casefold for stable matching.
    if re.fullmatch(r"-?\d+(\.\d+)?", text):
        if "." in text:
            try:
                num = float(text)
                if num.is_integer():
                    return str(int(num))
                return ("%s" % num).rstrip("0").rstrip(".")
            except ValueError:
                return text.casefold()
        return text
    return text.casefold()


def _column_values(dataset: Dataset, column_name: str) -> list[Any]:
    values: list[Any] = []
    for row in DataRow.objects.filter(dataset=dataset).iterator(chunk_size=1000):
        raw = row.data.get(column_name)
        if raw is None:
            for key, value in row.data.items():
                if str(key).lower() == column_name.lower():
                    raw = value
                    break
        values.append(raw)
    return values


def _column_meta(dataset: Dataset, column_name: str) -> DatasetColumn | None:
    return (
        DatasetColumn.objects.filter(dataset=dataset, original_name=column_name).first()
        or DatasetColumn.objects.filter(
            dataset=dataset, original_name__iexact=column_name
        ).first()
    )


def _analyze_side(
    values: list[Any],
    *,
    as_identifier: bool,
    unique_ratio_threshold: float,
) -> dict[str, Any]:
    total = len(values)
    normalized: list[str] = []
    null_count = 0
    for raw in values:
        norm = _normalize_value(raw, as_identifier=as_identifier)
        if norm is None:
            null_count += 1
        else:
            normalized.append(norm)
    counts = Counter(normalized)
    distinct_count = len(counts)
    non_null = len(normalized)
    unique_ratio = (distinct_count / non_null) if non_null else 0.0
    duplicate_count = sum(c - 1 for c in counts.values() if c > 1)
    is_unique = unique_ratio >= unique_ratio_threshold and non_null > 0
    return {
        "total": total,
        "non_null_count": non_null,
        "null_count": null_count,
        "null_pct": (null_count / total) if total else 1.0,
        "distinct_count": distinct_count,
        "unique_ratio": round(unique_ratio, 6),
        "is_unique": is_unique,
        "duplicate_count": duplicate_count,
        "distinct": set(counts.keys()),
        "counts": counts,
    }


def _name_similarity(a: str, b: str) -> dict[str, Any]:
    left = (a or "").strip()
    right = (b or "").strip()
    # Business rule: confirmation uses case-sensitive exact equality only.
    exact = left == right
    case_insensitive = left.casefold() == right.casefold()
    norm_left = re.sub(r"[^a-z0-9]+", "", left.lower())
    norm_right = re.sub(r"[^a-z0-9]+", "", right.lower())
    return {
        "exact_name_match": exact,
        "case_insensitive_name_match": case_insensitive,
        "normalized_name_match": bool(norm_left and norm_left == norm_right),
        "source_name": left,
        "target_name": right,
    }


def _semantic_flags(column_name: str) -> dict[str, bool]:
    return {
        "looks_identifier": bool(IDENTIFIER_RE.search(column_name or "")),
        "looks_shared_dimension": bool(SHARED_DIM_RE.search(column_name or "")),
        "looks_attribute": bool(ATTRIBUTE_RE.search(column_name or "")),
    }


def _types_compatible(source_type: str, target_type: str) -> bool:
    left = (source_type or "string").lower()
    right = (target_type or "string").lower()
    if left == right:
        return True
    pairs = {
        ("integer", "float"),
        ("float", "integer"),
        ("integer", "string"),
        ("string", "integer"),
        ("float", "string"),
        ("string", "float"),
        ("datetime", "string"),
        ("string", "datetime"),
    }
    return (left, right) in pairs


def detect_cardinality(source_unique: bool, target_unique: bool) -> str:
    if source_unique and target_unique:
        return DatasetRelationship.Cardinality.ONE_TO_ONE
    if source_unique and not target_unique:
        return DatasetRelationship.Cardinality.ONE_TO_MANY
    if not source_unique and target_unique:
        return DatasetRelationship.Cardinality.MANY_TO_ONE
    return DatasetRelationship.Cardinality.MANY_TO_MANY


def evaluate_relationship_pair(
    *,
    source_dataset: Dataset,
    source_column: str,
    target_dataset: Dataset,
    target_column: str,
) -> dict[str, Any]:
    thresholds = get_relationship_thresholds()
    source_meta = _column_meta(source_dataset, source_column)
    target_meta = _column_meta(target_dataset, target_column)
    source_type = (source_meta.inferred_type if source_meta else "") or "string"
    target_type = (target_meta.inferred_type if target_meta else "") or "string"
    name_info = _name_similarity(source_column, target_column)
    source_flags = _semantic_flags(source_column)
    target_flags = _semantic_flags(target_column)
    as_identifier = (
        source_flags["looks_identifier"] or target_flags["looks_identifier"]
    )

    source_raw = _column_values(source_dataset, source_column)
    target_raw = _column_values(target_dataset, target_column)
    source_stats = _analyze_side(
        source_raw,
        as_identifier=as_identifier,
        unique_ratio_threshold=thresholds.unique_ratio_threshold,
    )
    target_stats = _analyze_side(
        target_raw,
        as_identifier=as_identifier,
        unique_ratio_threshold=thresholds.unique_ratio_threshold,
    )

    source_distinct = source_stats["distinct"]
    target_distinct = target_stats["distinct"]
    intersection = source_distinct & target_distinct
    matching_values = len(intersection)
    overlap = (
        matching_values / min(len(source_distinct), len(target_distinct))
        if source_distinct and target_distinct
        else 0.0
    )
    coverage = (
        matching_values / len(source_distinct) if source_distinct else 0.0
    )
    reverse_coverage = (
        matching_values / len(target_distinct) if target_distinct else 0.0
    )

    cardinality = detect_cardinality(
        source_stats["is_unique"],
        target_stats["is_unique"],
    )
    types_ok = _types_compatible(source_type, target_type)
    shared_dimension = (
        source_flags["looks_shared_dimension"]
        and target_flags["looks_shared_dimension"]
        and not (
            source_flags["looks_identifier"] and target_flags["looks_identifier"]
        )
    )
    attribute_match = (
        source_flags["looks_attribute"]
        and target_flags["looks_attribute"]
        and not source_flags["looks_identifier"]
    )

    warnings: list[str] = []
    if not types_ok:
        warnings.append("Incompatible inferred data types.")
    if source_stats["null_pct"] > 0.35 or target_stats["null_pct"] > 0.35:
        warnings.append("High null percentage on join columns.")
    if target_stats["duplicate_count"] > 0 and cardinality in {
        DatasetRelationship.Cardinality.MANY_TO_ONE,
        DatasetRelationship.Cardinality.ONE_TO_ONE,
    }:
        warnings.append("Target key is not unique enough for a strict FK.")
    if coverage < thresholds.min_auto_confirm_coverage:
        warnings.append(
            f"Referential coverage is {coverage:.1%} (below auto-confirm threshold)."
        )
    if shared_dimension:
        warnings.append(
            "Columns look like a shared dimension rather than a foreign key."
        )
    if attribute_match:
        warnings.append(
            "Columns look like shared numeric attributes (e.g. price), not keys."
        )
    if cardinality == DatasetRelationship.Cardinality.MANY_TO_MANY:
        warnings.append(
            "Both sides contain repeated values; join may multiply rows."
        )

    # Score composition
    score = 0.15
    if name_info["exact_name_match"]:
        score += 0.18
    elif name_info["normalized_name_match"]:
        score += 0.10
    if types_ok:
        score += 0.12
    else:
        score -= 0.35
    score += min(0.30, coverage * 0.30)
    score += min(0.15, overlap * 0.15)
    if target_stats["is_unique"]:
        score += 0.12
    if source_flags["looks_identifier"] and target_flags["looks_identifier"]:
        score += 0.10
    if shared_dimension:
        score = min(score, thresholds.shared_dimension_max_confirm_score)
    if attribute_match:
        score = min(score, 0.55)
        relationship_type = DatasetRelationship.RelationshipType.LOOKUP
    elif shared_dimension:
        relationship_type = DatasetRelationship.RelationshipType.SHARED_DIMENSION
    elif (
        source_flags["looks_identifier"]
        and target_flags["looks_identifier"]
        and target_stats["is_unique"]
        and coverage >= thresholds.min_auto_confirm_coverage
    ):
        relationship_type = DatasetRelationship.RelationshipType.FOREIGN_KEY
    else:
        relationship_type = DatasetRelationship.RelationshipType.POSSIBLE_JOIN

    score = max(0.0, min(0.99, score))

    # Integrity coverage depends on orientation (informational for exact matches).
    if cardinality == DatasetRelationship.Cardinality.ONE_TO_MANY:
        integrity_coverage = reverse_coverage
        unique_side_ok = source_stats["is_unique"]
        unique_side_label = "source"
    elif cardinality == DatasetRelationship.Cardinality.MANY_TO_ONE:
        integrity_coverage = coverage
        unique_side_ok = target_stats["is_unique"]
        unique_side_label = "target"
    elif cardinality == DatasetRelationship.Cardinality.ONE_TO_ONE:
        integrity_coverage = min(coverage, reverse_coverage)
        unique_side_ok = source_stats["is_unique"] and target_stats["is_unique"]
        unique_side_label = "both"
    else:
        integrity_coverage = min(coverage, reverse_coverage)
        unique_side_ok = False
        unique_side_label = "neither"

    decision = "suggested"
    reason = ""
    confirmation_source = ""
    discovery_method = ""
    display_confidence = score

    # Core business rule: exact column-name equality auto-confirms.
    # Data validation remains informational and never blocks confirmation.
    if name_info["exact_name_match"]:
        decision = "confirmed"
        confirmation_source = "exact_column_name_match"
        discovery_method = DatasetRelationship.DiscoveryMethod.EXACT_NAME_MATCH
        display_confidence = 1.0
        if overlap < 1.0 or coverage < thresholds.min_auto_confirm_coverage:
            warn = (
                "Confirmed by exact column name. Data validation detected "
                "incomplete value overlap."
            )
            if warn not in warnings:
                warnings.append(warn)
            reason = warn
        else:
            reason = "Auto-confirmed by exact column name match."
    elif (not types_ok and matching_values == 0) or (
        matching_values == 0
        and overlap < thresholds.min_keep_suggested_overlap
        and coverage < thresholds.min_keep_suggested_coverage
    ):
        decision = "rejected"
        reason = (
            "Negligible value overlap and/or incompatible types provide strong "
            "evidence the relationship is invalid."
        )
    else:
        can_auto_confirm = (
            types_ok
            and not attribute_match
            and not shared_dimension
            and integrity_coverage >= thresholds.min_auto_confirm_coverage
            and overlap >= thresholds.min_auto_confirm_overlap
            and score >= thresholds.min_auto_confirm_score
            and unique_side_ok
            and cardinality
            in {
                DatasetRelationship.Cardinality.ONE_TO_ONE,
                DatasetRelationship.Cardinality.MANY_TO_ONE,
                DatasetRelationship.Cardinality.ONE_TO_MANY,
            }
            and (
                source_flags["looks_identifier"]
                and target_flags["looks_identifier"]
            )
        )
        if can_auto_confirm:
            decision = "confirmed"
            confirmation_source = "auto_validation"
            discovery_method = DatasetRelationship.DiscoveryMethod.HEURISTIC
            reason = (
                "Auto-confirmed: compatible types, identifier semantics, unique "
                f"{unique_side_label} key, and integrity coverage "
                f"{integrity_coverage:.1%}."
            )
        else:
            decision = "suggested"
            if attribute_match:
                reason = (
                    "Kept Suggested: matching attribute values (e.g. price) are "
                    "not sufficient proof of a foreign-key relationship."
                )
            elif shared_dimension:
                reason = (
                    "Kept Suggested: shared dimension candidate; confirm only if "
                    "you intentionally want this join."
                )
            elif cardinality == DatasetRelationship.Cardinality.MANY_TO_MANY:
                reason = (
                    "Kept Suggested: both sides contain repeated values; "
                    "relationship is ambiguous for automatic confirmation."
                )
            elif not unique_side_ok:
                reason = (
                    "Kept Suggested: required unique key side is not unique; "
                    f"cardinality is {cardinality.replace('_', '-')}."
                )
            elif integrity_coverage < thresholds.min_auto_confirm_coverage:
                reason = (
                    f"Kept Suggested: integrity coverage {integrity_coverage:.1%} "
                    f"is below the {thresholds.min_auto_confirm_coverage:.0%} "
                    "auto-confirm threshold."
                )
            else:
                reason = (
                    "Kept Suggested: evidence is incomplete or ambiguous for "
                    "automatic confirmation."
                )

    return {
        "decision": decision,
        "reason": reason,
        "confidence": round(display_confidence, 4),
        "validation_score": round(score, 4),
        "cardinality": cardinality,
        "relationship_type": relationship_type,
        "confirmation_source": confirmation_source,
        "discovery_method": discovery_method,
        "exact_name_match": bool(name_info["exact_name_match"]),
        "validation_details": {
            "name": name_info,
            "types": {
                "source_type": source_type,
                "target_type": target_type,
                "compatible": types_ok,
            },
            "semantics": {
                "source": source_flags,
                "target": target_flags,
                "shared_dimension": shared_dimension,
                "attribute_match": attribute_match,
            },
            "source": {
                "total": source_stats["total"],
                "non_null_count": source_stats["non_null_count"],
                "null_count": source_stats["null_count"],
                "distinct_count": source_stats["distinct_count"],
                "unique_ratio": source_stats["unique_ratio"],
                "is_unique": source_stats["is_unique"],
                "duplicate_count": source_stats["duplicate_count"],
            },
            "target": {
                "total": target_stats["total"],
                "non_null_count": target_stats["non_null_count"],
                "null_count": target_stats["null_count"],
                "distinct_count": target_stats["distinct_count"],
                "unique_ratio": target_stats["unique_ratio"],
                "is_unique": target_stats["is_unique"],
                "duplicate_count": target_stats["duplicate_count"],
            },
            "matching_values": matching_values,
            "value_overlap": round(overlap, 6),
            "referential_coverage": round(coverage, 6),
            "reverse_coverage": round(reverse_coverage, 6),
            "integrity_coverage": round(
                reverse_coverage
                if cardinality == DatasetRelationship.Cardinality.ONE_TO_MANY
                else coverage
                if cardinality == DatasetRelationship.Cardinality.MANY_TO_ONE
                else min(coverage, reverse_coverage),
                6,
            ),
            "warnings": warnings,
            "thresholds": {
                "min_auto_confirm_coverage": thresholds.min_auto_confirm_coverage,
                "min_auto_confirm_overlap": thresholds.min_auto_confirm_overlap,
                "min_auto_confirm_score": thresholds.min_auto_confirm_score,
            },
        },
    }


def apply_validation_result(
    rel: DatasetRelationship,
    result: dict[str, Any],
    *,
    force: bool = False,
) -> DatasetRelationship:
    """Update a relationship from validation evidence without clobbering manual edits."""
    now = dj_timezone.now()
    exact_match = bool(result.get("exact_name_match"))
    rel.validation_method = (
        DatasetRelationship.DiscoveryMethod.EXACT_NAME_MATCH
        if exact_match
        else "data_validation"
    )
    rel.validation_score = result["validation_score"]
    rel.validation_details = result["validation_details"]
    rel.validation_timestamp = now
    rel.review_reason = result["reason"]

    if rel.manually_modified and not force:
        # Preserve user decisions; only refresh evidence.
        if not rel.confirmation_source:
            rel.confirmation_source = "manual"
        rel.save(
            update_fields=[
                "validation_method",
                "validation_score",
                "validation_details",
                "validation_timestamp",
                "review_reason",
                "confirmation_source",
                "updated_at",
            ]
        )
        return rel

    # Never reactivate rejected/disabled rows during automatic processing.
    if (
        not force
        and rel.validation_status
        in {
            DatasetRelationship.ValidationStatus.REJECTED,
            DatasetRelationship.ValidationStatus.DISABLED,
        }
    ):
        rel.save(
            update_fields=[
                "validation_method",
                "validation_score",
                "validation_details",
                "validation_timestamp",
                "review_reason",
                "updated_at",
            ]
        )
        return rel

    # Safe to update structural evidence for non-manual rows.
    rel.cardinality = result["cardinality"]
    rel.relationship_type = result["relationship_type"]
    rel.confidence = result["confidence"]
    if result.get("discovery_method"):
        rel.discovery_method = result["discovery_method"]

    decision = result["decision"]
    if decision == "confirmed":
        rel.validation_status = DatasetRelationship.ValidationStatus.CONFIRMED
        rel.auto_confirmed = True
        rel.confirmation_source = (
            result.get("confirmation_source")
            or (
                "exact_column_name_match"
                if exact_match
                else "auto_validation"
            )
        )
        rel.enabled = True
        if exact_match:
            rel.confidence = 1.0
            rel.discovery_method = (
                DatasetRelationship.DiscoveryMethod.EXACT_NAME_MATCH
            )
    elif decision == "rejected":
        rel.validation_status = DatasetRelationship.ValidationStatus.REJECTED
        rel.auto_confirmed = False
        rel.confirmation_source = result.get("confirmation_source") or "auto_validation"
        rel.enabled = False
    else:
        # Keep suggested / pending review
        if rel.validation_status in {
            DatasetRelationship.ValidationStatus.SUGGESTED,
            DatasetRelationship.ValidationStatus.INFERRED,
        }:
            rel.validation_status = DatasetRelationship.ValidationStatus.SUGGESTED
        rel.auto_confirmed = False
        if not rel.confirmation_source:
            rel.confirmation_source = ""

    rel.save()
    return rel


def validate_relationship(rel: DatasetRelationship, *, force: bool = False) -> DatasetRelationship:
    result = evaluate_relationship_pair(
        source_dataset=rel.source_dataset,
        source_column=rel.source_column,
        target_dataset=rel.target_dataset,
        target_column=rel.target_column,
    )
    return apply_validation_result(rel, result, force=force)


def _find_existing_pair(
    account_id: int,
    source: Dataset,
    source_column: str,
    target: Dataset,
    target_column: str,
) -> DatasetRelationship | None:
    existing = DatasetRelationship.objects.filter(
        user_id=account_id,
        source_dataset=source,
        source_column=source_column,
        target_dataset=target,
        target_column=target_column,
    ).first()
    if existing:
        return existing
    return DatasetRelationship.objects.filter(
        user_id=account_id,
        source_dataset=target,
        source_column=target_column,
        target_dataset=source,
        target_column=source_column,
    ).first()


def auto_confirm_exact_column_matches(account_id: int) -> dict[str, Any]:
    """
    Idempotent: create/upgrade relationships for case-sensitive exact column names.

    Exact name equality is sufficient to Confirm. Validation evidence is attached
    for warnings/cardinality but never blocks confirmation. Manual
    rejected/disabled/edited rows are preserved.
    """
    datasets = list(
        Dataset.objects.filter(user_id=account_id).prefetch_related("columns")
    )
    summary: dict[str, Any] = {
        "account_id": account_id,
        "processed": 0,
        "created": 0,
        "auto_confirmed": 0,
        "kept_suggested": 0,
        "skipped_manual": 0,
        "skipped_preserved": 0,
        "relationship_ids": [],
    }

    with transaction.atomic():
        # Upgrade existing Suggested exact-name rows first.
        suggested = DatasetRelationship.objects.filter(
            user_id=account_id,
            validation_status__in=[
                DatasetRelationship.ValidationStatus.SUGGESTED,
                DatasetRelationship.ValidationStatus.INFERRED,
            ],
        ).select_related("source_dataset", "target_dataset")
        for rel in suggested:
            if rel.source_column != rel.target_column:
                continue
            if rel.manually_modified:
                validate_relationship(rel, force=False)
                summary["skipped_manual"] += 1
                summary["processed"] += 1
                summary["relationship_ids"].append(rel.id)
                continue
            updated = validate_relationship(rel, force=False)
            summary["processed"] += 1
            summary["relationship_ids"].append(updated.id)
            if (
                updated.validation_status
                == DatasetRelationship.ValidationStatus.CONFIRMED
            ):
                summary["auto_confirmed"] += 1
            else:
                summary["kept_suggested"] += 1

        # Discover missing exact-name pairs across datasets.
        for i, source in enumerate(datasets):
            source_cols = {
                c.original_name: c for c in source.columns.all() if c.original_name
            }
            for target in datasets[i + 1 :]:
                target_cols = {
                    c.original_name: c
                    for c in target.columns.all()
                    if c.original_name
                }
                for name in set(source_cols) & set(target_cols):
                    existing = _find_existing_pair(
                        account_id, source, name, target, name
                    )
                    if existing is not None:
                        if existing.id in summary["relationship_ids"]:
                            continue
                        if existing.manually_modified or existing.validation_status in {
                            DatasetRelationship.ValidationStatus.REJECTED,
                            DatasetRelationship.ValidationStatus.DISABLED,
                            DatasetRelationship.ValidationStatus.MANUALLY_CREATED,
                        }:
                            summary["skipped_preserved"] += 1
                            continue
                        if existing.validation_status in {
                            DatasetRelationship.ValidationStatus.SUGGESTED,
                            DatasetRelationship.ValidationStatus.INFERRED,
                        }:
                            # Already handled in the Suggested loop above.
                            continue
                        if (
                            existing.validation_status
                            == DatasetRelationship.ValidationStatus.CONFIRMED
                            and existing.confirmation_source
                            == "exact_column_name_match"
                        ):
                            # Refresh evidence only; stay confirmed.
                            validate_relationship(existing, force=False)
                            summary["processed"] += 1
                            summary["relationship_ids"].append(existing.id)
                            continue
                        # Confirmed by other means: refresh evidence, keep status.
                        validate_relationship(existing, force=False)
                        summary["processed"] += 1
                        summary["relationship_ids"].append(existing.id)
                        continue

                    result = evaluate_relationship_pair(
                        source_dataset=source,
                        source_column=name,
                        target_dataset=target,
                        target_column=name,
                    )
                    obj = DatasetRelationship.objects.create(
                        user_id=account_id,
                        source_dataset=source,
                        source_column=name,
                        target_dataset=target,
                        target_column=name,
                        column_pairs=[
                            {"source_column": name, "target_column": name}
                        ],
                        relationship_type=result["relationship_type"],
                        cardinality=result["cardinality"],
                        join_type=DatasetRelationship.JoinType.LEFT,
                        confidence=1.0,
                        ai_confidence=result["validation_score"],
                        discovery_method=(
                            DatasetRelationship.DiscoveryMethod.EXACT_NAME_MATCH
                        ),
                        discovery_evidence={
                            "exact_name_match": True,
                            "path": "exact_column_name_match",
                        },
                        validation_status=DatasetRelationship.ValidationStatus.CONFIRMED,
                        validation_method=(
                            DatasetRelationship.DiscoveryMethod.EXACT_NAME_MATCH
                        ),
                        validation_score=result["validation_score"],
                        validation_details=result["validation_details"],
                        validation_timestamp=dj_timezone.now(),
                        auto_confirmed=True,
                        confirmation_source="exact_column_name_match",
                        review_reason=result["reason"],
                        enabled=True,
                        manually_modified=False,
                    )
                    summary["created"] += 1
                    summary["auto_confirmed"] += 1
                    summary["processed"] += 1
                    summary["relationship_ids"].append(obj.id)

    return summary


def validate_existing_relationships(
    account_id: int,
    *,
    only_suggested: bool = True,
    force: bool = False,
) -> dict[str, Any]:
    """Idempotent validator for an account's relationships."""
    exact_summary = auto_confirm_exact_column_matches(account_id)

    qs = DatasetRelationship.objects.filter(user_id=account_id).select_related(
        "source_dataset",
        "target_dataset",
    )
    if only_suggested and not force:
        qs = qs.filter(
            validation_status__in=[
                DatasetRelationship.ValidationStatus.SUGGESTED,
                DatasetRelationship.ValidationStatus.INFERRED,
            ],
            manually_modified=False,
        )

    summary = {
        "account_id": account_id,
        "processed": exact_summary["processed"],
        "created": exact_summary.get("created", 0),
        "auto_confirmed": exact_summary["auto_confirmed"],
        "kept_suggested": exact_summary["kept_suggested"],
        "auto_rejected": 0,
        "skipped_manual": exact_summary["skipped_manual"],
        "skipped_preserved": exact_summary.get("skipped_preserved", 0),
        "relationship_ids": list(exact_summary["relationship_ids"]),
        "exact_name_matches": exact_summary,
    }

    with transaction.atomic():
        for rel in qs:
            if rel.id in summary["relationship_ids"]:
                continue
            if rel.manually_modified and not force:
                validate_relationship(rel, force=False)
                summary["skipped_manual"] += 1
                summary["processed"] += 1
                summary["relationship_ids"].append(rel.id)
                continue

            updated = validate_relationship(rel, force=force)
            summary["processed"] += 1
            summary["relationship_ids"].append(updated.id)
            if (
                updated.validation_status
                == DatasetRelationship.ValidationStatus.CONFIRMED
                and updated.auto_confirmed
            ):
                summary["auto_confirmed"] += 1
            elif (
                updated.validation_status
                == DatasetRelationship.ValidationStatus.REJECTED
            ):
                summary["auto_rejected"] += 1
            else:
                summary["kept_suggested"] += 1

    return summary
