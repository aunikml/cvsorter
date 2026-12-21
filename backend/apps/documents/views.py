"""API views for workspace CV ingestion (Local, Google Drive, CSV), CRUD, and monitoring."""

import csv
import io
import logging

from django.conf import settings
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole, get_user_role
from apps.accounts.permissions import (
    IsAuthenticatedViewer,
    IsRecruiterOrAdmin,
    IsRecruiterWriteOrViewerRead,
)
from apps.candidates.services import CandidateService
from apps.documents.csv_import_service import CSVImportError, CSVImportService
from apps.documents.google_drive_service import (
    DriveAccessDeniedError,
    DriveConfigurationError,
    DriveNotFoundError,
    GoogleDriveError,
    GoogleDriveService,
    InvalidDriveURLError,
    UnsupportedDriveFileError,
)
from apps.documents.models import (
    Document,
    ImportBatch,
    ProcessingStatus,
    SourceType,
)
from apps.documents.serializers import (
    BulkUploadRequestSerializer,
    BulkUploadResponseSerializer,
    DocumentBulkActionSerializer,
    DocumentDetailSerializer,
    DocumentStatusSerializer,
    DocumentSummarySerializer,
    DocumentUpdateSerializer,
    GoogleDriveFileImportSerializer,
    GoogleDriveFolderImportSerializer,
    ImportBatchSerializer,
)
from apps.documents.services import DocumentIngestionService
from apps.documents.validators import DocumentValidationError
from apps.processing.models import LogStatus, ProcessingLog
from apps.workspaces.models import RecruitmentWorkspace

audit_logger = logging.getLogger("audit")


def _get_active_workspace(workspace_id) -> RecruitmentWorkspace:
    return get_object_or_404(RecruitmentWorkspace, pk=workspace_id, is_deleted=False)


def _drive_error_response(exc: GoogleDriveError) -> Response:
    if isinstance(exc, InvalidDriveURLError):
        code = status.HTTP_400_BAD_REQUEST
    elif isinstance(exc, DriveConfigurationError):
        code = status.HTTP_503_SERVICE_UNAVAILABLE
    elif isinstance(exc, DriveAccessDeniedError):
        code = status.HTTP_403_FORBIDDEN
    elif isinstance(exc, DriveNotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, UnsupportedDriveFileError):
        code = status.HTTP_400_BAD_REQUEST
    else:
        code = status.HTTP_502_BAD_GATEWAY
    return Response({"detail": str(exc)}, status=code)


