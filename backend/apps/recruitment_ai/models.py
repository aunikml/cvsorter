"""Database models for Recruitment AI JD analysis, conversations, sessions, and rankings."""

import uuid

from django.conf import settings
from django.db import models


class MessageRole(models.TextChoices):
    USER = "user", "User"
    ASSISTANT = "assistant", "Assistant"
    SYSTEM = "system", "System"


class SearchMode(models.TextChoices):
    INITIAL_JD = "initial_jd", "Initial JD Search"
    ADDITIONAL_CRITERION = "additional_criterion", "Additional Criterion Search"
    MODIFIED_CRITERIA = "modified_criteria", "Modified Criteria Search"
    REFINED = "refined", "Refined Ranking"


class JDAnalysis(models.Model):
    """Cached Gemini Flash analysis and weighted evaluation framework per workspace JD."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.RecruitmentWorkspace",
        on_delete=models.CASCADE,
        related_name="jd_analyses",
    )
    jd_hash = models.CharField(max_length=64, db_index=True)
    raw_jd_snapshot = models.TextField(blank=True)
    analyzed_data = models.JSONField(default=dict, blank=True)
    evaluation_criteria = models.JSONField(default=list, blank=True)
    model_name = models.CharField(max_length=128, blank=True)
    prompt_version = models.CharField(max_length=32, default="v1.0")
    token_usage = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["workspace", "jd_hash"], name="idx_jd_ws_hash"),
            models.Index(fields=["workspace", "is_active"], name="idx_jd_ws_active"),
        ]

    def __str__(self) -> str:
        return f"JDAnalysis for {self.workspace.workspace_name} ({self.jd_hash[:8]})"


class RecruitmentConversation(models.Model):
    """Persistent conversational AI recruitment session scoped to a workspace."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.RecruitmentWorkspace",
        on_delete=models.CASCADE,
        related_name="ai_conversations",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recruitment_conversations",
    )
    title = models.CharField(max_length=255, default="CV Screening Session")
    active_result_set = models.ForeignKey(
        "SearchResultSet",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="active_in_conversations",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(
                fields=["workspace", "-updated_at"],
                name="idx_aiconv_ws_updated",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.workspace.workspace_name})"


class ConversationMessage(models.Model):
    """Stores recruiter and assistant turns with structured intent & token metadata."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(
        RecruitmentConversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=24, choices=MessageRole.choices)
    content = models.TextField()
    structured_intent = models.JSONField(default=dict, blank=True)
    token_usage = models.JSONField(default=dict, blank=True)
    model_name = models.CharField(max_length=128, blank=True)
    prompt_version = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["conversation", "created_at"],
                name="idx_aimsg_conv_created",
            ),
        ]


class SearchSession(models.Model):
    """Tracks search parameters, active criteria modifiers, and result limit per search."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(
        RecruitmentConversation,
        on_delete=models.CASCADE,
        related_name="search_sessions",
    )
    workspace = models.ForeignKey(
        "workspaces.RecruitmentWorkspace",
        on_delete=models.CASCADE,
        related_name="ai_search_sessions",
    )
    base_jd = models.TextField(blank=True)
    search_mode = models.CharField(
        max_length=32,
        choices=SearchMode.choices,
        default=SearchMode.INITIAL_JD,
    )
    additional_criteria = models.JSONField(default=list, blank=True)
    excluded_criteria = models.JSONField(default=list, blank=True)
    criteria_snapshot = models.JSONField(default=list, blank=True)
    min_experience_years = models.FloatField(null=True, blank=True)
    result_limit = models.PositiveIntegerField(default=10)
    result_set_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["conversation", "-created_at"],
                name="idx_aisess_conv_created",
            ),
        ]


