from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any, Callable
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils import timezone

from analytics.analyst_context import (
    build_analyst_context,
    column_statistics,
    dataset_compact_package,
)
from analytics.display_names import get_display_name_service
from analytics.joins import get_joinable_relationships, load_dataset_rows
from analytics.models import (
    AIInvestigation,
    AIReport,
    AIReportEvidence,
    AIReportSection,
    Dataset,
    DatasetColumn,
)
from analytics.query_engine import compare_periods, execute_query

ToolHandler = Callable[[Any, dict[str, Any]], dict[str, Any]]


def _dataset(user, dataset_id: int) -> Dataset | None:
    return Dataset.objects.filter(user=user, id=dataset_id).prefetch_related("columns").first()


def tool_list_available_datasets(user, args: dict[str, Any]) -> dict[str, Any]:
    del args
    svc = get_display_name_service()
    datasets = Dataset.objects.filter(user=user)
    return {
        "datasets": [
            {
                "id": d.id,
                "name": d.name,
                "display_name": svc.format_dataset_name(d.name),
                "domain": d.domain,
                "row_count": d.row_count,
            }
            for d in datasets
        ]
    }


def tool_inspect_dataset(user, args: dict[str, Any]) -> dict[str, Any]:
    ds = _dataset(user, int(args.get("dataset_id") or 0))
    if not ds:
        return {"ok": False, "error": "Dataset not found."}
    return {"ok": True, "dataset": dataset_compact_package(ds)}


def tool_inspect_columns(user, args: dict[str, Any]) -> dict[str, Any]:
    ds = _dataset(user, int(args.get("dataset_id") or 0))
    if not ds:
        return {"ok": False, "error": "Dataset not found."}
    rows = load_dataset_rows(ds)
    return {
        "ok": True,
        "columns": [column_statistics(ds, c, rows) for c in ds.columns.all()],
    }


def tool_get_dataset_statistics(user, args: dict[str, Any]) -> dict[str, Any]:
    return tool_inspect_dataset(user, args)


def tool_get_date_coverage(user, args: dict[str, Any]) -> dict[str, Any]:
    ds = _dataset(user, int(args.get("dataset_id") or 0))
    if not ds:
        return {"ok": False, "error": "Dataset not found."}
    pack = dataset_compact_package(ds)
    return {"ok": True, "date_coverage": pack.get("date_coverage"), "dataset_id": ds.id}


def tool_get_column_distribution(user, args: dict[str, Any]) -> dict[str, Any]:
    ds = _dataset(user, int(args.get("dataset_id") or 0))
    column = args.get("column") or args.get("column_name")
    if not ds or not column:
        return {"ok": False, "error": "dataset_id and column are required."}
    col = DatasetColumn.objects.filter(dataset=ds, original_name=column).first()
    if not col:
        return {"ok": False, "error": "Column not found."}
    rows = load_dataset_rows(ds)
    return {"ok": True, "stats": column_statistics(ds, col, rows)}


def tool_get_data_quality_summary(user, args: dict[str, Any]) -> dict[str, Any]:
    ds = _dataset(user, int(args.get("dataset_id") or 0))
    if not ds:
        return {"ok": False, "error": "Dataset not found."}
    pack = dataset_compact_package(ds)
    return {"ok": True, "quality": pack.get("quality"), "dataset_id": ds.id}


def tool_query_dataset(user, args: dict[str, Any]) -> dict[str, Any]:
    query = {
        "dataset_id": args.get("dataset_id"),
        "measure": args.get("measure") or args.get("column") or "",
        "aggregation": (args.get("aggregation") or "sum").lower(),
        "dimensions": args.get("dimensions") or [],
        "filters": args.get("filters") or [],
        "sort": args.get("sort") or [{"column": "value", "direction": "desc"}],
        "limit": min(int(args.get("limit") or 100), 200),
        "join_dataset_ids": args.get("join_dataset_ids") or [],
        "metric_id": args.get("metric_id"),
    }
    result = execute_query(user, query)
    result["query"] = {
        k: query[k]
        for k in ("dataset_id", "measure", "aggregation", "dimensions", "filters", "limit")
    }
    return result