class DocumentBulkUploadView(APIView):
    """Legacy/global bulk CV upload endpoint (accepts optional workspace_id)."""

    permission_classes = [IsRecruiterOrAdmin]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        request=BulkUploadRequestSerializer,
        responses={202: BulkUploadResponseSerializer},
        tags=["Documents"],
    )
    def post(self, request):
        files = request.FILES.getlist("files") or request.FILES.getlist("file")
        if not files:
            return Response(
                {"detail": "No files were provided under the 'files' field."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        workspace = None
        workspace_id = request.data.get("workspace_id")
        if workspace_id:
            workspace = _get_active_workspace(workspace_id)

        max_files = getattr(settings, "MAX_BULK_UPLOAD_FILES", 500)
        if len(files) > max_files:
            return Response(
                {"detail": f"Cannot upload more than {max_files} files in a single batch."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        batch, results = DocumentIngestionService.ingest_bulk_files(
            files=files,
            user=request.user,
            workspace=workspace,
        )
        return Response(
            BulkUploadResponseSerializer({"batch": batch, "results": results}).data,
            status=status.HTTP_202_ACCEPTED,
        )


class WorkspaceSingleUploadView(APIView):
    """Method A: Upload a single CV file (PDF/DOCX) into a recruitment workspace."""

    permission_classes = [IsRecruiterOrAdmin]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        request=BulkUploadRequestSerializer,
        responses={202: BulkUploadResponseSerializer},
        tags=["Workspace Uploads"],
    )
    def post(self, request, workspace_id):
        workspace = _get_active_workspace(workspace_id)
        uploaded = request.FILES.get("file") or (
            request.FILES.getlist("files")[0] if request.FILES.getlist("files") else None
        )
        if not uploaded:
            return Response(
                {"detail": "Please attach a single PDF or DOCX file under 'file'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        batch, results = DocumentIngestionService.ingest_bulk_files(
            files=[uploaded],
            user=request.user,
            workspace=workspace,
            source_type=SourceType.LOCAL_UPLOAD,
        )
        return Response(
            BulkUploadResponseSerializer({"batch": batch, "results": results}).data,
            status=status.HTTP_202_ACCEPTED,
        )


class WorkspaceBulkUploadView(APIView):
    """Method B (Local): Upload multiple PDF/DOCX CVs into a recruitment workspace."""

    permission_classes = [IsRecruiterOrAdmin]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        request=BulkUploadRequestSerializer,
        responses={202: BulkUploadResponseSerializer},
        tags=["Workspace Uploads"],
    )
    def post(self, request, workspace_id):
        workspace = _get_active_workspace(workspace_id)
        files = request.FILES.getlist("files") or request.FILES.getlist("file")
        if not files:
            return Response(
                {"detail": "Please provide one or more PDF/DOCX files under 'files'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        max_files = getattr(settings, "MAX_BULK_UPLOAD_FILES", 500)
        if len(files) > max_files:
            return Response(
                {"detail": f"Cannot upload more than {max_files} files in one batch."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        batch, results = DocumentIngestionService.ingest_bulk_files(
            files=files,
            user=request.user,
            workspace=workspace,
            source_type=SourceType.LOCAL_UPLOAD,
        )
        return Response(
            BulkUploadResponseSerializer({"batch": batch, "results": results}).data,
            status=status.HTTP_202_ACCEPTED,
        )


class WorkspaceGoogleDriveFileImportView(APIView):
    """Method A (Drive): Import an individual CV from a Google Drive file URL."""

    permission_classes = [IsRecruiterOrAdmin]

    @extend_schema(
        request=GoogleDriveFileImportSerializer,
        responses={202: BulkUploadResponseSerializer},
        tags=["Workspace Uploads"],
    )
    def post(self, request, workspace_id):
        workspace = _get_active_workspace(workspace_id)
        serializer = GoogleDriveFileImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        drive_url = serializer.validated_data["drive_url"]

        try:
            payload = GoogleDriveService.download_file_by_url(drive_url)
        except GoogleDriveError as exc:
            return _drive_error_response(exc)

        batch, results = DocumentIngestionService.ingest_entries(
            entries=[
                {
                    "uploaded_file": payload.uploaded_file,
                    "source_type": SourceType.GOOGLE_DRIVE_INDIVIDUAL,
                    "source_url": payload.source_url,
                    "source_metadata": {"drive_file_id": payload.file_id},
                    "filename_override": payload.filename,
                }
            ],
            workspace=workspace,
            source_type=SourceType.GOOGLE_DRIVE_INDIVIDUAL,
            user=request.user,
        )
        return Response(
            BulkUploadResponseSerializer({"batch": batch, "results": results}).data,
            status=status.HTTP_202_ACCEPTED,
        )


class WorkspaceGoogleDriveFolderImportView(APIView):
    """Method B (Drive): Import all supported CVs from a Google Drive folder URL."""

    permission_classes = [IsRecruiterOrAdmin]

    @extend_schema(
        request=GoogleDriveFolderImportSerializer,
        responses={202: dict},
        tags=["Workspace Uploads"],
    )
    def post(self, request, workspace_id):
        workspace = _get_active_workspace(workspace_id)
        serializer = GoogleDriveFolderImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        folder_url = serializer.validated_data["folder_url"]
        include_nested = serializer.validated_data.get("include_nested", False)

        try:
            client = GoogleDriveService.get_client()
            folder_id, supported_metas, unsupported_reports = (
                GoogleDriveService.list_folder_files(
                    folder_url=folder_url,
                    include_nested=include_nested,
                    client=client,
                )
            )
        except GoogleDriveError as exc:
            return _drive_error_response(exc)

        entries = []
        failed_downloads = []
        for meta in supported_metas:
            file_id = meta["id"]
            try:
                payload = GoogleDriveService.download_file_by_id(
                    file_id=file_id,
                    client=client,
                )
                entries.append(
                    {
                        "uploaded_file": payload.uploaded_file,
                        "source_type": SourceType.GOOGLE_DRIVE_FOLDER,
                        "source_url": payload.source_url,
                        "source_metadata": {
                            "drive_file_id": file_id,
                            "drive_folder_id": folder_id,
                        },
                        "filename_override": payload.filename,
                    }
                )
            except GoogleDriveError as exc:
                failed_downloads.append(
                    {
                        "document_id": None,
                        "filename": meta.get("name", file_id),
                        "status": "failed",
                        "is_duplicate": False,
                        "duplicate_of": None,
                        "error": str(exc),
                    }
                )

        batch, results = DocumentIngestionService.ingest_entries(
            entries=entries,
            workspace=workspace,
            source_type=SourceType.GOOGLE_DRIVE_FOLDER,
            user=request.user,
            pre_rejected=failed_downloads,
            batch_metadata={
                "drive_folder_id": folder_id,
                "folder_url": folder_url,
                "include_nested": include_nested,
                "unsupported_files": unsupported_reports,
            },
        )

        summary = {
            "total_discovered": len(supported_metas) + len(unsupported_reports),
            "supported_files": len(supported_metas),
            "successfully_downloaded": len(entries),
            "duplicates_skipped": batch.duplicate_files,
            "failed_downloads": len(failed_downloads),
            "unsupported_files": unsupported_reports,
        }
        return Response(
            {
                "batch": ImportBatchSerializer(batch).data,
                "summary": summary,
                "results": results,
            },
            status=status.HTTP_202_ACCEPTED,
        )


class WorkspaceCSVImportView(APIView):
    """Method C: Preview or confirm CSV-based Google Drive CV import into a workspace."""

    permission_classes = [IsRecruiterOrAdmin]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(request=dict, tags=["Workspace Uploads"], responses={200: dict})
    def post(self, request, workspace_id):
        workspace = _get_active_workspace(workspace_id)
        csv_file = request.FILES.get("file")
        if not csv_file:
            return Response(
                {"detail": "Please upload a CSV file under the 'file' field."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        url_column = request.data.get("url_column") or None
        confirm_raw = str(request.data.get("confirm", "false")).strip().lower()
        confirm = confirm_raw in ("true", "1", "yes")

        try:
            if not confirm:
                preview = CSVImportService.preview_csv(csv_file, url_column=url_column)
                return Response(preview, status=status.HTTP_200_OK)

            batch = CSVImportService.enqueue_csv_import(
                workspace=workspace,
                csv_file=csv_file,
                url_column=url_column,
                user=request.user,
            )
            return Response(
                BulkUploadResponseSerializer({"batch": batch, "results": []}).data,
                status=status.HTTP_202_ACCEPTED,
            )
        except CSVImportError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except GoogleDriveError as exc:
            return _drive_error_response(exc)


class WorkspaceDocumentListView(generics.ListAPIView):
    """List workspace CVs with search, status, source filtering, and sorting."""

    permission_classes = [IsAuthenticatedViewer]
    serializer_class = DocumentSummarySerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name="search", type=str),
            OpenApiParameter(name="processing_status", type=str),
            OpenApiParameter(name="source_type", type=str),
            OpenApiParameter(name="ordering", type=str),
        ],
        tags=["Documents"],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        workspace = _get_active_workspace(self.kwargs["workspace_id"])
        qs = (
            Document.objects.filter(workspace=workspace, is_deleted=False)
            .select_related("candidate", "workspace", "import_batch")
            .prefetch_related("contents", "chunks")
        )
        search = self.request.query_params.get("search")
        proc_status = self.request.query_params.get("processing_status")
        source_type = self.request.query_params.get("source_type")
        ordering = self.request.query_params.get("ordering") or "-uploaded_at"

        allowed_orderings = {
            "uploaded_at",
            "-uploaded_at",
            "original_filename",
            "-original_filename",
            "processing_status",
            "-processing_status",
            "candidate__full_name",
            "-candidate__full_name",
        }
        if ordering not in allowed_orderings:
            ordering = "-uploaded_at"

        if search:
            q = search.strip()
            qs = qs.filter(
                Q(original_filename__icontains=q)
                | Q(candidate__full_name__icontains=q)
                | Q(candidate__email__icontains=q)
            )
        if proc_status:
            qs = qs.filter(processing_status=proc_status)
        if source_type:
            qs = qs.filter(source_type=source_type)

        return qs.order_by(ordering)


class WorkspaceDocumentBulkActionView(APIView):
    """Bulk delete, retry failed, reprocess, or export workspace CVs to CSV."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(
        request=DocumentBulkActionSerializer,
        responses={200: dict},
        tags=["Documents"],
    )
    def post(self, request, workspace_id):
        workspace = _get_active_workspace(workspace_id)
        serializer = DocumentBulkActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        action = serializer.validated_data["action"]
        if (
            action != "export_csv"
            and getattr(settings, "REQUIRE_API_AUTH", True)
            and get_user_role(request.user) not in (UserRole.ADMIN, UserRole.RECRUITER)
        ):
            return Response(
                {"detail": "Only Admins and Recruiters can modify or delete CV records."},
                status=status.HTTP_403_FORBIDDEN,
            )
        doc_ids = serializer.validated_data.get("document_ids") or []

        qs = Document.objects.filter(workspace=workspace, is_deleted=False).select_related(
            "candidate"
        )
        if doc_ids:
            qs = qs.filter(id__in=doc_ids)

        if action == "export_csv":
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(
                [
                    "Document ID",
                    "Candidate Name",
                    "Email",
                    "Phone",
                    "Filename",
                    "Source Type",
                    "Processing Status",
                    "Markdown Status",
                    "Vectorization Status",
                    "Uploaded At",
                ]
            )
            for doc in qs.order_by("-uploaded_at"):
                writer.writerow(
                    [
                        str(doc.id),
                        doc.candidate.full_name if doc.candidate else "",
                        doc.candidate.email if doc.candidate else "",
                        doc.candidate.phone if doc.candidate else "",
                        doc.original_filename,
                        doc.source_type,
                        doc.processing_status,
                        doc.markdown_status,
                        doc.vectorization_status,
                        doc.uploaded_at.isoformat(),
                    ]
                )
            response = HttpResponse(buffer.getvalue(), content_type="text/csv")
            response["Content-Disposition"] = (
                f'attachment; filename="{workspace.reference_number}_candidates.csv"'
            )
            return response

        if not doc_ids:
            return Response(
                {"detail": "Select one or more documents to perform this bulk action."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        docs = list(qs)
        if action == "delete":
            for doc in docs:
                DocumentIngestionService.soft_delete_document(doc, user=request.user)
            return Response({"deleted_count": len(docs)})

        affected = 0
        for doc in docs:
            if action == "retry" and doc.processing_status != ProcessingStatus.FAILED:
                continue
            doc.processing_status = ProcessingStatus.QUEUED
            doc.processing_error = ""
            doc.save(update_fields=["processing_status", "processing_error"])
            ProcessingLog.objects.create(
                document=doc,
                step=f"bulk_{action}",
                status=LogStatus.INFO,
                message=f"Document queued via bulk '{action}' action.",
            )
            DocumentIngestionService._dispatch_processing_task(doc)
            affected += 1

        return Response({"queued_count": affected, "action": action})


class DocumentListView(generics.ListAPIView):
    """List non-deleted CV documents with optional status, workspace, and batch filters."""

    permission_classes = [IsAuthenticatedViewer]
    serializer_class = DocumentSummarySerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name="processing_status", type=str),
            OpenApiParameter(name="workspace_id", type=str),
            OpenApiParameter(name="batch_id", type=str),
            OpenApiParameter(name="candidate_id", type=str),
        ],
        tags=["Documents"],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = Document.objects.filter(is_deleted=False).select_related(
            "candidate", "workspace", "import_batch"
        )
        proc_status = self.request.query_params.get("processing_status")
        workspace_id = self.request.query_params.get("workspace_id")
        batch_id = self.request.query_params.get("batch_id")
        candidate_id = self.request.query_params.get("candidate_id")

        if proc_status:
            qs = qs.filter(processing_status=proc_status)
        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)
        if batch_id:
            qs = qs.filter(import_batch_id=batch_id)
        if candidate_id:
            qs = qs.filter(candidate_id=candidate_id)
        return qs


class DocumentDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update candidate/metadata or replace file, or soft-delete a CV document."""

    permission_classes = [IsRecruiterWriteOrViewerRead]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    serializer_class = DocumentDetailSerializer

    def get_queryset(self):
        return Document.objects.filter(is_deleted=False).select_related(
            "candidate", "workspace", "import_batch"
        ).prefetch_related("contents", "processing_logs", "chunks", "candidate__profiles")

    @extend_schema(tags=["Documents"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(request=DocumentUpdateSerializer, responses={200: DocumentDetailSerializer}, tags=["Documents"])
    def patch(self, request, *args, **kwargs):
        doc = self.get_object()
        serializer = DocumentUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Replace file if provided
        if "file" in request.FILES:
            try:
                DocumentIngestionService.replace_document_file(
                    doc, request.FILES["file"], user=request.user
                )
            except DocumentValidationError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        # Update or create linked candidate contact details
        candidate_fields = ("full_name", "email", "phone", "location", "professional_summary")
        if any(field in data for field in candidate_fields):
            if doc.candidate is None:
                candidate, _ = CandidateService.resolve_or_create_candidate(
                    full_name=data.get("full_name", doc.original_filename),
                    email=data.get("email"),
                    phone=data.get("phone", ""),
                    location=data.get("location", ""),
                    professional_summary=data.get("professional_summary", ""),
                )
                doc.candidate = candidate
                doc.save(update_fields=["candidate"])
            else:
                cand = doc.candidate
                changed = []
                for field in candidate_fields:
                    if field in data:
                        val = data[field]
                        if field == "email" and val == "":
                            val = None
                        setattr(cand, field, val)
                        changed.append(field)
                if changed:
                    changed.append("updated_at")
                    cand.save(update_fields=changed)

        if "source_metadata" in data:
            merged_meta = dict(doc.source_metadata or {})
            merged_meta.update(data["source_metadata"] or {})
            doc.source_metadata = merged_meta
            doc.save(update_fields=["source_metadata"])

        doc.refresh_from_db()
        return Response(DocumentDetailSerializer(doc).data)

    @extend_schema(tags=["Documents"])
    def delete(self, request, *args, **kwargs):
        doc = self.get_object()
        DocumentIngestionService.soft_delete_document(doc, user=request.user)
        return Response(
            {"detail": "Document deleted and vector chunks removed.", "id": str(doc.id)},
            status=status.HTTP_200_OK,
        )


class DocumentRetryView(APIView):
    """Retry processing for a failed (or stalled) document without duplicating records."""

    permission_classes = [IsRecruiterOrAdmin]

    @extend_schema(request=None, tags=["Documents"], responses={202: DocumentStatusSerializer})
    def post(self, request, pk):
        doc = get_object_or_404(Document, pk=pk, is_deleted=False)
        doc.processing_status = ProcessingStatus.QUEUED
        doc.processing_error = ""
        doc.save(update_fields=["processing_status", "processing_error"])
        ProcessingLog.objects.create(
            document=doc,
            step="manual_retry",
            status=LogStatus.INFO,
            message="Manual retry requested.",
        )
        DocumentIngestionService._dispatch_processing_task(doc)
        doc.refresh_from_db()
        return Response(DocumentStatusSerializer(doc).data, status=status.HTTP_202_ACCEPTED)


class DocumentReprocessView(APIView):
    """Re-run Markdown extraction and force idempotent embedding refresh for a document."""

    permission_classes = [IsRecruiterOrAdmin]

    @extend_schema(request=None, tags=["Documents"], responses={202: DocumentStatusSerializer})
    def post(self, request, pk):
        from apps.processing.tasks import process_document_task

        doc = get_object_or_404(Document, pk=pk, is_deleted=False)
        doc.processing_status = ProcessingStatus.QUEUED
        doc.processing_error = ""
        doc.save(update_fields=["processing_status", "processing_error"])
        ProcessingLog.objects.create(
            document=doc,
            step="manual_reprocess",
            status=LogStatus.INFO,
            message="Full reprocess and vector refresh requested.",
        )
        try:
            process_document_task.delay(str(doc.id), force_reembed=True)
        except Exception as exc:
            doc.processing_status = ProcessingStatus.UPLOADED
            doc.processing_error = f"Celery broker unreachable: {exc}"
            doc.save(update_fields=["processing_status", "processing_error"])
        doc.refresh_from_db()
        return Response(DocumentStatusSerializer(doc).data, status=status.HTTP_202_ACCEPTED)


class DocumentStatusView(generics.RetrieveAPIView):
    """Retrieve lightweight processing status for an uploaded CV document."""

    permission_classes = [IsAuthenticatedViewer]
    queryset = Document.objects.filter(is_deleted=False).prefetch_related("processing_logs")
    serializer_class = DocumentStatusSerializer

    @extend_schema(tags=["Documents"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class DocumentMarkdownView(APIView):
    """Retrieve structured Markdown content for a processed CV document."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(tags=["Documents"], responses={200: dict})
    def get(self, request, pk):
        doc = get_object_or_404(Document, pk=pk, is_deleted=False)
        content = doc.contents.first()
        if not content:
            return Response(
                {
                    "document_id": str(doc.id),
                    "markdown_status": doc.markdown_status,
                    "markdown_content": "",
                }
            )
        return Response(
            {
                "document_id": str(doc.id),
                "markdown_status": doc.markdown_status,
                "extraction_method": content.extraction_method,
                "page_count": content.page_count,
                "markdown_content": content.markdown_content,
                "updated_at": content.updated_at,
            }
        )


class ImportBatchDetailView(generics.RetrieveAPIView):
    """Retrieve progress and statistics for an ImportBatch."""

    permission_classes = [IsAuthenticatedViewer]
    queryset = ImportBatch.objects.select_related("workspace")
    serializer_class = ImportBatchSerializer

    @extend_schema(tags=["Processing"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class WorkspaceImportBatchListView(generics.ListAPIView):
    """List import batches for a recruitment workspace."""

    permission_classes = [IsAuthenticatedViewer]
    serializer_class = ImportBatchSerializer

    @extend_schema(tags=["Processing"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        workspace = _get_active_workspace(self.kwargs["workspace_id"])
        return ImportBatch.objects.filter(workspace=workspace).order_by("-created_at")


class DocumentDownloadView(APIView):
    """Serve the original CV file safely as an attachment."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(tags=["Documents"], responses={200: bytes})
    def get(self, request, pk):
        doc = get_object_or_404(Document, pk=pk, is_deleted=False)
        try:
            file_path = DocumentIngestionService.resolve_safe_file_path(doc.stored_file)
        except ValueError as exc:
            raise Http404("Invalid document path.") from exc

        if not file_path.exists() or not file_path.is_file():
            raise Http404("Document file not found on storage.")

        actor = (
            request.user.username
            if request.user and request.user.is_authenticated
            else "anonymous"
        )
        audit_logger.info("Document downloaded document_id=%s user=%s", doc.id, actor)

        response = FileResponse(
            file_path.open("rb"),
            content_type=doc.mime_type or "application/octet-stream",
            as_attachment=True,
            filename=doc.original_filename,
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response
