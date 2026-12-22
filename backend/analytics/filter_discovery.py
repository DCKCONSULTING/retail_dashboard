from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from django.core.cache import cache
from django.utils import timezone

from analytics.display_names import get_display_name_service
from analytics.joins import get_joinable_relationships, load_dataset_rows
from analytics.models import Dataset, DatasetColumn

DATE_RE = re.compile(r"(date|time|day|month|year|period|timestamp|created|updated|invoice|delivery|payment|order)", re.I)
GEO_RE = re.compile(r"(country|region|city|state|province|outlet|store|location|market)", re.I)
CATEGORY_RE = re.compile(
    r"(category|subcategory|brand|segment|channel|status|type|material|color|size|department|payment|currency)",
    re.I,
)
ID_RE = re.compile(r"(^id$|_id$|uuid|guid|sku$|code$)", re.I)
TEXT_BLOB_RE = re.compile(r"(description|note|comment|remark|address|email|phone|url|path)", re.I)
HIGH_CARDINALITY = 200
SAMPLE_LIMIT = 2000
OPTIONS_PAGE_SIZE = 50


def _dataset_fingerprint(user_id: int) -> str:
    """Version cache entries so stale IDs after recreate/rollback cannot leak."""
    rows = list(
        Dataset.objects.filter(user_id=user_id)
        .order_by("id")
        .values_list("id", "row_count")
    )
    if not rows:
        return "empty"
    return "|".join(f"{i}:{rc}" for i, rc in rows)


def _cache_key(user_id: int, suffix: str) -> str:
    return f"dash_filters:{user_id}:{_dataset_fingerprint(user_id)}:{suffix}"


def _parse_date(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    if hasattr(value, "isoformat") and not isinstance(value, str):
        try:
            return datetime.fromisoformat(str(value))
        except ValueError:
            return None
    text = str(value).strip()
    for fmt in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%d-%m-%Y",
    ):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00").split("+")[0])
    except ValueError:
        return None


def _column_stats(dataset: Dataset, column_name: str) -> dict[str, Any]:
    rows = load_dataset_rows(dataset, limit=SAMPLE_LIMIT)
    values = []
    for row in rows:
        raw = row.get(column_name)
        if raw is None:
            for k, v in row.items():
                if str(k).lower() == column_name.lower():
                    raw = v
                    break
        values.append(raw)
    total = len(values)
    non_null = [v for v in values if v is not None and v != ""]
    null_pct = (1 - len(non_null) / total) if total else 1.0
    distinct = {str(v) for v in non_null}
    nums = []
    dates = []
    for v in non_null:
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            nums.append(float(v))
        else:
            try:
                nums.append(float(str(v).replace(",", "")))
            except ValueError:
                pass
        d = _parse_date(v)
        if d:
            dates.append(d)
    return {
        "total": total,
        "non_null": len(non_null),
        "null_pct": round(null_pct, 4),
        "distinct_count": len(distinct),
        "sample_values": list(distinct)[:20],
        "min_num": min(nums) if nums else None,
        "max_num": max(nums) if nums else None,
        "min_date": min(dates).date().isoformat() if dates else None,
        "max_date": max(dates).date().isoformat() if dates else None,
        "date_ratio": (len(dates) / len(non_null)) if non_null else 0.0,
    }


