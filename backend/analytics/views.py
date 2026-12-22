from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import parsers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.ai.services.business_profiler import analyze_business_profile
from analytics.constants import ALLOWED_UPLOAD_EXTENSIONS, INDUSTRY_SUGGESTIONS
from analytics.joins import test_relationship_join
from analytics.metrics import compute_metric
from analytics.models import (
    BusinessProfile,
    DataRow,
    Dataset,
    DatasetColumn,
    DatasetRelationship,
    MetricDefinition,
    ProcessingJob,
    UploadedFile,
)
from analytics.pipeline import enqueue_file_processing
from analytics.serializers import (
    BusinessProfileSerializer,
    DatasetColumnSerializer,
    DatasetDetailSerializer,
    DatasetListSerializer,
    DatasetRelationshipSerializer,
    MetricDefinitionSerializer,
    ProcessingJobSerializer,
    RelationshipWriteSerializer,
    UploadedFileSerializer,
)
from analytics.storage import build_storage_path


def get_or_create_profile(user) -> BusinessProfile:
    profile, _ = BusinessProfile.objects.get_or_create(user=user)
    return profile


class IndustrySuggestionsView(APIView):
    def get(self, request):
        return Response({"suggestions": INDUSTRY_SUGGESTIONS})


class BusinessProfileView(APIView):
    def get(self, request):
        profile = get_or_create_profile(request.user)
        return Response(BusinessProfileSerializer(profile).data)

    def put(self, request):
        profile = get_or_create_profile(request.user)
        serializer = BusinessProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class BusinessProfileAnalyzeView(APIView):
    def post(self, request):
        profile = get_or_create_profile(request.user)
        payload = BusinessProfileSerializer(profile).data
        context = analyze_business_profile(payload)
        profile.ai_business_context = context
        profile.save(update_fields=["ai_business_context", "updated_at"])
        return Response(
            {
                "ai_business_context": context,
                "profile": BusinessProfileSerializer(profile).data,
            }
        )


class UploadedFileListCreateView(APIView):
    parser_classes = [parsers.MultiPartParser, parsers.FormParser]

    def get(self, request):
        files = UploadedFile.objects.filter(user=request.user).exclude(
            upload_status=UploadedFile.UploadStatus.DELETED
        )
        return Response(UploadedFileSerializer(files, many=True).data)

    def post(self, request):
        uploads = request.FILES.getlist("files") or (
            [request.FILES["file"]] if "file" in request.FILES else []
        )
        if not uploads:
            return Response({"detail": "No files provided."}, status=400)

        max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        created = []
        for upload in uploads:
            suffix = Path(upload.name).suffix.lower()
            if suffix not in ALLOWED_UPLOAD_EXTENSIONS:
                return Response(
                    {"detail": f"Unsupported file type: {upload.name}"},
                    status=400,
                )
            if upload.size > max_bytes:
                return Response(
                    {
                        "detail": (
                            f"{upload.name} exceeds max size "
                            f"({settings.MAX_UPLOAD_SIZE_MB} MB)."
                        )
                    },
                    status=400,
                )

            storage_path = build_storage_path(request.user.id, upload.name)
            with open(storage_path, "wb") as dest:
                for chunk in upload.chunks():
                    dest.write(chunk)

            file_type = suffix.lstrip(".")
            obj = UploadedFile.objects.create(
                user=request.user,
                original_filename=upload.name,
                file_type=file_type,
                file_size=upload.size,
                storage_path=str(storage_path),
                upload_status=UploadedFile.UploadStatus.UPLOADED,
                processing_status=UploadedFile.ProcessingStatus.PENDING,
            )
            enqueue_file_processing(obj.id)
            created.append(obj)

        return Response(
            UploadedFileSerializer(created, many=True).data,
            status=status.HTTP_201_CREATED,
        )


