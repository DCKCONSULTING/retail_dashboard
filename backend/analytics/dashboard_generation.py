from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.utils import timezone

from analytics.dashboard_tools import (
    get_or_create_default_dashboard,
    refresh_widget_data,
    serialize_dashboard,
)
from analytics.display_names import get_display_name_service
from analytics.joins import get_joinable_relationships, load_dataset_rows
from analytics.metric_discovery import discover_metrics_for_user
from analytics.models import (
    Dashboard,
    DashboardWidget,
    Dataset,
    DatasetColumn,
    MetricDefinition,
)
from analytics.query_engine import execute_query

DATE_RE = re.compile(r"(date|time|day|month|year|period|timestamp)", re.I)
MONEY_RE = re.compile(
    r"(sales|revenue|amount|total|price|cost|profit|margin|myr|usd|eur|fee|value)",
    re.I,
)
QTY_RE = re.compile(r"(qty|quantity|units|stock|inventory|count|volume)", re.I)
ID_RE = re.compile(r"(^id$|_id$|uuid|guid|code$|sku)", re.I)
CATEGORY_RE = re.compile(
    r"(category|region|city|country|outlet|store|brand|segment|status|type|color|size|material)",
    re.I,
)
NAME_RE = re.compile(r"(name|product|customer|client|item)", re.I)


@dataclass
class ColumnInsight:
    dataset_id: int
    dataset_name: str
    name: str
    inferred_type: str
    semantic_type: str
    is_measure: bool
    is_dimension: bool
    is_identifier: bool
    is_date: bool
    is_money: bool
    is_quantity: bool
    is_category: bool


@dataclass
class DatasetInsight:
    dataset: Dataset
    columns: list[ColumnInsight] = field(default_factory=list)

    @property
    def measures(self) -> list[ColumnInsight]:
        return [c for c in self.columns if c.is_measure and not c.is_identifier]

    @property
    def dimensions(self) -> list[ColumnInsight]:
        return [c for c in self.columns if c.is_dimension or c.is_category]

    @property
    def dates(self) -> list[ColumnInsight]:
        return [c for c in self.columns if c.is_date]

    @property
    def identifiers(self) -> list[ColumnInsight]:
        return [c for c in self.columns if c.is_identifier]


def _fingerprint(*parts: Any) -> str:
    raw = "|".join(str(p) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]


def compute_data_version(user) -> str:
    datasets = Dataset.objects.filter(user=user).values_list(
        "id", "row_count", "updated_at"
    )
    cols = DatasetColumn.objects.filter(dataset__user=user).values_list(
        "id", "original_name", "semantic_type", "is_measure", "is_dimension"
    )
    rels = get_joinable_relationships(user)
    blob = [
        f"d:{d[0]}:{d[1]}:{d[2].isoformat() if d[2] else ''}" for d in datasets
    ]
    blob += [f"c:{c[0]}:{c[1]}:{c[2]}:{c[3]}:{c[4]}" for c in cols]
    blob += [f"r:{r.id}:{r.updated_at.isoformat()}" for r in rels]
    metrics = MetricDefinition.objects.filter(user=user).values_list("id", "formula")
    blob += [f"m:{m[0]}:{m[1]}" for m in metrics]
    return hashlib.sha1("\n".join(sorted(blob)).encode("utf-8")).hexdigest()[:40]


def _classify_column(dataset: Dataset, col: DatasetColumn) -> ColumnInsight:
    name = col.original_name or ""
    semantic = (col.semantic_type or "").lower()
    inferred = (col.inferred_type or "").lower()
    is_identifier = semantic == "identifier" or bool(ID_RE.search(name))
    is_date = (
        semantic in {"date", "datetime", "timestamp"}
        or inferred in {"date", "datetime"}
        or bool(DATE_RE.search(name))
    )
    is_money = bool(MONEY_RE.search(name)) and not is_identifier
    is_quantity = bool(QTY_RE.search(name)) and not is_identifier
    is_category = bool(CATEGORY_RE.search(name)) or (
        col.is_dimension and not is_date and not is_identifier
    )
    is_measure = (
        col.is_measure
        or semantic == "measure"
        or (
            inferred in {"integer", "float", "number", "decimal"}
            and not is_identifier
            and not is_date
            and (is_money or is_quantity or col.is_measure)
        )
    )
    return ColumnInsight(
        dataset_id=dataset.id,
        dataset_name=dataset.name,
        name=name,
        inferred_type=inferred,
        semantic_type=semantic,
        is_measure=bool(is_measure and not is_identifier),
        is_dimension=bool(col.is_dimension or is_category or is_date),
        is_identifier=is_identifier,
        is_date=is_date,
        is_money=is_money,
        is_quantity=is_quantity,
        is_category=is_category,
    )


