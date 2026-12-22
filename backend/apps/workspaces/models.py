"""Database models for Recruitment Workspaces."""

import uuid
from datetime import datetime, timezone

from django.conf import settings
from django.db import models


class WorkspaceStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    ACTIVE = "active", "Active"
    ON_HOLD = "on_hold", "On Hold"
    CLOSED = "closed", "Closed"
    ARCHIVED = "archived", "Archived"


def generate_reference_number() -> str:
    """Generate a unique human-readable recruitment reference number."""
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = uuid.uuid4().hex[:6].upper()
    return f"REC-{date_part}-{suffix}"


class RecruitmentWorkspace(models.Model):
    """Represents a hiring role/requisition workspace grouping CVs and vectors."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace_name = models.CharField(max_length=255, db_index=True)
    job_title = models.CharField(max_length=255, db_index=True)
    department = models.CharField(max_length=255, db_index=True)
    job_description = models.TextField(blank=True)
    expanded_job_description = models.TextField(
        blank=True,
        help_text=(
            "AI-expanded and recruiter-editable job description used by the AI sorter bot."
        ),
    )
    description = models.TextField(blank=True)
    reference_number = models.CharField(
        max_length=64,
        unique=True,
        default=generate_reference_number,
        db_index=True,
    )
    status = models.CharField(
        max_length=24,
        choices=WorkspaceStatus.choices,
        default=WorkspaceStatus.DRAFT,
        db_index=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_workspaces",
    )
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"], name="idx_ws_status_created"),
            models.Index(fields=["is_deleted", "-created_at"], name="idx_ws_active_created"),
        ]

    @property
    def effective_job_description(self) -> str:
        """JD text used by AI analysis/sorting: expanded/edited version when available."""
        return (self.expanded_job_description or "").strip() or (self.job_description or "").strip()

    def __str__(self) -> str:
        return f"{self.workspace_name} [{self.reference_number}]"
