from __future__ import annotations

import csv
import io
import json

from django.http import HttpResponse
from openpyxl import Workbook
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.analyst_engine import (
    get_workspace_bootstrap,
    list_analyst_conversations,
    run_analyst_investigation,
)
from analytics.analyst_tools import serialize_report
from analytics.models import AIConversation, AIInvestigation, AIReport, BusinessProfile
from analytics.business_calendar import resolve_business_calendar


class AnalystWorkspaceView(APIView):
    def get(self, request):
        return Response(get_workspace_bootstrap(request.user))


class AnalystInvestigateView(APIView):
    def post(self, request):
        message = (request.data.get("message") or request.data.get("question") or "").strip()
        if not message:
            return Response({"detail": "message is required."}, status=400)
        conversation_id = request.data.get("conversation_id")
        dataset_ids = request.data.get("dataset_ids")
        result = run_analyst_investigation(
            request.user,
            message,
            conversation_id=int(conversation_id) if conversation_id else None,
            dataset_ids=dataset_ids,
        )
        return Response(result)


class AnalystConversationListView(APIView):
    def get(self, request):
        return Response({"conversations": list_analyst_conversations(request.user)})

    def post(self, request):
        title = (request.data.get("title") or "New analysis").strip()[:80]
        conversation = AIConversation.objects.create(user=request.user, title=title)
        return Response(
            {"id": conversation.id, "title": conversation.title, "messages": []},
            status=status.HTTP_201_CREATED,
        )


class AnalystConversationDetailView(APIView):
    def get(self, request, conversation_id: int):
        conversation = AIConversation.objects.filter(
            user=request.user, id=conversation_id
        ).first()
        if not conversation:
            return Response({"detail": "Not found."}, status=404)
        investigations = [
            {
                "id": i.id,
                "user_question": i.user_question,
                "execution_status": i.execution_status,
                "created_at": i.created_at.isoformat(),
                "completed_at": i.completed_at.isoformat() if i.completed_at else None,
            }
            for i in conversation.investigations.all()[:20]
        ]
        return Response(
            {
                "id": conversation.id,
                "title": conversation.title,
                "messages": conversation.messages or [],
                "investigations": investigations,
                "updated_at": conversation.updated_at.isoformat(),
            }
        )

    def delete(self, request, conversation_id: int):
        conversation = AIConversation.objects.filter(
            user=request.user, id=conversation_id
        ).first()
        if not conversation:
            return Response({"detail": "Not found."}, status=404)
        conversation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AnalystInvestigationDetailView(APIView):
    def get(self, request, investigation_id: int):
        inv = AIInvestigation.objects.filter(user=request.user, id=investigation_id).first()
        if not inv:
            return Response({"detail": "Not found."}, status=404)
        return Response(
            {
                "id": inv.id,
                "user_question": inv.user_question,
                "investigation_plan": inv.investigation_plan,
                "execution_status": inv.execution_status,
                "tool_execution_log": inv.tool_execution_log,
                "findings": inv.findings,
                "limitations": inv.limitations,
                "answer_markdown": inv.answer_markdown,
                "conversation_id": inv.conversation_id,
                "created_at": inv.created_at.isoformat(),
                "completed_at": inv.completed_at.isoformat() if inv.completed_at else None,
            }
        )


class AnalystCalendarView(APIView):
    def get(self, request):
        profile = BusinessProfile.objects.filter(user=request.user).first()
        return Response(resolve_business_calendar(profile))


