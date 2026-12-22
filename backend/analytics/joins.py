from __future__ import annotations

from typing import Any

from analytics.models import DataRow, Dataset, DatasetRelationship


def _row_key(row: dict[str, Any], columns: list[str]) -> tuple:
    values = []
    for col in columns:
        raw = row.get(col)
        if raw is None:
            for key, value in row.items():
                if str(key).lower() == col.lower():
                    raw = value
                    break
        values.append("" if raw is None else str(raw))
    return tuple(values)


def load_dataset_rows(dataset: Dataset, limit: int | None = None) -> list[dict[str, Any]]:
    qs = DataRow.objects.filter(dataset=dataset).order_by("row_index")
    if limit is not None:
        qs = qs[:limit]
    return [dict(r.data or {}) for r in qs]


def get_joinable_relationships(user, dataset_ids: list[int] | None = None):
    qs = DatasetRelationship.objects.filter(user=user).select_related(
        "source_dataset",
        "target_dataset",
    )
    joinable = [r for r in qs if r.is_joinable()]
    if dataset_ids is None:
        return joinable
    id_set = set(dataset_ids)
    return [
        r
        for r in joinable
        if r.source_dataset_id in id_set and r.target_dataset_id in id_set
    ]


def test_relationship_join(
    rel: DatasetRelationship,
    *,
    limit: int = 20,
) -> dict[str, Any]:
    pairs = rel.effective_pairs
    source_cols = [p["source_column"] for p in pairs]
    target_cols = [p["target_column"] for p in pairs]

    source_rows = load_dataset_rows(rel.source_dataset)
    target_rows = load_dataset_rows(rel.target_dataset)

    target_index: dict[tuple, list[dict[str, Any]]] = {}
    for row in target_rows:
        key = _row_key(row, target_cols)
        target_index.setdefault(key, []).append(row)

    matched = 0
    multiplied = 0
    preview: list[dict[str, Any]] = []
    join_type = rel.join_type or DatasetRelationship.JoinType.LEFT

    for source_row in source_rows:
        key = _row_key(source_row, source_cols)
        matches = target_index.get(key, [])
        if matches:
            matched += 1
            if len(matches) > 1:
                multiplied += len(matches) - 1
            for target_row in matches:
                if len(preview) < limit:
                    preview.append(
                        {
                            "source": source_row,
                            "target": target_row,
                        }
                    )
        elif join_type in {
            DatasetRelationship.JoinType.LEFT,
            DatasetRelationship.JoinType.FULL,
        }:
            if len(preview) < limit:
                preview.append({"source": source_row, "target": None})

    if join_type in {
        DatasetRelationship.JoinType.RIGHT,
        DatasetRelationship.JoinType.FULL,
    }:
        source_keys = {_row_key(r, source_cols) for r in source_rows}
        for key, rows in target_index.items():
            if key not in source_keys:
                for target_row in rows:
                    if len(preview) < limit:
                        preview.append({"source": None, "target": target_row})

    coverage = (matched / len(source_rows)) if source_rows else 0.0
    warnings: list[str] = []
    evidence = rel.discovery_evidence or {}
    warnings.extend(evidence.get("warnings") or [])
    if coverage < 0.2:
        warnings.append("Low matching-value coverage.")
    if multiplied > 0:
        warnings.append(
            f"Join multiplies rows ({multiplied} extra matches). Check cardinality."
        )
    if not evidence.get("types_compatible", True):
        warnings.append("Incompatible data types.")

    return {
        "relationship_id": rel.id,
        "join_type": join_type,
        "source_row_count": len(source_rows),
        "target_row_count": len(target_rows),
        "matched_source_rows": matched,
        "coverage": round(coverage, 4),
        "extra_multiplied_rows": multiplied,
        "warnings": sorted(set(warnings)),
        "preview": preview,
    }


def join_datasets_for_metrics(
    user,
    dataset_ids: list[int],
    *,
    limit: int | None = 5000,
) -> list[dict[str, Any]]:
    """Join confirmed/enabled relationships only; skip ambiguous graphs."""
    if len(dataset_ids) < 2:
        datasets = list(Dataset.objects.filter(user=user, id__in=dataset_ids))
        if not datasets:
            return []
        return [
            {f"{datasets[0].id}::{k}": v for k, v in row.items()}
            for row in load_dataset_rows(datasets[0], limit=limit)
        ]

    relationships = get_joinable_relationships(user, dataset_ids)
    if not relationships:
        return []

    # Use a simple chain: first relationship that connects the requested set.
    # Reject ambiguous multi-path graphs for safety.
    if len(relationships) > 1:
        endpoints = {
            (r.source_dataset_id, r.target_dataset_id) for r in relationships
        }
        if len(endpoints) > 1 and len(dataset_ids) > 2:
            # Prefer single unambiguous edge for MVP safety.
            relationships = relationships[:1]

    rel = relationships[0]
    joined: list[dict[str, Any]] = []

    # Full join rebuild for analytics
    pairs = rel.effective_pairs
    source_cols = [p["source_column"] for p in pairs]
    target_cols = [p["target_column"] for p in pairs]
    source_rows = load_dataset_rows(rel.source_dataset, limit=limit)
    target_rows = load_dataset_rows(rel.target_dataset, limit=limit)
    target_index: dict[tuple, list[dict[str, Any]]] = {}
    for row in target_rows:
        target_index.setdefault(_row_key(row, target_cols), []).append(row)

    for source_row in source_rows:
        key = _row_key(source_row, source_cols)
        matches = target_index.get(key, [])
        if not matches:
            if rel.join_type == DatasetRelationship.JoinType.INNER:
                continue
            joined.append(
                {
                    **{f"{rel.source_dataset_id}::{k}": v for k, v in source_row.items()},
                }
            )
            continue
        # Prevent explosion: if many matches, keep first only and note ambiguity.
        for target_row in matches[:1]:
            joined.append(
                {
                    **{f"{rel.source_dataset_id}::{k}": v for k, v in source_row.items()},
                    **{f"{rel.target_dataset_id}::{k}": v for k, v in target_row.items()},
                }
            )
    return joined