def analyze_account_data(user) -> list[DatasetInsight]:
    datasets = list(
        Dataset.objects.filter(user=user).prefetch_related("columns").order_by("name")
    )
    insights: list[DatasetInsight] = []
    for ds in datasets:
        cols = [_classify_column(ds, c) for c in ds.columns.all()]
        insights.append(DatasetInsight(dataset=ds, columns=cols))
    return insights


def _column_override(dataset_id: int, column_name: str) -> str | None:
    col = DatasetColumn.objects.filter(
        dataset_id=dataset_id, original_name=column_name
    ).first()
    if not col:
        return None
    if col.display_name:
        return col.display_name
    return (col.user_override or {}).get("display_name")


def _kpi_title(col: ColumnInsight, aggregation: str) -> str:
    svc = get_display_name_service()
    if aggregation == "count" and not col.name:
        return f"{svc.format_dataset_name(col.dataset_name)} Rows"
    return svc.format_metric_name(
        column_name=col.name,
        aggregation=aggregation,
        override=_column_override(col.dataset_id, col.name),
    )


def _layout_for(section: str, index: int) -> dict[str, int]:
    """Deterministic dense layout by section without hardcoding business content."""
    if section == "overview":
        return {"x": (index % 4) * 3, "y": 0, "w": 3, "h": 2}
    if section == "trends":
        return {"x": (index % 2) * 6, "y": 2, "w": 6, "h": 4}
    if section == "breakdown":
        return {"x": (index % 2) * 6, "y": 6, "w": 6, "h": 4}
    if section == "rankings":
        return {"x": (index % 2) * 6, "y": 10, "w": 6, "h": 4}
    if section == "tables":
        return {"x": 0, "y": 14, "w": 12, "h": 5}
    if section == "alerts":
        return {"x": (index % 2) * 6, "y": 19, "w": 6, "h": 3}
    if section == "cross":
        return {"x": (index % 2) * 6, "y": 22, "w": 6, "h": 4}
    return {"x": 0, "y": 26 + index * 4, "w": 6, "h": 4}