def tool_aggregate_dataset(user, args: dict[str, Any]) -> dict[str, Any]:
    args = {**args, "dimensions": []}
    return tool_query_dataset(user, args)


def tool_group_by_dimension(user, args: dict[str, Any]) -> dict[str, Any]:
    dimension = args.get("dimension") or args.get("column")
    if not dimension:
        return {"ok": False, "error": "dimension is required."}
    return tool_query_dataset(user, {**args, "dimensions": [dimension]})


def _normalize_period_args(args: dict[str, Any]) -> dict[str, Any]:
    """Map analyst-friendly start/end into query_engine current_*/previous_* bounds."""
    out = dict(args)
    start = args.get("start") or args.get("current_start")
    end = args.get("end") or args.get("current_end")
    if start and end and not args.get("previous_start"):
        try:
            start_d = datetime.fromisoformat(str(start)[:10]).date()
            end_d = datetime.fromisoformat(str(end)[:10]).date()
            span = (end_d - start_d).days + 1
            prev_end = start_d - timedelta(days=1)
            prev_start = prev_end - timedelta(days=span - 1)
            out.setdefault("current_start", start_d.isoformat())
            out.setdefault("current_end", end_d.isoformat())
            out.setdefault("previous_start", prev_start.isoformat())
            out.setdefault("previous_end", prev_end.isoformat())
        except ValueError:
            pass
    return out


def _period_scalar(value: Any) -> Any:
    if isinstance(value, dict):
        if "value" in value:
            return value.get("value")
        nested = value.get("current") if "current" in value else None
        if isinstance(nested, dict) and "value" in nested:
            return nested.get("value")
    return value


def tool_compare_periods(user, args: dict[str, Any]) -> dict[str, Any]:
    result = compare_periods(user, _normalize_period_args(args))
    if result.get("ok"):
        result["current_value"] = _period_scalar(result.get("current"))
        result["previous_value"] = _period_scalar(result.get("previous"))
    return result


def tool_calculate_growth(user, args: dict[str, Any]) -> dict[str, Any]:
    current = args.get("current_value")
    previous = args.get("previous_value")
    if current is None or previous is None:
        # Fallback: run compare_periods if query fields present.
        if args.get("dataset_id") and args.get("date_column"):
            compared = tool_compare_periods(user, args)
            if not compared.get("ok"):
                return compared
            current = compared.get("current_value")
            previous = compared.get("previous_value")
        else:
            return {"ok": False, "error": "current_value and previous_value are required."}
    # Treat missing current/previous as 0 only when the companion value exists
    # and the caller explicitly compared periods (zero sales is a valid finding).
    if current is None and previous is not None:
        current = 0
    if previous is None and current is not None:
        previous = 0
    try:
        cur = float(current)
        prev = float(previous)
    except (TypeError, ValueError):
        return {"ok": False, "error": "Values must be numeric."}
    abs_change = cur - prev
    pct = None if prev == 0 else (abs_change / abs(prev)) * 100
    return {
        "ok": True,
        "current": cur,
        "previous": prev,
        "absolute_change": abs_change,
        "percent_change": None if pct is None else round(pct, 4),
    }


def tool_identify_top_contributors(user, args: dict[str, Any]) -> dict[str, Any]:
    limit = min(int(args.get("limit") or 10), 50)
    result = tool_group_by_dimension(user, {**args, "limit": limit})
    if not result.get("ok"):
        return result
    points = list(zip(result.get("labels") or [], (result.get("series") or [{}])[0].get("data") or []))
    total = sum(v for _, v in points if isinstance(v, (int, float)))
    contributors = []
    for label, value in points:
        contributors.append(
            {
                "segment": label,
                "value": value,
                "share_pct": None
                if not total or not isinstance(value, (int, float))
                else round(100 * value / total, 2),
            }
        )
    return {
        "ok": True,
        "total": total,
        "contributors": contributors,
        "query": result.get("query"),
        "finding_type": "confirmed" if contributors else "insufficient_data",
    }


