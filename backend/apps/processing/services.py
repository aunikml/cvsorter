"""Orchestration service for the unified CV extraction, Markdown, chunking, and embedding pipeline."""

import logging
import traceback
from pathlib import Path

from django.db.models import Count, Q
from django.utils import timezone

from apps.candidates.services import CandidateService
from apps.documents.models import (
    BatchStatus,
    Document,
    ImportBatch,
    ProcessingStatus,
    StageStatus,
)
from apps.documents.services import DocumentIngestionService
from apps.embeddings.chunking import SectionChunker
from apps.embeddings.services import EmbeddingService
from apps.processing.extractors import DocumentExtractor
from apps.processing.markdown_converter import convert_to_markdown
from apps.processing.models import CVContent, ExtractionStatus, LogStatus, ProcessingLog

logger = logging.getLogger(__name__)


class DocumentProcessingService:
    """Executes asynchronous processing for a single CV Document with isolated error handling."""

    @staticmethod
    def _log(
        document: Document,
        step: str,
        status: str,
        message: str,
        tb: str = "",
    ) -> None:
        ProcessingLog.objects.create(
            document=document,
            step=step,
            status=status,
            message=message,
            error_traceback=tb,
        )

    @staticmethod
    def _refresh_import_batch(batch: ImportBatch | None) -> None:
        if not batch:
            return
        agg = batch.documents.filter(is_deleted=False).aggregate(
            completed=Count("id", filter=Q(processing_status=ProcessingStatus.COMPLETED)),
            failed=Count("id", filter=Q(processing_status=ProcessingStatus.FAILED)),
            duplicate=Count("id", filter=Q(processing_status=ProcessingStatus.DUPLICATE)),
            active=Count(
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
        )
        batch.successful_files = agg["completed"] or 0
        batch.failed_files = (agg["failed"] or 0) + (batch.rejected_files or 0)
        batch.duplicate_files = agg["duplicate"] or 0

        accounted_files = batch.successful_files + batch.failed_files + batch.duplicate_files
        if (agg["active"] or 0) == 0 and accounted_files >= (batch.total_files or 0):
            batch.completed_at = timezone.now()
            if batch.failed_files > 0 and batch.successful_files > 0:
                batch.batch_status = BatchStatus.COMPLETED_WITH_ERRORS
            elif batch.failed_files > 0 and batch.successful_files == 0:
                batch.batch_status = BatchStatus.FAILED
            else:
                batch.batch_status = BatchStatus.COMPLETED
        else:
            batch.batch_status = BatchStatus.IN_PROGRESS

        batch.save(
            update_fields=[
                "successful_files",
                "failed_files",
                "duplicate_files",
                "batch_status",
                "completed_at",
            ]
        )

    @classmethod
    def process_document(cls, document_id: str, force_reembed: bool = False) -> bool:
        """
        Run the unified 12-step CV pipeline for one Document.
        Returns True on completion, False on failure.
        """
        document = Document.objects.select_related("import_batch", "workspace").filter(
            pk=document_id, is_deleted=False
        ).first()
        if not document:
            logger.error("Document %s not found for processing.", document_id)
            return False

        if document.is_duplicate:
            cls._log(
                document,
                step="skip_duplicate",
                status=LogStatus.INFO,
                message="Skipped processing because document is flagged as duplicate.",
            )
            cls._refresh_import_batch(document.import_batch)
            return True

        document.processing_status = ProcessingStatus.EXTRACTING
        document.processing_error = ""
        document.save(update_fields=["processing_status", "processing_error"])
        cls._log(
            document,
            step="pipeline_start",
            status=LogStatus.STARTED,
            message=f"Started processing '{document.original_filename}'.",
        )

        try:
            file_path = DocumentIngestionService.resolve_safe_file_path(
                document.stored_file
            )
            if not file_path.exists():
                raise FileNotFoundError(f"Stored file missing at '{document.stored_file}'.")

            # 1. Text Extraction (PyMuPDF / python-docx / OCR foundation)
            extraction = DocumentExtractor.extract(file_path, document.file_type)
            cls._log(
                document,
                step="text_extraction",
                status=LogStatus.COMPLETED,
                message=(
                    f"Extracted {len(extraction.text)} characters via "
                    f"{extraction.method} ({extraction.page_count} page(s))."
                ),
            )

            # 2. Text Cleaning & Markdown Conversion
            fallback_name = (
                Path(document.original_filename).stem.replace("_", " ").replace("-", " ")
            )
            parsed = convert_to_markdown(extraction.text, fallback_name=fallback_name)

            # Incorporate preserved CSV source metadata when extracted fields are missing
            meta = document.source_metadata or {}
            csv_name = (meta.get("csv_candidate_name") or "").strip()
            csv_email = (meta.get("csv_candidate_email") or "").strip()
            csv_phone = (meta.get("csv_candidate_phone") or "").strip()

            candidate_name = csv_name or parsed.full_name
            candidate_email = parsed.email or (csv_email or None)
            candidate_phone = parsed.phone or csv_phone

            CVContent.objects.create(
                document=document,
                extracted_text=parsed.cleaned_text,
                markdown_content=parsed.markdown_content,
                extraction_status=ExtractionStatus.COMPLETED,
                extraction_method=extraction.method,
                page_count=extraction.page_count,
                page_details=extraction.page_details,
            )
            document.processing_status = ProcessingStatus.MARKDOWN_GENERATED
            document.markdown_status = StageStatus.COMPLETED
            document.save(update_fields=["processing_status", "markdown_status"])
            cls._log(
                document,
                step="markdown_conversion",
                status=LogStatus.COMPLETED,
                message=f"Converted CV into {len(parsed.sections)} Markdown section(s).",
            )

            # 3. Candidate Resolution (email-only auto-dedup; never merge on identical names)
            if document.candidate_id:
                candidate = document.candidate
                ambiguous_name = False
                changed_fields: list[str] = []
                # Refresh placeholder/page-marker names when reprocessing
                if parsed.full_name and (
                    candidate.full_name.startswith("(Page ")
                    or candidate.full_name in ("Unnamed Candidate", fallback_name)
                ):
                    candidate.full_name = parsed.full_name[:255]
                    changed_fields.append("full_name")
                # Refresh summary on explicit reprocess or if previously polluted by page header
                if parsed.summary and (
                    force_reembed
                    or not candidate.professional_summary
                    or "(Page " in candidate.professional_summary
                ):
                    candidate.professional_summary = parsed.summary
                    changed_fields.append("professional_summary")
                if parsed.phone and not candidate.phone:
                    candidate.phone = parsed.phone[:64]
                    changed_fields.append("phone")
                if changed_fields:
                    changed_fields.append("updated_at")
                    candidate.save(update_fields=changed_fields)
            else:
                candidate, ambiguous_name = CandidateService.resolve_or_create_candidate(
                    full_name=candidate_name,
                    email=candidate_email,
                    phone=candidate_phone,
                    professional_summary=parsed.summary,
                )
                document.candidate = candidate
                document.save(update_fields=["candidate"])

            from apps.recruitment_ai.services.cohort_analytics import (
                extract_heuristic_cohort_profile,
            )

            cohort_profile = extract_heuristic_cohort_profile(
                markdown_text=parsed.markdown_content,
                doc_hash=document.file_hash or "",
            )

            CandidateService.create_profile_snapshot(
                candidate=candidate,
                profile_data={
                    "education": parsed.education_entries,
                    "professional_experience": parsed.experience_entries,
                    "technical_skills": parsed.skills,
                    "certifications": parsed.certification_entries,
                    "total_experience": cohort_profile.get("years_of_experience"),
                    "extracted_metadata": {
                        "source_document_id": str(document.id),
                        "workspace_id": str(document.workspace_id)
                        if document.workspace_id
                        else None,
                        "extraction_method": extraction.method,
                        "detected_sections": list(parsed.sections.keys()),
                        "ambiguous_name_match": ambiguous_name,
                        "cohort_profile": cohort_profile,
                    },
                },
            )

            # 4. Chunking & Idempotent Gemini Vectorization
            document.processing_status = ProcessingStatus.VECTORIZING
            document.save(update_fields=["processing_status"])

            chunks = SectionChunker.chunk_sections(parsed.sections)
            try:
                saved_count, vectors_generated, reused = (
                    EmbeddingService.persist_document_chunks(
                        document=document,
                        chunks=chunks,
                        force_reembed=force_reembed,
                    )
                )
                if vectors_generated:
                    document.vectorization_status = StageStatus.COMPLETED
                    emb_msg = (
                        f"Reused {saved_count} unchanged vector chunk(s)."
                        if reused
                        else f"Generated & stored {saved_count} pgvector chunk(s)."
                    )
                else:
                    document.vectorization_status = StageStatus.SKIPPED
                    emb_msg = (
                        f"Persisted {saved_count} chunk(s); Gemini embedding deferred "
                        "(GEMINI_API_KEY not configured)."
                    )
                cls._log(
                    document,
                    step="chunking_embeddings",
                    status=LogStatus.COMPLETED,
                    message=emb_msg,
                )
            except Exception as emb_exc:
                document.vectorization_status = StageStatus.FAILED
                document.save(update_fields=["vectorization_status"])
                raise RuntimeError(f"Embedding generation failed: {emb_exc}") from emb_exc

            # 5. Complete Pipeline
            document.processing_status = ProcessingStatus.COMPLETED
            document.processed_at = timezone.now()
            document.save(
                update_fields=[
                    "processing_status",
                    "vectorization_status",
                    "processed_at",
                ]
            )
            cls._log(
                document,
                step="pipeline_complete",
                status=LogStatus.COMPLETED,
                message="Document processing completed successfully.",
            )
            cls._refresh_import_batch(document.import_batch)
            return True

        except Exception as exc:
            tb = traceback.format_exc()
            logger.exception("Failed processing document %s", document.id)
            document.processing_status = ProcessingStatus.FAILED
            document.processing_error = str(exc)[:1000]
            document.processed_at = timezone.now()
            document.save(
                update_fields=[
                    "processing_status",
                    "processing_error",
                    "processed_at",
                ]
            )
            cls._log(
                document,
                step="pipeline_error",
                status=LogStatus.ERROR,
                message=f"Processing failed: {exc}",
                tb=tb,
            )
            cls._refresh_import_batch(document.import_batch)
            return False