def _candidate_specs(user, insights: list[DatasetInsight]) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    overview_i = trends_i = breakdown_i = ranking_i = table_i = alert_i = cross_i = 0

    # Ensure metrics exist for KPI candidates.
    discover_metrics_for_user(user)
    metrics = list(MetricDefinition.objects.filter(user=user)[:12])

    for metric in metrics:
        source_ids = metric.source_datasets or []
        dataset_id = source_ids[0] if source_ids else None
        if not dataset_id:
            continue
        fp = _fingerprint("kpi", "metric", metric.id, metric.formula)
        svc = get_display_name_service()
        metric_title = svc.format_metric_name(
            column_name=metric.source_column or metric.name,
            aggregation=metric.aggregation,
            metric_name=metric.name,
        )
        specs.append(
            {
                "fingerprint": fp,
                "title": metric_title,
                "description": metric.description or f"From {metric.formula}",
                "widget_type": DashboardWidget.WidgetType.KPI,
                "visualization": DashboardWidget.Visualization.KPI,
                "section": "overview",
                "layout": _layout_for("overview", overview_i),
                "data_source_config": {
                    "type": "internal_metric",
                    "metric_id": metric.id,
                    "dataset_id": dataset_id,
                },
                "query_config": {"metric_id": metric.id},
                "display_config": {
                    "format": metric.format or "number",
                    "comparison": None,
                },
                "source_metadata": {
                    "metric_id": metric.id,
                    "formula": metric.formula,
                    "column_name": metric.source_column,
                    "display_name": metric_title,
                },
            }
        )
        overview_i += 1
        if overview_i >= 8:
            break

    # Dataset-derived KPIs if metrics sparse
    if overview_i < 4:
        for insight in insights:
            for col in insight.identifiers[:2]:
                fp = _fingerprint("kpi", "distinct", insight.dataset.id, col.name)
                specs.append(
                    {
                        "fingerprint": fp,
                        "title": _kpi_title(col, "count_distinct"),
                        "description": f"Distinct values in {insight.dataset.name}",
                        "widget_type": DashboardWidget.WidgetType.KPI,
                        "visualization": DashboardWidget.Visualization.KPI,
                        "section": "overview",
                        "layout": _layout_for("overview", overview_i),
                        "data_source_config": {
                            "type": "internal_dataset",
                            "dataset_id": insight.dataset.id,
                        },
                        "query_config": {
                            "dataset_id": insight.dataset.id,
                            "measure": col.name,
                            "aggregation": "count_distinct",
                            "dimensions": [],
                        },
                        "display_config": {"format": "number"},
                        "source_metadata": {"column": col.name},
                    }
                )
                overview_i += 1
            for col in insight.measures[:2]:
                agg = "sum" if (col.is_money or col.is_quantity) else "avg"
                fp = _fingerprint("kpi", agg, insight.dataset.id, col.name)
                specs.append(
                    {
                        "fingerprint": fp,
                        "title": _kpi_title(col, agg),
                        "description": f"{agg.upper()} of {col.name}",
                        "widget_type": DashboardWidget.WidgetType.KPI,
                        "visualization": DashboardWidget.Visualization.KPI,
                        "section": "overview",
                        "layout": _layout_for("overview", overview_i),
                        "data_source_config": {
                            "type": "internal_dataset",
                            "dataset_id": insight.dataset.id,
                        },
                        "query_config": {
                            "dataset_id": insight.dataset.id,
                            "measure": col.name,
                            "aggregation": agg,
                            "dimensions": [],
                        },
                        "display_config": {
                            "format": "currency" if col.is_money else "number"
                        },
                        "source_metadata": {"column": col.name, "aggregation": agg},
                    }
                )
                overview_i += 1
            if overview_i >= 8:
                break

    # Trends: date + measure
    for insight in insights:
        if not insight.dates or not insight.measures:
            continue
        date_col = insight.dates[0]
        measure = next(
            (m for m in insight.measures if m.is_money or m.is_quantity),
            insight.measures[0],
        )
        fp = _fingerprint("trend", insight.dataset.id, date_col.name, measure.name)
        svc = get_display_name_service()
        specs.append(
            {
                "fingerprint": fp,
                "title": svc.format_widget_title(
                    column_name=measure.name,
                    aggregation="sum",
                    kind="trend",
                ),
                "description": (
                    f"{svc.format_dataset_name(insight.dataset.name)} trend by "
                    f"{svc.format_column_name(date_col.name)}"
                ),
                "widget_type": DashboardWidget.WidgetType.CHART,
                "visualization": DashboardWidget.Visualization.LINE,
                "section": "trends",
                "layout": _layout_for("trends", trends_i),
                "data_source_config": {
                    "type": "internal_dataset",
                    "dataset_id": insight.dataset.id,
                },
                "query_config": {
                    "dataset_id": insight.dataset.id,
                    "measure": measure.name,
                    "aggregation": "sum",
                    "dimensions": [date_col.name],
                    "sort": [{"column": "dimension", "direction": "asc"}],
                    "limit": 60,
                },
                "display_config": {
                    "show_legend": True,
                    "measure_label": svc.format_metric_name(
                        column_name=measure.name, aggregation="sum"
                    ),
                    "dimension_label": svc.format_column_name(date_col.name),
                },
                "source_metadata": {
                    "date_column": date_col.name,
                    "measure": measure.name,
                    "display_name": svc.format_metric_name(
                        column_name=measure.name, aggregation="sum"
                    ),
                },
            }
        )
        trends_i += 1
        if trends_i >= 2:
            break

    # Breakdowns: category dims + measures
    for insight in insights:
        cats = [c for c in insight.columns if c.is_category][:3]
        measure = next(
            (m for m in insight.measures if m.is_money or m.is_quantity),
            insight.measures[0] if insight.measures else None,
        )
        if not cats:
            continue
        for cat in cats[:2]:
            svc = get_display_name_service()
            if measure:
                fp = _fingerprint(
                    "break", insight.dataset.id, cat.name, measure.name
                )
                specs.append(
                    {
                        "fingerprint": fp,
                        "title": svc.format_widget_title(
                            column_name=measure.name,
                            aggregation="sum",
                            dimension=cat.name,
                            kind="breakdown",
                        ),
                        "description": (
                            f"Breakdown in {svc.format_dataset_name(insight.dataset.name)}"
                        ),
                        "widget_type": DashboardWidget.WidgetType.CHART,
                        "visualization": DashboardWidget.Visualization.BAR
                        if breakdown_i % 2 == 0
                        else DashboardWidget.Visualization.DONUT,
                        "section": "breakdown",
                        "layout": _layout_for("breakdown", breakdown_i),
                        "data_source_config": {
                            "type": "internal_dataset",
                            "dataset_id": insight.dataset.id,
                        },
                        "query_config": {
                            "dataset_id": insight.dataset.id,
                            "measure": measure.name,
                            "aggregation": "sum",
                            "dimensions": [cat.name],
                            "sort": [{"column": "value", "direction": "desc"}],
                            "limit": 12,
                        },
                        "display_config": {
                            "show_legend": True,
                            "measure_label": svc.format_metric_name(
                                column_name=measure.name, aggregation="sum"
                            ),
                            "dimension_label": svc.format_column_name(cat.name),
                        },
                        "source_metadata": {
                            "dimension": cat.name,
                            "measure": measure.name,
                        },
                    }
                )
            else:
                fp = _fingerprint("break", "count", insight.dataset.id, cat.name)
                specs.append(
                    {
                        "fingerprint": fp,
                        "title": svc.format_widget_title(
                            dimension=cat.name, kind="count_by"
                        ),
                        "description": (
                            f"Counts in {svc.format_dataset_name(insight.dataset.name)}"
                        ),
                        "widget_type": DashboardWidget.WidgetType.CHART,
                        "visualization": DashboardWidget.Visualization.BAR,
                        "section": "breakdown",
                        "layout": _layout_for("breakdown", breakdown_i),
                        "data_source_config": {
                            "type": "internal_dataset",
                            "dataset_id": insight.dataset.id,
                        },
                        "query_config": {
                            "dataset_id": insight.dataset.id,
                            "aggregation": "count",
                            "dimensions": [cat.name],
                            "limit": 12,
                        },
                        "display_config": {
                            "dimension_label": svc.format_column_name(cat.name),
                        },
                        "source_metadata": {"dimension": cat.name},
                    }
                )
            breakdown_i += 1
            if breakdown_i >= 4:
                break
        if breakdown_i >= 4:
            break

    # Rankings: name-like dimensions
    for insight in insights:
        rank_dim = next(
            (
                c
                for c in insight.columns
                if NAME_RE.search(c.name) and not c.is_identifier
            ),
            next((c for c in insight.columns if c.is_category), None),
        )
        measure = next(
            (m for m in insight.measures if m.is_money or m.is_quantity),
            insight.measures[0] if insight.measures else None,
        )
        if not rank_dim or not measure:
            continue
        fp = _fingerprint("rank", insight.dataset.id, rank_dim.name, measure.name)
        svc = get_display_name_service()
        specs.append(
            {
                "fingerprint": fp,
                "title": svc.format_widget_title(
                    dimension=rank_dim.name, kind="ranking"
                ),
                "description": (
                    f"Ranked by {svc.format_metric_name(column_name=measure.name, aggregation='sum')}"
                ),
                "widget_type": DashboardWidget.WidgetType.RANKING,
                "visualization": DashboardWidget.Visualization.HBAR,
                "section": "rankings",
                "layout": _layout_for("rankings", ranking_i),
                "data_source_config": {
                    "type": "internal_dataset",
                    "dataset_id": insight.dataset.id,
                },
                "query_config": {
                    "dataset_id": insight.dataset.id,
                    "measure": measure.name,
                    "aggregation": "sum",
                    "dimensions": [rank_dim.name],
                    "sort": [{"column": "value", "direction": "desc"}],
                    "limit": 10,
                },
                "display_config": {
                    "measure_label": svc.format_metric_name(
                        column_name=measure.name, aggregation="sum"
                    ),
                    "dimension_label": svc.format_column_name(rank_dim.name),
                },
                "source_metadata": {
                    "dimension": rank_dim.name,
                    "measure": measure.name,
                },
            }
        )
        ranking_i += 1
        if ranking_i >= 2:
            break

    # Detail tables
    for insight in insights[:2]:
        fp = _fingerprint("table", insight.dataset.id)
        svc = get_display_name_service()
        specs.append(
            {
                "fingerprint": fp,
                "title": svc.format_widget_title(
                    dataset_name=insight.dataset.name, kind="table"
                ),
                "description": "Sample of recent records",
                "widget_type": DashboardWidget.WidgetType.TABLE,
                "visualization": DashboardWidget.Visualization.TABLE,
                "section": "tables",
                "layout": _layout_for("tables", table_i),
                "data_source_config": {
                    "type": "internal_dataset",
                    "dataset_id": insight.dataset.id,
                },
                "query_config": {
                    "dataset_id": insight.dataset.id,
                    "aggregation": "count",
                    "dimensions": [
                        c.name
                        for c in insight.columns
                        if not c.is_identifier or True
                    ][:1],
                    "limit": 25,
                    "_table_preview": True,
                },
                "display_config": {
                    "mode": "preview",
                    "column_labels": {
                        c.name: svc.format_column_name(
                            c.name,
                            override=_column_override(insight.dataset.id, c.name),
                        )
                        for c in insight.columns
                    },
                },
                "source_metadata": {"dataset_id": insight.dataset.id},
            }
        )
        table_i += 1

    # Cross-dataset when joinable
    rels = get_joinable_relationships(user)
    for rel in rels[:2]:
        source = next(
            (i for i in insights if i.dataset.id == rel.source_dataset_id), None
        )
        target = next(
            (i for i in insights if i.dataset.id == rel.target_dataset_id), None
        )
        if not source or not target:
            continue
        measure = next(
            (m for m in target.measures if m.is_money or m.is_quantity),
            target.measures[0] if target.measures else None,
        )
        dim = next((c for c in source.columns if c.is_category), None)
        if not measure:
            continue
        fp = _fingerprint(
            "cross",
            rel.id,
            measure.name,
            dim.name if dim else rel.source_column,
        )
        svc = get_display_name_service()
        specs.append(
            {
                "fingerprint": fp,
                "title": (
                    f"{svc.format_dataset_name(target.dataset.name)} via "
                    f"{svc.format_dataset_name(source.dataset.name)}"
                ),
                "description": (
                    f"Join on {svc.format_column_name(rel.source_column)} → "
                    f"{svc.format_column_name(rel.target_column)}"
                ),
                "widget_type": DashboardWidget.WidgetType.CHART,
                "visualization": DashboardWidget.Visualization.BAR,
                "section": "cross",
                "layout": _layout_for("cross", cross_i),
                "data_source_config": {
                    "type": "internal_join",
                    "dataset_id": target.dataset.id,
                    "join_dataset_ids": [source.dataset.id],
                    "relationship_id": rel.id,
                },
                "query_config": {
                    "dataset_id": target.dataset.id,
                    "join_dataset_ids": [source.dataset.id],
                    "measure": measure.name,
                    "aggregation": "sum",
                    "dimensions": [dim.name] if dim else [rel.target_column],
                    "limit": 12,
                },
                "display_config": {
                    "measure_label": svc.format_metric_name(
                        column_name=measure.name, aggregation="sum"
                    ),
                    "dimension_label": svc.format_column_name(
                        dim.name if dim else rel.target_column
                    ),
                },
                "source_metadata": {"relationship_id": rel.id},
            }
        )
        cross_i += 1

    # Data quality alerts from actual null/duplicate scans (limited)
    for insight in insights[:3]:
        rows = load_dataset_rows(insight.dataset, limit=500)
        if not rows:
            continue
        for col in insight.columns[:8]:
            values = [r.get(col.name) for r in rows]
            nulls = sum(1 for v in values if v is None or v == "")
            null_pct = nulls / len(values) if values else 0
            if null_pct >= 0.25:
                fp = _fingerprint("alert", "nulls", insight.dataset.id, col.name)
                svc = get_display_name_service()
                col_label = svc.format_column_name(col.name)
                specs.append(
                    {
                        "fingerprint": fp,
                        "title": svc.format_widget_title(
                            column_name=col.name, kind="alert_nulls"
                        ),
                        "description": (
                            f"{null_pct:.0%} of sampled rows in "
                            f"{svc.format_dataset_name(insight.dataset.name)} "
                            f"are empty for {col_label}."
                        ),
                        "widget_type": DashboardWidget.WidgetType.ALERT,
                        "visualization": DashboardWidget.Visualization.TEXT,
                        "section": "alerts",
                        "layout": _layout_for("alerts", alert_i),
                        "data_source_config": {
                            "type": "internal_dataset",
                            "dataset_id": insight.dataset.id,
                        },
                        "query_config": {},
                        "display_config": {
                            "severity": "medium" if null_pct < 0.5 else "high"
                        },
                        "cached_data": {
                            "ok": True,
                            "kind": "alert",
                            "severity": "medium" if null_pct < 0.5 else "high",
                            "value": null_pct,
                            "explanation": (
                                f"{nulls} of {len(values)} sampled values are missing "
                                f"in {col_label}."
                            ),
                        },
                        "source_metadata": {
                            "column": col.name,
                            "display_name": col_label,
                            "null_pct": null_pct,
                        },
                    }
                )
                alert_i += 1
            if col.is_identifier:
                non_null = [str(v) for v in values if v is not None and v != ""]
                dupes = len(non_null) - len(set(non_null))
                if dupes > 0:
                    fp = _fingerprint("alert", "dupes", insight.dataset.id, col.name)
                    svc = get_display_name_service()
                    col_label = svc.format_column_name(col.name)
                    specs.append(
                        {
                            "fingerprint": fp,
                            "title": svc.format_widget_title(
                                column_name=col.name, kind="alert_dupes"
                            ),
                            "description": (
                                f"Found {dupes} duplicate identifier values in "
                                f"{svc.format_dataset_name(insight.dataset.name)}."
                            ),
                            "widget_type": DashboardWidget.WidgetType.ALERT,
                            "visualization": DashboardWidget.Visualization.TEXT,
                            "section": "alerts",
                            "layout": _layout_for("alerts", alert_i),
                            "data_source_config": {
                                "type": "internal_dataset",
                                "dataset_id": insight.dataset.id,
                            },
                            "query_config": {},
                            "display_config": {"severity": "high"},
                            "cached_data": {
                                "ok": True,
                                "kind": "alert",
                                "severity": "high",
                                "value": dupes,
                                "explanation": (
                                    f"{dupes} duplicate {col_label} values detected in sample."
                                ),
                            },
                            "source_metadata": {
                                "column": col.name,
                                "display_name": col_label,
                                "duplicates": dupes,
                            },
                        }
                    )
                    alert_i += 1
            if alert_i >= 4:
                break
        if alert_i >= 4:
            break

    # Deduplicate fingerprints
    seen = set()
    unique = []
    for spec in specs:
        if spec["fingerprint"] in seen:
            continue
        seen.add(spec["fingerprint"])
        unique.append(spec)
    return unique


