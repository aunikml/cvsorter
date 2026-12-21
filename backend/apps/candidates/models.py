"""Database models for Candidate records and structured CandidateProfile data."""

import uuid

from django.db import models


class CandidateStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    SHORTLISTED = "shortlisted", "Shortlisted"
    ARCHIVED = "archived", "Archived"


class Candidate(models.Model):
    """Represents a candidate who may have one or multiple uploaded CV documents."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    full_name = models.CharField(max_length=255, db_index=True)
    email = models.EmailField(max_length=254, blank=True, null=True, db_index=True)
    phone = models.CharField(max_length=64, blank=True)
    location = models.CharField(max_length=255, blank=True)
    professional_summary = models.TextField(blank=True)
    status = models.CharField(
        max_length=32,
        choices=CandidateStatus.choices,
        default=CandidateStatus.ACTIVE,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "full_name"]
        indexes = [
            models.Index(fields=["full_name", "status"], name="idx_cand_name_status"),
            models.Index(fields=["-created_at"], name="idx_cand_created"),
        ]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.email or 'no-email'})"


class CandidateProfile(models.Model):
    """Structured profile attributes extracted from a candidate's CV documents."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    candidate = models.ForeignKey(
        Candidate,
        on_delete=models.CASCADE,
        related_name="profiles",
    )
    education = models.JSONField(default=list, blank=True)
    professional_experience = models.JSONField(default=list, blank=True)
    technical_skills = models.JSONField(default=list, blank=True)
    certifications = models.JSONField(default=list, blank=True)
    total_experience = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Estimated total years of professional experience.",
    )
    extracted_metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(
                fields=["candidate", "-updated_at"],
                name="idx_profile_cand_updated",
            ),
        ]

    def __str__(self) -> str:
        return f"Profile for {self.candidate.full_name}"
