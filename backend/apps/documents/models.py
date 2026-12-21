"""Database models for ImportBatch and versioned Document records."""

import uuid

from django.conf import settings
from django.db import models


class FileType(models.TextChoices):
    PDF = "pdf", "PDF"
    DOCX = "docx", "DOCX"


class SourceType(models.TextChoices):
    LOCAL_UPLOAD = "local_upload", "Local Upload"
    GOOGLE_DRIVE_INDIVIDUAL = "google_drive_individual", "Google Drive Individual"
    GOOGLE_DRIVE_FOLDER = "google_drive_folder", "Google Drive Folder"
    CSV_IMPORT = "csv_import", "CSV Import"


class ProcessingStatus(models.TextChoices):
    UPLOADED = "uploaded", "Uploaded"
    PENDING = "pending", "Pending"
    QUEUED = "queued", "Queued"
    EXTRACTING = "extracting", "Extracting"
    MARKDOWN_GENERATED = "markdown_generated", "Markdown Generated"
    VECTORIZING = "vectorizing", "Vectorizing"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"
    DUPLICATE = "duplicate", "Duplicate"


class BatchStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    IN_PROGRESS = "in_progress", "In Progress"
    COMPLETED = "completed", "Completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors", "Completed With Errors"
    FAILED = "failed", "Failed"


class StageStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    COMPLETED = "completed", "Completed"
    SKIPPED = "skipped", "Skipped"
    FAILED = "failed", "Failed"


class ImportBatch(models.Model):
    """Tracks bulk, Google Drive folder, and CSV CV import batches per workspace."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.RecruitmentWorkspace",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="import_batches",
    )
    source_type = models.CharField(
        max_length=32,
        choices=SourceType.choices,
        default=SourceType.LOCAL_UPLOAD,
        db_index=True,
    )
    total_files = models.PositiveIntegerField(default=0)
    successful_files = models.PositiveIntegerField(default=0)
    failed_files = models.PositiveIntegerField(default=0)
    duplicate_files = models.PositiveIntegerField(default=0)
    rejected_files = models.PositiveIntegerField(default=0)
    batch_status = models.CharField(
        max_length=32,
        choices=BatchStatus.choices,
        default=BatchStatus.PENDING,
        db_index=True,
    )
    source_metadata = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="import_batches",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["workspace", "-created_at"],
                name="idx_batch_ws_created",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"ImportBatch {self.id} [{self.source_type}] "
            f"({self.successful_files}/{self.total_files})"
        )


class Document(models.Model):
    """Represents a workspace-scoped CV document across local, Google Drive, or CSV sources."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    candidate = models.ForeignKey(
        "candidates.Candidate",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documents",
    )
    workspace = models.ForeignKey(
        "workspaces.RecruitmentWorkspace",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documents",
    )
    import_batch = models.ForeignKey(
        ImportBatch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documents",
    )
    original_filename = models.CharField(max_length=255)
    stored_file = models.CharField(max_length=512, default="")
    source_type = models.CharField(
        max_length=32,
        choices=SourceType.choices,
        default=SourceType.LOCAL_UPLOAD,
        db_index=True,
    )
    source_url = models.URLField(max_length=1024, blank=True)
    source_metadata = models.JSONField(default=dict, blank=True)
    file_type = models.CharField(max_length=16, choices=FileType.choices)
    mime_type = models.CharField(max_length=128, blank=True)
    file_hash = models.CharField(max_length=64, db_index=True)
    file_size = models.BigIntegerField()
    version = models.PositiveIntegerField(default=1)
    is_duplicate = models.BooleanField(default=False, db_index=True)
    duplicate_of = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="duplicates",
    )
    processing_status = models.CharField(
        max_length=32,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.UPLOADED,
        db_index=True,
    )
    markdown_status = models.CharField(
        max_length=24,
        choices=StageStatus.choices,
        default=StageStatus.PENDING,
        db_index=True,
    )
    vectorization_status = models.CharField(
        max_length=24,
        choices=StageStatus.choices,
        default=StageStatus.PENDING,
        db_index=True,
    )
    processing_error = models.TextField(blank=True)
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-uploaded_at"]
        indexes = [
            models.Index(
                fields=["workspace", "is_deleted", "-uploaded_at"],
                name="idx_doc_ws_active_up",
            ),
            models.Index(
                fields=["workspace", "file_hash", "is_duplicate"],
                name="idx_doc_ws_hash_dup",
            ),
            models.Index(
                fields=["processing_status", "-uploaded_at"],
                name="idx_doc_status_uploaded",
            ),
            models.Index(
                fields=["candidate", "version"],
                name="idx_doc_cand_version",
            ),
        ]

    @property
    def file_path(self) -> str:
        return self.stored_file

    def __str__(self) -> str:
        return f"{self.original_filename} [{self.processing_status}]"
