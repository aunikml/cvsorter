"""REST API views for Recruitment AI Assistant, JD analysis, and candidate ranking."""

import logging

from django.db.models import Count
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import (
    IsAuthenticatedViewer,
    IsRecruiterOrAdmin,
    IsRecruiterWriteOrViewerRead,
)
from apps.candidates.models import Candidate
from apps.recruitment_ai.models import (
    JDAnalysis,
    RankedCandidate,
    RecruitmentConversation,
    SearchResultSet,
    SearchSession,
)
from apps.recruitment_ai.serializers import (
    AnalyzeJDRequestSerializer,
    CandidateAskSerializer,
    CompareCandidatesSerializer,
    ConversationMessageSerializer,
    CreateConversationSerializer,
    JDAnalysisSerializer,
    PostMessageSerializer,
    RankedCandidateSerializer,
    RecruitmentConversationListSerializer,
    RecruitmentConversationSerializer,
    SearchResultSetSerializer,
    SearchResultSetSummarySerializer,
    SearchSessionSerializer,
    UpdateSearchSessionSerializer,
)
from apps.recruitment_ai.services.candidate_fit_service import CandidateFitService
from apps.recruitment_ai.services.cohort_analytics import CohortAnalyticsService
from apps.recruitment_ai.services.comparison import build_comparison_payload
from apps.recruitment_ai.services.conversation_manager import ConversationManagerService
from apps.recruitment_ai.services.jd_analyzer import (
    JDAnalyzerService,
    normalize_criteria_weights,
)
from apps.recruitment_ai.services.ranking_engine import (
    RankingEngineService,
    RankingValidationError,
)
from apps.recruitment_ai.services.response_generator import ResponseGeneratorService
from apps.recruitment_ai.services.search_execution import SearchExecutionService
from apps.recruitment_ai.utils import clamp_result_limit
from apps.workspaces.models import RecruitmentWorkspace

audit_logger = logging.getLogger("audit")


def _get_workspace(workspace_id) -> RecruitmentWorkspace:
    return get_object_or_404(RecruitmentWorkspace, pk=workspace_id, is_deleted=False)


class WorkspaceAnalyzeJDView(APIView):
    """Retrieve, analyze, or update weighted evaluation criteria for a workspace JD."""

    permission_classes = [IsRecruiterWriteOrViewerRead]

    @extend_schema(tags=["Recruitment AI"], responses={200: JDAnalysisSerializer})
    def get(self, request, workspace_id):
        workspace = _get_workspace(workspace_id)
        analysis = JDAnalyzerService.get_or_analyze(workspace, force=False)
        return Response(JDAnalysisSerializer(analysis).data)

    @extend_schema(
        tags=["Recruitment AI"],
        request=AnalyzeJDRequestSerializer,
        responses={200: JDAnalysisSerializer},
    )
    def post(self, request, workspace_id):
        workspace = _get_workspace(workspace_id)
        serializer = AnalyzeJDRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        force = serializer.validated_data.get("force", False)
        analysis = JDAnalyzerService.get_or_analyze(workspace, force=force)

        custom_criteria = serializer.validated_data.get("evaluation_criteria")
        if custom_criteria:
            try:
                RankingEngineService.validate_weights(custom_criteria)
            except RankingValidationError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            analysis.evaluation_criteria = normalize_criteria_weights(custom_criteria)
            analysis.save(update_fields=["evaluation_criteria", "updated_at"])

        return Response(JDAnalysisSerializer(analysis).data)


class WorkspaceConversationListCreateView(APIView):
    """List existing AI conversations in a workspace or start a new conversation."""

    permission_classes = [IsRecruiterWriteOrViewerRead]

    @extend_schema(
        tags=["Recruitment AI"],
        responses={200: RecruitmentConversationListSerializer(many=True)},
    )
    def get(self, request, workspace_id):
        workspace = _get_workspace(workspace_id)
        qs = (
            RecruitmentConversation.objects.filter(workspace=workspace)
            .annotate(message_count=Count("messages"))
            .order_by("-updated_at")
        )
        return Response(RecruitmentConversationListSerializer(qs, many=True).data)

    @extend_schema(
        tags=["Recruitment AI"],
        request=CreateConversationSerializer,
        responses={201: RecruitmentConversationSerializer},
    )
    def post(self, request, workspace_id):
        workspace = _get_workspace(workspace_id)
        serializer = CreateConversationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Ensure JD is analyzed and cached when a screening conversation begins
        JDAnalyzerService.get_or_analyze(workspace)

        user = (
            request.user
            if request.user and getattr(request.user, "is_authenticated", False)
            else None
        )
        conv = RecruitmentConversation.objects.create(
            workspace=workspace,
            user=user,
            title=serializer.validated_data.get("title") or "CV Screening Session",
        )
        return Response(
            RecruitmentConversationSerializer(conv).data,
            status=status.HTTP_201_CREATED,
        )


