"""Serializers for Recruitment AI JD analysis, conversations, search sessions, and rankings."""

from rest_framework import serializers

from apps.recruitment_ai.models import (
    ConversationMessage,
    JDAnalysis,
    RankedCandidate,
    RecruitmentConversation,
    SearchResultSet,
    SearchSession,
)
from apps.recruitment_ai.utils import MIN_RESULT_LIMIT, get_max_result_limit


class JDAnalysisSerializer(serializers.ModelSerializer):
    class Meta:
        model = JDAnalysis
        fields = [
            "id",
            "workspace",
            "jd_hash",
            "raw_jd_snapshot",
            "analyzed_data",
            "evaluation_criteria",
            "model_name",
            "prompt_version",
            "token_usage",
            "is_active",
            "created_at",
            "updated_at",
        ]


class RankedCandidateSerializer(serializers.ModelSerializer):
    candidate_name = serializers.CharField(source="candidate.full_name", read_only=True)
    candidate_email = serializers.EmailField(
        source="candidate.email", read_only=True, allow_null=True
    )
    candidate_status = serializers.CharField(source="candidate.status", read_only=True)
    source_filename = serializers.CharField(
        source="source_document.original_filename", read_only=True, allow_null=True
    )
    evidence_count = serializers.SerializerMethodField()

    class Meta:
        model = RankedCandidate
        fields = [
            "id",
            "result_set",
            "candidate",
            "candidate_name",
            "candidate_email",
            "candidate_status",
            "source_document",
            "source_filename",
            "rank",
            "overall_score",
            "criterion_scores",
            "evidence",
            "evidence_count",
            "strengths",
            "gaps",
            "verification_required",
            "relevant_qualifications",
            "estimated_experience_years",
            "confidence_score",
            "retrieval_score",
        ]

    def get_evidence_count(self, obj: RankedCandidate) -> int:
        return len(obj.evidence or [])


class SearchResultSetSerializer(serializers.ModelSerializer):
    ranked_candidates = RankedCandidateSerializer(many=True, read_only=True)

    class Meta:
        model = SearchResultSet
        fields = [
            "id",
            "workspace",
            "conversation",
            "search_session",
            "search_type",
            "label",
            "criteria_snapshot",
            "total_candidates_evaluated",
            "result_limit",
            "token_usage",
            "created_at",
            "ranked_candidates",
        ]


class SearchResultSetSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = SearchResultSet
        fields = [
            "id",
            "search_session",
            "search_type",
            "label",
            "total_candidates_evaluated",
            "result_limit",
            "created_at",
        ]


class SearchSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = SearchSession
        fields = [
            "id",
            "conversation",
            "workspace",
            "search_mode",
            "additional_criteria",
            "excluded_criteria",
            "criteria_snapshot",
            "min_experience_years",
            "result_limit",
            "result_set_id",
            "created_at",
            "updated_at",
        ]


class ConversationMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConversationMessage
        fields = [
            "id",
            "conversation",
            "role",
            "content",
            "structured_intent",
            "token_usage",
            "model_name",
            "prompt_version",
            "created_at",
        ]


class RecruitmentConversationSerializer(serializers.ModelSerializer):
    messages = ConversationMessageSerializer(many=True, read_only=True)
    search_sessions = SearchSessionSerializer(many=True, read_only=True)
    active_result_set_detail = SearchResultSetSerializer(
        source="active_result_set", read_only=True, allow_null=True
    )

    class Meta:
        model = RecruitmentConversation
        fields = [
            "id",
            "workspace",
            "user",
            "title",
            "active_result_set",
            "active_result_set_detail",
            "messages",
            "search_sessions",
            "created_at",
            "updated_at",
        ]


class RecruitmentConversationListSerializer(serializers.ModelSerializer):
    message_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = RecruitmentConversation
        fields = [
            "id",
            "workspace",
            "title",
            "active_result_set",
            "message_count",
            "created_at",
            "updated_at",
        ]


class AnalyzeJDRequestSerializer(serializers.Serializer):
    force = serializers.BooleanField(default=False, required=False)
    evaluation_criteria = serializers.ListField(
        child=serializers.DictField(),
        required=False,
    )


class CreateConversationSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, required=False, default="CV Screening Session")


class PostMessageSerializer(serializers.Serializer):
    message = serializers.CharField(min_length=1)
    result_limit = serializers.IntegerField(
        min_value=MIN_RESULT_LIMIT,
        max_value=get_max_result_limit(),
        required=False,
    )


class UpdateSearchSessionSerializer(serializers.Serializer):
    result_limit = serializers.IntegerField(
        min_value=MIN_RESULT_LIMIT,
        max_value=get_max_result_limit(),
        required=False,
    )
    additional_criteria = serializers.ListField(
        child=serializers.CharField(max_length=120),
        required=False,
    )
    evaluation_criteria = serializers.ListField(
        child=serializers.DictField(),
        required=False,
    )


class CompareCandidatesSerializer(serializers.Serializer):
    candidate_ids = serializers.ListField(
        child=serializers.UUIDField(),
        min_length=2,
        max_length=5,
    )
    result_set_id = serializers.UUIDField(required=False)
    workspace_id = serializers.UUIDField(required=False)


class CandidateAskSerializer(serializers.Serializer):
    workspace_id = serializers.UUIDField(required=True)
    question = serializers.CharField(min_length=1, max_length=2000)
    history = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=list,
    )
