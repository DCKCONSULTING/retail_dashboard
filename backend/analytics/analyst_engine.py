from __future__ import annotations

import json
import logging
from typing import Any

from django.conf import settings
from django.utils import timezone

from analytics.ai.providers import get_ai_provider
from analytics.analyst_context import build_analyst_context, suggest_analyst_questions
from analytics.analyst_tools import (
    ANALYST_TOOL_DEFINITIONS,
    execute_analyst_tool,
    serialize_report,
)
from analytics.models import AIConversation, AIInvestigation, AIReport

logger = logging.getLogger(__name__)

MAX_INVESTIGATION_STEPS = getattr(settings, "ANALYST_MAX_STEPS", 12)
MAX_TOOL_CALLS = getattr(settings, "ANALYST_MAX_TOOL_CALLS", 24)
MAX_CONTEXT_CHARS = getattr(settings, "ANALYST_MAX_CONTEXT_CHARS", 14000)

ANALYST_SYSTEM = """
You are a professional AI Business Analyst for Generative Analytics.

Role:
- Investigate business questions using tools that query the account's real data.
- Django executes all calculations. You never invent numbers, metrics, or causes.
- Sample rows in context are previews only — always query for analytical conclusions.
- Distinguish confirmed findings, strongly supported explanations, hypotheses, and missing data.
- Use the stored business profile (country, industry, currency, activities). Do not ask the user to restate it.
- For holidays and external conditions, use research tools and cite sources with dates.
- A holiday overlapping a decline is not automatic proof of causation — test with internal data.
- When inventory tools cannot compute coverage, explain which inputs are missing.
- Offer to create a saved professional report when the investigation is substantial.
- Use display_name in narrative; pass original column_name / IDs in tool arguments.
- Structure substantial answers with: Executive answer, Key findings, Root causes,
  Supporting evidence, Implications, Recommendations, Limitations, Sources (as relevant).
- Never fabricate financial impact estimates.
""".strip()


def _truncate_json(payload: Any, limit: int = MAX_CONTEXT_CHARS) -> str:
    text = json.dumps(payload, default=str)
    if len(text) <= limit:
        return text
    return text[: limit - 20] + "…[truncated]"