def _refresh_table_preview(user, widget: DashboardWidget) -> None:
    ds_id = (widget.data_source_config or {}).get("dataset_id")
    if not ds_id:
        return
    dataset = Dataset.objects.filter(user=user, id=ds_id).first()
    if not dataset:
        widget.cached_data = {"ok": False, "error": "Dataset unavailable."}
        widget.save(update_fields=["cached_data", "updated_at"])
        return
    rows = load_dataset_rows(dataset, limit=25)
    widget.cached_data = {
        "ok": True,
        "kind": "table",
        "rows": rows,
        "attribution": {"dataset_id": dataset.id, "dataset_name": dataset.name},
    }
    widget.last_refreshed_at = timezone.now()
    widget.save(update_fields=["cached_data", "last_refreshed_at", "updated_at"])


def _upsert_widget(dashboard: Dashboard, spec: dict[str, Any], user) -> DashboardWidget:
    existing = DashboardWidget.objects.filter(
        dashboard=dashboard, fingerprint=spec["fingerprint"]
    ).first()
    if existing and existing.manually_modified:
        return existing
    if existing:
        # Refresh data; preserve layout if user moved it (layout changes mark manually_modified ideally)
        for field in (
            "title",
            "description",
            "widget_type",
            "visualization",
            "data_source_config",
            "query_config",
            "display_config",
            "section",
            "source_metadata",
        ):
            setattr(existing, field, spec.get(field) or getattr(existing, field))
        if not existing.manually_modified:
            existing.layout = spec.get("layout") or existing.layout
        existing.generation_method = DashboardWidget.GenerationMethod.AUTO
        existing.save()
        widget = existing
    else:
        widget = DashboardWidget.objects.create(
            dashboard=dashboard,
            title=spec["title"],
            description=spec.get("description") or "",
            widget_type=spec["widget_type"],
            visualization=spec["visualization"],
            data_source_config=spec.get("data_source_config") or {},
            query_config=spec.get("query_config") or {},
            display_config=spec.get("display_config") or {},
            layout=spec.get("layout") or {},
            generation_method=DashboardWidget.GenerationMethod.AUTO,
            source_metadata=spec.get("source_metadata") or {},
            section=spec.get("section") or "",
            fingerprint=spec["fingerprint"],
            cached_data=spec.get("cached_data") or {},
        )

    if widget.widget_type == DashboardWidget.WidgetType.ALERT and spec.get("cached_data"):
        widget.cached_data = spec["cached_data"]
        widget.last_refreshed_at = timezone.now()
        widget.save(update_fields=["cached_data", "last_refreshed_at", "updated_at"])
    elif (widget.display_config or {}).get("mode") == "preview" or (
        widget.query_config or {}
    ).get("_table_preview"):
        _refresh_table_preview(user, widget)
    else:
        refresh_widget_data(user, widget)
    return widget