def tool_identify_bottom_contributors(user, args: dict[str, Any]) -> dict[str, Any]:
    result = tool_identify_top_contributors(
        user,
        {
            **args,
            "sort": [{"column": "value", "direction": "asc"}],
        },
    )
    if result.get("ok"):
        result["contributors"] = list(reversed(result.get("contributors") or []))
        # re-sort ascending for bottom
        result["contributors"] = sorted(
            result["contributors"],
            key=lambda c: (c.get("value") is None, c.get("value")),
        )[: min(int(args.get("limit") or 10), 50)]
    return result


def tool_investigate_metric_change(user, args: dict[str, Any]) -> dict[str, Any]:
    """Verify change then decompose by an optional dimension."""
    compared = tool_compare_periods(user, args) if args.get("date_column") else {"ok": False}
    growth = tool_calculate_growth(
        user,
        {
            "current_value": args.get("current_value")
            or (compared.get("current_value") if compared.get("ok") else None),
            "previous_value": args.get("previous_value")
            or (compared.get("previous_value") if compared.get("ok") else None),
            **args,
        },
    )
    decomposition = None
    if args.get("dimension"):
        decomposition = tool_identify_top_contributors(user, args)
    return {
        "ok": growth.get("ok", False),
        "verification": growth,
        "period_comparison": compared if compared.get("ok") else None,
        "decomposition": decomposition,
        "finding_type": "confirmed" if growth.get("ok") else "insufficient_data",
        "language_guidance": (
            "Report absolute and percent change as confirmed findings. "
            "Treat causal explanations as hypotheses unless supported by decomposition evidence."
        ),
    }


def tool_calculate_inventory_coverage(user, args: dict[str, Any]) -> dict[str, Any]:
    stock_ds = _dataset(user, int(args.get("stock_dataset_id") or args.get("dataset_id") or 0))
    stock_col = args.get("stock_column")
    demand_col = args.get("demand_column") or args.get("sales_column")
    if not stock_ds or not stock_col:
        return {"ok": False, "error": "stock_dataset_id and stock_column are required."}
    stock_rows = load_dataset_rows(stock_ds)
    stocks = []
    for r in stock_rows:
        n = None
        try:
            n = float(str(r.get(stock_col)).replace(",", ""))
        except (TypeError, ValueError):
            continue
        stocks.append(n)
    if not stocks:
        return {"ok": False, "error": "No valid stock quantities found.", "finding_type": "insufficient_data"}
    total_stock = sum(stocks)
    avg_daily_demand = args.get("average_daily_demand")
    if avg_daily_demand is None and demand_col:
        demands = []
        for r in stock_rows:
            try:
                demands.append(float(str(r.get(demand_col)).replace(",", "")))
            except (TypeError, ValueError):
                continue
        if demands:
            # Interpret demand column as period totals if days provided.
            days = float(args.get("period_days") or 30)
            avg_daily_demand = (sum(demands) / len(demands)) / days
    if not avg_daily_demand or float(avg_daily_demand) <= 0:
        return {
            "ok": False,
            "error": "average_daily_demand is required (or demand_column + period_days).",
            "total_stock": total_stock,
            "finding_type": "insufficient_data",
        }
    days_of_inventory = total_stock / float(avg_daily_demand)
    status = "healthy"
    if days_of_inventory > float(args.get("overstock_days") or 90):
        status = "excess"
    elif days_of_inventory < float(args.get("stockout_days") or 7):
        status = "stockout_risk"
    return {
        "ok": True,
        "total_stock": total_stock,
        "average_daily_demand": float(avg_daily_demand),
        "days_of_inventory": round(days_of_inventory, 2),
        "inventory_status": status,
        "finding_type": "confirmed",
        "formula": "Days of inventory = Available Stock / Average Daily Demand",
    }


