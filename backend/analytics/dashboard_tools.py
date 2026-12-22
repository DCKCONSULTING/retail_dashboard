from __future__ import annotations

from typing import Any, Callable

from django.utils import timezone

from analytics.connectors import (
    fetch_external_series,
    inspect_external_source,
    search_external_sources,
)
from analytics.display_names import get_display_name_service
from analytics.joins import get_joinable_relationships
from analytics.metrics import compute_metric
from analytics.models import (
    Dashboard,
    DashboardAction,
    DashboardWidget,
    Dataset,
    DatasetColumn,
    MetricDefinition,
)
from analytics.query_engine import compare_periods, execute_query

ToolHandler = Callable[[Any, dict[str, Any]], dict[str, Any]]


def get_or_create_default_dashboard(user) -> Dashboard:
    dashboard = (
        Dashboard.objects.filter(user=user, is_default=True).order_by("-updated_at").first()
    )
    if dashboard:
        return dashboard
    return Dashboard.objects.create(
        user=user,
        name="My Dashboard",
        description="AI-generated analytics workspace",
        is_default=True,
        configuration={},
    )


def serialize_widget(widget: DashboardWidget) -> dict[str, Any]:
    return {
        "id": widget.id,
        "dashboard_id": widget.dashboard_id,
        "title": widget.title,
        "description": widget.description,
        "widget_type": widget.widget_type,
        "visualization": widget.visualization,
        "data_source_config": widget.data_source_config or {},
        "query_config": widget.query_config or {},
        "display_config": widget.display_config or {},
        "layout": widget.layout
        or {"x": 0, "y": 0, "w": 6, "h": 4},
        "refresh_config": widget.refresh_config or {},
        "cached_data": widget.cached_data or {},
        "last_refreshed_at": widget.last_refreshed_at.isoformat()
        if widget.last_refreshed_at
        else None,
        "generation_method": widget.generation_method,
        "source_metadata": widget.source_metadata or {},
        "section": widget.section or "",
        "fingerprint": widget.fingerprint or "",
        "manually_modified": widget.manually_modified,
        "created_at": widget.created_at.isoformat(),
        "updated_at": widget.updated_at.isoformat(),
    }


def serialize_dashboard(dashboard: Dashboard) -> dict[str, Any]:
    widgets = [serialize_widget(w) for w in dashboard.widgets.all()]
    return {
        "id": dashboard.id,
        "name": dashboard.name,
        "description": dashboard.description,
        "is_default": dashboard.is_default,
        "configuration": dashboard.configuration or {},
        "generation_status": dashboard.generation_status,
        "generated_from_data_version": dashboard.generated_from_data_version,
        "generation_error": dashboard.generation_error,
        "last_generated_at": dashboard.last_generated_at.isoformat()
        if dashboard.last_generated_at
        else None,
        "widgets": widgets,
        "updated_at": dashboard.updated_at.isoformat(),
        "created_at": dashboard.created_at.isoformat(),
    }


def _next_layout(dashboard: Dashboard, width: int = 6, height: int = 4) -> dict[str, int]:
    widgets = list(dashboard.widgets.all())
    if not widgets:
        return {"x": 0, "y": 0, "w": width, "h": height}
    max_y = 0
    for w in widgets:
        layout = w.layout or {}
        max_y = max(max_y, int(layout.get("y", 0)) + int(layout.get("h", 4)))
    return {"x": 0, "y": max_y, "w": width, "h": height}


def refresh_widget_data(user, widget: DashboardWidget) -> DashboardWidget:
    ds = widget.data_source_config or {}
    if ds.get("type") == "external":
        result = fetch_external_series(
            user,
            ds.get("provider_key") or "",
            ds.get("params") or {},
        )
        widget.cached_data = result
        widget.last_refreshed_at = timezone.now()
        widget.save(update_fields=["cached_data", "last_refreshed_at", "updated_at"])
        return widget

    result = execute_query(user, widget.query_config or {})
    widget.cached_data = result
    widget.last_refreshed_at = timezone.now()
    widget.save(update_fields=["cached_data", "last_refreshed_at", "updated_at"])
    return widget


