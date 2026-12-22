from __future__ import annotations

import json
import logging
import re
from typing import Any

from analytics.ai.providers import get_ai_provider
from analytics.dashboard_tools import (
    TOOL_DEFINITIONS,
    execute_tool,
    get_or_create_default_dashboard,
    serialize_dashboard,
)
from analytics.display_names import get_display_name_service
from analytics.models import AIConversation, BusinessProfile, Dataset, MetricDefinition

logger = logging.getLogger(__name__)

SYSTEM_INSTRUCTION = """
You are the AI orchestration engine for an analytics dashboard.
You must use the provided tools to inspect real account data and modify the dashboard.
Never invent datasets, columns, metrics, or values.
Never emit SQL or executable code.
If requested data does not exist, explain that honestly and do not create a fake widget.
Prefer create_widget with a validated query after inspecting datasets.
For external market data (gold, FX), use search/inspect/fetch external tools.
When done, provide a short plain-language explanation of what you did.
Column payloads include both column_name (technical) and display_name (human-readable).
Always use display_name in widget titles, chart titles, metric names, insights, and explanations.
Always pass original column_name / IDs in tool arguments — never substitute display labels into queries.
""".strip()


def build_account_context(user, dashboard) -> dict[str, Any]:
    profile = BusinessProfile.objects.filter(user=user).first()
    datasets = Dataset.objects.filter(user=user).prefetch_related("columns")
    metrics = MetricDefinition.objects.filter(user=user)[:50]
    svc = get_display_name_service()
    return {
        "business_profile": {
            "company_name": getattr(profile, "company_name", "") if profile else "",
            "industry": getattr(profile, "industry", "") if profile else "",
            "ai_summary": (getattr(profile, "ai_business_context", {}) or {}).get("summary", "")
            if profile
            else "",
        },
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
                        "is_measure": c.is_measure,
                        "is_dimension": c.is_dimension,
                    }
                    for c in d.columns.all()[:40]
                ],
            }
            for d in datasets
        ],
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
            }
            for m in metrics
        ],
        "dashboard": serialize_dashboard(dashboard),
        "dataset_count": datasets.count(),
        "metric_count": metrics.count() if hasattr(metrics, "count") else len(list(metrics)),
        "naming_rule": (
            "Use display_name in titles and explanations. "
            "Keep column_name / formula identifiers for tools."
        ),
    }