class ConversationDetailView(APIView):
    """Retrieve a conversation with messages, search sessions, and active ranked results."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(tags=["Recruitment AI"], responses={200: RecruitmentConversationSerializer})
    def get(self, request, pk):
        conv = get_object_or_404(
            RecruitmentConversation.objects.select_related(
                "workspace", "active_result_set"
            ).prefetch_related(
                "messages",
                "search_sessions",
                "active_result_set__ranked_candidates__candidate",
                "active_result_set__ranked_candidates__source_document",
            ),
            pk=pk,
            workspace__is_deleted=False,
        )
        return Response(RecruitmentConversationSerializer(conv).data)


class ConversationMessageCreateView(APIView):
    """Send a natural-language recruiter instruction to the AI Recruitment Assistant."""

    permission_classes = [IsRecruiterOrAdmin]

    @extend_schema(
        tags=["Recruitment AI"],
        request=PostMessageSerializer,
        responses={200: dict},
    )
    def post(self, request, pk):
        conv = get_object_or_404(
            RecruitmentConversation.objects.select_related("workspace"),
            pk=pk,
            workspace__is_deleted=False,
        )
        serializer = PostMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        outcome = ConversationManagerService.handle_user_message(
            conversation=conv,
            user_message=serializer.validated_data["message"],
            explicit_limit=serializer.validated_data.get("result_limit"),
        )
        result_set = outcome.get("result_set")
        return Response(
            {
                "conversation_id": str(conv.id),
                "user_message": ConversationMessageSerializer(
                    outcome["user_message"]
                ).data,
                "assistant_message": ConversationMessageSerializer(
                    outcome["assistant_message"]
                ).data,
                "intent": outcome["intent"],
                "result_set": (
                    SearchResultSetSerializer(result_set).data if result_set else None
                ),
                "comparison": outcome.get("comparison"),
            }
        )


class ConversationResultListView(APIView):
    """List all SearchResultSets generated during a recruitment conversation."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(
        tags=["Recruitment AI"],
        responses={200: SearchResultSetSummarySerializer(many=True)},
    )
    def get(self, request, pk):
        conv = get_object_or_404(
            RecruitmentConversation, pk=pk, workspace__is_deleted=False
        )
        sets = SearchResultSet.objects.filter(conversation=conv).order_by("-created_at")
        return Response(SearchResultSetSummarySerializer(sets, many=True).data)


class SearchSessionUpdateView(APIView):
    """Update a SearchSession's result limit (10..30) or criteria and refresh ranking."""

    permission_classes = [IsRecruiterOrAdmin]

    @extend_schema(
        tags=["Recruitment AI"],
        request=UpdateSearchSessionSerializer,
        responses={200: dict},
    )
    def patch(self, request, pk):
        session = get_object_or_404(
            SearchSession.objects.select_related("workspace", "conversation"),
            pk=pk,
            workspace__is_deleted=False,
        )
        serializer = UpdateSearchSessionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if "result_limit" in data:
            session.result_limit = clamp_result_limit(data["result_limit"])
        if "additional_criteria" in data:
            session.additional_criteria = data["additional_criteria"]
        if "evaluation_criteria" in data:
            try:
                RankingEngineService.validate_weights(data["evaluation_criteria"])
            except RankingValidationError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            session.criteria_snapshot = data["evaluation_criteria"]

        session.save()

        result_set = SearchExecutionService.execute_session(session)
        return Response(
            {
                "search_session": SearchSessionSerializer(session).data,
                "result_set": SearchResultSetSerializer(result_set).data,
            }
        )


class SearchSessionRerunView(APIView):
    """Re-run a SearchSession using its stored criteria and result limit."""

    permission_classes = [IsRecruiterOrAdmin]

    @extend_schema(tags=["Recruitment AI"], request=None, responses={200: SearchResultSetSerializer})
    def post(self, request, pk):
        session = get_object_or_404(
            SearchSession.objects.select_related("workspace", "conversation"),
            pk=pk,
            workspace__is_deleted=False,
        )
        result_set = SearchExecutionService.execute_session(session)
        return Response(SearchResultSetSerializer(result_set).data)


class SearchResultSetDetailView(APIView):
    """Retrieve a specific SearchResultSet with its RankedCandidates."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(tags=["Recruitment AI"], responses={200: SearchResultSetSerializer})
    def get(self, request, pk):
        result_set = get_object_or_404(
            SearchResultSet.objects.prefetch_related(
                "ranked_candidates__candidate",
                "ranked_candidates__source_document",
            ),
            pk=pk,
            workspace__is_deleted=False,
        )
        return Response(SearchResultSetSerializer(result_set).data)


class CandidateAssessmentDetailView(APIView):
    """Retrieve detailed criterion-by-criterion assessment and CV evidence for a candidate."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(
        parameters=[
            OpenApiParameter(name="result_set_id", type=str),
            OpenApiParameter(name="workspace_id", type=str),
        ],
        tags=["Recruitment AI"],
        responses={200: RankedCandidateSerializer},
    )
    def get(self, request, pk):
        candidate = get_object_or_404(Candidate, pk=pk)
        result_set_id = request.query_params.get("result_set_id")
        workspace_id = request.query_params.get("workspace_id")

        qs = RankedCandidate.objects.filter(
            candidate=candidate,
            result_set__workspace__is_deleted=False,
        ).select_related("candidate", "source_document", "result_set")

        if result_set_id:
            qs = qs.filter(result_set_id=result_set_id)
        elif workspace_id:
            qs = qs.filter(result_set__workspace_id=workspace_id)

        ranked = qs.order_by("-result_set__created_at").first()
        if not ranked:
            return Response(
                {"detail": "No AI evaluation found for this candidate."},
                status=status.HTTP_404_NOT_FOUND,
            )

        data = RankedCandidateSerializer(ranked).data
        data["result_set_label"] = ranked.result_set.label
        data["total_candidates_evaluated"] = ranked.result_set.total_candidates_evaluated
        return Response(data)