def classify_filter_type(col: DatasetColumn, stats: dict[str, Any]) -> str | None:
    name = col.original_name or ""
    inferred = (col.inferred_type or "").lower()
    semantic = (col.semantic_type or "").lower()

    if semantic == "identifier" or ID_RE.search(name):
        # Identifiers can be categorical multi-select if low/med cardinality, never numeric range.
        if stats["distinct_count"] <= HIGH_CARDINALITY and stats["null_pct"] < 0.9:
            return "categorical"
        return None

    if TEXT_BLOB_RE.search(name) and stats["distinct_count"] > 40:
        return "text"

    is_date = (
        semantic in {"date", "datetime", "timestamp"}
        or inferred in {"date", "datetime"}
        or DATE_RE.search(name)
        or stats["date_ratio"] >= 0.6
    )
    if is_date and stats.get("min_date") and stats.get("max_date"):
        return "date_range"

    if inferred in {"boolean"} or semantic == "boolean":
        return "boolean"
    # Heuristic boolean: only two distinct values like true/false
    samples = {str(v).lower() for v in stats.get("sample_values") or []}
    if samples and samples.issubset({"true", "false", "0", "1", "yes", "no"}):
        return "boolean"

    if (
        inferred in {"integer", "float", "number", "decimal"}
        or semantic == "measure"
        or col.is_measure
    ) and stats.get("min_num") is not None:
        # Prefer numeric range for measures; skip pure ID-like names already handled.
        if col.is_measure or semantic == "measure":
            return "numeric_range"
        if stats["distinct_count"] > 25:
            return "numeric_range"

    if (
        col.is_dimension
        or semantic in {"dimension", "category"}
        or GEO_RE.search(name)
        or CATEGORY_RE.search(name)
        or inferred in {"string", "text", "category"}
    ):
        if stats["distinct_count"] == 0:
            return None
        if stats["distinct_count"] > HIGH_CARDINALITY:
            return "text"
        return "categorical"

    return None


def _priority(filter_type: str, name: str, stats: dict[str, Any]) -> int:
    score = 0
    if filter_type == "date_range":
        score += 100
    if GEO_RE.search(name):
        score += 80
    if CATEGORY_RE.search(name):
        score += 70
    if filter_type == "categorical":
        score += 40
    if filter_type == "numeric_range":
        score += 20
    if filter_type == "boolean":
        score += 15
    if filter_type == "text":
        score += 5
    # Prefer moderate cardinality dimensions
    dc = stats.get("distinct_count") or 0
    if 2 <= dc <= 50:
        score += 10
    if stats.get("null_pct", 1) > 0.5:
        score -= 15
    return score


def _date_presets(min_date: str | None, max_date: str | None) -> list[dict[str, str]]:
    if not min_date or not max_date:
        return [{"key": "all", "label": "All available dates"}]
    try:
        start = datetime.fromisoformat(min_date).date()
        end = datetime.fromisoformat(max_date).date()
    except ValueError:
        return [{"key": "all", "label": "All available dates"}]

    today = timezone.now().date()
    presets = [{"key": "all", "label": "All available dates"}]
    candidates = [
        ("today", "Today", today, today),
        ("yesterday", "Yesterday", today - timedelta(days=1), today - timedelta(days=1)),
        ("last_7_days", "Last 7 days", today - timedelta(days=6), today),
        ("last_30_days", "Last 30 days", today - timedelta(days=29), today),
        ("last_90_days", "Last 90 days", today - timedelta(days=89), today),
        (
            "this_month",
            "This month",
            today.replace(day=1),
            today,
        ),
        (
            "this_year",
            "This year",
            today.replace(month=1, day=1),
            today,
        ),
    ]
    # last month
    first_this = today.replace(day=1)
    last_month_end = first_this - timedelta(days=1)
    last_month_start = last_month_end.replace(day=1)
    candidates.append(("last_month", "Last month", last_month_start, last_month_end))
    candidates.append(
        (
            "last_year",
            "Last year",
            today.replace(year=today.year - 1, month=1, day=1),
            today.replace(year=today.year - 1, month=12, day=31),
        )
    )

    span_days = (end - start).days
    for key, label, p_start, p_end in candidates:
        # Only include presets that intersect available data range and aren't absurdly outside.
        if p_end < start or p_start > end:
            continue
        # Skip long presets if data span is tiny
        if key in {"last_90_days", "this_year", "last_year"} and span_days < 14:
            continue
        presets.append({"key": key, "label": label})
    presets.append({"key": "custom", "label": "Custom range"})
    return presets


