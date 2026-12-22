from __future__ import annotations

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.dashboard_ai import run_dashboard_command, suggest_prompts, build_account_context
from analytics.dashboard_filters import DashboardFilterService
from analytics.dashboard_generation import ensure_dashboard_for_user
from analytics.dashboard_tools import (
    get_or_create_default_dashboard,
    refresh_widget_data,
    serialize_dashboard,
    serialize_widget,
)
from analytics.filter_discovery import FilterDiscoveryService
from analytics.models import AIConversation, Dashboard, DashboardWidget, Dataset, MetricDefinition
from analytics.query_engine import execute_query


class DashboardView(APIView):
    def get(self, request):
        force = str(request.query_params.get("force", "")).lower() in {
            "1",
            "true",
            "yes",
        }
        data = ensure_dashboard_for_user(request.user, force=force)
        dashboard = get_or_create_default_dashboard(request.user)
        context = build_account_context(request.user, dashboard)
        data["suggestions"] = suggest_prompts(context)
        if "stats" not in data:
            data["stats"] = {
                "dataset_count": Dataset.objects.filter(user=request.user).count(),
                "metric_count": MetricDefinition.objects.filter(user=request.user).count(),
                "widget_count": dashboard.widgets.count(),
            }
        discovery = FilterDiscoveryService(request.user)
        filter_service = DashboardFilterService(request.user)
        data["filter_definitions"] = discovery.discover_filter_candidates()
        data["active_filters"] = filter_service.get_active_filters(dashboard)
        data["filters"] = [
            f for f in data["filter_definitions"] if f.get("primary")
        ]
        appearance = (dashboard.configuration or {}).get("appearance") or {}
        data["appearance"] = appearance
        data["template_id"] = appearance.get("template_id") or "enterprise_professional"
        return Response(data)

    def post(self, request):
        dashboard = get_or_create_default_dashboard(request.user)
        if "name" in request.data:
            dashboard.name = request.data["name"]
        if "description" in request.data:
            dashboard.description = request.data["description"]
        if "configuration" in request.data:
            dashboard.configuration = request.data["configuration"]
        dashboard.save()
        return Response(serialize_dashboard(dashboard), status=status.HTTP_201_CREATED)

    def patch(self, request, dashboard_id: int | None = None):
        qs = Dashboard.objects.filter(user=request.user)
        dashboard = (
            qs.filter(id=dashboard_id).first()
            if dashboard_id
            else get_or_create_default_dashboard(request.user)
        )
        if not dashboard:
            return Response({"detail": "Not found."}, status=404)
        for field in ("name", "description", "configuration"):
            if field in request.data:
                setattr(dashboard, field, request.data[field])
        dashboard.save()
        return Response(serialize_dashboard(dashboard))


class DashboardAppearanceView(APIView):
    """Persist visual template without altering widgets/query configuration."""

    def get(self, request):
        dashboard = get_or_create_default_dashboard(request.user)
        cfg = dashboard.configuration or {}
        appearance = cfg.get("appearance") or {}
        return Response(
            {
                "template_id": appearance.get("template_id") or "enterprise_professional",
                "layouts_by_template": appearance.get("layouts_by_template") or {},
                "appearance": appearance,
            }
        )

    def patch(self, request):
        dashboard = get_or_create_default_dashboard(request.user)
        cfg = dict(dashboard.configuration or {})
        appearance = dict(cfg.get("appearance") or {})

        template_id = request.data.get("template_id")
        if template_id:
            # Snapshot current widget layouts under the previous template key.
            previous = appearance.get("template_id") or "enterprise_professional"
            layouts_by_template = dict(appearance.get("layouts_by_template") or {})
            layouts_by_template[previous] = [
                {
                    "id": w.id,
                    "x": (w.layout or {}).get("x", 0),
                    "y": (w.layout or {}).get("y", 0),
                    "w": (w.layout or {}).get("w", 6),
                    "h": (w.layout or {}).get("h", 4),
                }
                for w in dashboard.widgets.all()
            ]
            appearance["layouts_by_template"] = layouts_by_template
            appearance["template_id"] = str(template_id)

            # Restore layout snapshot for the destination template when available.
            restore = layouts_by_template.get(str(template_id))
            if isinstance(restore, list) and restore:
                for item in restore:
                    widget = DashboardWidget.objects.filter(
                        dashboard=dashboard, id=item.get("id"),
                    ).first()
                    if not widget:
                        continue
                    layout = dict(widget.layout or {})
                    for key in ("x", "y", "w", "h"):
                        if key in item:
                            try:
                                layout[key] = int(item[key])
                            except (TypeError, ValueError):
                                pass
                    widget.layout = layout
                    widget.save(update_fields=["layout", "updated_at"])

        if "layouts_by_template" in request.data and isinstance(
            request.data.get("layouts_by_template"), dict
        ):
            appearance["layouts_by_template"] = request.data["layouts_by_template"]

        cfg["appearance"] = appearance
        dashboard.configuration = cfg
        dashboard.save(update_fields=["configuration", "updated_at"])
        return Response(
            {
                "ok": True,
                "template_id": appearance.get("template_id"),
                "layouts_by_template": appearance.get("layouts_by_template") or {},
                "dashboard": serialize_dashboard(dashboard),
            }
        )


