"""Serializers for Document CRUD, workspace uploads, Google Drive/CSV imports, and Markdown."""

from django.conf import settings
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.documents.models import Document, ImportBatch
from apps.processing.models import CVContent, ProcessingLog


class ProcessingLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProcessingLog
        fields = ["id", "step", "status", "message", "error_traceback", "created_at"]


class CVContentPreviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = CVContent
        fields = [
            "id",
            "extracted_text",
            "markdown_content",
            "extraction_status",
            "extraction_method",
            "page_count",
            "page_details",
            "created_at",
            "updated_at",
        ]


class DocumentSummarySerializer(serializers.ModelSerializer):
    candidate_name = serializers.CharField(
        source="candidate.full_name", read_only=True, allow_null=True
    )
    candidate_email = serializers.EmailField(
        source="candidate.email", read_only=True, allow_null=True
    )
    candidate_phone = serializers.CharField(
        source="candidate.phone", read_only=True, allow_null=True
    )
    workspace_name = serializers.CharField(
        source="workspace.workspace_name", read_only=True, allow_null=True
    )
    has_markdown = serializers.SerializerMethodField()
    chunk_count = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "candidate",
            "candidate_name",
            "candidate_email",
            "candidate_phone",
            "workspace",
            "workspace_name",
            "import_batch",
            "original_filename",
            "source_type",
            "source_url",
            "file_type",
            "mime_type",
            "file_hash",
            "file_size",
            "version",
            "is_duplicate",
            "duplicate_of",
            "processing_status",
            "markdown_status",
            "vectorization_status",
            "processing_error",
            "has_markdown",
            "chunk_count",
            "uploaded_at",
            "processed_at",
        ]

    def get_has_markdown(self, obj: Document) -> bool:
        return obj.contents.exists()

    def get_chunk_count(self, obj: Document) -> int:
        return obj.chunks.count()


class DocumentDetailSerializer(DocumentSummarySerializer):
    latest_content = serializers.SerializerMethodField()
    processing_logs = ProcessingLogSerializer(many=True, read_only=True)
    embedding_summary = serializers.SerializerMethodField()
    candidate_details = serializers.SerializerMethodField()

    class Meta(DocumentSummarySerializer.Meta):
        fields = DocumentSummarySerializer.Meta.fields + [
            "source_metadata",
            "candidate_details",
            "latest_content",
            "embedding_summary",
            "processing_logs",
        ]

    @extend_schema_field(CVContentPreviewSerializer(allow_null=True))
    def get_latest_content(self, obj: Document):
        content = obj.contents.first()
        if not content:
            return None
        return CVContentPreviewSerializer(content).data

    def get_candidate_details(self, obj: Document) -> dict | None:
        if not obj.candidate:
            return None
        c = obj.candidate
        latest_profile = c.profiles.first()
        return {
            "id": str(c.id),
            "full_name": c.full_name,
            "email": c.email,
            "phone": c.phone,
            "location": c.location,
            "professional_summary": c.professional_summary,
            "status": c.status,
            "technical_skills": latest_profile.technical_skills if latest_profile else [],
            "education": latest_profile.education if latest_profile else [],
            "professional_experience": (
                latest_profile.professional_experience if latest_profile else []
            ),
            "certifications": latest_profile.certifications if latest_profile else [],
            "ambiguous_name_match": (
                bool(latest_profile.extracted_metadata.get("ambiguous_name_match"))
                if latest_profile and latest_profile.extracted_metadata
                else False
            ),
        }

    def get_embedding_summary(self, obj: Document) -> dict:
        chunks = list(obj.chunks.all().order_by("chunk_index"))
        vectorized = [c for c in chunks if c.embedding is not None]
        models_used = sorted({c.embedding_model for c in vectorized if c.embedding_model})
        return {
            "vectorization_status": obj.vectorization_status,
            "chunk_count": len(chunks),
            "vectorized_chunks": len(vectorized),
            "embedding_model": (
                models_used[0]
                if models_used
                else getattr(settings, "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
            ),
            "embedding_dimensions": getattr(settings, "GEMINI_EMBEDDING_DIMENSIONS", 768),
            "chunks": [
                {
                    "id": str(c.id),
                    "chunk_index": c.chunk_index,
                    "section_name": c.section_name,
                    "content_preview": c.content[:280],
                    "has_vector": c.embedding is not None,
                    "embedding_model": c.embedding_model,
                    "created_at": c.created_at,
                }
                for c in chunks
            ],
        }


class DocumentStatusSerializer(serializers.ModelSerializer):
    latest_log = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "original_filename",
            "processing_status",
            "markdown_status",
            "vectorization_status",
            "is_duplicate",
            "processing_error",
            "uploaded_at",
            "processed_at",
            "latest_log",
        ]

    @extend_schema_field(ProcessingLogSerializer(allow_null=True))
    def get_latest_log(self, obj: Document):
        log = obj.processing_logs.first()
        if not log:
            return None
        return ProcessingLogSerializer(log).data


class DocumentUpdateSerializer(serializers.Serializer):
    """Allows editing candidate fields, metadata, or replacing the CV file."""

    full_name = serializers.CharField(max_length=255, required=False)
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    phone = serializers.CharField(max_length=64, required=False, allow_blank=True)
    location = serializers.CharField(max_length=255, required=False, allow_blank=True)
    professional_summary = serializers.CharField(required=False, allow_blank=True)
    source_metadata = serializers.JSONField(required=False)
    file = serializers.FileField(required=False)


class ImportBatchSerializer(serializers.ModelSerializer):
    workspace_name = serializers.CharField(
        source="workspace.workspace_name", read_only=True, allow_null=True
    )

    class Meta:
        model = ImportBatch
        fields = [
            "id",
            "workspace",
            "workspace_name",
            "source_type",
            "total_files",
            "successful_files",
            "failed_files",
            "duplicate_files",
            "rejected_files",
            "batch_status",
            "source_metadata",
            "created_at",
            "completed_at",
        ]


class BulkUploadFileResultSerializer(serializers.Serializer):
    document_id = serializers.UUIDField(allow_null=True)
    filename = serializers.CharField()
    status = serializers.CharField()
    is_duplicate = serializers.BooleanField()
    duplicate_of = serializers.UUIDField(allow_null=True)
    error = serializers.CharField(allow_null=True)


class BulkUploadRequestSerializer(serializers.Serializer):
    files = serializers.ListField(
        child=serializers.FileField(),
        allow_empty=False,
    )


class BulkUploadResponseSerializer(serializers.Serializer):
    batch = ImportBatchSerializer()
    results = BulkUploadFileResultSerializer(many=True)


class GoogleDriveFileImportSerializer(serializers.Serializer):
    drive_url = serializers.URLField(max_length=1024)


class GoogleDriveFolderImportSerializer(serializers.Serializer):
    folder_url = serializers.URLField(max_length=1024)
    include_nested = serializers.BooleanField(default=False, required=False)


class DocumentBulkActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(
        choices=["delete", "retry", "reprocess", "export_csv"]
    )
    document_ids = serializers.ListField(
        child=serializers.UUIDField(),
        required=False,
        default=list,
    )
