from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from django.utils import timezone

from analytics.dashboard_tools import (
    get_or_create_default_dashboard,
    refresh_widget_data,
    serialize_dashboard,
    serialize_widget,
)
from analytics.filter_discovery import FilterDiscoveryService, _parse_date
from analytics.joins import get_joinable_relationships
from analytics.models import Dashboard, DashboardWidget, Dataset, MetricDefinition
from analytics.query_engine import execute_query


def _preset_to_range(preset: str, available_start: str | None, available_end: str | None) -> tuple[str | None, str | None]:
    today = timezone.now().date()
    if preset == "all" or not preset:
        return available_start, available_end
    if preset == "today":
        return today.isoformat(), today.isoformat()
    if preset == "yesterday":
        d = today - timedelta(days=1)
        return d.isoformat(), d.isoformat()
    if preset == "last_7_days":
        return (today - timedelta(days=6)).isoformat(), today.isoformat()
    if preset == "last_30_days":
        return (today - timedelta(days=29)).isoformat(), today.isoformat()
    if preset == "last_90_days":
        return (today - timedelta(days=89)).isoformat(), today.isoformat()
    if preset == "this_month":
        return today.replace(day=1).isoformat(), today.isoformat()
    if preset == "last_month":
        first = today.replace(day=1)
        end = first - timedelta(days=1)
        return end.replace(day=1).isoformat(), end.isoformat()
    if preset == "this_year":
        return today.replace(month=1, day=1).isoformat(), today.isoformat()
    if preset == "last_year":
        return (
            today.replace(year=today.year - 1, month=1, day=1).isoformat(),
            today.replace(year=today.year - 1, month=12, day=31).isoformat(),
        )
    if preset == "this_quarter":
        q = (today.month - 1) // 3
        start = today.replace(month=q * 3 + 1, day=1)
        return start.isoformat(), today.isoformat()
    if preset == "last_quarter":
        q = (today.month - 1) // 3
        if q == 0:
            start = today.replace(year=today.year - 1, month=10, day=1)
            end = today.replace(year=today.year - 1, month=12, day=31)
        else:
            start = today.replace(month=(q - 1) * 3 + 1, day=1)
            end_month = q * 3
            # last day of end_month
            if end_month == 12:
                end = today.replace(month=12, day=31)
            else:
                end = today.replace(month=end_month + 1, day=1) - timedelta(days=1)
        return start.isoformat(), end.isoformat()
    return available_start, available_end


def selection_to_query_filters(
    selection: dict[str, Any], meta: dict[str, Any]
) -> list[dict[str, Any]]:
    """Convert a UI selection into query_engine filter ops for a local column."""
    ftype = meta["filter_type"]
    column = meta["column"]
    filters: list[dict[str, Any]] = []

    if ftype == "date_range":
        preset = selection.get("preset") or "all"
        start = selection.get("start")
        end = selection.get("end")
        if preset and preset != "custom":
            start, end = _preset_to_range(
                preset, meta.get("available_start"), meta.get("available_end")
            )
        if preset == "all":
            return []
        if start:
            filters.append({"column": column, "op": "gte", "value": start})
        if end:
            filters.append({"column": column, "op": "lte", "value": end})
        return filters

    if ftype == "categorical":
        values = selection.get("values")
        if values is None:
            values = selection.get("value")
        if values is None or values == [] or values == "all":
            return []
        if not isinstance(values, list):
            values = [values]
        filters.append({"column": column, "op": "in", "value": values})
        return filters

    if ftype == "numeric_range":
        op = (selection.get("op") or "between").lower()
        if op == "between" or ("min" in selection or "max" in selection):
            if selection.get("min") is not None:
                filters.append({"column": column, "op": "gte", "value": selection["min"]})
            if selection.get("max") is not None:
                filters.append({"column": column, "op": "lte", "value": selection["max"]})
            return filters
        if selection.get("value") is not None:
            filters.append({"column": column, "op": op, "value": selection["value"]})
        return filters

    if ftype == "boolean":
        val = selection.get("value")
        if val is None or val == "all":
            return []
        filters.append({"column": column, "op": "eq", "value": val})
        return filters

    if ftype == "text":
        val = selection.get("value")
        if not val:
            return []
        op = (selection.get("op") or "contains").lower()
        filters.append({"column": column, "op": op, "value": val})
        return filters

    return filters


