"""Unified CV ingestion service for Local Upload, Google Drive, and CSV sources."""

import hashlib
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.utils import timezone as dj_timezone

from apps.documents.models import (
    BatchStatus,
    Document,
    ImportBatch,
    ProcessingStatus,
    SourceType,
)
from apps.documents.validators import (
    DocumentValidationError,
    sanitize_filename,
    validate_uploaded_cv,
)
from apps.embeddings.models import CVChunk
from apps.processing.models import LogStatus, ProcessingLog
from apps.workspaces.models import RecruitmentWorkspace

logger = logging.getLogger(__name__)
audit_logger = logging.getLogger("audit")


class DocumentIngestionService:
    """
    Centralized ingestion entry point used by all upload methods:
    - Individual local upload
    - Bulk local upload
    - Google Drive individual file import
    - Google Drive folder import
    - CSV-based Google Drive import
    """

    @staticmethod
    def compute_sha256(uploaded_file: UploadedFile) -> str:
        """Calculate the SHA-256 hex digest of an uploaded file."""
        hasher = hashlib.sha256()
        uploaded_file.seek(0)
        for chunk in uploaded_file.chunks():
            hasher.update(chunk)
        uploaded_file.seek(0)
        return hasher.hexdigest()

    @staticmethod
    def save_secure_file(
        uploaded_file: UploadedFile,
        file_type: str,
        document_id: uuid.UUID,
    ) -> str:
        """Save the uploaded CV under MEDIA_ROOT using a UUID filename."""
        now = datetime.now(timezone.utc)
        rel_dir = Path("cvs") / f"{now.year:04d}" / f"{now.month:02d}"
        abs_dir = Path(settings.MEDIA_ROOT) / rel_dir
        abs_dir.mkdir(parents=True, exist_ok=True)

        rel_path = rel_dir / f"{document_id}.{file_type}"
        abs_path = Path(settings.MEDIA_ROOT) / rel_path

        uploaded_file.seek(0)
        with abs_path.open("wb") as destination:
            for chunk in uploaded_file.chunks():
                destination.write(chunk)
        uploaded_file.seek(0)
        return rel_path.as_posix()

    @staticmethod
    def resolve_safe_file_path(relative_path: str) -> Path:
        """Resolve a stored relative path safely within MEDIA_ROOT."""
        media_root = Path(settings.MEDIA_ROOT).resolve()
        candidate = (media_root / relative_path).resolve()
        if media_root not in candidate.parents:
            raise ValueError("Resolved document path escapes MEDIA_ROOT.")
        return candidate

    @staticmethod
    def _dispatch_processing_task(document: Document) -> None:
        from apps.processing.tasks import process_document_task

        try:
            process_document_task.delay(str(document.id))
        except Exception as broker_exc:
            logger.warning(
                "Failed to queue Celery task for document %s: %s",
                document.id,
                broker_exc,
            )
            document.processing_status = ProcessingStatus.UPLOADED
            document.processing_error = (
                "Saved locally; Celery broker is currently unreachable."
            )
            document.save(update_fields=["processing_status", "processing_error"])
            ProcessingLog.objects.create(
                document=document,
                step="queue",
                status=LogStatus.WARNING,
                message=f"Celery broker unreachable at ingestion time: {broker_exc}",
            )

    @classmethod
    def ingest_entry_into_batch(
        cls,
        batch: ImportBatch,
        entry: dict[str, Any],
        workspace: RecruitmentWorkspace | None = None,
        default_source_type: str = SourceType.LOCAL_UPLOAD,
        dispatch_task: bool = True,
    ) -> dict[str, Any]:
        """Validate, deduplicate, store, and optionally queue one CV entry into an ImportBatch."""
        uploaded_file: UploadedFile = entry["uploaded_file"]
        entry_source_type = entry.get("source_type", default_source_type)
        entry_source_url = entry.get("source_url", "")
        entry_metadata = entry.get("source_metadata") or {}
        safe_name = entry.get("filename_override") or getattr(
            uploaded_file, "name", "unknown"
        )

        try:
            safe_name = sanitize_filename(safe_name)
            file_type, mime_type = validate_uploaded_cv(uploaded_file)
            file_hash = cls.compute_sha256(uploaded_file)

            dup_query = Document.objects.filter(
                file_hash=file_hash,
                is_duplicate=False,
                is_deleted=False,
            )
            if workspace is not None:
                dup_query = dup_query.filter(workspace=workspace)
            existing_doc = dup_query.order_by("uploaded_at").first()

            if existing_doc:
                dup_doc = Document.objects.create(
                    candidate=existing_doc.candidate,
                    workspace=workspace,
                    import_batch=batch,
                    original_filename=safe_name,
                    stored_file=existing_doc.stored_file,
                    source_type=entry_source_type,
                    source_url=entry_source_url,
                    source_metadata=entry_metadata,
                    file_type=file_type,
                    mime_type=mime_type,
                    file_hash=file_hash,
                    file_size=uploaded_file.size or 0,
                    version=existing_doc.version,
                    is_duplicate=True,
                    duplicate_of=existing_doc,
                    processing_status=ProcessingStatus.DUPLICATE,
                    processing_error=(
                        f"Duplicate of document {existing_doc.id} "
                        f"({existing_doc.original_filename})."
                    ),
                )
                ProcessingLog.objects.create(
                    document=dup_doc,
                    step="deduplication",
                    status=LogStatus.WARNING,
                    message=f"SHA-256 matched existing document {existing_doc.id}.",
                )
                return {
                    "document_id": str(dup_doc.id),
                    "filename": safe_name,
                    "status": dup_doc.processing_status,
                    "is_duplicate": True,
                    "duplicate_of": str(existing_doc.id),
                    "error": None,
                }

            doc_id = uuid.uuid4()
            rel_path = cls.save_secure_file(uploaded_file, file_type, doc_id)

            doc = Document.objects.create(
                id=doc_id,
                workspace=workspace,
                import_batch=batch,
                original_filename=safe_name,
                stored_file=rel_path,
                source_type=entry_source_type,
                source_url=entry_source_url,
                source_metadata=entry_metadata,
                file_type=file_type,
                mime_type=mime_type,
                file_hash=file_hash,
                file_size=uploaded_file.size or 0,
                version=1,
                is_duplicate=False,
                processing_status=ProcessingStatus.QUEUED,
            )
            ProcessingLog.objects.create(
                document=doc,
                step="ingestion",
                status=LogStatus.COMPLETED,
                message=(
                    f"Validated, hashed (SHA-256), and stored securely from "
                    f"{entry_source_type}."
                ),
            )
            if dispatch_task:
                cls._dispatch_processing_task(doc)

            return {
                "document_id": str(doc.id),
                "filename": safe_name,
                "status": doc.processing_status,
                "is_duplicate": False,
                "duplicate_of": None,
                "error": None,
            }
        except DocumentValidationError as val_exc:
            return {
                "document_id": None,
                "filename": safe_name,
                "status": "rejected",
                "is_duplicate": False,
                "duplicate_of": None,
                "error": str(val_exc),
            }
        except Exception:
            logger.exception("Unexpected error ingesting file '%s'", safe_name)
            return {
                "document_id": None,
                "filename": safe_name,
                "status": "failed",
                "is_duplicate": False,
                "duplicate_of": None,
                "error": "Unexpected error while storing file.",
            }

    @classmethod
    def ingest_entries(
        cls,
        entries: list[dict[str, Any]],
        workspace: RecruitmentWorkspace | None = None,
        source_type: str = SourceType.LOCAL_UPLOAD,
        user=None,
        pre_rejected: list[dict[str, Any]] | None = None,
        batch_metadata: dict[str, Any] | None = None,
    ) -> tuple[ImportBatch, list[dict[str, Any]]]:
        """
        Validate, deduplicate (SHA-256 within workspace), store, and queue a list
        of normalized file entries through the single unified CV pipeline.
        """
        batch_user = user if (user and getattr(user, "is_authenticated", False)) else None
        pre_rejected_list = list(pre_rejected or [])
        total_count = len(entries) + len(pre_rejected_list)

        batch = ImportBatch.objects.create(
            workspace=workspace,
            source_type=source_type,
            total_files=total_count,
            failed_files=len(pre_rejected_list),
            batch_status=BatchStatus.IN_PROGRESS if entries else BatchStatus.FAILED,
            source_metadata=batch_metadata or {},
            created_by=batch_user,
        )

        results: list[dict[str, Any]] = list(pre_rejected_list)
        accepted = 0
        duplicates = 0
        rejected = 0

        for entry in entries:
            res = cls.ingest_entry_into_batch(
                batch=batch,
                entry=entry,
                workspace=workspace,
                default_source_type=source_type,
                dispatch_task=True,
            )
            results.append(res)
            if res["is_duplicate"]:
                duplicates += 1
            elif res["document_id"]:
                accepted += 1
            else:
                rejected += 1

        batch.duplicate_files = duplicates
        batch.rejected_files = rejected
        batch.failed_files = len(pre_rejected_list) + rejected
        if accepted == 0:
            batch.batch_status = (
                BatchStatus.COMPLETED if duplicates > 0 and batch.failed_files == 0 else BatchStatus.FAILED
            )
            batch.completed_at = dj_timezone.now()
        batch.save(
            update_fields=[
                "duplicate_files",
                "rejected_files",
                "failed_files",
                "batch_status",
                "completed_at",
            ]
        )

        actor = batch_user.username if batch_user else "anonymous"
        audit_logger.info(
            "Ingestion batch=%s workspace=%s source=%s user=%s total=%d accepted=%d dup=%d rejected=%d",
            batch.id,
            workspace.id if workspace else None,
            source_type,
            actor,
            batch.total_files,
            accepted,
            duplicates,
            rejected,
        )
        return batch, results

    @classmethod
    def ingest_bulk_files(
        cls,
        files: list[UploadedFile],
        user=None,
        workspace: RecruitmentWorkspace | None = None,
        source_type: str = SourceType.LOCAL_UPLOAD,
    ) -> tuple[ImportBatch, list[dict[str, Any]]]:
        """Ingest one or multiple local UploadedFile instances into the unified pipeline."""
        entries = [
            {"uploaded_file": f, "source_type": source_type}
            for f in files
        ]
        return cls.ingest_entries(
            entries=entries,
            workspace=workspace,
            source_type=source_type,
            user=user,
        )

    @classmethod
    def replace_document_file(
        cls,
        document: Document,
        uploaded_file: UploadedFile,
        user=None,
    ) -> Document:
        """Replace a document's CV file, increment version, and re-queue processing."""
        safe_name = sanitize_filename(uploaded_file.name)
        file_type, mime_type = validate_uploaded_cv(uploaded_file)
        file_hash = cls.compute_sha256(uploaded_file)
        new_rel_path = cls.save_secure_file(uploaded_file, file_type, uuid.uuid4())

        document.original_filename = safe_name
        document.stored_file = new_rel_path
        document.file_type = file_type
        document.mime_type = mime_type
        document.file_hash = file_hash
        document.file_size = uploaded_file.size or 0
        document.version += 1
        document.is_duplicate = False
        document.duplicate_of = None
        document.processing_status = ProcessingStatus.QUEUED
        document.processing_error = ""
        document.save()

        ProcessingLog.objects.create(
            document=document,
            step="file_replaced",
            status=LogStatus.INFO,
            message=f"CV file replaced with '{safe_name}' (v{document.version}).",
        )
        cls._dispatch_processing_task(document)

        actor = user.username if user and getattr(user, "is_authenticated", False) else "anonymous"
        audit_logger.info(
            "Document replaced document_id=%s version=%d user=%s",
            document.id,
            document.version,
            actor,
        )
        return document

    @classmethod
    def soft_delete_document(cls, document: Document, user=None) -> None:
        """
        Soft-delete a document record and purge its vector chunks.
        Respects DELETE_ORIGINAL_CV_FILES_ON_DELETE retention policy.
        """
        CVChunk.objects.filter(document=document).delete()
        document.is_deleted = True
        document.deleted_at = dj_timezone.now()
        document.save(update_fields=["is_deleted", "deleted_at"])

        if getattr(settings, "DELETE_ORIGINAL_CV_FILES_ON_DELETE", False):
            try:
                file_path = cls.resolve_safe_file_path(document.stored_file)
                if file_path.exists():
                    file_path.unlink()
            except Exception as exc:
                logger.warning("Could not unlink file %s: %s", document.stored_file, exc)

        actor = user.username if user and getattr(user, "is_authenticated", False) else "anonymous"
        audit_logger.info(
            "Document soft-deleted document_id=%s user=%s",
            document.id,
            actor,
        )
