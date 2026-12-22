from __future__ import annotations

import math
import statistics
from collections import Counter
from datetime import datetime
from typing import Any

from analytics.display_names import get_display_name_service
from analytics.joins import get_joinable_relationships, load_dataset_rows
from analytics.models import BusinessProfile, Dataset, DatasetColumn, MetricDefinition

SAMPLE_ROWS = 10
MAX_DISTRIBUTION = 12


def _to_number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _parse_date(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for fmt in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
    ):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def column_statistics(dataset: Dataset, column: DatasetColumn, rows: list[dict]) -> dict[str, Any]:
    values = [r.get(column.original_name) for r in rows]
    non_null = [v for v in values if v is not None and v != ""]
    null_pct = 1 - (len(non_null) / len(values)) if values else 0
    distinct = {str(v) for v in non_null}
    stats: dict[str, Any] = {
        "column_id": column.id,
        "column_name": column.original_name,
        "display_name": column.resolved_display_name(),
        "data_type": column.inferred_type,
        "semantic_type": column.semantic_type,
        "is_measure": column.is_measure,
        "is_dimension": column.is_dimension,
        "null_pct": round(null_pct, 4),
        "distinct_count": len(distinct),
    }
    nums = [_to_number(v) for v in non_null]
    nums = [n for n in nums if n is not None]
    if nums and (
        column.is_measure
        or (column.inferred_type or "").lower() in {"integer", "float", "number", "decimal"}
    ):
        stats.update(
            {
                "min": min(nums),
                "max": max(nums),
                "avg": round(sum(nums) / len(nums), 4),
                "sum": round(sum(nums), 4),
                "median": round(statistics.median(nums), 4) if nums else None,
            }
        )
    dates = [_parse_date(v) for v in non_null]
    dates = [d for d in dates if d]
    if dates or "date" in (column.semantic_type or "").lower() or "date" in (
        column.original_name or ""
    ).lower():
        if dates:
            stats["min_date"] = min(dates).date().isoformat()
            stats["max_date"] = max(dates).date().isoformat()
    if column.is_dimension or column.semantic_type in {"categorical", "dimension"}:
        counts = Counter(str(v) for v in non_null)
        stats["top_values"] = [
            {"value": k, "count": c} for k, c in counts.most_common(MAX_DISTRIBUTION)
        ]
    return stats


