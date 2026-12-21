"""Celery tasks for asynchronous CV document processing and CSV batch ingestion."""

import logging

from celery import shared_task

from apps.processing.services import DocumentProcessingService

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=15)
def process_document_task(
    self,
    document_id: str,
    force_reembed: bool = False,
) -> dict:
    """
    Process a single uploaded CV document asynchronously in Celery.
    Isolated errors are recorded on the Document and ProcessingLog without
    interrupting other documents in the batch.
    """
    logger.info(
        "Celery task starting for document_id=%s force_reembed=%s",
        document_id,
        force_reembed,
    )
    success = DocumentProcessingService.process_document(
        document_id,
        force_reembed=force_reembed,
    )
    return {"document_id": document_id, "success": success}


@shared_task(bind=True, max_retries=0)
def process_csv_import_task(
    self,
    batch_id: str,
    workspace_id: str,
    rows: list[dict],
    col_map: dict,
) -> dict:
    """Download and queue all CVs from a confirmed CSV import batch in Celery."""
    from apps.documents.csv_import_service import CSVImportService

    logger.info("Celery CSV import starting for batch_id=%s (%d rows)", batch_id, len(rows))
    results = CSVImportService.process_csv_batch(
        batch_id=batch_id,
        workspace_id=workspace_id,
        rows=rows,
        col_map=col_map,
        process_inline=False,
    )
    return {"batch_id": batch_id, "processed": len(results)}