def tool_list_confirmed_relationships(user, args: dict[str, Any]) -> dict[str, Any]:
    del args
    rels = get_joinable_relationships(user)
    return {
        "relationships": [
            {
                "id": r.id,
                "source_dataset_id": r.source_dataset_id,
                "source_column": r.source_column,
                "target_dataset_id": r.target_dataset_id,
                "target_column": r.target_column,
                "cardinality": r.cardinality,
            }
            for r in rels
        ]
    }


def tool_get_business_profile_context(user, args: dict[str, Any]) -> dict[str, Any]:
    del args
    ctx = build_analyst_context(user, dataset_ids=[])
    return {"ok": True, "business_profile": ctx.get("business_profile")}


def tool_search_local_holidays(user, args: dict[str, Any]) -> dict[str, Any]:
    """Fetch public holidays when country/year known; never invent holidays."""
    del user
    country = (args.get("country") or "").strip()
    year = int(args.get("year") or timezone.now().year)
    if not country:
        return {
            "ok": False,
            "error": "country is required.",
            "finding_type": "insufficient_data",
        }
    # Use Nager.Date public API (no key) when country code looks like ISO-2.
    code = country.upper() if len(country) == 2 else _country_to_iso(country)
    if not code:
        return {
            "ok": False,
            "error": f"Could not resolve ISO country code for '{country}'. Ask the user to confirm.",
            "finding_type": "insufficient_data",
        }
    url = f"https://date.nager.at/api/v3/PublicHolidays/{year}/{code}"
    retrieved = timezone.now()
    try:
        req = Request(url, headers={"User-Agent": "DCK-Dashboard-Analyst/1.0"})
        with urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "error": f"Holiday lookup failed: {exc}",
            "source_url": url,
            "retrieval_timestamp": retrieved.isoformat(),
            "finding_type": "insufficient_data",
        }
    holidays = [
        {
            "date": h.get("date"),
            "name": h.get("localName") or h.get("name"),
            "global": h.get("global"),
        }
        for h in payload
    ]
    return {
        "ok": True,
        "country_code": code,
        "year": year,
        "holidays": holidays,
        "source_url": url,
        "source_title": "Nager.Date Public Holidays API",
        "publication_date": None,
        "retrieval_timestamp": retrieved.isoformat(),
        "finding_type": "external_research",
        "caution": (
            "A holiday overlapping a sales decline is not proof of causation. "
            "Compare internal timing and segment evidence before claiming impact."
        ),
    }


def _country_to_iso(name: str) -> str | None:
    mapping = {
        "malaysia": "MY",
        "singapore": "SG",
        "united states": "US",
        "usa": "US",
        "united kingdom": "GB",
        "uk": "GB",
        "indonesia": "ID",
        "thailand": "TH",
        "vietnam": "VN",
        "philippines": "PH",
        "india": "IN",
        "australia": "AU",
        "canada": "CA",
        "germany": "DE",
        "france": "FR",
        "uae": "AE",
        "united arab emirates": "AE",
        "saudi arabia": "SA",
        "egypt": "EG",
    }
    return mapping.get(name.strip().lower())


def tool_search_economic_conditions(user, args: dict[str, Any]) -> dict[str, Any]:
    """Structured placeholder that refuses to invent economics without a verified source."""
    del user
    country = args.get("country") or ""
    topic = args.get("topic") or "inflation"
    return {
        "ok": True,
        "finding_type": "hypothesis",
        "summary": (
            f"No automatic economic feed is configured for '{topic}' in {country or 'unknown country'}. "
            "Provide a trusted source URL or enable an authorized data provider."
        ),
        "suggested_sources": [
            "National statistics agency",
            "Central bank publications",
            "IMF / World Bank official releases",
        ],
        "retrieval_timestamp": timezone.now().isoformat(),
    }