def tool_list_datasets(user, args: dict[str, Any]) -> dict[str, Any]:
    del args
    svc = get_display_name_service()
    datasets = Dataset.objects.filter(user=user).prefetch_related("columns")
    return {
        "datasets": [
            {
                "id": d.id,
                "name": d.name,
                "display_name": svc.format_dataset_name(d.name),
                "domain": d.domain,
                "row_count": d.row_count,
                "columns": [
                    {
                        "column_id": c.id,
                        "column_name": c.original_name,
                        "name": c.original_name,
                        "display_name": c.resolved_display_name(),
                        "data_type": c.inferred_type,
                        "type": c.inferred_type,
                        "semantic_type": c.semantic_type,
                        "is_dimension": c.is_dimension,
                        "is_measure": c.is_measure,
                        "is_identifier": c.semantic_type == "identifier",
                    }
                    for c in d.columns.all()
                ],
            }
            for d in datasets
        ]
    }


def tool_inspect_dataset(user, args: dict[str, Any]) -> dict[str, Any]:
    dataset = Dataset.objects.filter(user=user, id=args.get("dataset_id")).first()
    if not dataset:
        return {"error": "Dataset not found for this account."}
    svc = get_display_name_service()
    cols = list(dataset.columns.all())
    return {
        "id": dataset.id,
        "name": dataset.name,
        "display_name": svc.format_dataset_name(dataset.name),
        "domain": dataset.domain,
        "row_count": dataset.row_count,
        "measures": [c.original_name for c in cols if c.is_measure],
        "dimensions": [c.original_name for c in cols if c.is_dimension],
        "identifiers": [c.original_name for c in cols if c.semantic_type == "identifier"],
        "columns": [
            {
                "column_id": c.id,
                "column_name": c.original_name,
                "name": c.original_name,
                "display_name": c.resolved_display_name(),
                "data_type": c.inferred_type,
                "type": c.inferred_type,
                "semantic_type": c.semantic_type,
            }
            for c in cols
        ],
    }


def tool_list_available_metrics(user, args: dict[str, Any]) -> dict[str, Any]:
    del args
    svc = get_display_name_service()
    metrics = MetricDefinition.objects.filter(user=user)
    return {
        "metrics": [
            {
                "id": m.id,
                "name": m.name,
                "display_name": svc.format_metric_name(
                    column_name=m.source_column or m.name,
                    aggregation=m.aggregation,
                    metric_name=m.name,
                ),
                "formula": m.formula,
                "aggregation": m.aggregation,
                "source_column": m.source_column,
                "source_datasets": m.source_datasets,
                "available_dimensions": m.available_dimensions,
            }
            for m in metrics
        ]
    }


def tool_list_available_dimensions(user, args: dict[str, Any]) -> dict[str, Any]:
    dataset_id = args.get("dataset_id")
    qs = DatasetColumn.objects.filter(dataset__user=user, is_dimension=True)
    if dataset_id:
        qs = qs.filter(dataset_id=dataset_id)
    return {
        "dimensions": [
            {
                "dataset_id": c.dataset_id,
                "column": c.original_name,
                "column_name": c.original_name,
                "display_name": c.resolved_display_name(),
                "type": c.inferred_type,
            }
            for c in qs
        ]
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
                "join_type": r.join_type,
            }
            for r in rels
        ]
    }


def tool_query_dataset(user, args: dict[str, Any]) -> dict[str, Any]:
    return execute_query(user, args)


def tool_calculate_metric(user, args: dict[str, Any]) -> dict[str, Any]:
    metric = MetricDefinition.objects.filter(user=user, id=args.get("metric_id")).first()
    if not metric:
        return {"error": "Metric not found."}
    return compute_metric(user, metric)


