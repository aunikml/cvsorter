"""Service layer for RecruitmentWorkspace stats, lifecycle, and safe archival/deletion."""

import logging

from django.db.models import Count, Q
from django.utils import timezone

from apps.documents.models import Document, ProcessingStatus
from apps.embeddings.models import CVChunk
from apps.workspaces.models import RecruitmentWorkspace, WorkspaceStatus

audit_logger = logging.getLogger("audit")


class WorkspaceService:
    """Encapsulates workspace statistics and safe deletion/archival rules."""

    @staticmethod
    def get_annotated_queryset():
        active_doc = Q(documents__is_deleted=False)
        return RecruitmentWorkspace.objects.filter(is_deleted=False).annotate(
            total_cvs=Count("documents", filter=active_doc, distinct=True),
            processed_cvs=Count(
                "documents",
                filter=active_doc & Q(documents__processing_status=ProcessingStatus.COMPLETED),
                distinct=True,
            ),
            pending_cvs=Count(
                "documents",
                filter=active_doc
                & Q(
                    documents__processing_status__in=[
                        ProcessingStatus.UPLOADED,
                        ProcessingStatus.PENDING,
                        ProcessingStatus.QUEUED,
                        ProcessingStatus.EXTRACTING,
                        ProcessingStatus.MARKDOWN_GENERATED,
                        ProcessingStatus.VECTORIZING,
                    ]
                ),
                distinct=True,
            ),
            failed_cvs=Count(
                "documents",
                filter=active_doc & Q(documents__processing_status=ProcessingStatus.FAILED),
                distinct=True,
            ),
            duplicate_cvs=Count(
                "documents",
                filter=active_doc & Q(documents__processing_status=ProcessingStatus.DUPLICATE),
                distinct=True,
            ),
            total_candidates=Count(
                "documents__candidate",
                filter=active_doc & Q(documents__candidate__isnull=False),
                distinct=True,
            ),
        )

    @staticmethod
    def get_workspace_statistics(workspace: RecruitmentWorkspace) -> dict:
        docs = Document.objects.filter(workspace=workspace, is_deleted=False)
        agg = docs.aggregate(
            total_cvs=Count("id"),
            processed_cvs=Count(
                "id", filter=Q(processing_status=ProcessingStatus.COMPLETED)
            ),
            pending_cvs=Count(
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
            failed_cvs=Count(
                "id", filter=Q(processing_status=ProcessingStatus.FAILED)
            ),
            duplicate_cvs=Count(
                "id", filter=Q(processing_status=ProcessingStatus.DUPLICATE)
            ),
            total_candidates=Count("candidate", distinct=True),
        )
        return {
            "total_cvs": agg["total_cvs"] or 0,
            "processed_cvs": agg["processed_cvs"] or 0,
            "pending_cvs": agg["pending_cvs"] or 0,
            "failed_cvs": agg["failed_cvs"] or 0,
            "duplicate_cvs": agg["duplicate_cvs"] or 0,
            "total_candidates": agg["total_candidates"] or 0,
            "total_chunks": CVChunk.objects.filter(workspace=workspace).count(),
        }

    @staticmethod
    def safe_delete_workspace(workspace: RecruitmentWorkspace, user=None) -> None:
        """
        Soft-delete / archive a workspace without deleting original CV files on disk.
        Removes workspace-scoped vector chunks while preserving document records safely.
        """
        CVChunk.objects.filter(workspace=workspace).delete()
        Document.objects.filter(workspace=workspace, is_deleted=False).update(
            is_deleted=True,
            deleted_at=timezone.now(),
        )
        workspace.is_deleted = True
        workspace.deleted_at = timezone.now()
        workspace.status = WorkspaceStatus.ARCHIVED
        workspace.save(update_fields=["is_deleted", "deleted_at", "status", "updated_at"])

        actor = (
            user.username if user and getattr(user, "is_authenticated", False) else "anonymous"
        )
        audit_logger.info(
            "Workspace soft-deleted workspace_id=%s ref=%s user=%s (original CV files preserved)",
            workspace.id,
            workspace.reference_number,
            actor,
        )