def tool_create_report(user, args: dict[str, Any]) -> dict[str, Any]:
    title = (args.get("title") or "Business Analysis Report").strip()
    report_type = args.get("report_type") or "custom"
    content = args.get("report_content") or {}
    sections = args.get("sections") or []
    evidence = args.get("evidence") or []
    investigation_id = args.get("investigation_id")
    conversation_id = args.get("conversation_id")
    parent_id = args.get("parent_report_id")

    parent = None
    version = 1
    if parent_id:
        parent = AIReport.objects.filter(user=user, id=parent_id).first()
        if parent:
            version = (parent.version or 1) + 1
            if not title:
                title = parent.title

    investigation = None
    if investigation_id:
        investigation = AIInvestigation.objects.filter(user=user, id=investigation_id).first()

    report = AIReport.objects.create(
        user=user,
        title=title,
        report_type=report_type,
        description=args.get("description") or "",
        status=args.get("status") or AIReport.Status.FINAL,
        conversation_id=conversation_id,
        investigation=investigation,
        parent_report=parent,
        version=version,
        report_period_start=_parse_date_arg(args.get("report_period_start")),
        report_period_end=_parse_date_arg(args.get("report_period_end")),
        report_content=content if isinstance(content, dict) else {"markdown": str(content)},
        report_configuration=args.get("report_configuration") or {},
        generated_by_model=getattr(settings, "GEMINI_MODEL", "") or "",
    )

    if not sections and isinstance(content, dict) and content.get("markdown"):
        sections = [
            {
                "title": "Report",
                "section_type": "body",
                "content": {"markdown": content.get("markdown")},
                "display_order": 0,
            }
        ]
    for idx, section in enumerate(sections):
        AIReportSection.objects.create(
            report=report,
            title=section.get("title") or f"Section {idx + 1}",
            section_type=section.get("section_type") or "body",
            content=section.get("content") or {},
            display_order=int(section.get("display_order") or idx),
        )
    for item in evidence:
        AIReportEvidence.objects.create(
            report=report,
            dataset_id=item.get("dataset_id"),
            metric_definition=item.get("metric_definition") or "",
            applied_filters=item.get("applied_filters") or [],
            query_summary=item.get("query_summary") or "",
            calculated_result=item.get("calculated_result") or {},
            source_type=item.get("source_type") or AIReportEvidence.SourceType.INTERNAL,
            external_source_url=item.get("external_source_url") or "",
            external_source_title=item.get("external_source_title") or "",
            publication_date=_parse_date_arg(item.get("publication_date")),
            retrieval_timestamp=timezone.now()
            if item.get("external_source_url")
            else None,
        )

    return {
        "ok": True,
        "report_id": report.id,
        "title": report.title,
        "version": report.version,
        "url_path": f"/reports/{report.id}",
    }


def tool_list_reports(user, args: dict[str, Any]) -> dict[str, Any]:
    del args
    reports = AIReport.objects.filter(user=user)[:50]
    return {
        "reports": [
            {
                "id": r.id,
                "title": r.title,
                "report_type": r.report_type,
                "status": r.status,
                "version": r.version,
                "generated_at": r.generated_at.isoformat(),
            }
            for r in reports
        ]
    }


def tool_get_report(user, args: dict[str, Any]) -> dict[str, Any]:
    report = AIReport.objects.filter(user=user, id=args.get("report_id")).first()
    if not report:
        return {"ok": False, "error": "Report not found."}
    return {"ok": True, "report": serialize_report(report)}


def _parse_date_arg(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value)[:10]).date()
    except ValueError:
        return None


