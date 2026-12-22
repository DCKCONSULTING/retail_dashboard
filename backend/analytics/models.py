from django.conf import settings
from django.db import models


class BusinessProfile(models.Model):
    class BusinessSize(models.TextChoices):
        MICRO = "micro", "Micro"
        SMALL = "small", "Small"
        MEDIUM = "medium", "Medium"
        LARGE = "large", "Large"
        ENTERPRISE = "enterprise", "Enterprise"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="business_profile",
    )
    company_name = models.CharField(max_length=255, blank=True, default="")
    website_url = models.URLField(blank=True, default="")
    company_description = models.TextField(blank=True, default="")
    business_natures = models.JSONField(default=list, blank=True)
    country = models.CharField(max_length=100, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    currency = models.CharField(max_length=10, blank=True, default="")
    business_size = models.CharField(
        max_length=20,
        choices=BusinessSize.choices,
        blank=True,
        default="",
    )
    employee_count = models.PositiveIntegerField(null=True, blank=True)
    additional_info = models.TextField(blank=True, default="")
    ai_business_context = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return self.company_name or f"Profile<{self.user_id}>"


class UploadedFile(models.Model):
    class FileType(models.TextChoices):
        XLSX = "xlsx", "Excel XLSX"
        XLS = "xls", "Excel XLS"
        CSV = "csv", "CSV"

    class UploadStatus(models.TextChoices):
        UPLOADED = "uploaded", "Uploaded"
        REPLACED = "replaced", "Replaced"
        DELETED = "deleted", "Deleted"

    class ProcessingStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        QUEUED = "queued", "Queued"
        INSPECTING = "inspecting", "Inspecting"
        DISCOVERING = "discovering", "Discovering"
        IMPORTING = "importing", "Importing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        NEEDS_REVIEW = "needs_review", "Needs Review"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="uploaded_files",
    )
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10, choices=FileType.choices)
    file_size = models.PositiveBigIntegerField(default=0)
    storage_path = models.CharField(max_length=1024)
    upload_status = models.CharField(
        max_length=20,
        choices=UploadStatus.choices,
        default=UploadStatus.UPLOADED,
    )
    processing_status = models.CharField(
        max_length=20,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.PENDING,
    )
    inspection_result = models.JSONField(default=dict, blank=True)
    processing_error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.original_filename


class ProcessingJob(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="processing_jobs",
    )
    uploaded_file = models.ForeignKey(
        UploadedFile,
        on_delete=models.CASCADE,
        related_name="jobs",
    )
    idempotency_key = models.CharField(max_length=128)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    progress = models.PositiveSmallIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    attempt_count = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("uploaded_file", "idempotency_key")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Job<{self.uploaded_file_id}:{self.status}>"


class Dataset(models.Model):
    class DiscoveryStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        CLASSIFIED = "classified", "Classified"
        UNCLASSIFIED = "unclassified", "Unclassified"
        CONFLICT = "conflict", "Conflict"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="datasets",
    )
    uploaded_file = models.ForeignKey(
        UploadedFile,
        on_delete=models.CASCADE,
        related_name="datasets",
    )
    name = models.CharField(max_length=255)
    domain = models.CharField(max_length=100, blank=True, default="")
    description = models.TextField(blank=True, default="")
    source_sheet = models.CharField(max_length=255, blank=True, default="")
    schema_definition = models.JSONField(default=dict, blank=True)
    row_count = models.PositiveIntegerField(default=0)
    discovery_status = models.CharField(
        max_length=20,
        choices=DiscoveryStatus.choices,
        default=DiscoveryStatus.PENDING,
    )
    confidence = models.FloatField(default=0.0)
    filename_conflict = models.BooleanField(default=False)
    quality_warnings = models.JSONField(default=list, blank=True)
    suggested_metrics = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return self.name


class DatasetColumn(models.Model):
    dataset = models.ForeignKey(
        Dataset,
        on_delete=models.CASCADE,
        related_name="columns",
    )
    original_name = models.CharField(max_length=255)
    normalized_name = models.CharField(max_length=255)
    display_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Optional user-facing label override. Empty = auto-format.",
    )
    inferred_type = models.CharField(max_length=50, blank=True, default="")
    semantic_type = models.CharField(max_length=100, blank=True, default="")
    description = models.TextField(blank=True, default="")
    is_dimension = models.BooleanField(default=False)
    is_measure = models.BooleanField(default=False)
    confidence = models.FloatField(default=0.0)
    user_override = models.JSONField(default=dict, blank=True)
    position = models.PositiveIntegerField(default=0)

    def resolved_display_name(self) -> str:
        from analytics.display_names import column_display_name

        return column_display_name(self)

    class Meta:
        ordering = ["position", "id"]
        unique_together = ("dataset", "original_name")

    def __str__(self) -> str:
        return f"{self.dataset_id}:{self.original_name}"