def tool_aggregate_data(user, args: dict[str, Any]) -> dict[str, Any]:
    return execute_query(user, args)


def tool_get_chart_data(user, args: dict[str, Any]) -> dict[str, Any]:
    return execute_query(user, args)


def tool_compare_periods(user, args: dict[str, Any]) -> dict[str, Any]:
    return compare_periods(user, args)


def tool_get_dashboard(user, args: dict[str, Any]) -> dict[str, Any]:
    dashboard_id = args.get("dashboard_id")
    if dashboard_id:
        dashboard = Dashboard.objects.filter(user=user, id=dashboard_id).first()
        if not dashboard:
            return {"error": "Dashboard not found."}
    else:
        dashboard = get_or_create_default_dashboard(user)
    return serialize_dashboard(dashboard)


def tool_create_widget(user, args: dict[str, Any]) -> dict[str, Any]:
    dashboard = get_or_create_default_dashboard(user)
    if args.get("dashboard_id"):
        dashboard = Dashboard.objects.filter(user=user, id=args["dashboard_id"]).first() or dashboard

    layout = args.get("layout") or _next_layout(
        dashboard,
        width=int((args.get("layout") or {}).get("w", 6)),
        height=int((args.get("layout") or {}).get("h", 4)),
    )
    widget = DashboardWidget.objects.create(
        dashboard=dashboard,
        title=args.get("title") or "Untitled widget",
        description=args.get("description") or "",
        widget_type=args.get("widget_type") or DashboardWidget.WidgetType.CHART,
        visualization=args.get("visualization") or DashboardWidget.Visualization.BAR,
        data_source_config=args.get("data_source_config") or args.get("data_source") or {},
        query_config=args.get("query_config") or args.get("query") or {},
        display_config=args.get("display_config") or args.get("display") or {},
        layout=layout,
        refresh_config=args.get("refresh_config") or {},
        generation_method=DashboardWidget.GenerationMethod.AI,
        section=args.get("section") or "other",
        fingerprint=args.get("fingerprint") or "",
    )
    refresh_widget_data(user, widget)
    return {"widget": serialize_widget(widget)}


def tool_update_widget(user, args: dict[str, Any]) -> dict[str, Any]:
    widget = DashboardWidget.objects.filter(
        id=args.get("widget_id"),
        dashboard__user=user,
    ).first()
    if not widget:
        return {"error": "Widget not found."}
    for field in (
        "title",
        "description",
        "widget_type",
        "visualization",
        "data_source_config",
        "query_config",
        "display_config",
        "layout",
        "refresh_config",
    ):
        if field in args and args[field] is not None:
            setattr(widget, field, args[field])
    # Accept nested aliases
    if "data_source" in args and args["data_source"] is not None:
        widget.data_source_config = args["data_source"]
    if "query" in args and args["query"] is not None:
        widget.query_config = args["query"]
    widget.save()
    if args.get("refresh", True):
        refresh_widget_data(user, widget)
    return {"widget": serialize_widget(widget)}


def tool_remove_widget(user, args: dict[str, Any]) -> dict[str, Any]:
    widget_id = args.get("widget_id")
    title_query = (args.get("title_contains") or args.get("title") or "").strip().lower()
    qs = DashboardWidget.objects.filter(dashboard__user=user)
    if widget_id:
        widget = qs.filter(id=widget_id).first()
    elif title_query:
        widget = next(
            (w for w in qs if title_query in w.title.lower()),
            None,
        )
    else:
        return {"error": "widget_id or title is required."}
    if not widget:
        return {"error": "Widget not found."}
    removed = serialize_widget(widget)
    widget.delete()
    return {"removed": removed}


