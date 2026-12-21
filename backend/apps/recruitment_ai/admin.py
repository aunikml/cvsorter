from django.contrib import admin

from apps.recruitment_ai.models import (
    CandidateEvaluationCache,
    CandidateFitCache,
    ConversationMessage,
    JDAnalysis,
    RankedCandidate,
    RecruitmentConversation,
    SearchResultSet,
    SearchSession,
)


@admin.register(JDAnalysis)
class JDAnalysisAdmin(admin.ModelAdmin):
    list_display = ("workspace", "model_name", "is_active", "updated_at")
    list_filter = ("is_active", "model_name")


@admin.register(RecruitmentConversation)
class RecruitmentConversationAdmin(admin.ModelAdmin):
    list_display = ("title", "workspace", "user", "updated_at")


@admin.register(ConversationMessage)
class ConversationMessageAdmin(admin.ModelAdmin):
    list_display = ("conversation", "role", "created_at")


@admin.register(SearchSession)
class SearchSessionAdmin(admin.ModelAdmin):
    list_display = ("workspace", "search_mode", "result_limit", "created_at")


@admin.register(SearchResultSet)
class SearchResultSetAdmin(admin.ModelAdmin):
    list_display = (
        "label",
        "workspace",
        "search_type",
        "total_candidates_evaluated",
        "result_limit",
        "created_at",
    )


@admin.register(RankedCandidate)
class RankedCandidateAdmin(admin.ModelAdmin):
    list_display = ("result_set", "rank", "candidate", "overall_score")


@admin.register(CandidateEvaluationCache)
class CandidateEvaluationCacheAdmin(admin.ModelAdmin):
    list_display = ("workspace", "candidate", "model_name", "created_at")


@admin.register(CandidateFitCache)
class CandidateFitCacheAdmin(admin.ModelAdmin):
    list_display = ("workspace", "candidate", "model_name", "updated_at")