class DatasetRelationship(models.Model):
    class RelationshipType(models.TextChoices):
        FOREIGN_KEY = "foreign_key", "Foreign Key"
        LOOKUP = "lookup", "Lookup"
        POSSIBLE_JOIN = "possible_join", "Possible Join"
        SHARED_DIMENSION = "shared_dimension", "Shared Dimension"

    class ValidationStatus(models.TextChoices):
        SUGGESTED = "suggested", "Suggested"
        CONFIRMED = "confirmed", "Confirmed"
        REJECTED = "rejected", "Rejected"
        MANUALLY_CREATED = "manually_created", "Manually Created"
        DISABLED = "disabled", "Disabled"
        # Legacy alias kept for migration compatibility
        INFERRED = "inferred", "Inferred"

    class Cardinality(models.TextChoices):
        ONE_TO_ONE = "one_to_one", "One-to-one"
        ONE_TO_MANY = "one_to_many", "One-to-many"
        MANY_TO_ONE = "many_to_one", "Many-to-one"
        MANY_TO_MANY = "many_to_many", "Many-to-many"
        UNKNOWN = "unknown", "Unknown"

    class JoinType(models.TextChoices):
        INNER = "inner", "INNER JOIN"
        LEFT = "left", "LEFT JOIN"
        RIGHT = "right", "RIGHT JOIN"
        FULL = "full", "FULL OUTER JOIN"

    class DiscoveryMethod(models.TextChoices):
        HEURISTIC = "heuristic", "Heuristic"
        AI = "ai", "AI"
        MANUAL = "manual", "Manual"
        EXACT_NAME_MATCH = "exact_name_match", "Exact name match"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="dataset_relationships",
    )
    source_dataset = models.ForeignKey(
        Dataset,
        on_delete=models.CASCADE,
        related_name="outgoing_relationships",
    )
    source_column = models.CharField(max_length=255)
    target_dataset = models.ForeignKey(
        Dataset,
        on_delete=models.CASCADE,
        related_name="incoming_relationships",
    )
    target_column = models.CharField(max_length=255)
    column_pairs = models.JSONField(default=list, blank=True)
    relationship_type = models.CharField(
        max_length=30,
        choices=RelationshipType.choices,
        default=RelationshipType.POSSIBLE_JOIN,
    )
    cardinality = models.CharField(
        max_length=20,
        choices=Cardinality.choices,
        default=Cardinality.UNKNOWN,
    )
    join_type = models.CharField(
        max_length=10,
        choices=JoinType.choices,
        default=JoinType.LEFT,
    )
    confidence = models.FloatField(default=0.0)
    ai_confidence = models.FloatField(default=0.0)
    discovery_method = models.CharField(
        max_length=20,
        choices=DiscoveryMethod.choices,
        default=DiscoveryMethod.HEURISTIC,
    )
    discovery_evidence = models.JSONField(default=dict, blank=True)
    validation_status = models.CharField(
        max_length=20,
        choices=ValidationStatus.choices,
        default=ValidationStatus.SUGGESTED,
    )
    validation_method = models.CharField(max_length=40, blank=True, default="")
    validation_score = models.FloatField(default=0.0)
    validation_details = models.JSONField(default=dict, blank=True)
    validation_timestamp = models.DateTimeField(null=True, blank=True)
    auto_confirmed = models.BooleanField(default=False)
    confirmation_source = models.CharField(max_length=40, blank=True, default="")
    review_reason = models.TextField(blank=True, default="")
    enabled = models.BooleanField(default=True)
    manually_modified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = (
            "source_dataset",
            "source_column",
            "target_dataset",
            "target_column",
        )
        ordering = ["-confidence", "-updated_at"]

    @property
    def effective_pairs(self) -> list[dict]:
        if self.column_pairs:
            return self.column_pairs
        return [
            {
                "source_column": self.source_column,
                "target_column": self.target_column,
            }
        ]

    def is_joinable(self) -> bool:
        if not self.enabled:
            return False
        if self.validation_status not in {
            self.ValidationStatus.CONFIRMED,
            self.ValidationStatus.MANUALLY_CREATED,
        }:
            return False
        # Suggested/rejected/disabled never join. Confirmed rows should be
        # auto-validated or manually trusted.
        if self.validation_status == self.ValidationStatus.MANUALLY_CREATED:
            return True
        if self.manually_modified or self.confirmation_source in {
            "manual",
            "auto_validation",
            "exact_column_name_match",
        }:
            return True
        return bool(self.validation_timestamp) and bool(self.validation_details)

    def __str__(self) -> str:
        return f"{self.source_dataset_id}.{self.source_column} -> {self.target_dataset_id}.{self.target_column}"


