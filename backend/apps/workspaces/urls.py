"""URL routes for Recruitment Workspaces."""

from django.urls import path

from apps.workspaces.views import (
    WorkspaceDetailView,
    WorkspaceExpandJobDescriptionView,
    WorkspaceListCreateView,
)

urlpatterns = [
    path("workspaces/", WorkspaceListCreateView.as_view(), name="workspace-list-create"),
    path(
        "workspaces/<uuid:pk>/",
        WorkspaceDetailView.as_view(),
        name="workspace-detail",
    ),
    path(
        "workspaces/<uuid:workspace_id>/expand-job-description/",
        WorkspaceExpandJobDescriptionView.as_view(),
        name="workspace-expand-job-description",
    ),
]
