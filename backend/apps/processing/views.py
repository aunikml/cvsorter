"""API views for Dashboard statistics, Workspace processing activity, and System status."""

from django.conf import settings
from django.db import connection
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import (
    IsAdminRole,
    IsAuthenticatedViewer,
)
from apps.candidates.models import Candidate
from apps.documents.google_drive_service import GoogleDriveService
from apps.documents.models import Document, ImportBatch, ProcessingStatus
from apps.documents.serializers import ImportBatchSerializer
from apps.embeddings.models import CVChunk
from apps.embeddings.services import EmbeddingService
from apps.processing.extractors import OCRFoundation
from apps.processing.models import ProcessingLog
from apps.workspaces.models import RecruitmentWorkspace
from apps.workspaces.services import WorkspaceService


class DashboardStatisticsView(APIView):
    """Return global CV database counts, workspace summary, batches, and activity."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(tags=["Dashboard"], responses={200: dict})
    def get(self, request):
        active_docs = Document.objects.filter(is_deleted=False)
        doc_agg = active_docs.aggregate(
            total_documents=Count("id"),
            processed_documents=Count(
                "id", filter=Q(processing_status=ProcessingStatus.COMPLETED)
            ),
            pending_documents=Count(
                "id",
                filter=Q(
                    processing_status__in=[
                        ProcessingStatus.UPLOADED,
                        ProcessingStatus.PENDING,
                        ProcessingStatus.QUEUED,
                        ProcessingStatus.EXTRACTING,
                        ProcessingStatus.MARKDOWN_GENERATED,
                        ProcessingStatus.VECTORIZING,
                    ]
                ),
            ),
            failed_documents=Count(
                "id", filter=Q(processing_status=ProcessingStatus.FAILED)
            ),
            duplicate_documents=Count(
                "id", filter=Q(processing_status=ProcessingStatus.DUPLICATE)
            ),
        )

        recent_batches = ImportBatchSerializer(
            ImportBatch.objects.select_related("workspace")[:8], many=True
        ).data

        recent_logs = [
            {
                "id": str(log.id),
                "document_id": str(log.document_id),
                "filename": log.document.original_filename,
                "step": log.step,
                "status": log.status,
                "message": log.message,
                "created_at": log.created_at,
            }
            for log in ProcessingLog.objects.select_related("document").filter(
                document__is_deleted=False
            )[:12]
        ]

        return Response(
            {
                "total_workspaces": RecruitmentWorkspace.objects.filter(
                    is_deleted=False
                ).count(),
                "total_candidates": Candidate.objects.count(),
                "total_documents": doc_agg["total_documents"] or 0,
                "processed_documents": doc_agg["processed_documents"] or 0,
                "pending_documents": doc_agg["pending_documents"] or 0,
                "failed_documents": doc_agg["failed_documents"] or 0,
                "duplicate_documents": doc_agg["duplicate_documents"] or 0,
                "total_chunks": CVChunk.objects.count(),
                "recent_batches": recent_batches,
                "recent_activity": recent_logs,
            }
        )


class WorkspaceProcessingActivityView(APIView):
    """Return processing progress, batch history, and logs scoped to a workspace."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(tags=["Processing"], responses={200: dict})
    def get(self, request, workspace_id):
        workspace = get_object_or_404(
            RecruitmentWorkspace, pk=workspace_id, is_deleted=False
        )
        stats = WorkspaceService.get_workspace_statistics(workspace)
        docs = Document.objects.filter(workspace=workspace, is_deleted=False)
        markdown_completed = docs.filter(markdown_status="completed").count()
        vectorized_completed = docs.filter(vectorization_status="completed").count()

        batches = ImportBatchSerializer(
            ImportBatch.objects.filter(workspace=workspace)[:15],
            many=True,
        ).data

        logs = [
            {
                "id": str(log.id),
                "document_id": str(log.document_id),
                "filename": log.document.original_filename,
                "step": log.step,
                "status": log.status,
                "message": log.message,
                "created_at": log.created_at,
            }
            for log in ProcessingLog.objects.select_related("document")
            .filter(document__workspace=workspace, document__is_deleted=False)[:30]
        ]

        return Response(
            {
                "workspace_id": str(workspace.id),
                "stats": {
                    **stats,
                    "markdown_completed": markdown_completed,
                    "vectorized_completed": vectorized_completed,
                },
                "batches": batches,
                "recent_logs": logs,
            }
        )


