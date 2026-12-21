"""URL routes for Documents, Workspace Uploads, Google Drive/CSV Imports, and ImportBatches."""

from django.urls import path

from apps.documents.views import (
    DocumentBulkUploadView,
    DocumentDetailView,
    DocumentDownloadView,
    DocumentListView,
    DocumentMarkdownView,
    DocumentReprocessView,
    DocumentRetryView,
    DocumentStatusView,
    ImportBatchDetailView,
    WorkspaceBulkUploadView,
    WorkspaceCSVImportView,
    WorkspaceDocumentBulkActionView,
    WorkspaceDocumentListView,
    WorkspaceGoogleDriveFileImportView,
    WorkspaceGoogleDriveFolderImportView,
    WorkspaceImportBatchListView,
    WorkspaceSingleUploadView,
)

urlpatterns = [
    # Workspace-scoped uploads & imports
    path(
        "workspaces/<uuid:workspace_id>/upload/single/",
        WorkspaceSingleUploadView.as_view(),
        name="workspace-upload-single",
    ),
    path(
        "workspaces/<uuid:workspace_id>/upload/bulk/",
        WorkspaceBulkUploadView.as_view(),
        name="workspace-upload-bulk",
    ),
    path(
        "workspaces/<uuid:workspace_id>/import/google-drive/file/",
        WorkspaceGoogleDriveFileImportView.as_view(),
        name="workspace-import-drive-file",
    ),
    path(
        "workspaces/<uuid:workspace_id>/import/google-drive/folder/",
        WorkspaceGoogleDriveFolderImportView.as_view(),
        name="workspace-import-drive-folder",
    ),
    path(
        "workspaces/<uuid:workspace_id>/import/csv/",
        WorkspaceCSVImportView.as_view(),
        name="workspace-import-csv",
    ),
    # Workspace CV collection & batch monitoring
    path(
        "workspaces/<uuid:workspace_id>/documents/",
        WorkspaceDocumentListView.as_view(),
        name="workspace-document-list",
    ),
    path(
        "workspaces/<uuid:workspace_id>/documents/bulk-action/",
        WorkspaceDocumentBulkActionView.as_view(),
        name="workspace-document-bulk-action",
    ),
    path(
        "workspaces/<uuid:workspace_id>/import-batches/",
        WorkspaceImportBatchListView.as_view(),
        name="workspace-import-batch-list",
    ),
    # Document CRUD & processing endpoints
    path("documents/upload/", DocumentBulkUploadView.as_view(), name="document-upload"),
    path("documents/", DocumentListView.as_view(), name="document-list"),
    path("documents/<uuid:pk>/", DocumentDetailView.as_view(), name="document-detail"),
    path(
        "documents/<uuid:pk>/retry/",
        DocumentRetryView.as_view(),
        name="document-retry",
    ),
    path(
        "documents/<uuid:pk>/reprocess/",
        DocumentReprocessView.as_view(),
        name="document-reprocess",
    ),
    path(
        "documents/<uuid:pk>/status/",
        DocumentStatusView.as_view(),
        name="document-status",
    ),
    path(
        "documents/<uuid:pk>/processing-status/",
        DocumentStatusView.as_view(),
        name="document-processing-status",
    ),
    path(
        "documents/<uuid:pk>/markdown/",
        DocumentMarkdownView.as_view(),
        name="document-markdown",
    ),
    path(
        "documents/<uuid:pk>/download/",
        DocumentDownloadView.as_view(),
        name="document-download",
    ),
    path(
        "import-batches/<uuid:pk>/",
        ImportBatchDetailView.as_view(),
        name="import-batch-detail",
    ),
]
