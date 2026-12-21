"""API views for RecruitmentWorkspace CRUD and workspace-level statistics."""

import logging

from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response

from apps.accounts.permissions import (
    IsRecruiterWriteOrViewerRead,
    WorkspaceDetailPermission,
)
from apps.workspaces.serializers import RecruitmentWorkspaceSerializer
from apps.workspaces.services import WorkspaceService

audit_logger = logging.getLogger("audit")


class WorkspaceListCreateView(generics.ListCreateAPIView):
    """List recruitment workspaces or create a new workspace."""

    permission_classes = [IsRecruiterWriteOrViewerRead]
    serializer_class = RecruitmentWorkspaceSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name="status", type=str),
            OpenApiParameter(name="search", type=str),
        ],
        tags=["Workspaces"],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(tags=["Workspaces"])
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def get_queryset(self):
        qs = WorkspaceService.get_annotated_queryset()
        status_filter = self.request.query_params.get("status")
        search = self.request.query_params.get("search")
        if status_filter:
            qs = qs.filter(status=status_filter)
        if search:
            q = search.strip()
            qs = qs.filter(
                Q(workspace_name__icontains=q)
                | Q(job_title__icontains=q)
                | Q(department__icontains=q)
                | Q(reference_number__icontains=q)
            )
        return qs

    def perform_create(self, serializer):
        creator = (
            self.request.user
            if self.request.user and self.request.user.is_authenticated
            else None
        )
        workspace = serializer.save(created_by=creator)
        if workspace.job_description.strip():
            try:
                from apps.recruitment_ai.tasks import analyze_workspace_jd_task

                analyze_workspace_jd_task.delay(str(workspace.id))
            except Exception:
                pass
        audit_logger.info(
            "Workspace created workspace_id=%s ref=%s user=%s",
            workspace.id,
            workspace.reference_number,
            creator.username if creator else "anonymous",
        )


class WorkspaceDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, archive, or safely soft-delete a recruitment workspace."""

    permission_classes = [WorkspaceDetailPermission]
    serializer_class = RecruitmentWorkspaceSerializer

    def get_queryset(self):
        return WorkspaceService.get_annotated_queryset()

    @extend_schema(tags=["Workspaces"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(tags=["Workspaces"])
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)

    @extend_schema(tags=["Workspaces"])
    def put(self, request, *args, **kwargs):
        return super().put(request, *args, **kwargs)

    def perform_update(self, serializer):
        old_jd = serializer.instance.job_description
        workspace = serializer.save()
        if workspace.job_description.strip() and workspace.job_description != old_jd:
            try:
                from apps.recruitment_ai.tasks import analyze_workspace_jd_task

                analyze_workspace_jd_task.delay(str(workspace.id))
            except Exception:
                pass

    @extend_schema(tags=["Workspaces"])
    def delete(self, request, *args, **kwargs):
        workspace = self.get_object()
        WorkspaceService.safe_delete_workspace(workspace, user=request.user)
        return Response(
            {
                "detail": "Workspace deleted safely. Original CV files have been preserved.",
                "id": str(workspace.id),
            },
            status=status.HTTP_200_OK,
        )