class SystemStatusView(APIView):
    """
    Report safe configuration and connectivity status for database, pgvector,
    Redis/Celery workers, Gemini embedding config, and Google Drive integration.
    """

    permission_classes = [IsAdminRole]

    @extend_schema(tags=["System"], responses={200: dict})
    def get(self, request):
        db_status = {
            "engine": (
                "SQLite (Local Test Mode)"
                if connection.vendor == "sqlite"
                else "PostgreSQL"
            ),
            "host": settings.DATABASES["default"].get("HOST", "localhost"),
            "port": settings.DATABASES["default"].get("PORT", "5432"),
            "name": str(settings.DATABASES["default"].get("NAME", "")),
            "connected": False,
            "pgvector_installed": False,
            "pgvector_version": None,
            "error": None,
        }
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1;")
                db_status["connected"] = True
                if connection.vendor == "postgresql":
                    cursor.execute(
                        "SELECT extversion FROM pg_extension WHERE extname = 'vector';"
                    )
                    row = cursor.fetchone()
                    if row:
                        db_status["pgvector_installed"] = True
                        db_status["pgvector_version"] = row[0]
        except Exception as exc:
            db_status["error"] = str(exc)

        redis_status = {"connected": False, "version": None, "error": None}
        redis_major_version = None
        try:
            import redis

            client = redis.from_url(
                settings.REDIS_URL,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
            )
            redis_status["connected"] = bool(client.ping())
            if redis_status["connected"]:
                ver = (client.info("server") or {}).get("redis_version", "")
                redis_status["version"] = ver or None
                if ver:
                    try:
                        redis_major_version = int(ver.split(".")[0])
                    except ValueError:
                        redis_major_version = None
                if redis_major_version is not None and redis_major_version < 5:
                    redis_status["error"] = (
                        f"Redis {ver} detected. Celery 5.x requires Redis 5.0+ "
                        "(Windows Redis 3.0 lacks modern Lua script support)."
                    )
        except Exception as exc:
            redis_status["error"] = str(exc)

        celery_status = {"online": False, "worker_count": 0, "workers": [], "error": None}
        if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
            celery_status["online"] = True
            celery_status["worker_count"] = 1
            celery_status["workers"] = ["local-eager-background-runner"]
        elif redis_status["connected"]:
            if redis_major_version is not None and redis_major_version < 5:
                celery_status["error"] = (
                    "Incompatible Redis version (< 5.0) for Celery broker."
                )
            else:
                try:
                    from config.celery import app as celery_app

                    inspect = celery_app.control.inspect(timeout=1.0)
                    pong = inspect.ping() or {}
                    celery_status["workers"] = list(pong.keys())
                    celery_status["worker_count"] = len(pong)
                    celery_status["online"] = len(pong) > 0
                except Exception as exc:
                    celery_status["error"] = str(exc)
        else:
            celery_status["error"] = "Redis broker is not reachable."

        embedding_status = {
            "provider": "Google Gemini",
            "api_key_configured": EmbeddingService.is_configured(),
            "embedding_model": settings.GEMINI_EMBEDDING_MODEL,
            "embedding_dimensions": settings.GEMINI_EMBEDDING_DIMENSIONS,
        }

        google_drive_status = {
            "auth_mode": getattr(settings, "GOOGLE_DRIVE_AUTH_MODE", "service_account"),
            "configured": GoogleDriveService.is_configured(),
        }

        ocr_status = {"tesseract_available": OCRFoundation.is_available()}
        security_status = {
            "require_api_auth": settings.REQUIRE_API_AUTH,
            "max_upload_file_size_mb": settings.MAX_UPLOAD_FILE_SIZE_MB,
            "allowed_extensions": sorted(settings.ALLOWED_CV_EXTENSIONS),
            "authenticated_user": (
                request.user.username
                if request.user and request.user.is_authenticated
                else None
            ),
        }

        return Response(
            {
                "database": db_status,
                "redis": redis_status,
                "celery": celery_status,
                "embedding": embedding_status,
                "google_drive": google_drive_status,
                "ocr": ocr_status,
                "security": security_status,
            }
        )