def dataset_compact_package(dataset: Dataset, *, sample_limit: int = SAMPLE_ROWS) -> dict[str, Any]:
    svc = get_display_name_service()
    rows = load_dataset_rows(dataset)
    first_rows = rows[:sample_limit]
    # Representative sample: first, middle, last slices when large.
    representative = first_rows
    if len(rows) > sample_limit * 2:
        mid = len(rows) // 2
        representative = (
            rows[: max(3, sample_limit // 3)]
            + rows[mid : mid + max(3, sample_limit // 3)]
            + rows[-max(3, sample_limit // 3) :]
        )[:sample_limit]

    columns = list(dataset.columns.all())
    col_stats = [column_statistics(dataset, c, rows) for c in columns]
    date_cols = [c for c in col_stats if c.get("min_date") and c.get("max_date")]
    date_coverage = None
    if date_cols:
        date_coverage = {
            "column": date_cols[0]["column_name"],
            "display_name": date_cols[0]["display_name"],
            "start": min(c["min_date"] for c in date_cols),
            "end": max(c["max_date"] for c in date_cols),
        }

    return {
        "id": dataset.id,
        "name": dataset.name,
        "display_name": svc.format_dataset_name(dataset.name),
        "domain": dataset.domain,
        "description": dataset.description,
        "row_count": dataset.row_count or len(rows),
        "date_coverage": date_coverage,
        "columns": col_stats,
        "sample_rows": first_rows,
        "representative_rows": representative,
        "quality": {
            "duplicate_estimate": _duplicate_estimate(rows),
            "columns_with_nulls": [
                c["display_name"] for c in col_stats if (c.get("null_pct") or 0) > 0.05
            ][:10],
        },
    }


def _duplicate_estimate(rows: list[dict]) -> float:
    if not rows:
        return 0.0
    serialized = [tuple(sorted((str(k), str(v)) for k, v in r.items())) for r in rows]
    return round(1 - (len(set(serialized)) / len(serialized)), 4)


def build_analyst_context(
    user,
    *,
    dataset_ids: list[int] | None = None,
    question: str | None = None,
) -> dict[str, Any]:
    profile = BusinessProfile.objects.filter(user=user).first()
    ai_ctx = (profile.ai_business_context if profile else {}) or {}
    datasets_qs = Dataset.objects.filter(user=user).prefetch_related("columns")
    if dataset_ids:
        datasets_qs = datasets_qs.filter(id__in=dataset_ids)
    elif question:
        datasets_qs = _rank_datasets_for_question(datasets_qs, question)[:6]

    datasets = list(datasets_qs)
    packages = [dataset_compact_package(ds) for ds in datasets]
    metrics = MetricDefinition.objects.filter(user=user)[:40]
    svc = get_display_name_service()
    rels = get_joinable_relationships(user, [d.id for d in datasets] or None)

    return {
        "business_profile": {
            "company_name": getattr(profile, "company_name", "") if profile else "",
            "country": getattr(profile, "country", "") if profile else "",
            "city": getattr(profile, "city", "") if profile else "",
            "currency": getattr(profile, "currency", "") if profile else "",
            "business_natures": getattr(profile, "business_natures", []) if profile else [],
            "business_size": getattr(profile, "business_size", "") if profile else "",
            "employee_count": getattr(profile, "employee_count", None) if profile else None,
            "company_description": getattr(profile, "company_description", "") if profile else "",
            "additional_info": getattr(profile, "additional_info", "") if profile else "",
            "industry": ai_ctx.get("industry") or "",
            "business_model": ai_ctx.get("business_model") or [],
            "main_activities": ai_ctx.get("main_activities") or [],
            "ai_summary": ai_ctx.get("summary") or "",
        },
        "datasets": packages,
        "metrics": [
            {
                "id": m.id,
                "name": m.name,
                "display_name": svc.format_metric_name(
                    column_name=m.source_column or m.name,
                    aggregation=m.aggregation,
                    metric_name=m.name,
                ),
                "aggregation": m.aggregation,
                "source_column": m.source_column,
                "source_datasets": m.source_datasets,
                "formula": m.formula,
            }
            for m in metrics
        ],
        "confirmed_relationships": [
            {
                "id": r.id,
                "source_dataset_id": r.source_dataset_id,
                "source_column": r.source_column,
                "target_dataset_id": r.target_dataset_id,
                "target_column": r.target_column,
                "cardinality": r.cardinality,
            }
            for r in rels
        ],
        "naming_rule": (
            "Use display_name in explanations. Keep column_name / IDs in tool arguments."
        ),
        "analysis_rules": [
            "Never invent values or causes.",
            "Distinguish confirmed findings from hypotheses.",
            "Use tools to query the full dataset — sample rows are not sufficient evidence.",
            "Cite external sources with publication and retrieval dates.",
            "If data is missing, say what is missing instead of guessing.",
        ],
    }


def _rank_datasets_for_question(qs, question: str):
    text = (question or "").lower()
    scored = []
    for ds in qs:
        score = 0
        blob = f"{ds.name} {ds.domain} {ds.description}".lower()
        for token in text.split():
            if len(token) > 3 and token in blob:
                score += 2
        keywords = {
            "sales": ["sale", "revenue", "order"],
            "inventory": ["stock", "inventory", "reorder"],
            "customer": ["customer", "client"],
            "profit": ["profit", "margin", "cost"],
            "product": ["product", "sku", "item"],
        }
        for needle, hints in keywords.items():
            if needle in text and any(h in blob for h in hints):
                score += 5
        score += min(3, int(math.log10(max(ds.row_count or 1, 1))))
        scored.append((score, ds))
    scored.sort(key=lambda x: (-x[0], x[1].name))
    return [ds for _, ds in scored]


def suggest_analyst_questions(context: dict[str, Any]) -> list[str]:
    datasets = context.get("datasets") or []
    names = " ".join(f"{d.get('name')} {d.get('domain')}" for d in datasets).lower()
    suggestions: list[str] = []
    if any(k in names for k in ("sale", "revenue", "order", "fact")):
        suggestions.extend(
            [
                "Why did sales change in the most recent complete month?",
                "Which products or categories contributed most to recent sales?",
                "Compare this period's sales to the previous period.",
            ]
        )
    if any(k in names for k in ("inventory", "stock")):
        suggestions.extend(
            [
                "Is our inventory healthy?",
                "Which products show overstock or stockout risk?",
            ]
        )
    if any(k in names for k in ("customer", "client")):
        suggestions.append("Which customers are becoming less active?")
    if any(k in names for k in ("profit", "cost", "margin")):
        suggestions.append("What is driving changes in profitability?")
    if not suggestions:
        suggestions = [
            "Summarize key business metrics available in my data.",
            "What data quality issues should I address first?",
            "Prepare a business performance overview from available datasets.",
        ]
    profile = context.get("business_profile") or {}
    country = profile.get("country")
    if country:
        suggestions.append(
            f"How might local holidays or seasonal patterns in {country} affect recent performance?"
        )
    return suggestions[:8]