class MetricDefinition(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="metric_definitions",
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    formula = models.CharField(max_length=255)
    source_datasets = models.JSONField(default=list, blank=True)
    source_column = models.CharField(max_length=255, blank=True, default="")
    aggregation = models.CharField(max_length=30, blank=True, default="")
    available_dimensions = models.JSONField(default=list, blank=True)
    confidence = models.FloatField(default=0.0)
    format = models.CharField(max_length=50, blank=True, default="number")
    created_by = models.CharField(max_length=20, default="ai")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        unique_together = ("user", "formula")

    def __str__(self) -> str:
        return self.name


class DataRow(models.Model):
    dataset = models.ForeignKey(
        Dataset,
        on_delete=models.CASCADE,
        related_name="rows",
    )
    row_index = models.PositiveIntegerField()
    data = models.JSONField(default=dict)

    class Meta:
        indexes = [
            models.Index(fields=["dataset", "row_index"]),
        ]
        unique_together = ("dataset", "row_index")
        ordering = ["row_index"]

    def __str__(self) -> str:
        return f"Row<{self.dataset_id}:{self.row_index}>"


class Dashboard(models.Model):
    class GenerationStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        GENERATING = "generating", "Generating"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"
        NEEDS_REFRESH = "needs_refresh", "Needs refresh"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="dashboards",
    )
    name = models.CharField(max_length=255, default="My Dashboard")
    description = models.TextField(blank=True, default="")
    is_default = models.BooleanField(default=True)
    configuration = models.JSONField(default=dict, blank=True)
    generation_status = models.CharField(
        max_length=20,
        choices=GenerationStatus.choices,
        default=GenerationStatus.PENDING,
    )
    generated_from_data_version = models.CharField(max_length=64, blank=True, default="")
    generation_error = models.TextField(blank=True, default="")
    last_generated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"Dashboard<{self.user_id}:{self.name}>"


class DashboardWidget(models.Model):
    class WidgetType(models.TextChoices):
        KPI = "kpi", "KPI"
        CHART = "chart", "Chart"
        TABLE = "table", "Table"
        RANKING = "ranking", "Ranking"
        INSIGHT = "insight", "Insight"
        COMPARISON = "comparison", "Comparison"
        ALERT = "alert", "Alert"

    class GenerationMethod(models.TextChoices):
        AUTO = "auto", "Auto"
        AI = "ai", "AI"
        MANUAL = "manual", "Manual"

    class Visualization(models.TextChoices):
        LINE = "line", "Line"
        AREA = "area", "Area"
        BAR = "bar", "Bar"
        HBAR = "hbar", "Horizontal Bar"
        PIE = "pie", "Pie"
        DONUT = "donut", "Donut"
        SCATTER = "scatter", "Scatter"
        TABLE = "table", "Table"
        KPI = "kpi", "KPI"
        TEXT = "text", "Text"

    dashboard = models.ForeignKey(
        Dashboard,
        on_delete=models.CASCADE,
        related_name="widgets",
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    widget_type = models.CharField(
        max_length=30,
        choices=WidgetType.choices,
        default=WidgetType.CHART,
    )
    visualization = models.CharField(
        max_length=30,
        choices=Visualization.choices,
        default=Visualization.BAR,
    )
    data_source_config = models.JSONField(default=dict, blank=True)
    query_config = models.JSONField(default=dict, blank=True)
    display_config = models.JSONField(default=dict, blank=True)
    layout = models.JSONField(default=dict, blank=True)
    refresh_config = models.JSONField(default=dict, blank=True)
    cached_data = models.JSONField(default=dict, blank=True)
    last_refreshed_at = models.DateTimeField(null=True, blank=True)
    generation_method = models.CharField(
        max_length=20,
        choices=GenerationMethod.choices,
        default=GenerationMethod.AUTO,
    )
    source_metadata = models.JSONField(default=dict, blank=True)
    section = models.CharField(max_length=40, blank=True, default="")
    fingerprint = models.CharField(max_length=120, blank=True, default="", db_index=True)
    manually_modified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"Widget<{self.dashboard_id}:{self.title}>"


class AIConversation(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_conversations",
    )
    dashboard = models.ForeignKey(
        Dashboard,
        on_delete=models.CASCADE,
        related_name="conversations",
        null=True,
        blank=True,
    )
    title = models.CharField(max_length=255, blank=True, default="")
    messages = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"Conversation<{self.user_id}:{self.id}>"


class DashboardAction(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="dashboard_actions",
    )
    dashboard = models.ForeignKey(
        Dashboard,
        on_delete=models.CASCADE,
        related_name="actions",
        null=True,
        blank=True,
    )
    conversation = models.ForeignKey(
        AIConversation,
        on_delete=models.SET_NULL,
        related_name="actions",
        null=True,
        blank=True,
    )
    action_type = models.CharField(max_length=80)
    action_configuration = models.JSONField(default=dict, blank=True)
    execution_status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    execution_result = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Action<{self.action_type}:{self.execution_status}>"


class ExternalDataSource(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="external_data_sources",
    )
    name = models.CharField(max_length=255)
    provider_key = models.CharField(max_length=80)
    base_url = models.URLField()
    requires_api_key = models.BooleanField(default=False)
    api_key_authorized = models.BooleanField(default=False)
    encrypted_credentials = models.TextField(blank=True, default="")
    config = models.JSONField(default=dict, blank=True)
    attribution = models.CharField(max_length=255, blank=True, default="")
    last_fetched_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        unique_together = ("user", "provider_key")

    def __str__(self) -> str:
        return f"ExternalSource<{self.provider_key}>"


class AIInvestigation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        NEEDS_INPUT = "needs_input", "Needs input"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_investigations",
    )
    conversation = models.ForeignKey(
        AIConversation,
        on_delete=models.SET_NULL,
        related_name="investigations",
        null=True,
        blank=True,
    )
    user_question = models.TextField()
    investigation_plan = models.JSONField(default=list, blank=True)
    execution_status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    tool_execution_log = models.JSONField(default=list, blank=True)
    findings = models.JSONField(default=dict, blank=True)
    limitations = models.JSONField(default=list, blank=True)
    answer_markdown = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Investigation<{self.id}:{self.execution_status}>"


