from django.contrib import admin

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


@admin.register(BusinessProfile)
class BusinessProfileAdmin(admin.ModelAdmin):
    list_display = ("company_name", "user", "country", "currency", "updated_at")
    search_fields = ("company_name", "user__username", "user__email")


@admin.register(UploadedFile)
class UploadedFileAdmin(admin.ModelAdmin):
    list_display = (
        "original_filename",
        "user",
        "processing_status",
        "file_size",
        "created_at",
    )
    list_filter = ("processing_status", "file_type")


admin.site.register(ProcessingJob)
admin.site.register(Dataset)
admin.site.register(DatasetColumn)
admin.site.register(DatasetRelationship)
admin.site.register(MetricDefinition)
admin.site.register(DataRow)
