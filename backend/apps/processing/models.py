"""Database models for extracted CV content and per-document processing logs."""

import uuid

from django.db import models


class ExtractionMethod(models.TextChoices):
    PYMUPDF = "pymupdf", "PyMuPDF"
    PYTHON_DOCX = "python-docx", "python-docx"
    OCR_TESSERACT = "ocr_tesseract", "Tesseract OCR"


class ExtractionStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"


class LogStatus(models.TextChoices):
    INFO = "info", "Info"
    STARTED = "started", "Started"
    COMPLETED = "completed", "Completed"
    WARNING = "warning", "Warning"
    ERROR = "error", "Error"


class CVContent(models.Model):
    """Stores raw extracted text, page-level metadata, and structured Markdown for a Document."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        "documents.Document",
        on_delete=models.CASCADE,
        related_name="contents",
    )
    extracted_text = models.TextField()
    markdown_content = models.TextField()
    extraction_status = models.CharField(
        max_length=24,
        choices=ExtractionStatus.choices,
        default=ExtractionStatus.COMPLETED,
    )
    extraction_method = models.CharField(
        max_length=32,
        choices=ExtractionMethod.choices,
        default=ExtractionMethod.PYMUPDF,
    )
    page_count = models.PositiveIntegerField(default=0)
    page_details = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["document", "-created_at"], name="idx_cvcontent_doc"),
        ]

    def __str__(self) -> str:
        return f"Content for {self.document.original_filename}"


class ProcessingLog(models.Model):
    """Tracks step-by-step processing events and isolated errors per CV document."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        "documents.Document",
        on_delete=models.CASCADE,
        related_name="processing_logs",
    )
    step = models.CharField(max_length=64)
    status = models.CharField(
        max_length=24,
        choices=LogStatus.choices,
        default=LogStatus.INFO,
    )
    message = models.TextField()
    error_traceback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["document", "-created_at"],
                name="idx_proclog_doc_created",
            ),
        ]

    def __str__(self) -> str:
        return f"[{self.status}] {self.document_id} - {self.step}"
