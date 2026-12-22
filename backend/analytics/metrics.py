from __future__ import annotations

from typing import Any

from analytics.joins import get_joinable_relationships, join_datasets_for_metrics
from analytics.models import DataRow, Dataset, DatasetColumn, MetricDefinition


def _parse_formula(formula: str) -> tuple[str, str]:
    """Return (operation, column) from formulas like sum:Quantity@4 or count_rows:4."""
    raw = (formula or "").strip()
    if "|join:" in raw:
        raw = raw.split("|join:", 1)[0]
    if raw.startswith("count_rows"):
        return "count_rows", ""
    if ":" not in raw:
        return raw.lower(), ""
    op, _, rest = raw.partition(":")
    column = rest.split("@", 1)[0].strip()
    return op.lower(), column


def _extract_values(user, metric: MetricDefinition, column: str) -> list[Any]:
    source_ids = [int(x) for x in (metric.source_datasets or [])]
    values: list[Any] = []

    if len(source_ids) > 1:
        joinable = get_joinable_relationships(user, source_ids)
        if not joinable:
            return []
        joined = join_datasets_for_metrics(user, source_ids)
        for row in joined:
            raw = None
            for key, value in row.items():
                plain = key.split("::", 1)[-1]
                if plain.lower() == column.lower():
                    raw = value
                    break
            if raw is not None and raw != "":
                values.append(raw)
        return values

    datasets = Dataset.objects.filter(user=user, id__in=source_ids)
    for dataset in datasets:
        for row in DataRow.objects.filter(dataset=dataset).iterator():
            raw = row.data.get(column)
            if raw is None:
                for key, value in row.data.items():
                    if str(key).lower() == column.lower():
                        raw = value
                        break
            if raw is not None and raw != "":
                values.append(raw)
    return values


def _to_floats(values: list[Any]) -> list[float]:
    out: list[float] = []
    for raw in values:
        try:
            out.append(float(raw))
        except (TypeError, ValueError):
            continue
    return out


def compute_metric(user, metric: MetricDefinition) -> dict[str, Any]:
    op, column = _parse_formula(metric.formula)
    source_ids = [int(x) for x in (metric.source_datasets or [])]
    datasets = Dataset.objects.filter(user=user, id__in=source_ids)
    meta = metric.metadata or {}

    base = {
        "metric_id": metric.id,
        "name": metric.name,
        "description": metric.description,
        "source_dataset": meta.get("source_dataset_name")
        or (
            datasets.first().name
            if datasets.exists()
            else None
        ),
        "source_column": metric.source_column or column or None,
        "aggregation": metric.aggregation or op.upper().replace("_", " "),
        "available_dimensions": metric.available_dimensions or [],
        "confidence": metric.confidence,
        "format": metric.format,
    }

    if not datasets.exists():
        return {
            **base,
            "available": False,
            "reason": "Source datasets are unavailable.",
            "value": None,
        }

    if op == "count_rows":
        if len(source_ids) > 1:
            joinable = get_joinable_relationships(user, source_ids)
            if not joinable:
                return {
                    **base,
                    "available": False,
                    "reason": (
                        "Multiple datasets require a confirmed and enabled "
                        "relationship before joining."
                    ),
                    "value": None,
                }
            rows = join_datasets_for_metrics(user, source_ids)
            return {
                **base,
                "available": True,
                "value": len(rows),
                "used_relationships": [r.id for r in joinable],
            }
        return {
            **base,
            "available": True,
            "value": sum(d.row_count for d in datasets),
        }

    if op == "count_distinct":
        values = _extract_values(user, metric, column)
        if not values and len(source_ids) > 1 and not get_joinable_relationships(user, source_ids):
            return {
                **base,
                "available": False,
                "reason": (
                    "Rejected/pending/disabled relationships are not used "
                    "for analytics joins."
                ),
                "value": None,
            }
        distinct = {str(v) for v in values}
        return {
            **base,
            "available": True,
            "value": len(distinct),
        }

    if op in {"sum", "avg", "min", "max", "count"}:
        if len(source_ids) > 1 and not get_joinable_relationships(user, source_ids):
            return {
                **base,
                "available": False,
                "reason": (
                    "Rejected/pending/disabled relationships are not used "
                    "for analytics joins."
                ),
                "value": None,
            }

        # Guard: never aggregate identifier columns with sum/avg/min/max
        for dataset in datasets:
            col = DatasetColumn.objects.filter(
                dataset=dataset,
                original_name=column,
            ).first()
            if col and col.semantic_type == "identifier" and op in {
                "sum",
                "avg",
                "min",
                "max",
            }:
                return {
                    **base,
                    "available": False,
                    "reason": "Identifiers are not aggregated as measurable values.",
                    "value": None,
                }

        values = _extract_values(user, metric, column)
        if op == "count":
            return {
                **base,
                "available": True,
                "value": len(values),
            }

        numbers = _to_floats(values)
        if not numbers:
            return {
                **base,
                "available": False,
                "reason": f"No numeric values found for column '{column}'.",
                "value": None,
            }
        if op == "sum":
            value = sum(numbers)
        elif op == "avg":
            value = sum(numbers) / len(numbers)
        elif op == "min":
            value = min(numbers)
        else:
            value = max(numbers)
        return {
            **base,
            "available": True,
            "value": value,
        }

    return {
        **base,
        "available": False,
        "reason": "Metric formula is not supported by the analytics engine yet.",
        "value": None,
    }