class DashboardGenerateView(APIView):
    def post(self, request):
        force = str(request.data.get("force", True)).lower() not in {
            "0",
            "false",
            "no",
        }
        FilterDiscoveryService(request.user).invalidate_cache()
        data = ensure_dashboard_for_user(request.user, force=force)
        discovery = FilterDiscoveryService(request.user)
        service = DashboardFilterService(request.user)
        data["filter_definitions"] = discovery.discover_filter_candidates()
        data["active_filters"] = service.get_active_filters()
        data["filters"] = [f for f in data["filter_definitions"] if f.get("primary")]
        return Response(data)


class DashboardWidgetListCreateView(APIView):
    def get(self, request, dashboard_id: int):
        dashboard = Dashboard.objects.filter(user=request.user, id=dashboard_id).first()
        if not dashboard:
            return Response({"detail": "Not found."}, status=404)
        return Response([serialize_widget(w) for w in dashboard.widgets.all()])

    def post(self, request, dashboard_id: int):
        from analytics.dashboard_tools import tool_create_widget

        dashboard = Dashboard.objects.filter(user=request.user, id=dashboard_id).first()
        if not dashboard:
            return Response({"detail": "Not found."}, status=404)
        payload = dict(request.data)
        payload["dashboard_id"] = dashboard.id
        result = tool_create_widget(request.user, payload)
        if result.get("error"):
            return Response(result, status=400)
        widget = DashboardWidget.objects.filter(id=result["widget"]["id"]).first()
        if widget:
            widget.generation_method = DashboardWidget.GenerationMethod.MANUAL
            widget.manually_modified = True
            widget.save(update_fields=["generation_method", "manually_modified", "updated_at"])
            return Response(serialize_widget(widget), status=201)
        return Response(result["widget"], status=201)


class DashboardWidgetDetailView(APIView):
    def patch(self, request, widget_id: int):
        from analytics.dashboard_tools import tool_update_widget

        payload = dict(request.data)
        payload["widget_id"] = widget_id
        result = tool_update_widget(request.user, payload)
        if result.get("error"):
            return Response(result, status=404)
        widget = DashboardWidget.objects.filter(
            id=widget_id, dashboard__user=request.user
        ).first()
        if widget:
            widget.manually_modified = True
            widget.save(update_fields=["manually_modified", "updated_at"])
            return Response(serialize_widget(widget))
        return Response(result["widget"])

    def delete(self, request, widget_id: int):
        from analytics.dashboard_tools import tool_remove_widget

        result = tool_remove_widget(request.user, {"widget_id": widget_id})
        if result.get("error"):
            return Response(result, status=404)
        return Response(result)


class DashboardWidgetRefreshView(APIView):
    def post(self, request, widget_id: int):
        widget = DashboardWidget.objects.filter(
            id=widget_id, dashboard__user=request.user
        ).first()
        if not widget:
            return Response({"detail": "Not found."}, status=404)
        refresh_widget_data(request.user, widget)
        return Response(serialize_widget(widget))


