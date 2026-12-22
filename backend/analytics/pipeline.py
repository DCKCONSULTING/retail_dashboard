from __future__ import annotations

import logging
from typing import Any

from django.db import transaction

from analytics.ai.providers import get_ai_provider
from analytics.ai.services.data_discovery import discover_datasets
from analytics.ai.services.relationship_discovery import discover_heuristic_relationships
from analytics.ai.services.schema_inference import normalize_column_name
from analytics.inspection import inspect_workbook, iter_sheet_rows
from analytics.models import (
    BusinessProfile,
    DataRow,
    Dataset,
    DatasetColumn,
    MetricDefinition,
    ProcessingJob,
    UploadedFile,
)

logger = logging.getLogger(__name__)


def _profile_payload(user) -> dict[str, Any]:
    try:
        profile = user.business_profile
    except BusinessProfile.DoesNotExist:
        return {}
    return {
        "company_name": profile.company_name,
        "website_url": profile.website_url,
        "company_description": profile.company_description,
        "business_natures": profile.business_natures,
        "country": profile.country,
        "city": profile.city,
        "currency": profile.currency,
        "business_size": profile.business_size,
        "employee_count": profile.employee_count,
        "additional_info": profile.additional_info,
        "ai_business_context": profile.ai_business_context,
    }


def enqueue_file_processing(uploaded_file_id: int, *, force: bool = False) -> ProcessingJob:
    uploaded = UploadedFile.objects.get(pk=uploaded_file_id)
    key = f"process:{uploaded.id}:{uploaded.updated_at.isoformat()}"
    if force:
        key = f"{key}:retry:{ProcessingJob.objects.filter(uploaded_file=uploaded).count() + 1}"

    job, _ = ProcessingJob.objects.get_or_create(
        uploaded_file=uploaded,
        idempotency_key=key,
        defaults={
            "user": uploaded.user,
            "status": ProcessingJob.Status.PENDING,
        },
    )
    uploaded.processing_status = UploadedFile.ProcessingStatus.QUEUED
    uploaded.processing_error = ""
    uploaded.save(update_fields=["processing_status", "processing_error", "updated_at"])

    from django.conf import settings

    if getattr(settings, "ANALYTICS_PROCESS_SYNC", False):
        run_processing_job(job.id)
        return job

    try:
        from django_q.tasks import async_task

        async_task("analytics.pipeline.run_processing_job", job.id)
    except Exception:
        # Fallback for environments without qcluster running.
        run_processing_job(job.id)
    return job