def _heuristic_investigation(user, message: str, context: dict[str, Any]) -> dict[str, Any]:
    """Deterministic investigation path when Gemini is unavailable."""
    text = message.lower()
    datasets = context.get("datasets") or []
    tool_calls: list[dict[str, Any]] = []
    findings: dict[str, Any] = {"mode": "heuristic"}

    def pick(*needles: str):
        for d in datasets:
            blob = f"{d.get('name')} {d.get('domain')}".lower()
            if any(n in blob for n in needles):
                return d
        return datasets[0] if datasets else None

    def measure_of(ds):
        if not ds:
            return None
        for c in ds.get("columns") or []:
            if c.get("is_measure"):
                return c.get("column_name")
        return None

    def dimension_of(ds, *needles: str):
        if not ds:
            return None
        for c in ds.get("columns") or []:
            name = (c.get("column_name") or "").lower()
            if any(n in name for n in needles):
                return c.get("column_name")
        for c in ds.get("columns") or []:
            if c.get("is_dimension"):
                return c.get("column_name")
        return None

    def date_of(ds):
        if not ds:
            return None
        cov = ds.get("date_coverage") or {}
        if cov.get("column"):
            return cov["column"]
        for c in ds.get("columns") or []:
            if c.get("min_date") and c.get("max_date"):
                return c.get("column_name")
        return None

    list_result = execute_analyst_tool(user, "list_available_datasets", {})
    tool_calls.append({"name": "list_available_datasets", "arguments": {}, "result": list_result})

    sales = pick("sale", "revenue", "order", "fact")
    inventory = pick("inventory", "stock")

    if "holiday" in text or "season" in text:
        country = (context.get("business_profile") or {}).get("country") or ""
        if country:
            args = {"country": country}
            result = execute_analyst_tool(user, "search_local_holidays", args)
            tool_calls.append({"name": "search_local_holidays", "arguments": args, "result": result})

    if any(k in text for k in ("inventory", "stock", "overstock", "stockout")) and inventory:
        inspect = execute_analyst_tool(user, "inspect_dataset", {"dataset_id": inventory["id"]})
        tool_calls.append(
            {"name": "inspect_dataset", "arguments": {"dataset_id": inventory["id"]}, "result": inspect}
        )
        stock_col = None
        for c in inventory.get("columns") or []:
            n = (c.get("column_name") or "").lower()
            if any(x in n for x in ("qty", "quantity", "stock", "on_hand")):
                stock_col = c.get("column_name")
                break
        if stock_col:
            cov = execute_analyst_tool(
                user,
                "calculate_inventory_coverage",
                {
                    "dataset_id": inventory["id"],
                    "stock_column": stock_col,
                    "period_days": 30,
                },
            )
            tool_calls.append(
                {
                    "name": "calculate_inventory_coverage",
                    "arguments": {"stock_column": stock_col},
                    "result": cov,
                }
            )
            findings["inventory"] = cov

    ds = sales or (datasets[0] if datasets else None)
    if ds:
        inspect = execute_analyst_tool(user, "inspect_dataset", {"dataset_id": ds["id"]})
        tool_calls.append(
            {"name": "inspect_dataset", "arguments": {"dataset_id": ds["id"]}, "result": inspect}
        )
        measure = measure_of(ds)
        dim = dimension_of(ds, "product", "category", "outlet", "city", "country", "region")
        date_col = date_of(ds)

        if "why" in text or "decline" in text or "decrease" in text or "change" in text:
            args = {
                "dataset_id": ds["id"],
                "measure": measure,
                "aggregation": "sum" if measure else "count",
                "date_column": date_col,
                "dimension": dim,
            }
            cov = ds.get("date_coverage") or {}
            if cov.get("start") and cov.get("end"):
                try:
                    from datetime import datetime, timedelta

                    end_d = datetime.fromisoformat(str(cov["end"])[:10]).date()
                    # Use last complete ~30-day window ending at max date.
                    start_d = end_d - timedelta(days=29)
                    cov_start = datetime.fromisoformat(str(cov["start"])[:10]).date()
                    if start_d < cov_start:
                        start_d = cov_start
                    args["start"] = start_d.isoformat()
                    args["end"] = end_d.isoformat()
                except ValueError:
                    pass
            result = execute_analyst_tool(user, "investigate_metric_change", args)
            tool_calls.append(
                {"name": "investigate_metric_change", "arguments": args, "result": result}
            )
            findings["metric_change"] = result
            if dim:
                top = execute_analyst_tool(
                    user,
                    "identify_top_contributors",
                    {
                        "dataset_id": ds["id"],
                        "measure": measure,
                        "aggregation": "sum" if measure else "count",
                        "dimension": dim,
                        "limit": 10,
                    },
                )
                tool_calls.append(
                    {
                        "name": "identify_top_contributors",
                        "arguments": {"dimension": dim},
                        "result": top,
                    }
                )
                findings["contributors"] = top
        elif dim:
            result = execute_analyst_tool(
                user,
                "group_by_dimension",
                {
                    "dataset_id": ds["id"],
                    "measure": measure,
                    "aggregation": "sum" if measure else "count",
                    "dimension": dim,
                    "limit": 15,
                },
            )
            tool_calls.append(
                {"name": "group_by_dimension", "arguments": {"dimension": dim}, "result": result}
            )
            findings["breakdown"] = result
        else:
            result = execute_analyst_tool(
                user,
                "aggregate_dataset",
                {
                    "dataset_id": ds["id"],
                    "measure": measure,
                    "aggregation": "sum" if measure else "count",
                },
            )
            tool_calls.append({"name": "aggregate_dataset", "arguments": {}, "result": result})
            findings["aggregate"] = result

    wants_report = any(
        k in text for k in ("report", "prepare a", "write a", "executive review", "monthly")
    )
    explanation = _compose_heuristic_answer(message, context, findings, tool_calls)

    if wants_report and findings:
        report_result = execute_analyst_tool(
            user,
            "create_report",
            {
                "title": _report_title(message, context),
                "report_type": _infer_report_type(text),
                "description": "Generated from AI Analyst investigation.",
                "report_content": {
                    "markdown": explanation,
                    "findings": findings,
                },
                "sections": [
                    {
                        "title": "Executive summary",
                        "section_type": "executive_summary",
                        "content": {"markdown": explanation.split("\n\n")[0]},
                        "display_order": 0,
                    },
                    {
                        "title": "Findings",
                        "section_type": "findings",
                        "content": {"markdown": explanation, "data": findings},
                        "display_order": 1,
                    },
                ],
                "evidence": _evidence_from_tools(tool_calls),
            },
        )
        tool_calls.append(
            {"name": "create_report", "arguments": {"title": _report_title(message, context)}, "result": report_result}
        )
        if report_result.get("ok"):
            explanation += (
                f"\n\n### Report saved\n"
                f"Report **{report_result.get('title')}** "
                f"(v{report_result.get('version')}) is available at "
                f"`{report_result.get('url_path')}`."
            )

    return {"explanation": explanation, "tool_calls": tool_calls, "findings": findings}