class UploadedFileDetailView(APIView):
    def get(self, request, file_id: int):
        obj = get_object_or_404(
            UploadedFile,
            pk=file_id,
            user=request.user,
        )
        return Response(UploadedFileSerializer(obj).data)

    def delete(self, request, file_id: int):
        obj = get_object_or_404(UploadedFile, pk=file_id, user=request.user)
        Dataset.objects.filter(uploaded_file=obj).delete()
        path = Path(obj.storage_path)
        if path.exists():
            path.unlink(missing_ok=True)
        obj.upload_status = UploadedFile.UploadStatus.DELETED
        obj.save(update_fields=["upload_status", "updated_at"])
        return Response({"ok": True})


class UploadedFileReplaceView(APIView):
    parser_classes = [parsers.MultiPartParser, parsers.FormParser]

    def post(self, request, file_id: int):
        obj = get_object_or_404(UploadedFile, pk=file_id, user=request.user)
        upload = request.FILES.get("file")
        if not upload:
            return Response({"detail": "No file provided."}, status=400)

        suffix = Path(upload.name).suffix.lower()
        if suffix not in ALLOWED_UPLOAD_EXTENSIONS:
            return Response({"detail": "Unsupported file type."}, status=400)

        max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if upload.size > max_bytes:
            return Response({"detail": "File exceeds max upload size."}, status=400)

        old_path = Path(obj.storage_path)
        storage_path = build_storage_path(request.user.id, upload.name)
        with open(storage_path, "wb") as dest:
            for chunk in upload.chunks():
                dest.write(chunk)
        if old_path.exists():
            old_path.unlink(missing_ok=True)

        Dataset.objects.filter(uploaded_file=obj).delete()
        obj.original_filename = upload.name
        obj.file_type = suffix.lstrip(".")
        obj.file_size = upload.size
        obj.storage_path = str(storage_path)
        obj.upload_status = UploadedFile.UploadStatus.REPLACED
        obj.processing_status = UploadedFile.ProcessingStatus.PENDING
        obj.processing_error = ""
        obj.inspection_result = {}
        obj.save()
        enqueue_file_processing(obj.id, force=True)
        return Response(UploadedFileSerializer(obj).data)


class UploadedFileReprocessView(APIView):
    def post(self, request, file_id: int):
        obj = get_object_or_404(UploadedFile, pk=file_id, user=request.user)
        job = enqueue_file_processing(obj.id, force=True)
        return Response(
            {
                "file": UploadedFileSerializer(obj).data,
                "job": ProcessingJobSerializer(job).data,
            }
        )


class ProcessingJobListView(APIView):
    def get(self, request):
        jobs = ProcessingJob.objects.filter(user=request.user)[:50]
        return Response(ProcessingJobSerializer(jobs, many=True).data)


class DatasetListView(APIView):
    def get(self, request):
        datasets = Dataset.objects.filter(user=request.user).prefetch_related("columns")
        return Response(DatasetListSerializer(datasets, many=True).data)


class DatasetDetailView(APIView):
    def get(self, request, dataset_id: int):
        dataset = get_object_or_404(
            Dataset.objects.prefetch_related("columns"),
            pk=dataset_id,
            user=request.user,
        )
        return Response(DatasetDetailSerializer(dataset).data)

    def patch(self, request, dataset_id: int):
        dataset = get_object_or_404(Dataset, pk=dataset_id, user=request.user)
        for field in ("name", "domain", "description", "discovery_status"):
            if field in request.data:
                setattr(dataset, field, request.data[field])
        dataset.save()
        return Response(DatasetDetailSerializer(dataset).data)


class DatasetPreviewView(APIView):
    def get(self, request, dataset_id: int):
        dataset = get_object_or_404(Dataset, pk=dataset_id, user=request.user)
        try:
            limit = min(int(request.query_params.get("limit", 50)), 200)
            offset = max(int(request.query_params.get("offset", 0)), 0)
        except ValueError:
            return Response({"detail": "Invalid pagination."}, status=400)
        rows = DataRow.objects.filter(dataset=dataset).order_by("row_index")[
            offset : offset + limit
        ]
        return Response(
            {
                "dataset_id": dataset.id,
                "offset": offset,
                "limit": limit,
                "total": dataset.row_count,
                "rows": [{"row_index": r.row_index, "data": r.data} for r in rows],
            }
        )