class CandidateCompareView(APIView):
    """Compare 2 to 5 ranked candidates side-by-side within a workspace/result set."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(
        tags=["Recruitment AI"],
        request=CompareCandidatesSerializer,
        responses={200: dict},
    )
    def post(self, request):
        serializer = CompareCandidatesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        cand_ids = [str(cid) for cid in serializer.validated_data["candidate_ids"]]
        result_set_id = serializer.validated_data.get("result_set_id")
        workspace_id = serializer.validated_data.get("workspace_id")

        qs = RankedCandidate.objects.filter(
            candidate_id__in=cand_ids,
            result_set__workspace__is_deleted=False,
        ).select_related("candidate", "source_document", "result_set")

        if result_set_id:
            qs = qs.filter(result_set_id=result_set_id)
        elif workspace_id:
            qs = qs.filter(result_set__workspace_id=workspace_id)

        by_cand: dict[str, RankedCandidate] = {}
        for r in qs.order_by("-result_set__created_at"):
            cid = str(r.candidate_id)
            if cid not in by_cand:
                by_cand[cid] = r

        ordered_rows = [by_cand[cid] for cid in cand_ids if cid in by_cand]
        if not ordered_rows:
            return Response(
                {"detail": "No evaluated rankings found for the selected candidates."},
                status=status.HTTP_404_NOT_FOUND,
            )

        comparison_payload = build_comparison_payload(
            ordered_rows,
            include_source_filename=True,
        )
        summary, usage = ResponseGeneratorService.generate_comparison_response(
            user_message="Compare these selected candidates side-by-side.",
            candidates_data=comparison_payload,
        )
        return Response(
            {
                "candidates": comparison_payload,
                "summary": summary,
                "token_usage": usage,
            }
        )


class WorkspaceCohortSummaryView(APIView):
    """Aggregate CV cohort analytics (degrees, qualifications, organizations, alma maters)."""

    permission_classes = [IsRecruiterWriteOrViewerRead]

    @extend_schema(tags=["Recruitment AI"], responses={200: dict})
    def get(self, request, workspace_id):
        workspace = _get_workspace(workspace_id)
        summary = CohortAnalyticsService.get_workspace_summary(
            workspace=workspace,
            enrich_with_ai=False,
        )
        return Response(summary)

    @extend_schema(tags=["Recruitment AI"], request=None, responses={200: dict})
    def post(self, request, workspace_id):
        workspace = _get_workspace(workspace_id)
        summary = CohortAnalyticsService.get_workspace_summary(
            workspace=workspace,
            enrich_with_ai=True,
        )
        return Response(summary)


class CandidateJDFitView(APIView):
    """Interactive CV reader & LLM JD-fit analysis (experience + education fit)."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(
        parameters=[
            OpenApiParameter(name="workspace_id", type=str, required=True),
            OpenApiParameter(name="result_set_id", type=str),
            OpenApiParameter(name="force", type=bool),
        ],
        tags=["Recruitment AI"],
        responses={200: dict},
    )
    def get(self, request, pk):
        candidate = get_object_or_404(Candidate, pk=pk)
        workspace_id = request.query_params.get("workspace_id")
        if not workspace_id:
            return Response(
                {"detail": "workspace_id query parameter is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        workspace = _get_workspace(workspace_id)
        result_set_id = request.query_params.get("result_set_id")
        force = str(request.query_params.get("force", "")).lower() in ("1", "true", "yes")
        payload = CandidateFitService.get_or_generate_jd_fit(
            candidate=candidate,
            workspace=workspace,
            result_set_id=result_set_id,
            force=force,
        )
        return Response(payload)


class CandidateAskView(APIView):
    """Answer a recruiter follow-up question grounded in one candidate's CV and workspace JD."""

    permission_classes = [IsRecruiterOrAdmin]

    @extend_schema(
        tags=["Recruitment AI"],
        request=CandidateAskSerializer,
        responses={200: dict},
    )
    def post(self, request, pk):
        candidate = get_object_or_404(Candidate, pk=pk)
        serializer = CandidateAskSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        workspace = _get_workspace(serializer.validated_data["workspace_id"])
        answer_payload = CandidateFitService.ask_candidate_question(
            candidate=candidate,
            workspace=workspace,
            question=serializer.validated_data["question"],
            history=serializer.validated_data.get("history") or [],
        )
        return Response(answer_payload)