def _heuristic_tool_plan(user, message: str, context: dict[str, Any]) -> list[dict[str, Any]]:
    """Deterministic tool plan for MockAI / offline / fallback."""
    text = message.lower().strip()
    datasets = context.get("datasets") or []
    widgets = (context.get("dashboard") or {}).get("widgets") or []

    def find_dataset(*needles: str):
        for d in datasets:
            name = (d.get("name") or "").lower()
            if any(n in name for n in needles):
                return d
        return datasets[0] if datasets else None

    def find_column(dataset, *needles: str):
        if not dataset:
            return None
        for c in dataset.get("columns") or []:
            n = (c.get("name") or "").lower()
            if any(nd in n for nd in needles):
                return c.get("name")
        return None

    def find_measure(dataset):
        if not dataset:
            return None
        for c in dataset.get("columns") or []:
            if c.get("is_measure"):
                return c.get("name")
        # common sales columns
        return find_column(dataset, "amount", "revenue", "sales", "total", "qty", "quantity")

    if "remove" in text:
        title = message
        for prefix in ("remove", "delete", "Remove", "Delete"):
            title = title.replace(prefix, "")
        title = title.strip(" .")
        return [{"name": "remove_widget", "arguments": {"title_contains": title or text}}]

    if "twice as large" in text or "larger" in text or "make" in text and "large" in text:
        target = None
        for w in widgets:
            if any(tok in w.get("title", "").lower() for tok in text.split() if len(tok) > 3):
                target = w
                break
        if not target and widgets:
            target = widgets[0]
        if target:
            return [{"name": "resize_widget", "arguments": {"widget_id": target["id"], "scale": 2}}]

    if "move" in text and "below" in text:
        if len(widgets) >= 2:
            return [
                {
                    "name": "move_widget",
                    "arguments": {
                        "widget_id": widgets[-1]["id"],
                        "below_widget_id": widgets[0]["id"],
                    },
                }
            ]

    if "table instead" in text or "as a table" in text:
        target = widgets[0] if widgets else None
        for w in widgets:
            if "inventory" in w.get("title", "").lower() or "inventory" in text:
                target = w
                break
        if target:
            return [
                {
                    "name": "change_widget_visualization",
                    "arguments": {"widget_id": target["id"], "visualization": "table"},
                }
            ]

    if "gold" in text:
        return [
            {"name": "search_external_data_sources", "arguments": {"query": "gold"}},
            {"name": "inspect_external_data_source", "arguments": {"provider_key": "metals_live_gold"}},
            {
                "name": "fetch_external_data",
                "arguments": {"provider_key": "metals_live_gold", "params": {"metal": "gold"}},
            },
            {
                "name": "create_widget",
                "arguments": {
                    "title": "World Gold Price",
                    "widget_type": "chart",
                    "visualization": "line",
                    "data_source_config": {
                        "type": "external",
                        "provider_key": "metals_live_gold",
                        "params": {"metal": "gold"},
                    },
                    "query_config": {},
                    "layout": {"w": 6, "h": 4},
                },
            },
        ]

    if "exchange" in text or "fx" in text or "currency" in text:
        return [
            {
                "name": "create_widget",
                "arguments": {
                    "title": "USD Exchange Rates",
                    "widget_type": "chart",
                    "visualization": "bar",
                    "data_source_config": {
                        "type": "external",
                        "provider_key": "frankfurter_fx",
                        "params": {"base": "USD", "symbols": "EUR,GBP,JPY"},
                    },
                    "layout": {"w": 6, "h": 4},
                },
            }
        ]

    # Chart / KPI from internal data
    sales = find_dataset("sales", "fact")
    inventory = find_dataset("inventory", "stock")
    products = find_dataset("product")

    if "inventory" in text and ("category" in text or "by" in text):
        ds = inventory or find_dataset("inventory")
        dim = find_column(ds, "category") or find_column(ds, "cat")
        measure = find_measure(ds) or find_column(ds, "stock", "qty", "quantity")
        if not ds:
            return []
        return [
            {
                "name": "create_widget",
                "arguments": {
                    "title": "Inventory by Category" if dim else "Inventory",
                    "widget_type": "chart" if dim else "kpi",
                    "visualization": "bar" if dim else "kpi",
                    "data_source_config": {"type": "internal_dataset", "dataset_id": ds["id"]},
                    "query_config": {
                        "dataset_id": ds["id"],
                        "measure": measure,
                        "aggregation": "sum" if measure else "count",
                        "dimensions": [dim] if dim else [],
                        "limit": 20,
                    },
                },
            }
        ]

    if "top" in text and "product" in text:
        ds = sales or products
        dim = find_column(ds, "product_name", "product", "material")
        measure = find_measure(ds)
        if ds and dim:
            return [
                {
                    "name": "create_widget",
                    "arguments": {
                        "title": "Top Products",
                        "widget_type": "ranking",
                        "visualization": "hbar",
                        "data_source_config": {"type": "internal_dataset", "dataset_id": ds["id"]},
                        "query_config": {
                            "dataset_id": ds["id"],
                            "measure": measure,
                            "aggregation": "sum" if measure else "count",
                            "dimensions": [dim],
                            "sort": [{"column": "value", "direction": "desc"}],
                            "limit": 10,
                        },
                    },
                }
            ]

    if "country" in text or "by city" in text or "outlet" in text or "category" in text or "sales" in text:
        ds = sales or find_dataset("sales") or (datasets[0] if datasets else None)
        dim = (
            find_column(ds, "country")
            or find_column(ds, "city")
            or find_column(ds, "outlet")
            or find_column(ds, "category")
        )
        measure = find_measure(ds)
        if not ds:
            return []
        title = "Sales"
        if "country" in text:
            title = "Sales by Country"
        elif "city" in text:
            title = "Sales by City"
        elif "outlet" in text:
            title = "Sales by Outlet"
        elif "category" in text:
            title = "Sales by Category"
        elif "month" in text:
            title = "Monthly Sales"
            dim = find_column(ds, "date", "month", "order_date") or dim
        return [
            {
                "name": "inspect_dataset",
                "arguments": {"dataset_id": ds["id"]},
            },
            {
                "name": "create_widget",
                "arguments": {
                    "title": title,
                    "widget_type": "chart" if dim else "kpi",
                    "visualization": "bar" if dim else "kpi",
                    "data_source_config": {"type": "internal_dataset", "dataset_id": ds["id"]},
                    "query_config": {
                        "dataset_id": ds["id"],
                        "measure": measure,
                        "aggregation": "sum" if measure else "count",
                        "dimensions": [dim] if dim else [],
                        "limit": 25,
                    },
                    "layout": {"w": 6, "h": 4},
                },
            },
        ]

    if "salary" in text or "employee" in text:
        return [{"name": "list_datasets", "arguments": {}}]

    if datasets:
        ds = sales or datasets[0]
        measure = find_measure(ds)
        return [
            {
                "name": "create_widget",
                "arguments": {
                    "title": f"{ds.get('name')} overview",
                    "widget_type": "kpi",
                    "visualization": "kpi",
                    "data_source_config": {"type": "internal_dataset", "dataset_id": ds["id"]},
                    "query_config": {
                        "dataset_id": ds["id"],
                        "measure": measure,
                        "aggregation": "sum" if measure else "count",
                        "dimensions": [],
                    },
                },
            }
        ]
    return [{"name": "list_datasets", "arguments": {}}]