class DatasetColumnUpdateView(APIView):
    def patch(self, request, dataset_id: int, column_id: int):
        column = get_object_or_404(
            DatasetColumn,
            pk=column_id,
            dataset_id=dataset_id,
            dataset__user=request.user,
        )
        serializer = DatasetColumnSerializer(column, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        override = dict(column.user_override or {})
        for key in (
            "semantic_type",
            "description",
            "is_dimension",
            "is_measure",
            "normalized_name",
        ):
            if key in request.data:
                override[key] = request.data[key]
        column.user_override = override
        column.save(update_fields=["user_override"])
        return Response(DatasetColumnSerializer(column).data)


class RelationshipListView(APIView):
    def get(self, request):
        rels = DatasetRelationship.objects.filter(user=request.user).select_related(
            "source_dataset",
            "target_dataset",
        )
        # Normalize legacy inferred -> suggested for API consumers
        for rel in rels:
            if rel.validation_status == DatasetRelationship.ValidationStatus.INFERRED:
                rel.validation_status = DatasetRelationship.ValidationStatus.SUGGESTED
                rel.save(update_fields=["validation_status"])
        return Response(DatasetRelationshipSerializer(rels, many=True).data)

    def post(self, request):
        serializer = RelationshipWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        source = get_object_or_404(
            Dataset, pk=data["source_dataset"], user=request.user
        )
        target = get_object_or_404(
            Dataset, pk=data["target_dataset"], user=request.user
        )
        rel = DatasetRelationship.objects.create(
            user=request.user,
            source_dataset=source,
            source_column=data["source_column"],
            target_dataset=target,
            target_column=data["target_column"],
            column_pairs=data["column_pairs"],
            relationship_type=data.get(
                "relationship_type",
                DatasetRelationship.RelationshipType.FOREIGN_KEY,
            ),
            cardinality=data.get(
                "cardinality",
                DatasetRelationship.Cardinality.UNKNOWN,
            ),
            join_type=data.get("join_type", DatasetRelationship.JoinType.LEFT),
            confidence=1.0,
            ai_confidence=0.0,
            discovery_method=DatasetRelationship.DiscoveryMethod.MANUAL,
            discovery_evidence={"created_by": "user"},
            validation_status=data.get(
                "validation_status",
                DatasetRelationship.ValidationStatus.MANUALLY_CREATED,
            ),
            enabled=data.get("enabled", True),
            manually_modified=True,
        )
        return Response(
            DatasetRelationshipSerializer(rel).data,
            status=status.HTTP_201_CREATED,
        )


class RelationshipDetailView(APIView):
    def patch(self, request, relationship_id: int):
        rel = get_object_or_404(
            DatasetRelationship,
            pk=relationship_id,
            user=request.user,
        )
        serializer = RelationshipWriteSerializer(
            data=request.data,
            partial=True,
        )
        # Allow partial field edits without full pair rewrite
        writable = {}
        for field in (
            "relationship_type",
            "cardinality",
            "join_type",
            "enabled",
            "validation_status",
            "column_pairs",
            "source_column",
            "target_column",
            "source_dataset",
            "target_dataset",
        ):
            if field in request.data:
                writable[field] = request.data[field]

        if "column_pairs" in writable or (
            "source_column" in writable and "target_column" in writable
        ):
            serializer = RelationshipWriteSerializer(
                data={
                    "source_dataset": writable.get(
                        "source_dataset", rel.source_dataset_id
                    ),
                    "target_dataset": writable.get(
                        "target_dataset", rel.target_dataset_id
                    ),
                    "source_column": writable.get("source_column", rel.source_column),
                    "target_column": writable.get("target_column", rel.target_column),
                    "column_pairs": writable.get("column_pairs", rel.column_pairs),
                    "relationship_type": writable.get(
                        "relationship_type", rel.relationship_type
                    ),
                    "cardinality": writable.get("cardinality", rel.cardinality),
                    "join_type": writable.get("join_type", rel.join_type),
                    "enabled": writable.get("enabled", rel.enabled),
                    "validation_status": writable.get(
                        "validation_status", rel.validation_status
                    ),
                }
            )
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data
            if "source_dataset" in writable:
                rel.source_dataset = get_object_or_404(
                    Dataset, pk=data["source_dataset"], user=request.user
                )
            if "target_dataset" in writable:
                rel.target_dataset = get_object_or_404(
                    Dataset, pk=data["target_dataset"], user=request.user
                )
            rel.source_column = data["source_column"]
            rel.target_column = data["target_column"]
            rel.column_pairs = data["column_pairs"]
            rel.relationship_type = data["relationship_type"]
            rel.cardinality = data["cardinality"]
            rel.join_type = data["join_type"]
            rel.enabled = data["enabled"]
            if data.get("validation_status"):
                rel.validation_status = data["validation_status"]
        else:
            for field, value in writable.items():
                if field in {"source_dataset", "target_dataset"}:
                    continue
                setattr(rel, field, value)

        rel.manually_modified = True
        if rel.validation_status in {
            DatasetRelationship.ValidationStatus.SUGGESTED,
            DatasetRelationship.ValidationStatus.INFERRED,
        }:
            rel.validation_status = DatasetRelationship.ValidationStatus.CONFIRMED
        rel.save()
        return Response(DatasetRelationshipSerializer(rel).data)

    def delete(self, request, relationship_id: int):
        rel = get_object_or_404(
            DatasetRelationship,
            pk=relationship_id,
            user=request.user,
        )
        rel.delete()
        return Response({"ok": True})


class RelationshipValidateView(APIView):
    def post(self, request, relationship_id: int):
        rel = get_object_or_404(
            DatasetRelationship,
            pk=relationship_id,
            user=request.user,
        )
        action = (request.data.get("action") or "").lower()
        if action == "confirm":
            rel.validation_status = DatasetRelationship.ValidationStatus.CONFIRMED
            rel.enabled = True
            rel.auto_confirmed = False
            rel.confirmation_source = "manual"
            rel.review_reason = "Manually confirmed by user."
        elif action == "reject":
            rel.validation_status = DatasetRelationship.ValidationStatus.REJECTED
            rel.enabled = False
            rel.auto_confirmed = False
            rel.confirmation_source = "manual"
            rel.review_reason = "Manually rejected by user."
        elif action == "disable":
            rel.validation_status = DatasetRelationship.ValidationStatus.DISABLED
            rel.enabled = False
            rel.auto_confirmed = False
            rel.confirmation_source = "manual"
            rel.review_reason = "Manually disabled by user."
        elif action == "enable":
            rel.enabled = True
            if rel.validation_status == DatasetRelationship.ValidationStatus.DISABLED:
                rel.validation_status = DatasetRelationship.ValidationStatus.CONFIRMED
            rel.auto_confirmed = False
            rel.confirmation_source = "manual"
            rel.review_reason = "Manually re-enabled by user."
        else:
            return Response(
                {"detail": "action must be confirm, reject, disable, or enable."},
                status=400,
            )
        rel.manually_modified = True
        rel.save(
            update_fields=[
                "validation_status",
                "enabled",
                "manually_modified",
                "auto_confirmed",
                "confirmation_source",
                "review_reason",
                "updated_at",
            ]
        )
        return Response(DatasetRelationshipSerializer(rel).data)


class RelationshipRevalidateView(APIView):
    def post(self, request):
        from analytics.relationship_validation import validate_existing_relationships

        only_suggested = str(
            request.data.get("only_suggested", True)
        ).lower() not in {"0", "false", "no"}
        # validate_existing_relationships runs exact-name auto-confirm first.
        summary = validate_existing_relationships(
            request.user.id,
            only_suggested=only_suggested,
            force=False,
        )
        rels = DatasetRelationship.objects.filter(user=request.user).select_related(
            "source_dataset",
            "target_dataset",
        )
        return Response(
            {
                "summary": summary,
                "relationships": DatasetRelationshipSerializer(rels, many=True).data,
            }
        )


class RelationshipTestView(APIView):
    def post(self, request, relationship_id: int | None = None):
        if relationship_id:
            rel = get_object_or_404(
                DatasetRelationship,
                pk=relationship_id,
                user=request.user,
            )
            if "join_type" in request.data:
                rel.join_type = request.data["join_type"]
            return Response(test_relationship_join(rel))

        serializer = RelationshipWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        source = get_object_or_404(
            Dataset, pk=data["source_dataset"], user=request.user
        )
        target = get_object_or_404(
            Dataset, pk=data["target_dataset"], user=request.user
        )
        temp = DatasetRelationship(
            user=request.user,
            source_dataset=source,
            source_column=data["source_column"],
            target_dataset=target,
            target_column=data["target_column"],
            column_pairs=data["column_pairs"],
            join_type=data.get("join_type", DatasetRelationship.JoinType.LEFT),
            discovery_evidence={},
        )
        return Response(test_relationship_join(temp))


class MetricListView(APIView):
    def get(self, request):
        from analytics.metric_discovery import discover_metrics_for_user
        from analytics.models import Dataset

        # If account has datasets but metrics were never derived, discover now.
        has_datasets = Dataset.objects.filter(user=request.user).exists()
        has_metrics = MetricDefinition.objects.filter(user=request.user).exists()
        refresh = str(request.query_params.get("refresh", "")).lower() in {
            "1",
            "true",
            "yes",
        }
        discovery = None
        if has_datasets and (not has_metrics or refresh):
            discovery = discover_metrics_for_user(request.user)

        metrics = MetricDefinition.objects.filter(user=request.user)
        payload = {
            "metrics": MetricDefinitionSerializer(metrics, many=True).data,
            "datasets_inspected": (
                discovery["datasets_inspected"]
                if discovery
                else Dataset.objects.filter(user=request.user).count()
            ),
            "missing_domains": (
                discovery["missing_domains"]
                if discovery
                else []
            ),
            "message": (
                discovery["message"]
                if discovery
                else (
                    "No metrics discovered yet"
                    if not metrics.exists() and has_datasets
                    else None
                )
            ),
        }
        return Response(payload)


class MetricDiscoverView(APIView):
    def post(self, request):
        from analytics.metric_discovery import discover_metrics_for_user

        discovery = discover_metrics_for_user(request.user)
        return Response(
            {
                "datasets_inspected": discovery["datasets_inspected"],
                "missing_domains": discovery["missing_domains"],
                "message": discovery["message"],
                "metrics": MetricDefinitionSerializer(
                    discovery["metrics"],
                    many=True,
                ).data,
            }
        )


class MetricComputeView(APIView):
    def get(self, request):
        from analytics.metric_discovery import discover_metrics_for_user
        from analytics.models import Dataset

        if (
            Dataset.objects.filter(user=request.user).exists()
            and not MetricDefinition.objects.filter(user=request.user).exists()
        ):
            discover_metrics_for_user(request.user)

        metrics = MetricDefinition.objects.filter(user=request.user)
        results = [compute_metric(request.user, metric) for metric in metrics]
        missing = []
        # lightweight missing-domain note for UI
        from analytics.metric_discovery import COMMON_DOMAINS

        present = set()
        for d in Dataset.objects.filter(user=request.user):
            text = f"{d.name} {d.domain} {d.uploaded_file.original_filename}".lower()
            for domain in COMMON_DOMAINS:
                if domain.lower() in text:
                    present.add(domain.lower())
        missing = [d for d in COMMON_DOMAINS if d.lower() not in present]
        return Response(
            {
                "metrics": results,
                "missing_domains": missing,
                "datasets_inspected": Dataset.objects.filter(user=request.user).count(),
            }
        )
