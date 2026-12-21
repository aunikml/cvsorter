from django.contrib import admin

from apps.documents.models import Document, ImportBatch


@admin.register(ImportBatch)
class ImportBatchAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "workspace",
        "source_type",
        "batch_status",
        "total_files",
        "successful_files",
        "duplicate_files",
        "failed_files",
        "created_at",
    )
    list_filter = ("source_type", "batch_status")


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "original_filename",
        "workspace",
        "source_type",
        "processing_status",
        "markdown_status",
        "vectorization_status",
        "is_duplicate",
        "is_deleted",
        "uploaded_at",
    )
    search_fields = ("original_filename", "file_hash", "source_url")
    list_filter = (
        "processing_status",
        "source_type",
        "file_type",
        "is_duplicate",
        "is_deleted",
    )