def _explanation_for_actions(message: str, actions: list[dict[str, Any]], context: dict[str, Any]) -> str:
    if not actions:
        if re.search(r"salary|salaries|employee", message, re.I):
            return (
                "I could not find employee salary data in your uploaded datasets. "
                "No widget was created."
            )
        if context.get("dataset_count", 0) == 0:
            return (
                "Your dashboard is ready, but there is no uploaded data yet. "
                "Connect a data source or upload a file, then tell me what to analyze."
            )
        return "I could not determine a safe dashboard change from that request."

    parts = []
    for item in actions:
        name = item.get("name")
        result = item.get("result") or {}
        if name == "create_widget" and result.get("widget"):
            parts.append(f"Created widget “{result['widget'].get('title')}”.")
        elif name == "remove_widget" and result.get("removed"):
            parts.append(f"Removed widget “{result['removed'].get('title')}”.")
        elif name == "resize_widget" and result.get("widget"):
            parts.append(f"Resized “{result['widget'].get('title')}”.")
        elif name == "move_widget" and result.get("widget"):
            parts.append(f"Moved “{result['widget'].get('title')}”.")
        elif name == "change_widget_visualization" and result.get("widget"):
            parts.append(
                f"Changed “{result['widget'].get('title')}” to {result['widget'].get('visualization')}."
            )
        elif result.get("error"):
            parts.append(result["error"])
        elif name == "list_datasets" and re.search(
            r"salary|salaries|employee", message, re.I
        ):
            parts.append(
                "Employee salary data is not available in your datasets. No widget was created."
            )
    return " ".join(parts) or "Updated the dashboard based on your request."