class DashboardGenerationService:
    """Analyze account data and auto-compose a BI dashboard."""

    def __init__(self, user):
        self.user = user

    def should_generate(self, dashboard: Dashboard, *, force: bool = False) -> bool:
        if force:
            return True
        version = compute_data_version(self.user)
        if dashboard.generation_status == Dashboard.GenerationStatus.READY:
            if dashboard.generated_from_data_version == version and dashboard.widgets.exists():
                return False
            return True
        if dashboard.generation_status in {
            Dashboard.GenerationStatus.PENDING,
            Dashboard.GenerationStatus.NEEDS_REFRESH,
            Dashboard.GenerationStatus.FAILED,
        }:
            return True
        if not dashboard.widgets.exists() and Dataset.objects.filter(user=self.user).exists():
            return True
        return False

    def generate(self, *, force: bool = False) -> dict[str, Any]:
        dashboard = get_or_create_default_dashboard(self.user)
        insights = analyze_account_data(self.user)
        version = compute_data_version(self.user)

        if not insights:
            dashboard.generation_status = Dashboard.GenerationStatus.READY
            dashboard.generated_from_data_version = version
            dashboard.last_generated_at = timezone.now()
            dashboard.generation_error = ""
            dashboard.description = "Connect data to generate business intelligence."
            dashboard.save()
            payload = serialize_dashboard(dashboard)
            payload["stats"] = {
                "dataset_count": 0,
                "metric_count": 0,
                "widget_count": 0,
            }
            payload["generation_status"] = dashboard.generation_status
            payload["filters"] = []
            payload["sections"] = []
            return payload

        if not self.should_generate(dashboard, force=force):
            payload = serialize_dashboard(dashboard)
            payload["generation_status"] = dashboard.generation_status
            payload["filters"] = self._available_filters(insights)
            payload["sections"] = self._section_summary(dashboard)
            payload["stats"] = {
                "dataset_count": len(insights),
                "metric_count": MetricDefinition.objects.filter(user=self.user).count(),
                "widget_count": dashboard.widgets.count(),
            }
            return payload

        dashboard.generation_status = Dashboard.GenerationStatus.GENERATING
        dashboard.generation_error = ""
        dashboard.save(
            update_fields=["generation_status", "generation_error", "updated_at"]
        )

        try:
            with transaction.atomic():
                specs = _candidate_specs(self.user, insights)
                keep_fps = {s["fingerprint"] for s in specs}
                for spec in specs:
                    _upsert_widget(dashboard, spec, self.user)

                # Remove stale auto widgets that are no longer supported by data,
                # but preserve manual/AI widgets and manually modified ones.
                stale = DashboardWidget.objects.filter(
                    dashboard=dashboard,
                    generation_method=DashboardWidget.GenerationMethod.AUTO,
                    manually_modified=False,
                ).exclude(fingerprint__in=keep_fps)
                stale.delete()

                dashboard.generation_status = Dashboard.GenerationStatus.READY
                dashboard.generated_from_data_version = version
                dashboard.last_generated_at = timezone.now()
                dashboard.name = dashboard.name or "Business Intelligence"
                if dashboard.name == "My Dashboard":
                    dashboard.name = "Business Intelligence"
                dashboard.description = (
                    f"Auto-generated from {len(insights)} dataset"
                    f"{'' if len(insights) == 1 else 's'}."
                )
                dashboard.configuration = {
                    **(dashboard.configuration or {}),
                    "filters": self._available_filters(insights),
                    "data_version": version,
                }
                dashboard.save()
        except Exception as exc:  # noqa: BLE001
            dashboard.generation_status = Dashboard.GenerationStatus.FAILED
            dashboard.generation_error = str(exc)
            dashboard.save(
                update_fields=["generation_status", "generation_error", "updated_at"]
            )
            raise

        payload = serialize_dashboard(dashboard)
        payload["generation_status"] = dashboard.generation_status
        payload["filters"] = self._available_filters(insights)
        payload["sections"] = self._section_summary(dashboard)
        payload["stats"] = {
            "dataset_count": len(insights),
            "metric_count": MetricDefinition.objects.filter(user=self.user).count(),
            "widget_count": dashboard.widgets.count(),
        }
        return payload

    def _available_filters(self, insights: list[DatasetInsight]) -> list[dict[str, Any]]:
        svc = get_display_name_service()
        filters = []
        for insight in insights:
            for col in insight.dates[:1]:
                filters.append(
                    {
                        "type": "date_range",
                        "dataset_id": insight.dataset.id,
                        "column": col.name,
                        "label": svc.format_filter_label(
                            col.name,
                            dataset_name=insight.dataset.name,
                            include_dataset=True,
                        ),
                    }
                )
            for col in [c for c in insight.columns if c.is_category][:3]:
                filters.append(
                    {
                        "type": "dimension",
                        "dataset_id": insight.dataset.id,
                        "column": col.name,
                        "label": svc.format_filter_label(
                            col.name,
                            dataset_name=insight.dataset.name,
                            include_dataset=True,
                        ),
                    }
                )
        return filters[:10]

    def _section_summary(self, dashboard: Dashboard) -> list[dict[str, Any]]:
        counts: dict[str, int] = {}
        for w in dashboard.widgets.all():
            section = w.section or "other"
            counts[section] = counts.get(section, 0) + 1
        order = [
            "overview",
            "trends",
            "breakdown",
            "rankings",
            "cross",
            "tables",
            "alerts",
            "other",
        ]
        return [
            {"id": key, "widget_count": counts[key]}
            for key in order
            if key in counts
        ]


def ensure_dashboard_for_user(user, *, force: bool = False) -> dict[str, Any]:
    return DashboardGenerationService(user).generate(force=force)