def run_processing_job(job_id: int) -> None:
    job = ProcessingJob.objects.select_related("uploaded_file", "user").get(pk=job_id)
    uploaded = job.uploaded_file
    job.status = ProcessingJob.Status.RUNNING
    job.attempt_count += 1
    job.progress = 5
    job.error_message = ""
    job.save(update_fields=["status", "attempt_count", "progress", "error_message", "updated_at"])

    try:
        uploaded.processing_status = UploadedFile.ProcessingStatus.INSPECTING
        uploaded.save(update_fields=["processing_status", "updated_at"])
        inspection = inspect_workbook(uploaded.storage_path, uploaded.original_filename)
        uploaded.inspection_result = inspection
        uploaded.save(update_fields=["inspection_result", "updated_at"])
        job.progress = 25
        job.save(update_fields=["progress", "updated_at"])

        uploaded.processing_status = UploadedFile.ProcessingStatus.DISCOVERING
        uploaded.save(update_fields=["processing_status", "updated_at"])

        siblings = list(
            Dataset.objects.filter(user=uploaded.user)
            .exclude(uploaded_file=uploaded)
            .values("id", "name", "domain", "source_sheet")
        )
        discovery = discover_datasets(
            profile_payload=_profile_payload(uploaded.user),
            sibling_datasets=siblings,
            inspection_payload=inspection,
            provider=get_ai_provider(),
        )
        job.progress = 55
        job.save(update_fields=["progress", "updated_at"])

        with transaction.atomic():
            Dataset.objects.filter(uploaded_file=uploaded).delete()
            sheet_map = {s["sheet_name"]: s for s in inspection.get("sheets", [])}
            created_datasets: list[Dataset] = []

            discovered = discovery.get("datasets") or []
            if not discovered:
                # Fallback: create unclassified datasets from inspection only.
                for sheet in inspection.get("sheets", []):
                    discovered.append(
                        {
                            "source_sheet": sheet["sheet_name"],
                            "name": f"{uploaded.original_filename} / {sheet['sheet_name']}",
                            "domain": "unclassified",
                            "description": "Awaiting classification confirmation.",
                            "confidence": 0.2,
                            "filename_conflict": False,
                            "discovery_status": Dataset.DiscoveryStatus.UNCLASSIFIED,
                            "quality_warnings": ["AI discovery returned no classification."],
                            "columns": [
                                {
                                    "original_name": c["original_name"],
                                    "normalized_name": c["normalized_name"],
                                    "inferred_type": c["inferred_type"],
                                    "semantic_type": "",
                                    "description": "",
                                    "is_dimension": False,
                                    "is_measure": False,
                                    "confidence": 0.2,
                                }
                                for c in sheet.get("columns", [])
                            ],
                            "suggested_metrics": [],
                        }
                    )

            for item in discovered:
                sheet_name = item.get("source_sheet") or next(iter(sheet_map), "")
                sheet_info = sheet_map.get(sheet_name, {})
                status = item.get("discovery_status") or Dataset.DiscoveryStatus.CLASSIFIED
                if item.get("filename_conflict"):
                    status = Dataset.DiscoveryStatus.CONFLICT
                if float(item.get("confidence") or 0) < 0.4 and status == "classified":
                    status = Dataset.DiscoveryStatus.UNCLASSIFIED

                dataset = Dataset.objects.create(
                    user=uploaded.user,
                    uploaded_file=uploaded,
                    name=item.get("name") or f"{uploaded.original_filename}:{sheet_name}",
                    domain=item.get("domain") or "unclassified",
                    description=item.get("description") or "",
                    source_sheet=sheet_name,
                    schema_definition={"columns": item.get("columns") or []},
                    row_count=int(sheet_info.get("row_count") or 0),
                    discovery_status=status,
                    confidence=float(item.get("confidence") or 0),
                    filename_conflict=bool(item.get("filename_conflict")),
                    quality_warnings=item.get("quality_warnings") or [],
                    suggested_metrics=item.get("suggested_metrics") or [],
                )
                for position, col in enumerate(item.get("columns") or []):
                    original = col.get("original_name") or f"column_{position}"
                    DatasetColumn.objects.create(
                        dataset=dataset,
                        original_name=original,
                        normalized_name=col.get("normalized_name")
                        or normalize_column_name(original),
                        inferred_type=col.get("inferred_type") or "string",
                        semantic_type=col.get("semantic_type") or "",
                        description=col.get("description") or "",
                        is_dimension=bool(col.get("is_dimension")),
                        is_measure=bool(col.get("is_measure")),
                        confidence=float(col.get("confidence") or 0),
                        position=position,
                    )
                for metric in item.get("suggested_metrics") or []:
                    MetricDefinition.objects.update_or_create(
                        user=uploaded.user,
                        name=metric.get("name") or "Untitled metric",
                        defaults={
                            "description": metric.get("description") or "",
                            "formula": metric.get("formula") or "",
                            "source_datasets": [dataset.id],
                            "format": metric.get("format") or "number",
                            "created_by": "ai",
                        },
                    )
                created_datasets.append(dataset)

            uploaded.processing_status = UploadedFile.ProcessingStatus.IMPORTING
            uploaded.save(update_fields=["processing_status", "updated_at"])
            job.progress = 70
            job.save(update_fields=["progress", "updated_at"])

            for dataset in created_datasets:
                DataRow.objects.filter(dataset=dataset).delete()
                rows_to_create: list[DataRow] = []
                for sheet_name, df in iter_sheet_rows(
                    uploaded.storage_path, dataset.source_sheet or None
                ):
                    if dataset.source_sheet and sheet_name != dataset.source_sheet:
                        continue
                    df.columns = [
                        str(c) if str(c).strip() else f"Unnamed_{i}"
                        for i, c in enumerate(df.columns)
                    ]
                    records = df.where(df.notnull(), None).to_dict(orient="records")
                    for idx, record in enumerate(records):
                        cleaned = {}
                        for key, value in record.items():
                            cleaned[key] = (
                                value.isoformat() if hasattr(value, "isoformat") else value
                            )
                        rows_to_create.append(
                            DataRow(dataset=dataset, row_index=idx, data=cleaned)
                        )
                    dataset.row_count = len(records)
                    dataset.save(update_fields=["row_count", "updated_at"])
                DataRow.objects.bulk_create(rows_to_create, batch_size=500)

            discover_heuristic_relationships(uploaded.user)
            from analytics.relationship_validation import (
                validate_existing_relationships,
            )

            validate_existing_relationships(
                uploaded.user_id,
                only_suggested=True,
                force=False,
            )
            from analytics.models import Dashboard
            from analytics.filter_discovery import FilterDiscoveryService

            Dashboard.objects.filter(user=uploaded.user, is_default=True).update(
                generation_status=Dashboard.GenerationStatus.NEEDS_REFRESH
            )
            FilterDiscoveryService(uploaded.user).invalidate_cache()

        uploaded.processing_status = UploadedFile.ProcessingStatus.COMPLETED
        if any(
            d.discovery_status
            in {
                Dataset.DiscoveryStatus.UNCLASSIFIED,
                Dataset.DiscoveryStatus.CONFLICT,
            }
            for d in Dataset.objects.filter(uploaded_file=uploaded)
        ):
            uploaded.processing_status = UploadedFile.ProcessingStatus.NEEDS_REVIEW
        uploaded.processing_error = ""
        uploaded.save(
            update_fields=["processing_status", "processing_error", "updated_at"]
        )
        job.status = ProcessingJob.Status.SUCCEEDED
        job.progress = 100
        job.save(update_fields=["status", "progress", "updated_at"])
    except Exception as exc:
        logger.exception("Processing job %s failed", job_id)
        uploaded.processing_status = UploadedFile.ProcessingStatus.FAILED
        uploaded.processing_error = str(exc)
        uploaded.save(
            update_fields=["processing_status", "processing_error", "updated_at"]
        )
        job.status = ProcessingJob.Status.FAILED
        job.error_message = str(exc)
        job.save(update_fields=["status", "error_message", "updated_at"])
        raise