class AIReport(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        FINAL = "final", "Final"
        ARCHIVED = "archived", "Archived"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_reports",
    )
    title = models.CharField(max_length=255)
    report_type = models.CharField(max_length=80, blank=True, default="custom")
    description = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    conversation = models.ForeignKey(
        AIConversation,
        on_delete=models.SET_NULL,
        related_name="reports",
        null=True,
        blank=True,
    )
    investigation = models.ForeignKey(
        AIInvestigation,
        on_delete=models.SET_NULL,
        related_name="reports",
        null=True,
        blank=True,
    )
    parent_report = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        related_name="versions",
        null=True,
        blank=True,
    )
    version = models.PositiveIntegerField(default=1)
    report_period_start = models.DateField(null=True, blank=True)
    report_period_end = models.DateField(null=True, blank=True)
    report_content = models.JSONField(default=dict, blank=True)
    report_configuration = models.JSONField(default=dict, blank=True)
    generated_by_model = models.CharField(max_length=120, blank=True, default="")
    generated_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"AIReport<{self.id}:{self.title}>"


class AIReportSection(models.Model):
    report = models.ForeignKey(
        AIReport,
        on_delete=models.CASCADE,
        related_name="sections",
    )
    title = models.CharField(max_length=255)
    section_type = models.CharField(max_length=80, blank=True, default="body")
    content = models.JSONField(default=dict, blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self) -> str:
        return f"ReportSection<{self.report_id}:{self.title}>"


class AIReportEvidence(models.Model):
    class SourceType(models.TextChoices):
        INTERNAL = "internal", "Internal"
        EXTERNAL = "external", "External"
        HYPOTHESIS = "hypothesis", "Hypothesis"

    report = models.ForeignKey(
        AIReport,
        on_delete=models.CASCADE,
        related_name="evidence",
    )
    dataset_id = models.IntegerField(null=True, blank=True)
    metric_definition = models.CharField(max_length=255, blank=True, default="")
    applied_filters = models.JSONField(default=list, blank=True)
    query_summary = models.TextField(blank=True, default="")
    calculated_result = models.JSONField(default=dict, blank=True)
    source_type = models.CharField(
        max_length=20,
        choices=SourceType.choices,
        default=SourceType.INTERNAL,
    )
    external_source_url = models.URLField(blank=True, default="")
    external_source_title = models.CharField(max_length=255, blank=True, default="")
    publication_date = models.DateField(null=True, blank=True)
    retrieval_timestamp = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"ReportEvidence<{self.report_id}:{self.source_type}>"