def tool_resize_widget(user, args: dict[str, Any]) -> dict[str, Any]:
    widget = DashboardWidget.objects.filter(
        id=args.get("widget_id"),
        dashboard__user=user,
    ).first()
    if not widget:
        return {"error": "Widget not found."}
    layout = dict(widget.layout or {})
    if "w" in args:
        layout["w"] = int(args["w"])
    if "h" in args:
        layout["h"] = int(args["h"])
    if args.get("scale"):
        scale = float(args["scale"])
        layout["w"] = max(2, int(layout.get("w", 6) * scale))
        layout["h"] = max(2, int(layout.get("h", 4) * scale))
    widget.layout = layout
    widget.save(update_fields=["layout", "updated_at"])
    return {"widget": serialize_widget(widget)}


def tool_move_widget(user, args: dict[str, Any]) -> dict[str, Any]:
    widget = DashboardWidget.objects.filter(
        id=args.get("widget_id"),
        dashboard__user=user,
    ).first()
    if not widget:
        return {"error": "Widget not found."}
    layout = dict(widget.layout or {})
    if "x" in args:
        layout["x"] = int(args["x"])
    if "y" in args:
        layout["y"] = int(args["y"])
    if args.get("below_widget_id"):
        other = DashboardWidget.objects.filter(
            id=args["below_widget_id"],
            dashboard__user=user,
        ).first()
        if other:
            ol = other.layout or {}
            layout["x"] = int(ol.get("x", 0))
            layout["y"] = int(ol.get("y", 0)) + int(ol.get("h", 4))
    widget.layout = layout
    widget.save(update_fields=["layout", "updated_at"])
    return {"widget": serialize_widget(widget)}


def tool_change_widget_visualization(user, args: dict[str, Any]) -> dict[str, Any]:
    widget = DashboardWidget.objects.filter(
        id=args.get("widget_id"),
        dashboard__user=user,
    ).first()
    if not widget:
        # Allow title match
        title = (args.get("title_contains") or "").lower()
        widget = next(
            (
                w
                for w in DashboardWidget.objects.filter(dashboard__user=user)
                if title and title in w.title.lower()
            ),
            None,
        )
    if not widget:
        return {"error": "Widget not found."}
    viz = args.get("visualization")
    if not viz:
        return {"error": "visualization is required."}
    widget.visualization = viz
    if viz == "table":
        widget.widget_type = DashboardWidget.WidgetType.TABLE
    elif viz == "kpi":
        widget.widget_type = DashboardWidget.WidgetType.KPI
    else:
        widget.widget_type = DashboardWidget.WidgetType.CHART
    widget.save(update_fields=["visualization", "widget_type", "updated_at"])
    return {"widget": serialize_widget(widget)}


def tool_update_widget_filters(user, args: dict[str, Any]) -> dict[str, Any]:
    widget = DashboardWidget.objects.filter(
        id=args.get("widget_id"),
        dashboard__user=user,
    ).first()
    if not widget:
        return {"error": "Widget not found."}
    q = dict(widget.query_config or {})
    q["filters"] = args.get("filters") or []
    widget.query_config = q
    widget.save(update_fields=["query_config", "updated_at"])
    refresh_widget_data(user, widget)
    return {"widget": serialize_widget(widget)}


def tool_save_dashboard(user, args: dict[str, Any]) -> dict[str, Any]:
    dashboard = get_or_create_default_dashboard(user)
    if args.get("dashboard_id"):
        dashboard = (
            Dashboard.objects.filter(user=user, id=args["dashboard_id"]).first()
            or dashboard
        )
    if "name" in args:
        dashboard.name = args["name"]
    if "description" in args:
        dashboard.description = args["description"]
    if "configuration" in args:
        dashboard.configuration = args["configuration"]
    dashboard.save()
    return serialize_dashboard(dashboard)


def tool_search_external_data_sources(user, args: dict[str, Any]) -> dict[str, Any]:
    del user
    return {"sources": search_external_sources(args.get("query") or "")}


def tool_inspect_external_data_source(user, args: dict[str, Any]) -> dict[str, Any]:
    del user
    return inspect_external_source(args.get("provider_key") or "")


