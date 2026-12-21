"""URL routes for Dashboard statistics, Workspace activity, and System status."""

from django.urls import path

from apps.processing.views import (
    DashboardStatisticsView,
    SystemStatusView,
    WorkspaceProcessingActivityView,
)

urlpatterns = [
    path(
        "dashboard/statistics/",
        DashboardStatisticsView.as_view(),
        name="dashboard-statistics",
    ),
    path(
        "workspaces/<uuid:workspace_id>/processing-activity/",
        WorkspaceProcessingActivityView.as_view(),
        name="workspace-processing-activity",
    ),
    path("system/status/", SystemStatusView.as_view(), name="system-status"),
]
