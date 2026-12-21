from django.contrib import admin

from apps.processing.models import CVContent, ProcessingLog


@admin.register(CVContent)
class CVContentAdmin(admin.ModelAdmin):
    list_display = ("document", "extraction_method", "page_count", "created_at")
    search_fields = ("document__original_filename",)


@admin.register(ProcessingLog)
class ProcessingLogAdmin(admin.ModelAdmin):
    list_display = ("document", "step", "status", "created_at")
    list_filter = ("status", "step")
    search_fields = ("document__original_filename", "message")
