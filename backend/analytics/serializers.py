from rest_framework import serializers

from analytics.constants import INDUSTRY_SUGGESTIONS
from analytics.models import (
    BusinessProfile,
    Dataset,
    DatasetColumn,
    DatasetRelationship,
    MetricDefinition,
    ProcessingJob,
    UploadedFile,
)


class BusinessProfileSerializer(serializers.ModelSerializer):
    industry_suggestions = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = BusinessProfile
        fields = [
            "id",
            "company_name",
            "website_url",
            "company_description",
            "business_natures",
            "country",
            "city",
            "currency",
            "business_size",
            "employee_count",
            "additional_info",
            "ai_business_context",
            "industry_suggestions",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "ai_business_context",
            "industry_suggestions",
            "created_at",
            "updated_at",
        ]

    def get_industry_suggestions(self, obj):
        del obj
        return INDUSTRY_SUGGESTIONS

    def validate_business_natures(self, value):
        if value is None:
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("business_natures must be a list.")
        cleaned = []
        for item in value:
            text = str(item).strip()
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned


class UploadedFileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UploadedFile
        fields = [
            "id",
            "original_filename",
            "file_type",
            "file_size",
            "upload_status",
            "processing_status",
            "inspection_result",
            "processing_error",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ProcessingJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProcessingJob
        fields = [
            "id",
            "uploaded_file",
            "status",
            "progress",
            "error_message",
            "attempt_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DatasetColumnSerializer(serializers.ModelSerializer):
    resolved_display_name = serializers.SerializerMethodField()

    class Meta:
        model = DatasetColumn
        fields = [
            "id",
            "original_name",
            "normalized_name",
            "display_name",
            "resolved_display_name",
            "inferred_type",
            "semantic_type",
            "description",
            "is_dimension",
            "is_measure",
            "confidence",
            "user_override",
            "position",
        ]
        read_only_fields = ["id", "original_name", "position", "resolved_display_name"]

    def get_resolved_display_name(self, obj):
        return obj.resolved_display_name()

    def update(self, instance, validated_data):
        # Preserve user display overrides across rediscovery.
        display = validated_data.get("display_name", None)
        instance = super().update(instance, validated_data)
        if display is not None:
            override = dict(instance.user_override or {})
            if display:
                override["display_name"] = display
            else:
                override.pop("display_name", None)
            instance.user_override = override
            instance.save(update_fields=["user_override"])
        return instance


class DatasetListSerializer(serializers.ModelSerializer):
    source_filename = serializers.CharField(
        source="uploaded_file.original_filename",
        read_only=True,
    )
    column_count = serializers.IntegerField(source="columns.count", read_only=True)

    class Meta:
        model = Dataset
        fields = [
            "id",
            "name",
            "domain",
            "description",
            "source_sheet",
            "source_filename",
            "row_count",
            "column_count",
            "discovery_status",
            "confidence",
            "filename_conflict",
            "updated_at",
        ]


class DatasetDetailSerializer(serializers.ModelSerializer):
    source_filename = serializers.CharField(
        source="uploaded_file.original_filename",
        read_only=True,
    )
    columns = DatasetColumnSerializer(many=True, read_only=True)

    class Meta:
        model = Dataset
        fields = [
            "id",
            "name",
            "domain",
            "description",
            "source_sheet",
            "source_filename",
            "schema_definition",
            "row_count",
            "discovery_status",
            "confidence",
            "filename_conflict",
            "quality_warnings",
            "suggested_metrics",
            "columns",
            "created_at",
            "updated_at",
        ]


class DatasetRelationshipSerializer(serializers.ModelSerializer):
    source_dataset_name = serializers.CharField(source="source_dataset.name", read_only=True)
    target_dataset_name = serializers.CharField(source="target_dataset.name", read_only=True)

    class Meta:
        model = DatasetRelationship
        fields = [
            "id",
            "source_dataset",
            "source_dataset_name",
            "source_column",
            "target_dataset",
            "target_dataset_name",
            "target_column",
            "column_pairs",
            "relationship_type",
            "cardinality",
            "join_type",
            "confidence",
            "ai_confidence",
            "discovery_method",
            "discovery_evidence",
            "validation_status",
            "validation_method",
            "validation_score",
            "validation_details",
            "validation_timestamp",
            "auto_confirmed",
            "confirmation_source",
            "review_reason",
            "enabled",
            "manually_modified",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "source_dataset_name",
            "target_dataset_name",
            "ai_confidence",
            "discovery_method",
            "discovery_evidence",
            "validation_method",
            "validation_score",
            "validation_details",
            "validation_timestamp",
            "auto_confirmed",
            "confirmation_source",
            "review_reason",
            "created_at",
            "updated_at",
        ]


class RelationshipWriteSerializer(serializers.Serializer):
    source_dataset = serializers.IntegerField()
    target_dataset = serializers.IntegerField()
    source_column = serializers.CharField(required=False, allow_blank=True)
    target_column = serializers.CharField(required=False, allow_blank=True)
    column_pairs = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        allow_empty=False,
    )
    relationship_type = serializers.ChoiceField(
        choices=DatasetRelationship.RelationshipType.choices,
        required=False,
        default=DatasetRelationship.RelationshipType.FOREIGN_KEY,
    )
    cardinality = serializers.ChoiceField(
        choices=DatasetRelationship.Cardinality.choices,
        required=False,
        default=DatasetRelationship.Cardinality.UNKNOWN,
    )
    join_type = serializers.ChoiceField(
        choices=DatasetRelationship.JoinType.choices,
        required=False,
        default=DatasetRelationship.JoinType.LEFT,
    )
    enabled = serializers.BooleanField(required=False, default=True)
    validation_status = serializers.ChoiceField(
        choices=DatasetRelationship.ValidationStatus.choices,
        required=False,
    )

    def validate(self, attrs):
        pairs = attrs.get("column_pairs") or []
        if not pairs:
            if not attrs.get("source_column") or not attrs.get("target_column"):
                raise serializers.ValidationError(
                    "Provide column_pairs or source_column/target_column."
                )
            pairs = [
                {
                    "source_column": attrs["source_column"],
                    "target_column": attrs["target_column"],
                }
            ]
        cleaned = []
        for pair in pairs:
            source = str(pair.get("source_column") or "").strip()
            target = str(pair.get("target_column") or "").strip()
            if not source or not target:
                raise serializers.ValidationError(
                    "Each column pair needs source_column and target_column."
                )
            cleaned.append({"source_column": source, "target_column": target})
        attrs["column_pairs"] = cleaned
        attrs["source_column"] = cleaned[0]["source_column"]
        attrs["target_column"] = cleaned[0]["target_column"]
        if attrs["source_dataset"] == attrs["target_dataset"]:
            raise serializers.ValidationError(
                "Source and target datasets must be different."
            )
        return attrs


class MetricDefinitionSerializer(serializers.ModelSerializer):
    source_dataset_name = serializers.SerializerMethodField()

    class Meta:
        model = MetricDefinition
        fields = [
            "id",
            "name",
            "description",
            "formula",
            "source_datasets",
            "source_column",
            "aggregation",
            "available_dimensions",
            "confidence",
            "format",
            "created_by",
            "metadata",
            "source_dataset_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_source_dataset_name(self, obj):
        meta = obj.metadata or {}
        if meta.get("source_dataset_name"):
            return meta["source_dataset_name"]
        return None