def serialize_report(report: AIReport) -> dict[str, Any]:
    return {
        "id": report.id,
        "title": report.title,
        "report_type": report.report_type,
        "description": report.description,
        "status": report.status,
        "version": report.version,
        "parent_report_id": report.parent_report_id,
        "conversation_id": report.conversation_id,
        "investigation_id": report.investigation_id,
        "report_period_start": report.report_period_start.isoformat()
        if report.report_period_start
        else None,
        "report_period_end": report.report_period_end.isoformat()
        if report.report_period_end
        else None,
        "report_content": report.report_content or {},
        "report_configuration": report.report_configuration or {},
        "generated_by_model": report.generated_by_model,
        "generated_at": report.generated_at.isoformat(),
        "updated_at": report.updated_at.isoformat(),
        "sections": [
            {
                "id": s.id,
                "title": s.title,
                "section_type": s.section_type,
                "content": s.content,
                "display_order": s.display_order,
            }
            for s in report.sections.all()
        ],
        "evidence": [
            {
                "id": e.id,
                "dataset_id": e.dataset_id,
                "metric_definition": e.metric_definition,
                "applied_filters": e.applied_filters,
                "query_summary": e.query_summary,
                "calculated_result": e.calculated_result,
                "source_type": e.source_type,
                "external_source_url": e.external_source_url,
                "external_source_title": e.external_source_title,
                "publication_date": e.publication_date.isoformat()
                if e.publication_date
                else None,
                "retrieval_timestamp": e.retrieval_timestamp.isoformat()
                if e.retrieval_timestamp
                else None,
            }
            for e in report.evidence.all()
        ],
    }