class DashboardFilterService:
    def __init__(self, user):
        self.user = user
        self.discovery = FilterDiscoveryService(user)

    def get_active_filters(self, dashboard: Dashboard | None = None) -> list[dict[str, Any]]:
        dashboard = dashboard or get_or_create_default_dashboard(self.user)
        cfg = dashboard.configuration or {}
        return list(cfg.get("active_filters") or [])

    def save_active_filters(
        self, selections: list[dict[str, Any]], dashboard: Dashboard | None = None
    ) -> list[dict[str, Any]]:
        dashboard = dashboard or get_or_create_default_dashboard(self.user)
        # Always validate against a fresh catalog — never trust a stale cache here.
        candidates = self.discovery.discover_filter_candidates(use_cache=False)
        validated = []
        for sel in selections:
            check = self.discovery.validate_filter_selection(sel, candidates)
            if not check.get("ok"):
                continue
            meta = check["filter"]
            validated.append(
                {
                    "filter_id": meta["id"],
                    "dataset_id": meta["dataset_id"],
                    "column": meta["column"],
                    "filter_type": meta["filter_type"],
                    "label": meta["full_label"],
                    **{
                        k: sel[k]
                        for k in (
                            "op",
                            "value",
                            "values",
                            "min",
                            "max",
                            "start",
                            "end",
                            "preset",
                        )
                        if k in sel
                    },
                }
            )
        cfg = dict(dashboard.configuration or {})
        cfg["active_filters"] = validated
        # Keep definitions separate from state
        cfg["filter_definitions_version"] = dashboard.generated_from_data_version
        dashboard.configuration = cfg
        dashboard.save(update_fields=["configuration", "updated_at"])
        return validated

    def resolve_cross_dataset_filters(
        self, widget: DashboardWidget, active: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """
        Map global filter selections onto filters applicable to this widget's dataset.
        Returns {applicable: [...], skipped: [...]} 
        """
        ds_cfg = widget.data_source_config or {}
        query = widget.query_config or {}
        widget_dataset_id = ds_cfg.get("dataset_id") or query.get("dataset_id")
        if query.get("metric_id"):
            metric = MetricDefinition.objects.filter(
                user=self.user, id=query["metric_id"]
            ).first()
            if metric and metric.source_datasets:
                widget_dataset_id = metric.source_datasets[0]

        if not widget_dataset_id:
            return {
                "applicable": [],
                "skipped": [
                    {"filter_id": a.get("filter_id"), "reason": "Widget has no dataset."}
                    for a in active
                ],
            }

        widget_dataset_id = int(widget_dataset_id)
        joinable = get_joinable_relationships(self.user)
        # Build adjacency: dataset -> list of (other_dataset, source_col, target_col, orientation)
        edges: dict[int, list[tuple[int, str, str]]] = {}
        for rel in joinable:
            edges.setdefault(rel.source_dataset_id, []).append(
                (rel.target_dataset_id, rel.source_column, rel.target_column)
            )
            edges.setdefault(rel.target_dataset_id, []).append(
                (rel.source_dataset_id, rel.target_column, rel.source_column)
            )

        candidates = {
            c["id"]: c for c in self.discovery.discover_filter_candidates()
        }
        applicable: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []

        for sel in active:
            filter_id = sel.get("filter_id") or f"{sel.get('dataset_id')}:{sel.get('column')}"
            meta = candidates.get(filter_id)
            if not meta:
                skipped.append({"filter_id": filter_id, "reason": "Unknown filter."})
                continue
            source_ds = int(meta["dataset_id"])
            local_filters = selection_to_query_filters(sel, meta)
            if not local_filters:
                continue

            if source_ds == widget_dataset_id:
                applicable.extend(local_filters)
                continue

            # Cross-dataset: only via confirmed relationship path (1 hop for safety)
            path = edges.get(source_ds) or []
            mapped = False
            for other_id, src_col, tgt_col in path:
                if other_id != widget_dataset_id:
                    continue
                # Remap filter column if it is the join key; otherwise only apply when
                # the filter column exists on the widget dataset with same name.
                for lf in local_filters:
                    col = lf["column"]
                    if col == src_col:
                        applicable.append({**lf, "column": tgt_col})
                        mapped = True
                    elif Dataset.objects.filter(
                        user=self.user, id=widget_dataset_id, columns__original_name=col
                    ).exists():
                        applicable.append(lf)
                        mapped = True
                    else:
                        skipped.append(
                            {
                                "filter_id": filter_id,
                                "reason": (
                                    f"Filter column '{col}' cannot be mapped through "
                                    f"relationship to dataset {widget_dataset_id}."
                                ),
                            }
                        )
                break
            if not mapped and source_ds != widget_dataset_id:
                # already may have skipped; if no edge at all:
                if not any(other_id == widget_dataset_id for other_id, _, _ in path):
                    skipped.append(
                        {
                            "filter_id": filter_id,
                            "reason": "No confirmed enabled relationship path.",
                        }
                    )

        return {"applicable": applicable, "skipped": skipped}

    def apply_widget_filters(
        self, widget: DashboardWidget, active: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        active = active if active is not None else self.get_active_filters(widget.dashboard)
        resolved = self.resolve_cross_dataset_filters(widget, active)
        query = dict(widget.query_config or {})

        # Table preview mode
        if (widget.display_config or {}).get("mode") == "preview" or query.get(
            "_table_preview"
        ):
            from analytics.dashboard_generation import _refresh_table_preview

            # Apply filters by reloading rows then filtering in preview helper path
            ds_id = (widget.data_source_config or {}).get("dataset_id")
            if ds_id:
                from analytics.joins import load_dataset_rows
                from analytics.query_engine import _apply_filters

                dataset = Dataset.objects.filter(user=self.user, id=ds_id).first()
                if dataset:
                    rows = load_dataset_rows(dataset, limit=200)
                    rows = _apply_filters(rows, resolved["applicable"])[:25]
                    widget.cached_data = {
                        "ok": True,
                        "kind": "table",
                        "rows": rows,
                        "filter_skipped": resolved["skipped"],
                        "attribution": {
                            "dataset_id": dataset.id,
                            "dataset_name": dataset.name,
                        },
                    }
                    widget.last_refreshed_at = timezone.now()
                    widget.save(
                        update_fields=["cached_data", "last_refreshed_at", "updated_at"]
                    )
                    return {
                        "widget": serialize_widget(widget),
                        "skipped": resolved["skipped"],
                    }

        if widget.widget_type == "alert":
            # Alerts stay metadata-based; mark applicability
            data = dict(widget.cached_data or {})
            data["filter_skipped"] = resolved["skipped"]
            data["filters_applied"] = bool(resolved["applicable"])
            widget.cached_data = data
            widget.save(update_fields=["cached_data", "updated_at"])
            return {"widget": serialize_widget(widget), "skipped": resolved["skipped"]}

        base_filters = list(query.get("filters") or [])
        # Strip previous global-applied markers if any; keep widget-local filters only
        local = [f for f in base_filters if not f.get("_global")]
        merged = local + [{**f, "_global": True} for f in resolved["applicable"]]
        query["filters"] = merged
        # Temporarily set query for refresh
        widget.query_config = query
        widget.save(update_fields=["query_config", "updated_at"])
        refresh_widget_data(self.user, widget)
        data = dict(widget.cached_data or {})
        data["filter_skipped"] = resolved["skipped"]
        data["filters_applied"] = bool(resolved["applicable"])
        widget.cached_data = data
        widget.save(update_fields=["cached_data", "updated_at"])
        return {"widget": serialize_widget(widget), "skipped": resolved["skipped"]}

    def apply_global_filters(
        self,
        selections: list[dict[str, Any]] | None = None,
        *,
        persist: bool = True,
    ) -> dict[str, Any]:
        dashboard = get_or_create_default_dashboard(self.user)
        if selections is not None and persist:
            active = self.save_active_filters(selections, dashboard)
        else:
            active = selections if selections is not None else self.get_active_filters(dashboard)

        results = []
        for widget in dashboard.widgets.all():
            results.append(self.apply_widget_filters(widget, active))

        payload = serialize_dashboard(dashboard)
        payload["active_filters"] = active
        payload["filter_definitions"] = self.discovery.discover_filter_candidates()
        payload["widgets"] = [serialize_widget(w) for w in dashboard.widgets.all()]
        return payload