def suggest_prompts(context: dict[str, Any]) -> list[str]:
    prompts = []
    for d in context.get("datasets") or []:
        name = (d.get("name") or "").lower()
        cols = { (c.get("name") or "").lower(): c.get("name") for c in d.get("columns") or [] }
        if "sales" in name or "fact" in name:
            if any("city" in c for c in cols):
                prompts.append("Show sales by city")
            if any("category" in c for c in cols):
                prompts.append("Show sales by category")
            prompts.append("Show total sales")
        if "inventory" in name:
            if any("category" in c for c in cols):
                prompts.append("Show inventory by category")
        if "product" in name:
            prompts.append("Show the top 10 products")
    prompts.append("Add world gold price")
    # Deduplicate preserving order
    seen = set()
    out = []
    for p in prompts:
        if p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return out[:8]


def run_dashboard_command(
    user,
    message: str,
    *,
    dashboard_id: int | None = None,
    conversation_id: int | None = None,
) -> dict[str, Any]:
    if dashboard_id:
        from analytics.models import Dashboard

        dashboard = Dashboard.objects.filter(user=user, id=dashboard_id).first()
        if not dashboard:
            return {"ok": False, "error": "Dashboard not found."}
    else:
        dashboard = get_or_create_default_dashboard(user)

    if conversation_id:
        conversation = AIConversation.objects.filter(
            user=user, id=conversation_id
        ).first()
        if not conversation:
            conversation = AIConversation.objects.create(
                user=user, dashboard=dashboard, title=message[:80]
            )
    else:
        conversation = AIConversation.objects.create(
            user=user, dashboard=dashboard, title=message[:80]
        )

    context = build_account_context(user, dashboard)
    provider = get_ai_provider()

    tool_calls: list[dict[str, Any]] = []
    explanation = ""

    if hasattr(provider, "generate_with_tools"):
        try:
            loop_result = provider.generate_with_tools(
                prompt=(
                    f"User request: {message}\n\n"
                    f"Account context (metadata only):\n{json.dumps(context, default=str)[:12000]}"
                ),
                tools=TOOL_DEFINITIONS,
                system_instruction=SYSTEM_INSTRUCTION,
                execute_tool=lambda name, args: execute_tool(
                    user,
                    name,
                    args,
                    dashboard=dashboard,
                    conversation=conversation,
                ),
                max_steps=8,
            )
            tool_calls = loop_result.get("tool_calls") or []
            explanation = loop_result.get("explanation") or ""
        except Exception:
            logger.exception("Gemini tool loop failed; falling back to heuristic plan")
            tool_calls = []

    if not tool_calls:
        plan = _heuristic_tool_plan(user, message, context)
        executed = []
        for step in plan:
            result = execute_tool(
                user,
                step["name"],
                step.get("arguments") or {},
                dashboard=dashboard,
                conversation=conversation,
            )
            executed.append({"name": step["name"], "arguments": step.get("arguments") or {}, "result": result})
            # Stop creating widgets if data clearly missing for salary requests
            if step["name"] == "list_datasets" and re.search(r"salary|employee", message, re.I):
                break
        tool_calls = executed
        explanation = _explanation_for_actions(message, tool_calls, context)

    if not explanation:
        explanation = _explanation_for_actions(message, tool_calls, context)

    messages = list(conversation.messages or [])
    messages.append({"role": "user", "content": message})
    messages.append(
        {
            "role": "assistant",
            "content": explanation,
            "actions": [
                {"name": t.get("name"), "arguments": t.get("arguments"), "ok": "error" not in (t.get("result") or {})}
                for t in tool_calls
            ],
        }
    )
    conversation.messages = messages
    conversation.save(update_fields=["messages", "updated_at"])

    dashboard.refresh_from_db()
    context = build_account_context(user, dashboard)
    return {
        "ok": True,
        "explanation": explanation,
        "actions": tool_calls,
        "dashboard": serialize_dashboard(dashboard),
        "conversation_id": conversation.id,
        "messages": conversation.messages,
        "suggestions": suggest_prompts(context),
        "stats": {
            "dataset_count": context.get("dataset_count", 0),
            "metric_count": context.get("metric_count", 0),
            "widget_count": len((context.get("dashboard") or {}).get("widgets") or []),
        },
    }
