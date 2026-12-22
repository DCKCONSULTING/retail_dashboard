from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Any

from analytics.display_names import get_display_name_service
from analytics.joins import get_joinable_relationships, join_datasets_for_metrics, load_dataset_rows
from analytics.metrics import compute_metric
from analytics.models import Dataset, DatasetColumn, MetricDefinition

ALLOWED_AGGREGATIONS = {"sum", "avg", "min", "max", "count", "count_distinct"}


def _parse_flexible_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%m-%d-%Y",
        "%d-%m-%Y",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
    ):
        try:
            return datetime.strptime(text[:19], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _measure_display_name(
    user, dataset_id: int, measure: str, aggregation: str
) -> str:
    svc = get_display_name_service()
    if not measure:
        return svc.format_aggregation_name(aggregation) if aggregation else "Count"
    col = _get_column(user, dataset_id, measure)
    override = None
    if col:
        override = col.display_name or (col.user_override or {}).get("display_name")
    return svc.format_metric_name(
        column_name=measure,
        aggregation=aggregation,
        override=override,
    )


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


def _get_column(user, dataset_id: int, column_name: str) -> DatasetColumn | None:
    return (
        DatasetColumn.objects.filter(
            dataset_id=dataset_id,
            dataset__user=user,
            original_name=column_name,
        ).first()
        or DatasetColumn.objects.filter(
            dataset_id=dataset_id,
            dataset__user=user,
            original_name__iexact=column_name,
        ).first()
    )


def _row_value(row: dict[str, Any], column: str) -> Any:
    if column in row:
        return row[column]
    for key, value in row.items():
        if str(key).lower() == column.lower():
            return value
        if "::" in str(key) and str(key).split("::", 1)[-1].lower() == column.lower():
            return value
    return None


def _as_comparable_date(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()[:10]
        except Exception:
            return None
    text = str(value).strip()
    return text[:10] if text else None


def _apply_filters(rows: list[dict[str, Any]], filters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not filters:
        return rows
    out = []
    for row in rows:
        ok = True
        for flt in filters:
            col = flt.get("column")
            op = (flt.get("op") or "eq").lower()
            expected = flt.get("value")
            actual = _row_value(row, col) if col else None
            if op == "eq":
                left = str(actual).lower() if actual is not None else ""
                right = str(expected).lower() if expected is not None else ""
                if left != right and str(actual) != str(expected):
                    ok = False
            elif op == "neq" and str(actual) == str(expected):
                ok = False
            elif op == "contains" and str(expected).lower() not in str(actual or "").lower():
                ok = False
            elif op == "starts_with" and not str(actual or "").lower().startswith(
                str(expected or "").lower()
            ):
                ok = False
            elif op == "in":
                values = expected if isinstance(expected, list) else [expected]
                if str(actual) not in {str(v) for v in values}:
                    ok = False
            elif op == "gt":
                a, b = _to_number(actual), _to_number(expected)
                if a is None or b is None or not (a > b):
                    ok = False
            elif op == "gte":
                a, b = _to_number(actual), _to_number(expected)
                if a is not None and b is not None:
                    if not (a >= b):
                        ok = False
                else:
                    ad, bd = _as_comparable_date(actual), _as_comparable_date(expected)
                    if not ad or not bd or not (ad >= bd):
                        ok = False
            elif op == "lt":
                a, b = _to_number(actual), _to_number(expected)
                if a is None or b is None or not (a < b):
                    ok = False
            elif op == "lte":
                a, b = _to_number(actual), _to_number(expected)
                if a is not None and b is not None:
                    if not (a <= b):
                        ok = False
                else:
                    ad, bd = _as_comparable_date(actual), _as_comparable_date(expected)
                    if not ad or not bd or not (ad <= bd):
                        ok = False
            elif op == "between":
                # expected: [min, max]
                bounds = expected if isinstance(expected, (list, tuple)) and len(expected) == 2 else None
                if not bounds:
                    ok = False
                else:
                    a = _to_number(actual)
                    lo, hi = _to_number(bounds[0]), _to_number(bounds[1])
                    if a is not None and lo is not None and hi is not None:
                        if not (lo <= a <= hi):
                            ok = False
                    else:
                        ad = _as_comparable_date(actual)
                        lo_d, hi_d = _as_comparable_date(bounds[0]), _as_comparable_date(bounds[1])
                        if not ad or not lo_d or not hi_d or not (lo_d <= ad <= hi_d):
                            ok = False
        if ok:
            out.append(row)
    return out


def _aggregate(values: list[Any], aggregation: str) -> float | int | None:
    agg = aggregation.lower()
    if agg == "count":
        return len([v for v in values if v is not None and v != ""])
    if agg == "count_distinct":
        return len({str(v) for v in values if v is not None and v != ""})
    nums = [n for n in (_to_number(v) for v in values) if n is not None]
    if not nums:
        return None
    if agg == "sum":
        return sum(nums)
    if agg == "avg":
        return sum(nums) / len(nums)
    if agg == "min":
        return min(nums)
    if agg == "max":
        return max(nums)
    raise ValueError(f"Unsupported aggregation: {aggregation}")


def execute_query(user, query: dict[str, Any]) -> dict[str, Any]:
    """
    Safe allowlisted query over account DataRows.

    Expected query shape:
    {
      "dataset_id": int,
      "measure": "column"|null,
      "aggregation": "sum"|...,
      "dimensions": ["col"],
      "filters": [{"column","op","value"}],
      "sort": [{"column"|"value", "direction"}],
      "limit": 50,
      "metric_id": optional
    }
    """
    if query.get("metric_id"):
        metric = MetricDefinition.objects.filter(user=user, id=query["metric_id"]).first()
        if not metric:
            return {"ok": False, "error": "Metric not found.", "rows": [], "series": []}
        result = compute_metric(user, metric)
        return {
            "ok": True,
            "kind": "kpi",
            "value": result.get("value"),
            "available": result.get("available", False),
            "reason": result.get("reason", ""),
            "rows": [],
            "series": [],
            "labels": [],
        }

    dataset_id = query.get("dataset_id")
    if not dataset_id:
        return {"ok": False, "error": "dataset_id is required.", "rows": [], "series": []}

    dataset = Dataset.objects.filter(user=user, id=dataset_id).first()
    if not dataset:
        return {"ok": False, "error": "Dataset not found.", "rows": [], "series": []}

    aggregation = (query.get("aggregation") or "count").lower()
    if aggregation not in ALLOWED_AGGREGATIONS:
        return {"ok": False, "error": f"Aggregation '{aggregation}' is not allowed.", "rows": [], "series": []}

    measure = query.get("measure") or ""
    dimensions = list(query.get("dimensions") or [])
    filters = list(query.get("filters") or [])
    limit = min(int(query.get("limit") or 100), 500)

    if measure and aggregation in {"sum", "avg", "min", "max"}:
        col = _get_column(user, dataset_id, measure)
        if col and col.semantic_type == "identifier":
            return {
                "ok": False,
                "error": f"Cannot aggregate identifier column '{measure}'.",
                "rows": [],
                "series": [],
            }

    join_dataset_ids = query.get("join_dataset_ids") or []
    if join_dataset_ids:
        ids = [int(dataset_id)] + [int(x) for x in join_dataset_ids]
        joinable = get_joinable_relationships(user, ids)
        if not joinable:
            return {
                "ok": False,
                "error": "No confirmed enabled relationships available for this join.",
                "rows": [],
                "series": [],
            }
        rows = join_datasets_for_metrics(user, ids)
    else:
        rows = load_dataset_rows(dataset)

    rows = _apply_filters(rows, filters)

    if not dimensions:
        values = [_row_value(r, measure) for r in rows] if measure else [1] * len(rows)
        value = _aggregate(values, aggregation)
        display = _measure_display_name(user, dataset_id, measure, aggregation)
        return {
            "ok": True,
            "kind": "kpi",
            "value": value,
            "available": value is not None,
            "rows": [],
            "series": [{"name": display, "data": [value]}],
            "labels": [display],
            "measure": measure or None,
            "measure_display_name": display,
            "attribution": {"dataset_id": dataset_id, "dataset_name": dataset.name},
        }

    buckets: dict[str, list[Any]] = defaultdict(list)
    for row in rows:
        key_parts = [str(_row_value(row, d) if _row_value(row, d) is not None else "") for d in dimensions]
        key = " | ".join(key_parts)
        buckets[key].append(_row_value(row, measure) if measure else 1)

    points = []
    for key, vals in buckets.items():
        points.append({"dimension": key, "value": _aggregate(vals, aggregation)})

    sort_specs = query.get("sort") or [{"column": "value", "direction": "desc"}]
    for spec in reversed(sort_specs):
        col = spec.get("column") or "value"
        reverse = (spec.get("direction") or "desc").lower() != "asc"
        if col == "value":
            points.sort(key=lambda p: (p["value"] is None, p["value"]), reverse=reverse)
        else:
            points.sort(key=lambda p: str(p.get("dimension") or ""), reverse=reverse)

    points = points[:limit]
    labels = [p["dimension"] for p in points]
    data = [p["value"] for p in points]
    display = _measure_display_name(user, dataset_id, measure, aggregation)
    svc = get_display_name_service()
    column_display_names: dict[str, str] = {}
    for dim in dimensions:
        dim_col = _get_column(user, dataset_id, dim)
        override = None
        if dim_col:
            override = dim_col.display_name or (dim_col.user_override or {}).get(
                "display_name"
            )
        column_display_names[dim] = svc.format_column_name(dim, override=override)
    return {
        "ok": True,
        "kind": "series",
        "labels": labels,
        "series": [{"name": display, "data": data}],
        "rows": [
            {**{dimensions[i]: part for i, part in enumerate(str(p["dimension"]).split(" | "))}, "value": p["value"]}
            for p in points
        ],
        "measure": measure or None,
        "measure_display_name": display,
        "column_display_names": column_display_names,
        "attribution": {"dataset_id": dataset_id, "dataset_name": dataset.name},
    }


def compare_periods(user, query: dict[str, Any]) -> dict[str, Any]:
    """Simple period comparison using a date dimension filter split."""
    date_column = query.get("date_column")
    if not date_column:
        return {"ok": False, "error": "date_column is required for period comparison."}

    current = dict(query)
    previous = dict(query)
    current_filters = list(query.get("filters") or [])
    previous_filters = list(query.get("filters") or [])

    current_start = query.get("current_start")
    current_end = query.get("current_end")
    previous_start = query.get("previous_start")
    previous_end = query.get("previous_end")

    def _between(start, end):
        return [
            {"column": date_column, "op": "gte", "value": start},
            {"column": date_column, "op": "lte", "value": end},
        ]

    # Extend filter ops for gte/lte
    def _run(q, extra):
        q = dict(q)
        q["filters"] = list(q.get("filters") or []) + extra
        # Monkey-patch filter handling inline for gte/lte via preprocess
        return execute_query(user, q)

    # Preprocess rows with date bounds using existing eq filters is insufficient;
    # expand execute_query filters temporarily by converting to python filter here.
    base = execute_query(user, {**query, "filters": current_filters, "dimensions": query.get("dimensions") or []})
    # For MVP return current query + metadata; full date split when bounds provided.
    if not all([current_start, current_end, previous_start, previous_end]):
        return {
            "ok": True,
            "kind": "comparison",
            "current": base,
            "previous": None,
            "note": "Provide current_start/end and previous_start/end for full comparison.",
        }

    dataset_id = query["dataset_id"]
    dataset = Dataset.objects.get(user=user, id=dataset_id)
    rows = load_dataset_rows(dataset)

    start_c = _parse_flexible_date(current_start)
    end_c = _parse_flexible_date(current_end)
    start_p = _parse_flexible_date(previous_start)
    end_p = _parse_flexible_date(previous_end)
    if not all([start_c, end_c, start_p, end_p]):
        return {"ok": False, "error": "Invalid period date bounds."}

    def in_range(row, start: date, end: date) -> bool:
        parsed = _parse_flexible_date(_row_value(row, date_column))
        if parsed is None:
            return False
        return start <= parsed <= end

    cur_rows = [r for r in rows if in_range(r, start_c, end_c)]
    prev_rows = [r for r in rows if in_range(r, start_p, end_p)]

    def summarize(subset):
        measure = query.get("measure") or ""
        agg = (query.get("aggregation") or "sum").lower()
        values = [_row_value(r, measure) for r in subset] if measure else [1] * len(subset)
        return _aggregate(values, agg)

    return {
        "ok": True,
        "kind": "comparison",
        "current": {"value": summarize(cur_rows), "row_count": len(cur_rows)},
        "previous": {"value": summarize(prev_rows), "row_count": len(prev_rows)},
    }