def tool_fetch_external_data(user, args: dict[str, Any]) -> dict[str, Any]:
    return fetch_external_series(
        user,
        args.get("provider_key") or "",
        args.get("params") or {},
    )


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "list_datasets",
        "description": "List account datasets with columns and semantic types.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "inspect_dataset",
        "description": "Inspect one dataset: measures, dimensions, identifiers.",
        "parameters": {
            "type": "object",
            "properties": {"dataset_id": {"type": "integer"}},
            "required": ["dataset_id"],
        },
    },
    {
        "name": "list_available_metrics",
        "description": "List discovered metrics for the account.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "list_available_dimensions",
        "description": "List dimension columns, optionally for one dataset.",
        "parameters": {
            "type": "object",
            "properties": {"dataset_id": {"type": "integer"}},
            "required": [],
        },
    },
    {
        "name": "list_confirmed_relationships",
        "description": "List confirmed enabled relationships usable for joins.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "query_dataset",
        "description": "Run an allowlisted aggregate query on a dataset.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "filters": {"type": "array"},
                "limit": {"type": "integer"},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "calculate_metric",
        "description": "Calculate a persisted metric by id.",
        "parameters": {
            "type": "object",
            "properties": {"metric_id": {"type": "integer"}},
            "required": ["metric_id"],
        },
    },
    {
        "name": "aggregate_data",
        "description": "Aggregate data with allowlisted operations.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "get_chart_data",
        "description": "Get chart series data for a query specification.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "compare_periods",
        "description": "Compare metric values across two date periods.",
        "parameters": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer"},
                "measure": {"type": "string"},
                "aggregation": {"type": "string"},
                "date_column": {"type": "string"},
                "current_start": {"type": "string"},
                "current_end": {"type": "string"},
                "previous_start": {"type": "string"},
                "previous_end": {"type": "string"},
            },
            "required": ["dataset_id", "date_column"],
        },
    },
    {
        "name": "get_dashboard",
        "description": "Get the current dashboard and widgets.",
        "parameters": {
            "type": "object",
            "properties": {"dashboard_id": {"type": "integer"}},
            "required": [],
        },
    },
    {
        "name": "create_widget",
        "description": "Create a dashboard widget from a validated specification.",
        "parameters": {
            "type": "object",
            "properties": {
                "dashboard_id": {"type": "integer"},
                "title": {"type": "string"},
                "description": {"type": "string"},
                "widget_type": {"type": "string"},
                "visualization": {"type": "string"},
                "data_source_config": {"type": "object"},
                "query_config": {"type": "object"},
                "display_config": {"type": "object"},
                "layout": {"type": "object"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "update_widget",
        "description": "Update an existing widget.",
        "parameters": {
            "type": "object",
            "properties": {
                "widget_id": {"type": "integer"},
                "title": {"type": "string"},
                "visualization": {"type": "string"},
                "query_config": {"type": "object"},
                "layout": {"type": "object"},
            },
            "required": ["widget_id"],
        },
    },
    {
        "name": "remove_widget",
        "description": "Remove a widget by id or title match.",
        "parameters": {
            "type": "object",
            "properties": {
                "widget_id": {"type": "integer"},
                "title": {"type": "string"},
                "title_contains": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "resize_widget",
        "description": "Resize a widget (w/h or scale factor).",
        "parameters": {
            "type": "object",
            "properties": {
                "widget_id": {"type": "integer"},
                "w": {"type": "integer"},
                "h": {"type": "integer"},
                "scale": {"type": "number"},
            },
            "required": ["widget_id"],
        },
    },
    {
        "name": "move_widget",
        "description": "Move a widget to x/y or below another widget.",
        "parameters": {
            "type": "object",
            "properties": {
                "widget_id": {"type": "integer"},
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "below_widget_id": {"type": "integer"},
            },
            "required": ["widget_id"],
        },
    },
    {
        "name": "change_widget_visualization",
        "description": "Change a widget visualization type.",
        "parameters": {
            "type": "object",
            "properties": {
                "widget_id": {"type": "integer"},
                "title_contains": {"type": "string"},
                "visualization": {"type": "string"},
            },
            "required": ["visualization"],
        },
    },
    {
        "name": "update_widget_filters",
        "description": "Update filters on a widget and refresh data.",
        "parameters": {
            "type": "object",
            "properties": {
                "widget_id": {"type": "integer"},
                "filters": {"type": "array"},
            },
            "required": ["widget_id"],
        },
    },
    {
        "name": "save_dashboard",
        "description": "Save dashboard name/description/configuration.",
        "parameters": {
            "type": "object",
            "properties": {
                "dashboard_id": {"type": "integer"},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "configuration": {"type": "object"},
            },
            "required": [],
        },
    },
    {
        "name": "search_external_data_sources",
        "description": "Search available external data providers.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": [],
        },
    },
    {
        "name": "inspect_external_data_source",
        "description": "Inspect an external provider capabilities and auth needs.",
        "parameters": {
            "type": "object",
            "properties": {"provider_key": {"type": "string"}},
            "required": ["provider_key"],
        },
    },
    {
        "name": "fetch_external_data",
        "description": "Fetch live series from an allowlisted external provider.",
        "parameters": {
            "type": "object",
            "properties": {
                "provider_key": {"type": "string"},
                "params": {"type": "object"},
            },
            "required": ["provider_key"],
        },
    },
]


TOOL_HANDLERS: dict[str, ToolHandler] = {
    "list_datasets": tool_list_datasets,
    "inspect_dataset": tool_inspect_dataset,
    "list_available_metrics": tool_list_available_metrics,
    "list_available_dimensions": tool_list_available_dimensions,
    "list_confirmed_relationships": tool_list_confirmed_relationships,
    "query_dataset": tool_query_dataset,
    "calculate_metric": tool_calculate_metric,
    "aggregate_data": tool_aggregate_data,
    "get_chart_data": tool_get_chart_data,
    "compare_periods": tool_compare_periods,
    "get_dashboard": tool_get_dashboard,
    "create_widget": tool_create_widget,
    "update_widget": tool_update_widget,
    "remove_widget": tool_remove_widget,
    "resize_widget": tool_resize_widget,
    "move_widget": tool_move_widget,
    "change_widget_visualization": tool_change_widget_visualization,
    "update_widget_filters": tool_update_widget_filters,
    "save_dashboard": tool_save_dashboard,
    "search_external_data_sources": tool_search_external_data_sources,
    "inspect_external_data_source": tool_inspect_external_data_source,
    "fetch_external_data": tool_fetch_external_data,
}


def execute_tool(
    user,
    name: str,
    args: dict[str, Any],
    *,
    dashboard: Dashboard | None = None,
    conversation=None,
) -> dict[str, Any]:
    handler = TOOL_HANDLERS.get(name)
    action = DashboardAction.objects.create(
        user=user,
        dashboard=dashboard,
        conversation=conversation,
        action_type=name,
        action_configuration=args or {},
        execution_status=DashboardAction.Status.PENDING,
    )
    if not handler:
        action.execution_status = DashboardAction.Status.FAILED
        action.execution_result = {"error": f"Unknown tool '{name}'."}
        action.save(update_fields=["execution_status", "execution_result"])
        return action.execution_result

    try:
        result = handler(user, args or {})
        action.execution_status = DashboardAction.Status.SUCCEEDED
        action.execution_result = result if isinstance(result, dict) else {"result": result}
        action.save(update_fields=["execution_status", "execution_result"])
        return action.execution_result
    except Exception as exc:  # noqa: BLE001 - surface to AI loop
        action.execution_status = DashboardAction.Status.FAILED
        action.execution_result = {"error": str(exc)}
        action.save(update_fields=["execution_status", "execution_result"])
        return action.execution_result