class FilterDiscoveryService:
    def __init__(self, user):
        self.user = user

    def discover_filter_candidates(self, *, use_cache: bool = True) -> list[dict[str, Any]]:
        key = _cache_key(self.user.id, "candidates")
        if use_cache:
            cached = cache.get(key)
            if cached is not None:
                return cached

        datasets = list(
            Dataset.objects.filter(user=self.user).prefetch_related("columns")
        )
        joinable = get_joinable_relationships(self.user)
        related_pairs = {
            (r.source_dataset_id, r.target_dataset_id) for r in joinable
        } | {(r.target_dataset_id, r.source_dataset_id) for r in joinable}

        candidates: list[dict[str, Any]] = []
        for ds in datasets:
            for col in ds.columns.all():
                stats = _column_stats(ds, col.original_name)
                ftype = classify_filter_type(col, stats)
                if not ftype:
                    continue
                filter_id = f"{ds.id}:{col.original_name}"
                primary = _priority(ftype, col.original_name, stats) >= 70 or ftype == "date_range"
                # Promote moderate category dims
                if ftype == "categorical" and GEO_RE.search(col.original_name or ""):
                    primary = True
                if ftype == "categorical" and CATEGORY_RE.search(col.original_name or ""):
                    primary = True

                svc = get_display_name_service()
                override = col.display_name or (col.user_override or {}).get("display_name")
                display = svc.format_column_name(col.original_name, override=override)
                dataset_display = svc.format_dataset_name(ds.name)
                item = {
                    "id": filter_id,
                    "dataset_id": ds.id,
                    "dataset_name": ds.name,
                    "dataset_display_name": dataset_display,
                    "column": col.original_name,
                    "column_display_name": display,
                    "label": display,
                    "full_label": f"{dataset_display} · {display}",
                    "filter_type": ftype,
                    "inferred_type": col.inferred_type,
                    "semantic_type": col.semantic_type,
                    "primary": primary,
                    "priority": _priority(ftype, col.original_name, stats),
                    "null_pct": stats["null_pct"],
                    "distinct_count": stats["distinct_count"],
                    "high_cardinality": stats["distinct_count"] > HIGH_CARDINALITY,
                    "operators": self._operators_for(ftype),
                    "related_dataset_ids": sorted(
                        {
                            other
                            for a, other in related_pairs
                            if a == ds.id
                        }
                    ),
                    "stats": {
                        "min_num": stats["min_num"],
                        "max_num": stats["max_num"],
                        "min_date": stats["min_date"],
                        "max_date": stats["max_date"],
                    },
                }
                if ftype == "date_range":
                    item["presets"] = _date_presets(
                        stats["min_date"], stats["max_date"]
                    )
                    item["available_start"] = stats["min_date"]
                    item["available_end"] = stats["max_date"]
                candidates.append(item)

        candidates.sort(key=lambda c: (-c["priority"], c["dataset_name"], c["column"]))
        # Ensure only one primary date by default (highest priority date)
        date_seen = False
        for c in candidates:
            if c["filter_type"] == "date_range":
                if date_seen:
                    c["primary"] = False
                else:
                    c["primary"] = True
                    date_seen = True

        cache.set(key, candidates, 120)
        return candidates

    def _operators_for(self, filter_type: str) -> list[str]:
        return {
            "date_range": ["between", "gte", "lte"],
            "categorical": ["in", "eq", "neq"],
            "numeric_range": ["between", "gte", "lte", "gt", "lt", "eq"],
            "boolean": ["eq"],
            "text": ["contains", "starts_with", "eq"],
        }.get(filter_type, ["eq"])

    def get_filter_options(
        self,
        *,
        dataset_id: int,
        column: str,
        search: str = "",
        page: int = 1,
        page_size: int = OPTIONS_PAGE_SIZE,
    ) -> dict[str, Any]:
        dataset = Dataset.objects.filter(user=self.user, id=dataset_id).first()
        if not dataset:
            return {"ok": False, "error": "Dataset not found.", "options": []}
        col = DatasetColumn.objects.filter(
            dataset=dataset, original_name=column
        ).first()
        if not col:
            return {"ok": False, "error": "Column not found.", "options": []}

        rows = load_dataset_rows(dataset, limit=SAMPLE_LIMIT)
        counts: Counter[str] = Counter()
        for row in rows:
            raw = row.get(column)
            if raw is None:
                for k, v in row.items():
                    if str(k).lower() == column.lower():
                        raw = v
                        break
            if raw is None or raw == "":
                continue
            text = str(raw)
            if search and search.lower() not in text.lower():
                continue
            counts[text] += 1

        # Cap options for high-cardinality fields
        items = sorted(counts.items(), key=lambda x: (-x[1], x[0]))
        total = len(items)
        page = max(1, int(page or 1))
        page_size = min(max(1, int(page_size or OPTIONS_PAGE_SIZE)), 100)
        start = (page - 1) * page_size
        end = start + page_size
        page_items = items[start:end]
        return {
            "ok": True,
            "dataset_id": dataset_id,
            "column": column,
            "total": total,
            "page": page,
            "page_size": page_size,
            "has_more": end < total,
            "options": [
                {"value": value, "label": value, "count": count}
                for value, count in page_items
            ],
        }

    def get_date_range(self, dataset_id: int, column: str) -> dict[str, Any]:
        dataset = Dataset.objects.filter(user=self.user, id=dataset_id).first()
        if not dataset:
            return {"ok": False, "error": "Dataset not found."}
        stats = _column_stats(dataset, column)
        return {
            "ok": True,
            "min_date": stats["min_date"],
            "max_date": stats["max_date"],
            "presets": _date_presets(stats["min_date"], stats["max_date"]),
        }

    def validate_filter_selection(
        self, selection: dict[str, Any], candidates: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        candidates = candidates or self.discover_filter_candidates()
        by_id = {c["id"]: c for c in candidates}
        filter_id = selection.get("filter_id") or (
            f"{selection.get('dataset_id')}:{selection.get('column')}"
        )
        meta = by_id.get(filter_id)
        if not meta:
            return {"ok": False, "error": "Unknown or unsupported filter."}
        ftype = meta["filter_type"]
        op = (selection.get("op") or "").lower()
        if op and op not in meta["operators"]:
            return {"ok": False, "error": f"Operator '{op}' not allowed for this filter."}

        if ftype == "date_range":
            start = selection.get("start") or (selection.get("value") or {}).get("start")
            end = selection.get("end") or (selection.get("value") or {}).get("end")
            preset = selection.get("preset")
            if preset and preset not in {p["key"] for p in meta.get("presets") or []}:
                return {"ok": False, "error": "Unknown date preset."}
            if preset == "custom" or (start or end):
                if start and _parse_date(start) is None:
                    return {"ok": False, "error": "Invalid start date."}
                if end and _parse_date(end) is None:
                    return {"ok": False, "error": "Invalid end date."}
        elif ftype == "categorical":
            values = selection.get("values") or selection.get("value")
            if values is None:
                return {"ok": False, "error": "values required."}
            if not isinstance(values, list):
                values = [values]
            if len(values) > HIGH_CARDINALITY:
                return {"ok": False, "error": "Too many selected values."}
        elif ftype == "numeric_range":
            # allow min/max
            for key in ("min", "max", "value"):
                if key in selection and selection[key] is not None:
                    try:
                        float(selection[key])
                    except (TypeError, ValueError):
                        return {"ok": False, "error": f"Invalid numeric {key}."}
        elif ftype == "boolean":
            if selection.get("value") not in {True, False, "true", "false", 0, 1, "0", "1", "yes", "no"}:
                return {"ok": False, "error": "Invalid boolean value."}
        elif ftype == "text":
            if not isinstance(selection.get("value", ""), str):
                return {"ok": False, "error": "Text value must be a string."}

        return {"ok": True, "filter": meta}

    def invalidate_cache(self) -> None:
        cache.delete(_cache_key(self.user.id, "candidates"))