class DashboardLayoutView(APIView):
    def post(self, request):
        items = request.data.get("widgets") or request.data.get("layout") or []
        updated = []
        for item in items:
            widget = DashboardWidget.objects.filter(
                id=item.get("id"),
                dashboard__user=request.user,
            ).first()
            if not widget:
                continue
            layout = dict(widget.layout or {})
            for key in ("x", "y", "w", "h"):
                if key in item:
                    layout[key] = int(item[key])
            if "layout" in item and isinstance(item["layout"], dict):
                layout.update(
                    {
                        k: int(item["layout"][k])
                        for k in ("x", "y", "w", "h")
                        if k in item["layout"]
                    }
                )
            widget.layout = layout
            widget.manually_modified = True
            widget.save(update_fields=["layout", "manually_modified", "updated_at"])
            updated.append(serialize_widget(widget))
        return Response({"widgets": updated})


class DashboardQueryView(APIView):
    def post(self, request):
        result = execute_query(request.user, request.data or {})
        status_code = 200 if result.get("ok") else 400
        return Response(result, status=status_code)


class DashboardAICommandView(APIView):
    def post(self, request):
        message = (request.data.get("message") or "").strip()
        if not message:
            return Response({"detail": "message is required."}, status=400)
        result = run_dashboard_command(
            request.user,
            message,
            dashboard_id=request.data.get("dashboard_id"),
            conversation_id=request.data.get("conversation_id"),
        )
        status_code = 200 if result.get("ok") else 400
        return Response(result, status=status_code)


class DashboardConversationListView(APIView):
    def get(self, request):
        qs = AIConversation.objects.filter(user=request.user)[:30]
        return Response(
            [
                {
                    "id": c.id,
                    "title": c.title,
                    "dashboard_id": c.dashboard_id,
                    "updated_at": c.updated_at.isoformat(),
                    "message_count": len(c.messages or []),
                }
                for c in qs
            ]
        )


class DashboardConversationDetailView(APIView):
    def get(self, request, conversation_id: int):
        conversation = AIConversation.objects.filter(
            user=request.user, id=conversation_id
        ).first()
        if not conversation:
            return Response({"detail": "Not found."}, status=404)
        return Response(
            {
                "id": conversation.id,
                "title": conversation.title,
                "dashboard_id": conversation.dashboard_id,
                "messages": conversation.messages,
                "updated_at": conversation.updated_at.isoformat(),
            }
        )


class DashboardFiltersView(APIView):
    def get(self, request):
        discovery = FilterDiscoveryService(request.user)
        service = DashboardFilterService(request.user)
        candidates = discovery.discover_filter_candidates()
        return Response(
            {
                "filters": candidates,
                "primary": [f for f in candidates if f.get("primary")],
                "active_filters": service.get_active_filters(),
            }
        )


class DashboardFilterOptionsView(APIView):
    def get(self, request):
        dataset_id = request.query_params.get("dataset_id")
        column = request.query_params.get("column")
        if not dataset_id or not column:
            return Response(
                {"detail": "dataset_id and column are required."}, status=400
            )
        discovery = FilterDiscoveryService(request.user)
        result = discovery.get_filter_options(
            dataset_id=int(dataset_id),
            column=column,
            search=request.query_params.get("search") or "",
            page=int(request.query_params.get("page") or 1),
            page_size=int(request.query_params.get("page_size") or 50),
        )
        status_code = 200 if result.get("ok") else 404
        return Response(result, status=status_code)


class DashboardFiltersApplyView(APIView):
    def post(self, request):
        selections = request.data.get("filters")
        if selections is None:
            selections = request.data.get("active_filters") or []
        clear = str(request.data.get("clear", "")).lower() in {"1", "true", "yes"}
        if clear:
            selections = []
        service = DashboardFilterService(request.user)
        payload = service.apply_global_filters(selections, persist=True)
        return Response(payload)