ANALYST_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "list_available_datasets",
        "description": "List account datasets with display names and row counts.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "inspect_dataset",
        "description": "Compact dataset package: columns, stats, sample rows, date coverage.",
        "parameters": {
            "type": "object",
            "properties": {"dataset_id": {"type": "integer"}},
            "required": ["dataset_id"],
        },
    },
    {
        "name": "inspect_columns",
        "description": "Column-level statistics for a dataset.",
        "parameters": {
            "type": "object",
            "properties": {"dataset_id": {"type": "integer"}},
            "required": ["dataset_id"],
        },
    },
    {
        "name": "get_dataset_statistics",
        "description": "Alias of inspect_dataset focused on statistics.",
        "parameters": {
            "type": "object",
            "properties": {"dataset_id": {"type": "integer"}},
            "required": ["dataset_id"],
        },
    },
    {
        "name": "get_date_coverage",
        "description": "Return date coverage for a dataset.",
        "parameters": {
            "type": "object",
            "properties": {"dataset_id": {"type": "integer"}},
            "required": ["dataset_id"],
        },
    },
    {
        "name": "get_column_distribution",
        "description": "Distribution and stats for one column.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "column": {"type": "string"},
            },
            "required": ["dataset_id", "column"],
        },
    },
    {
        "name": "get_data_quality_summary",
        "description": "Nulls/duplicates quality summary for a dataset.",
        "parameters": {
            "type": "object",
            "properties": {"dataset_id": {"type": "integer"}},
            "required": ["dataset_id"],
        },
    },
    {
        "name": "query_dataset",
        "description": "Run a validated aggregation query on account data.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "filters": {"type": "array", "items": {"type": "object"}},
                "limit": {"type": "integer"},
                "join_dataset_ids": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "aggregate_dataset",
        "description": "KPI-style aggregation without dimensions.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "filters": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "group_by_dimension",
        "description": "Aggregate a measure grouped by one dimension.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "dimension": {"type": "string"},
                "filters": {"type": "array", "items": {"type": "object"}},
                "limit": {"type": "integer"},
            },
            "required": ["dataset_id", "dimension"],
        },
    },
    {
        "name": "compare_periods",
        "description": "Compare current vs previous period for a measure.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "date_column": {"type": "string"},
                "start": {"type": "string"},
                "end": {"type": "string"},
            },
            "required": ["dataset_id", "date_column"],
        },
    },
    {
        "name": "calculate_growth",
        "description": "Absolute and percent change between two values or periods.",
        "parameters": {
            "type": "object",
            "properties": {
                "current_value": {"type": "number"},
                "previous_value": {"type": "number"},
                "dataset_id": {"type": "integer"},
                "date_column": {"type": "string"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "identify_top_contributors",
        "description": "Top segments contributing to a measure.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "dimension": {"type": "string"},
                "filters": {"type": "array", "items": {"type": "object"}},
                "limit": {"type": "integer"},
            },
            "required": ["dataset_id", "dimension"],
        },
    },
    {
        "name": "identify_bottom_contributors",
        "description": "Lowest-performing segments for a measure.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "dimension": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": ["dataset_id", "dimension"],
        },
    },
    {
        "name": "investigate_metric_change",
        "description": "Verify a metric change and optionally decompose by dimension.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "date_column": {"type": "string"},
                "dimension": {"type": "string"},
                "start": {"type": "string"},
                "end": {"type": "string"},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "calculate_inventory_coverage",
        "description": "Days of inventory = stock / average daily demand when both exist.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "stock_dataset_id": {"type": "integer"},
                "stock_column": {"type": "string"},
                "demand_column": {"type": "string"},
                "average_daily_demand": {"type": "number"},
                "period_days": {"type": "number"},
            },
            "required": ["stock_column"],
        },
    },
    {
        "name": "list_confirmed_relationships",
        "description": "List confirmed enabled relationships only.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_business_profile_context",
        "description": "Return stored business profile context.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "search_local_holidays",
        "description": "Look up official public holidays for a country/year via verified API.",
        "parameters": {
            "type": "object",
            "properties": {
                "country": {"type": "string"},
                "year": {"type": "integer"},
            },
            "required": ["country"],
        },
    },
    {
        "name": "search_economic_conditions",
        "description": "Economic context helper — does not invent figures without sources.",
        "parameters": {
            "type": "object",
            "properties": {
                "country": {"type": "string"},
                "topic": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "create_report",
        "description": "Persist a professional report from investigation findings.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "report_type": {"type": "string"},
                "description": {"type": "string"},
                "report_content": {"type": "object"},
                "sections": {"type": "array", "items": {"type": "object"}},
                "evidence": {"type": "array", "items": {"type": "object"}},
                "investigation_id": {"type": "integer"},
                "conversation_id": {"type": "integer"},
                "parent_report_id": {"type": "integer"},
                "report_period_start": {"type": "string"},
                "report_period_end": {"type": "string"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "list_reports",
        "description": "List saved AI reports for this account.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_report",
        "description": "Fetch a saved report by id.",
        "parameters": {
            "type": "object",
            "properties": {"report_id": {"type": "integer"}},
            "required": ["report_id"],
        },
    },
]

ANALYST_TOOL_HANDLERS: dict[str, ToolHandler] = {
    "list_available_datasets": tool_list_available_datasets,
    "inspect_dataset": tool_inspect_dataset,
    "inspect_columns": tool_inspect_columns,
    "get_dataset_statistics": tool_get_dataset_statistics,
    "get_date_coverage": tool_get_date_coverage,
    "get_column_distribution": tool_get_column_distribution,
    "get_data_quality_summary": tool_get_data_quality_summary,
    "query_dataset": tool_query_dataset,
    "aggregate_dataset": tool_aggregate_dataset,
    "group_by_dimension": tool_group_by_dimension,
    "compare_periods": tool_compare_periods,
    "calculate_growth": tool_calculate_growth,
    "identify_top_contributors": tool_identify_top_contributors,
    "identify_bottom_contributors": tool_identify_bottom_contributors,
    "investigate_metric_change": tool_investigate_metric_change,
    "calculate_inventory_coverage": tool_calculate_inventory_coverage,
    "list_confirmed_relationships": tool_list_confirmed_relationships,
    "get_business_profile_context": tool_get_business_profile_context,
    "search_local_holidays": tool_search_local_holidays,
    "search_economic_conditions": tool_search_economic_conditions,
    "create_report": tool_create_report,
    "list_reports": tool_list_reports,
    "get_report": tool_get_report,
}


def execute_analyst_tool(user, name: str, args: dict[str, Any]) -> dict[str, Any]:
    handler = ANALYST_TOOL_HANDLERS.get(name)
    if not handler:
        return {"ok": False, "error": f"Unknown tool '{name}'."}
    try:
        result = handler(user, args or {})
        return result if isinstance(result, dict) else {"ok": True, "result": result}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
