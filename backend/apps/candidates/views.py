"""API views for Candidate listing, detail retrieval, and linked documents."""

import logging

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics

from apps.accounts.permissions import (
    IsAuthenticatedViewer,
    IsRecruiterWriteOrViewerRead,
)
from apps.candidates.models import Candidate
from apps.candidates.serializers import (
    CandidateDetailSerializer,
    CandidateListSerializer,
)
from apps.candidates.services import CandidateService
from apps.documents.models import Document
from apps.documents.serializers import DocumentDetailSerializer

audit_logger = logging.getLogger("audit")


class CandidateListView(generics.ListAPIView):
    """List candidates with optional search by name/email and status filters."""

    permission_classes = [IsAuthenticatedViewer]
    serializer_class = CandidateListSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="search",
                type=str,
                description="Filter candidates by name, email, or location.",
            ),
            OpenApiParameter(
                name="processing_status",
                type=str,
                description="Filter candidates by associated document processing status.",
            ),
            OpenApiParameter(
                name="status",
                type=str,
                description="Filter candidates by candidate status (active, shortlisted, archived).",
            ),
            OpenApiParameter(
                name="workspace_id",
                type=str,
                description="Filter candidates with documents in a specific workspace.",
            ),
        ],
        tags=["Candidates"],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return CandidateService.get_filtered_queryset(
            search_query=self.request.query_params.get("search"),
            processing_status=self.request.query_params.get("processing_status"),
            candidate_status=self.request.query_params.get("status"),
            workspace_id=self.request.query_params.get("workspace_id"),
        )


class CandidateDetailView(generics.RetrieveUpdateAPIView):
    """Retrieve or update a candidate's details and latest structured profile."""

    permission_classes = [IsRecruiterWriteOrViewerRead]
    queryset = Candidate.objects.prefetch_related("profiles", "documents")
    serializer_class = CandidateDetailSerializer

    @extend_schema(tags=["Candidates"])
    def get(self, request, *args, **kwargs):
        candidate = self.get_object()
        user_label = (
            request.user.username if request.user and request.user.is_authenticated else "anonymous"
        )
        audit_logger.info(
            "Candidate record accessed candidate_id=%s user=%s",
            candidate.id,
            user_label,
        )
        return super().get(request, *args, **kwargs)

    @extend_schema(tags=["Candidates"])
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)

    @extend_schema(tags=["Candidates"])
    def put(self, request, *args, **kwargs):
        return super().put(request, *args, **kwargs)


class CandidateDocumentsView(generics.ListAPIView):
    """List all CV documents associated with a specific candidate."""

    permission_classes = [IsAuthenticatedViewer]
    serializer_class = DocumentDetailSerializer

    @extend_schema(tags=["Candidates"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        candidate = get_object_or_404(Candidate, pk=self.kwargs["pk"])
        return (
            Document.objects.filter(candidate=candidate, is_deleted=False)
            .prefetch_related("contents", "processing_logs", "chunks")
            .order_by("-version", "-uploaded_at")
        )