class SearchResultSet(models.Model):
    """Immutable snapshot of a ranked candidate result set for reproducibility."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.RecruitmentWorkspace",
        on_delete=models.CASCADE,
        related_name="ai_result_sets",
    )
    conversation = models.ForeignKey(
        RecruitmentConversation,
        on_delete=models.CASCADE,
        related_name="result_sets",
    )
    search_session = models.ForeignKey(
        SearchSession,
        on_delete=models.CASCADE,
        related_name="result_sets",
    )
    search_type = models.CharField(max_length=64, default="jd_baseline")
    label = models.CharField(max_length=255, default="JD Baseline Ranking")
    criteria_snapshot = models.JSONField(default=list, blank=True)
    total_candidates_evaluated = models.PositiveIntegerField(default=0)
    result_limit = models.PositiveIntegerField(default=10)
    token_usage = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["workspace", "-created_at"],
                name="idx_aires_ws_created",
            ),
        ]


class RankedCandidate(models.Model):
    """Stores an evaluated candidate's deterministic rank, criterion scores, and CV evidence."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    result_set = models.ForeignKey(
        SearchResultSet,
        on_delete=models.CASCADE,
        related_name="ranked_candidates",
    )
    candidate = models.ForeignKey(
        "candidates.Candidate",
        on_delete=models.CASCADE,
        related_name="ai_rankings",
    )
    source_document = models.ForeignKey(
        "documents.Document",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_rankings",
    )
    rank = models.PositiveIntegerField()
    overall_score = models.DecimalField(max_digits=6, decimal_places=2)
    criterion_scores = models.JSONField(default=list, blank=True)
    evidence = models.JSONField(default=list, blank=True)
    strengths = models.JSONField(default=list, blank=True)
    gaps = models.JSONField(default=list, blank=True)
    verification_required = models.JSONField(default=list, blank=True)
    relevant_qualifications = models.TextField(blank=True)
    estimated_experience_years = models.FloatField(null=True, blank=True)
    confidence_score = models.FloatField(default=0.0)
    retrieval_score = models.FloatField(default=0.0)

    class Meta:
        ordering = ["rank"]
        constraints = [
            models.UniqueConstraint(
                fields=["result_set", "candidate"],
                name="uniq_ranked_candidate_per_result_set",
            ),
        ]
        indexes = [
            models.Index(fields=["result_set", "rank"], name="idx_airank_res_rank"),
        ]


class CandidateEvaluationCache(models.Model):
    """Caches Gemini Flash candidate evaluations per (workspace, candidate, criteria_hash)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.RecruitmentWorkspace",
        on_delete=models.CASCADE,
        related_name="evaluation_caches",
    )
    candidate = models.ForeignKey(
        "candidates.Candidate",
        on_delete=models.CASCADE,
        related_name="evaluation_caches",
    )
    source_document = models.ForeignKey(
        "documents.Document",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="evaluation_caches",
    )
    criteria_hash = models.CharField(max_length=64, db_index=True)
    document_hash = models.CharField(max_length=64, blank=True)
    evaluation_payload = models.JSONField(default=dict, blank=True)
    model_name = models.CharField(max_length=128, blank=True)
    prompt_version = models.CharField(max_length=32, default="v1.0")
    token_usage = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "candidate", "criteria_hash"],
                name="uniq_eval_cache_ws_cand_crit",
            ),
        ]
        indexes = [
            models.Index(
                fields=["workspace", "criteria_hash"],
                name="idx_evalcache_ws_crit",
            ),
        ]


class CandidateFitCache(models.Model):
    """Caches interactive Gemini JD-fit narratives per (workspace, candidate, jd_hash)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.RecruitmentWorkspace",
        on_delete=models.CASCADE,
        related_name="fit_caches",
    )
    candidate = models.ForeignKey(
        "candidates.Candidate",
        on_delete=models.CASCADE,
        related_name="fit_caches",
    )
    source_document = models.ForeignKey(
        "documents.Document",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fit_caches",
    )
    jd_hash = models.CharField(max_length=64, db_index=True)
    document_hash = models.CharField(max_length=64, blank=True)
    fit_payload = models.JSONField(default=dict, blank=True)
    model_name = models.CharField(max_length=128, blank=True)
    prompt_version = models.CharField(max_length=32, default="v1.0")
    token_usage = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "candidate", "jd_hash"],
                name="uniq_fit_cache_ws_cand_jd",
            ),
        ]
        indexes = [
            models.Index(
                fields=["workspace", "jd_hash"],
                name="idx_fitcache_ws_jd",
            ),
        ]
