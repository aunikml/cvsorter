"""URL routes for Recruitment Workspaces."""

from django.urls import path

from apps.workspaces.views import WorkspaceDetailView, WorkspaceListCreateView

urlpatterns = [
    path("workspaces/", WorkspaceListCreateView.as_view(), name="workspace-list-create"),
    path(
        "workspaces/<uuid:pk>/",
        WorkspaceDetailView.as_view(),
        name="workspace-detail",
    ),
]