class ReportListView(APIView):
    def get(self, request):
        qs = AIReport.objects.filter(user=request.user)
        q = (request.query_params.get("q") or "").strip().lower()
        report_type = (request.query_params.get("type") or "").strip()
        if q:
            qs = qs.filter(title__icontains=q)
        if report_type:
            qs = qs.filter(report_type=report_type)
        date_from = request.query_params.get("from")
        date_to = request.query_params.get("to")
        if date_from:
            qs = qs.filter(generated_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(generated_at__date__lte=date_to)
        return Response(
            {
                "reports": [
                    {
                        "id": r.id,
                        "title": r.title,
                        "report_type": r.report_type,
                        "description": r.description,
                        "status": r.status,
                        "version": r.version,
                        "parent_report_id": r.parent_report_id,
                        "report_period_start": r.report_period_start.isoformat()
                        if r.report_period_start
                        else None,
                        "report_period_end": r.report_period_end.isoformat()
                        if r.report_period_end
                        else None,
                        "generated_at": r.generated_at.isoformat(),
                        "updated_at": r.updated_at.isoformat(),
                    }
                    for r in qs[:100]
                ]
            }
        )


class ReportDetailView(APIView):
    def get(self, request, report_id: int):
        report = (
            AIReport.objects.filter(user=request.user, id=report_id)
            .prefetch_related("sections", "evidence")
            .first()
        )
        if not report:
            return Response({"detail": "Not found."}, status=404)
        data = serialize_report(report)
        data["versions"] = [
            {
                "id": v.id,
                "version": v.version,
                "title": v.title,
                "status": v.status,
                "generated_at": v.generated_at.isoformat(),
            }
            for v in AIReport.objects.filter(
                user=request.user, parent_report_id=report.parent_report_id or report.id
            ).order_by("version")
        ]
        if report.parent_report_id:
            siblings = AIReport.objects.filter(
                user=request.user, parent_report_id=report.parent_report_id
            ) | AIReport.objects.filter(user=request.user, id=report.parent_report_id)
            data["versions"] = [
                {
                    "id": v.id,
                    "version": v.version,
                    "title": v.title,
                    "status": v.status,
                    "generated_at": v.generated_at.isoformat(),
                }
                for v in siblings.order_by("version")
            ]
        return Response(data)

    def patch(self, request, report_id: int):
        report = AIReport.objects.filter(user=request.user, id=report_id).first()
        if not report:
            return Response({"detail": "Not found."}, status=404)
        # Amend creates a new version rather than silently overwriting finals.
        create_version = bool(request.data.get("create_version")) or report.status == AIReport.Status.FINAL
        if create_version:
            new_report = AIReport.objects.create(
                user=request.user,
                title=request.data.get("title") or report.title,
                report_type=request.data.get("report_type") or report.report_type,
                description=request.data.get("description") or report.description,
                status=request.data.get("status") or AIReport.Status.DRAFT,
                conversation=report.conversation,
                investigation=report.investigation,
                parent_report=report.parent_report or report,
                version=(report.version or 1) + 1,
                report_period_start=report.report_period_start,
                report_period_end=report.report_period_end,
                report_content=request.data.get("report_content") or report.report_content,
                report_configuration=request.data.get("report_configuration")
                or report.report_configuration,
                generated_by_model=report.generated_by_model,
            )
            for section in report.sections.all():
                new_report.sections.create(
                    title=section.title,
                    section_type=section.section_type,
                    content=section.content,
                    display_order=section.display_order,
                )
            if request.data.get("additional_markdown"):
                new_report.sections.create(
                    title=request.data.get("additional_section_title") or "Amendment",
                    section_type="amendment",
                    content={"markdown": request.data.get("additional_markdown")},
                    display_order=900 + new_report.version,
                )
            return Response(serialize_report(new_report))

        for field in ("title", "description", "status", "report_content", "report_configuration"):
            if field in request.data:
                setattr(report, field, request.data[field])
        report.save()
        return Response(serialize_report(report))

    def delete(self, request, report_id: int):
        report = AIReport.objects.filter(user=request.user, id=report_id).first()
        if not report:
            return Response({"detail": "Not found."}, status=404)
        report.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReportExportView(APIView):
    def get(self, request, report_id: int):
        report = (
            AIReport.objects.filter(user=request.user, id=report_id)
            .prefetch_related("sections", "evidence")
            .first()
        )
        if not report:
            return Response({"detail": "Not found."}, status=404)
        # Avoid DRF's reserved ?format= content-negotiation param.
        fmt = (
            request.query_params.get("export_format")
            or request.query_params.get("file_format")
            or "pdf"
        ).lower()
        if fmt == "csv":
            return _export_csv(report)
        if fmt in {"xlsx", "excel"}:
            return _export_xlsx(report)
        return _export_pdf_like(report)


def _report_plaintext(report: AIReport) -> str:
    data = serialize_report(report)
    lines = [
        data.get("title") or "Report",
        f"Generated: {data.get('generated_at')}",
        f"Type: {data.get('report_type')} | Version: {data.get('version')}",
        "",
    ]
    content = data.get("report_content") or {}
    if content.get("markdown"):
        lines.append(str(content["markdown"]))
        lines.append("")
    for section in data.get("sections") or []:
        lines.append(f"## {section.get('title')}")
        body = section.get("content") or {}
        if body.get("markdown"):
            lines.append(str(body["markdown"]))
        else:
            lines.append(json.dumps(body, default=str, indent=2))
        lines.append("")
    if data.get("evidence"):
        lines.append("## Sources and evidence")
        for e in data["evidence"]:
            lines.append(
                f"- [{e.get('source_type')}] {e.get('query_summary') or e.get('metric_definition')} "
                f"{e.get('external_source_url') or ''}"
            )
    return "\n".join(lines)


def _export_pdf_like(report: AIReport) -> HttpResponse:
    """Minimal PDF (text stream) without inventing chart bitmaps."""
    text = _report_plaintext(report)
    # Build a very small PDF containing the report text.
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    # Split into lines for PDF text objects
    pdf_lines = escaped.split("\n")
    content_lines = ["BT /F1 10 Tf 50 780 Td 12 TL"]
    for i, line in enumerate(pdf_lines[:900]):
        safe = line[:110]
        if i == 0:
            content_lines.append(f"({safe}) Tj")
        else:
            content_lines.append(f"T* ({safe}) Tj")
    content_lines.append("ET")
    stream = "\n".join(content_lines).encode("latin-1", errors="replace")

    objects = []
    objects.append(b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n")
    objects.append(b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n")
    objects.append(
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>endobj\n"
    )
    objects.append(
        f"4 0 obj<< /Length {len(stream)} >>stream\n".encode() + stream + b"\nendstream\nendobj\n"
    )
    objects.append(b"5 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n")

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(
        f"trailer<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode()
    )

    response = HttpResponse(bytes(out), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="report-{report.id}.pdf"'
    return response


def _export_csv(report: AIReport) -> HttpResponse:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["section", "field", "value"])
    writer.writerow(["meta", "title", report.title])
    writer.writerow(["meta", "type", report.report_type])
    writer.writerow(["meta", "version", report.version])
    writer.writerow(["meta", "generated_at", report.generated_at.isoformat()])
    for section in report.sections.all():
        content = section.content or {}
        writer.writerow([section.title, "markdown", content.get("markdown") or json.dumps(content)])
    for e in report.evidence.all():
        writer.writerow(
            [
                "evidence",
                e.source_type,
                e.external_source_url or e.query_summary or e.metric_definition,
            ]
        )
    response = HttpResponse(buffer.getvalue(), content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="report-{report.id}.csv"'
    return response


def _export_xlsx(report: AIReport) -> HttpResponse:
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.append(["Title", report.title])
    ws.append(["Type", report.report_type])
    ws.append(["Version", report.version])
    ws.append(["Generated", report.generated_at.isoformat()])
    ws.append([])
    ws.append(["Section", "Content"])
    for section in report.sections.all():
        content = section.content or {}
        ws.append([section.title, content.get("markdown") or json.dumps(content)])

    evidence_ws = wb.create_sheet("Evidence")
    evidence_ws.append(
        [
            "source_type",
            "dataset_id",
            "metric",
            "query_summary",
            "external_url",
            "publication_date",
            "retrieved",
        ]
    )
    for e in report.evidence.all():
        evidence_ws.append(
            [
                e.source_type,
                e.dataset_id,
                e.metric_definition,
                e.query_summary,
                e.external_source_url,
                e.publication_date.isoformat() if e.publication_date else "",
                e.retrieval_timestamp.isoformat() if e.retrieval_timestamp else "",
            ]
        )

    buffer = io.BytesIO()
    wb.save(buffer)
    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="report-{report.id}.xlsx"'
    return response
