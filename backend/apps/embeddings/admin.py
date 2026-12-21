from django.contrib import admin

from apps.embeddings.models import CVChunk


@admin.register(CVChunk)
class CVChunkAdmin(admin.ModelAdmin):
    list_display = (
        "document",
        "chunk_index",
        "section_name",
        "embedding_model",
        "embedding_version",
        "created_at",
    )
    search_fields = ("document__original_filename", "section_name", "content")
    list_filter = ("embedding_model", "section_name")