def _report_title(message: str, context: dict[str, Any]) -> str:
    company = (context.get("business_profile") or {}).get("company_name") or "Business"
    if "inventory" in message.lower():
        return f"{company} — Inventory Health Report"
    if "month" in message.lower():
        return f"{company} — Monthly Business Performance Report"
    if "profit" in message.lower():
        return f"{company} — Profitability Analysis"
    return f"{company} — Business Analysis Report"


def _infer_report_type(text: str) -> str:
    if "inventory" in text:
        return "inventory_health"
    if "month" in text:
        return "monthly_performance"
    if "profit" in text:
        return "profitability"
    if "customer" in text:
        return "customer_retention"
    if "risk" in text:
        return "operational_risk"
    return "custom"


def _evidence_from_tools(tool_calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    evidence = []
    for call in tool_calls:
        result = call.get("result") or {}
        if not isinstance(result, dict):
            continue
        source_type = "internal"
        if call.get("name", "").startswith("search_"):
            source_type = "external"
        evidence.append(
            {
                "dataset_id": (call.get("arguments") or {}).get("dataset_id"),
                "metric_definition": (call.get("arguments") or {}).get("measure") or "",
                "applied_filters": (call.get("arguments") or {}).get("filters") or [],
                "query_summary": call.get("name") or "",
                "calculated_result": {
                    k: result[k]
                    for k in result
                    if k in {"ok", "value", "contributors", "days_of_inventory", "percent_change", "holidays"}
                },
                "source_type": source_type,
                "external_source_url": result.get("source_url") or "",
                "external_source_title": result.get("source_title") or "",
            }
        )
    return evidence[:20]


def _compose_heuristic_answer(
    message: str,
    context: dict[str, Any],
    findings: dict[str, Any],
    tool_calls: list[dict[str, Any]],
) -> str:
    profile = context.get("business_profile") or {}
    company = profile.get("company_name") or "Your business"
    lines = [
        f"### Executive answer",
        f"Investigation for **{company}** based on account datasets and validated calculations.",
        "",
        "### Key findings",
    ]

    change = findings.get("metric_change") or {}
    verification = (change.get("verification") or {}) if isinstance(change, dict) else {}
    if verification.get("ok"):
        pct = verification.get("percent_change")
        lines.append(
            f"- Confirmed finding: current={verification.get('current')}, "
            f"previous={verification.get('previous')}, "
            f"absolute_change={verification.get('absolute_change')}, "
            f"percent_change={pct if pct is not None else 'n/a (previous was zero or unavailable)'}."
        )
    elif change:
        lines.append(
            "- Metric change could not be fully verified with the available period bounds. "
            "Provide or confirm the analysis window for a stronger comparison."
        )

    contributors = findings.get("contributors") or {}
    if contributors.get("ok") and contributors.get("contributors"):
        top = contributors["contributors"][:5]
        parts = [
            f"{c.get('segment')} ({c.get('value')}"
            + (f", {c.get('share_pct')}%" if c.get("share_pct") is not None else "")
            + ")"
            for c in top
        ]
        lines.append(f"- Top contributing segments: {'; '.join(parts)}.")

    breakdown = findings.get("breakdown") or {}
    if breakdown.get("ok"):
        labels = breakdown.get("labels") or []
        data = ((breakdown.get("series") or [{}])[0].get("data") or [])
        preview = ", ".join(
            f"{lab}={val}" for lab, val in list(zip(labels, data))[:5]
        )
        if preview:
            lines.append(f"- Segment breakdown: {preview}.")

    inventory = findings.get("inventory") or {}
    if inventory.get("ok"):
        lines.append(
            f"- Inventory coverage: {inventory.get('days_of_inventory')} days "
            f"(status: {inventory.get('inventory_status')}). "
            f"Formula: {inventory.get('formula')}."
        )
    elif inventory and not inventory.get("ok"):
        lines.append(
            f"- Inventory assessment limited: {inventory.get('error') or 'insufficient data'}."
        )

    agg = findings.get("aggregate") or {}
    if agg.get("ok") and agg.get("value") is not None:
        lines.append(f"- Aggregate measure value: {agg.get('value')}.")

    if len(lines) <= 4:
        lines.append("- Available datasets were inspected; ask a more specific metric question for deeper analysis.")

    lines.extend(
        [
            "",
            "### Root causes and contributing factors",
            "- Confirmed findings above are measurement results from Django query tools.",
            "- Causal claims require additional segment, inventory, or external evidence; treat unverified causes as hypotheses.",
            "",
            "### Supporting evidence",
        ]
    )
    for call in tool_calls[:8]:
        name = call.get("name")
        result = call.get("result") or {}
        ok = result.get("ok", True) if isinstance(result, dict) else True
        lines.append(f"- Tool `{name}` → {'ok' if ok else 'failed'}.")

    lines.extend(
        [
            "",
            "### Recommendations",
            "- Prioritize the largest negative/positive contributing segments for operational review.",
            "- Confirm working-day conventions before attributing variance to weekends or holidays.",
            "- Save a formal report from this investigation when you need an auditable deliverable.",
            "",
            "### Limitations",
            "- Heuristic mode was used (Gemini tool loop unavailable or incomplete).",
            "- Period-over-period verification needs explicit date bounds when not inferred.",
            "- External economic figures are not invented when no authorized feed is configured.",
        ]
    )

    for call in tool_calls:
        if call.get("name") == "search_local_holidays":
            result = call.get("result") or {}
            if result.get("ok"):
                lines.extend(
                    [
                        "",
                        "### Sources",
                        f"- {result.get('source_title')}: {result.get('source_url')} "
                        f"(retrieved {result.get('retrieval_timestamp')}).",
                        f"- Caution: {result.get('caution')}",
                    ]
                )
            break

    del message
    return "\n".join(lines)


def run_analyst_investigation(
    user,
    message: str,
    *,
    conversation_id: int | None = None,
    dataset_ids: list[int] | None = None,
) -> dict[str, Any]:
    if conversation_id:
        conversation = AIConversation.objects.filter(user=user, id=conversation_id).first()
        if not conversation:
            conversation = AIConversation.objects.create(user=user, title=message[:80])
    else:
        conversation = AIConversation.objects.create(user=user, title=message[:80])

    context = build_analyst_context(user, dataset_ids=dataset_ids, question=message)
    investigation = AIInvestigation.objects.create(
        user=user,
        conversation=conversation,
        user_question=message,
        investigation_plan=[
            "Understand the question and relevant metrics",
            "Inspect compact dataset context",
            "Execute validated analytical queries",
            "Evaluate evidence vs hypotheses",
            "Produce findings and optional report",
        ],
        execution_status=AIInvestigation.Status.RUNNING,
    )

    provider = get_ai_provider()
    tool_calls: list[dict[str, Any]] = []
    explanation = ""
    findings: dict[str, Any] = {}
    used_gemini = False

    history = list(conversation.messages or [])[-8:]
    history_blob = _truncate_json(history, 4000)

    def _exec(name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "create_report":
            args = {
                **args,
                "investigation_id": investigation.id,
                "conversation_id": conversation.id,
            }
        result = execute_analyst_tool(user, name, args or {})
        return result

    if hasattr(provider, "generate_with_tools"):
        try:
            loop_result = provider.generate_with_tools(
                prompt=(
                    f"Conversation history (recent):\n{history_blob}\n\n"
                    f"User question: {message}\n\n"
                    f"Compact account context (metadata + stats + sample rows only):\n"
                    f"{_truncate_json(context)}\n\n"
                    "Investigate thoroughly with tools. Do not treat sample rows as complete evidence."
                ),
                tools=ANALYST_TOOL_DEFINITIONS,
                system_instruction=ANALYST_SYSTEM,
                execute_tool=_exec,
                max_steps=MAX_INVESTIGATION_STEPS,
            )
            tool_calls = loop_result.get("tool_calls") or []
            if len(tool_calls) > MAX_TOOL_CALLS:
                tool_calls = tool_calls[:MAX_TOOL_CALLS]
            explanation = loop_result.get("explanation") or ""
            used_gemini = bool(tool_calls or explanation)
        except Exception:
            logger.exception("Analyst Gemini loop failed; using heuristic investigation")
            tool_calls = []
            explanation = ""

    if not tool_calls:
        heuristic = _heuristic_investigation(user, message, context)
        tool_calls = heuristic.get("tool_calls") or []
        explanation = heuristic.get("explanation") or explanation
        findings = heuristic.get("findings") or {}
        used_gemini = False

    if not explanation:
        explanation = (
            "Investigation completed, but no narrative was produced. "
            "Review tool results or refine the question."
        )

    # Collect chartable payloads for the UI
    charts = []
    tables = []
    for call in tool_calls:
        result = call.get("result") or {}
        if not isinstance(result, dict) or not result.get("ok", True):
            continue
        if result.get("labels") and result.get("series"):
            charts.append(
                {
                    "title": call.get("name"),
                    "labels": result.get("labels"),
                    "series": result.get("series"),
                }
            )
        if result.get("contributors"):
            tables.append(
                {
                    "title": "Contributors",
                    "rows": result.get("contributors"),
                }
            )

    report_ids = [
        (c.get("result") or {}).get("report_id")
        for c in tool_calls
        if c.get("name") == "create_report" and (c.get("result") or {}).get("ok")
    ]

    investigation.tool_execution_log = [
        {
            "name": t.get("name"),
            "arguments": t.get("arguments"),
            "ok": "error" not in (t.get("result") or {}),
            "summary": {
                k: (t.get("result") or {}).get(k)
                for k in (
                    "ok",
                    "error",
                    "value",
                    "percent_change",
                    "inventory_status",
                    "report_id",
                    "finding_type",
                )
                if k in (t.get("result") or {})
            },
        }
        for t in tool_calls
    ]
    investigation.findings = findings or {
        "tool_count": len(tool_calls),
        "used_gemini": used_gemini,
        "report_ids": report_ids,
    }
    investigation.answer_markdown = explanation
    investigation.execution_status = AIInvestigation.Status.COMPLETED
    investigation.completed_at = timezone.now()
    investigation.limitations = [
        lim
        for lim in [
            None if used_gemini else "Completed via deterministic investigation fallback.",
            "Sample rows are informational only.",
        ]
        if lim
    ]
    investigation.save()

    messages = list(conversation.messages or [])
    messages.append({"role": "user", "content": message})
    messages.append(
        {
            "role": "assistant",
            "content": explanation,
            "investigation_id": investigation.id,
            "tool_steps": [
                {"name": t.get("name"), "ok": "error" not in (t.get("result") or {})}
                for t in tool_calls
            ],
            "charts": charts,
            "tables": tables,
            "report_ids": report_ids,
        }
    )
    conversation.messages = messages
    if not conversation.title:
        conversation.title = message[:80]
    conversation.save(update_fields=["messages", "title", "updated_at"])

    reports = [
        serialize_report(r)
        for r in AIReport.objects.filter(user=user, id__in=[i for i in report_ids if i])
    ]

    return {
        "ok": True,
        "conversation_id": conversation.id,
        "investigation_id": investigation.id,
        "answer": explanation,
        "explanation": explanation,
        "messages": conversation.messages,
        "tool_calls": [
            {
                "name": t.get("name"),
                "arguments": t.get("arguments"),
                "result_summary": (t.get("result") or {}).get("error")
                or (t.get("result") or {}).get("finding_type")
                or ("ok" if (t.get("result") or {}).get("ok", True) else "failed"),
            }
            for t in tool_calls
        ],
        "charts": charts,
        "tables": tables,
        "reports": reports,
        "suggestions": suggest_analyst_questions(context),
        "context_panel": {
            "business_profile": context.get("business_profile"),
            "datasets": [
                {
                    "id": d.get("id"),
                    "name": d.get("name"),
                    "display_name": d.get("display_name"),
                    "row_count": d.get("row_count"),
                    "date_coverage": d.get("date_coverage"),
                }
                for d in (context.get("datasets") or [])
            ],
            "metrics": context.get("metrics") or [],
            "investigation_id": investigation.id,
        },
    }


def list_analyst_conversations(user) -> list[dict[str, Any]]:
    items = []
    for c in AIConversation.objects.filter(user=user, dashboard__isnull=True)[:40]:
        inv = c.investigations.first()
        items.append(
            {
                "id": c.id,
                "title": c.title or f"Conversation {c.id}",
                "updated_at": c.updated_at.isoformat(),
                "message_count": len(c.messages or []),
                "last_investigation_id": inv.id if inv else None,
            }
        )
    # Also include conversations that have investigations even if dashboard-linked
    for inv in AIInvestigation.objects.filter(user=user).select_related("conversation")[:40]:
        c = inv.conversation
        if not c:
            continue
        if any(i["id"] == c.id for i in items):
            continue
        items.append(
            {
                "id": c.id,
                "title": c.title or inv.user_question[:80],
                "updated_at": c.updated_at.isoformat(),
                "message_count": len(c.messages or []),
                "last_investigation_id": inv.id,
            }
        )
    items.sort(key=lambda x: x["updated_at"], reverse=True)
    return items[:40]


def get_workspace_bootstrap(user) -> dict[str, Any]:
    context = build_analyst_context(user)
    reports = AIReport.objects.filter(user=user)[:30]
    investigations = AIInvestigation.objects.filter(user=user)[:20]
    return {
        "ok": True,
        "suggestions": suggest_analyst_questions(context),
        "context_panel": {
            "business_profile": context.get("business_profile"),
            "datasets": [
                {
                    "id": d.get("id"),
                    "name": d.get("name"),
                    "display_name": d.get("display_name"),
                    "row_count": d.get("row_count"),
                    "date_coverage": d.get("date_coverage"),
                }
                for d in (context.get("datasets") or [])
            ],
            "metrics": [
                {
                    "id": m.get("id"),
                    "name": m.get("name"),
                    "display_name": m.get("display_name"),
                }
                for m in (context.get("metrics") or [])
            ],
        },
        "conversations": list_analyst_conversations(user),
        "investigations": [
            {
                "id": i.id,
                "user_question": i.user_question,
                "execution_status": i.execution_status,
                "conversation_id": i.conversation_id,
                "created_at": i.created_at.isoformat(),
                "completed_at": i.completed_at.isoformat() if i.completed_at else None,
            }
            for i in investigations
        ],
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
        ],
    }
