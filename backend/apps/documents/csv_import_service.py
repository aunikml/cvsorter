"""Flexible CSV parser and background-capable Google Drive CV import service."""

import csv
import io
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import close_old_connections
from django.utils import timezone

from apps.documents.google_drive_service import (
    GoogleDriveError,
    GoogleDriveService,
    extract_drive_file_id,
)
from apps.documents.models import BatchStatus, ImportBatch, SourceType
from apps.documents.services import DocumentIngestionService
from apps.workspaces.models import RecruitmentWorkspace

logger = logging.getLogger(__name__)

# Single-worker serialized background executor for local eager/SQLite mode
_LOCAL_CSV_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="csv-import")

URL_COLUMN_CANDIDATES = [
    "google drive link",
    "drive url",
    "drive link",
    "cv link",
    "cv url",
    "resume link",
    "resume url",
    "file url",
    "file link",
    "url",
    "link",
]
NAME_COLUMN_CANDIDATES = ["full_name", "full name", "candidate name", "name"]
EMAIL_COLUMN_CANDIDATES = ["email", "email address", "e-mail", "candidate email"]
PHONE_COLUMN_CANDIDATES = ["phone", "phone number", "mobile", "contact", "telephone"]


class CSVImportError(Exception):
    """Raised when an uploaded CSV cannot be parsed or lacks a usable URL column."""


def _normalize_header(header: str) -> str:
    return re.sub(r"\s+", " ", (header or "").strip().lower())


def detect_column(headers: list[str], candidates: list[str]) -> str | None:
    normalized = {_normalize_header(h): h for h in headers}
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    for norm_key, original in normalized.items():
        if any(cand in norm_key for cand in candidates):
            return original
    return None


class CSVImportService:
    """Handles CSV parsing, 10-row preview, URL validation, metadata extraction, and import."""

    @staticmethod
    def parse_csv_rows(csv_file: UploadedFile) -> tuple[list[str], list[dict[str, str]]]:
        csv_file.seek(0)
        raw_bytes = csv_file.read()
        csv_file.seek(0)

        if not raw_bytes:
            raise CSVImportError("Uploaded CSV file is empty.")

        text = None
        for encoding in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                text = raw_bytes.decode(encoding)
                break
            except UnicodeDecodeError:
                continue

        if text is None:
            raise CSVImportError("Unable to decode CSV file as UTF-8 or Latin-1.")

        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise CSVImportError("CSV file does not contain a header row.")

        headers = [h.strip() for h in reader.fieldnames if h is not None]
        rows: list[dict[str, str]] = []
        for raw_row in reader:
            cleaned_row = {
                (k.strip() if k else ""): (v.strip() if isinstance(v, str) else "")
                for k, v in raw_row.items()
                if k is not None
            }
            if any(cleaned_row.values()):
                rows.append(cleaned_row)

        return headers, rows

    @classmethod
    def preview_csv(
        cls,
        csv_file: UploadedFile,
        url_column: str | None = None,
    ) -> dict[str, Any]:
        """Parse CSV, return first 10 preview rows, detect URL column, and validate URLs."""
        headers, rows = cls.parse_csv_rows(csv_file)

        selected_col = (
            url_column
            if url_column in headers
            else detect_column(headers, URL_COLUMN_CANDIDATES)
        )
        name_col = detect_column(headers, NAME_COLUMN_CANDIDATES)
        email_col = detect_column(headers, EMAIL_COLUMN_CANDIDATES)
        phone_col = detect_column(headers, PHONE_COLUMN_CANDIDATES)

        valid_records: list[dict[str, Any]] = []
        invalid_records: list[dict[str, Any]] = []
        preview_rows: list[dict[str, Any]] = []

        for idx, row in enumerate(rows, start=1):
            raw_url = row.get(selected_col, "") if selected_col else ""
            is_valid = False
            error_msg = None

            if not selected_col:
                error_msg = (
                    "Google Drive URL column could not be auto-detected; please select a column."
                )
            else:
                try:
                    extract_drive_file_id(raw_url)
                    is_valid = True
                except GoogleDriveError as exc:
                    error_msg = str(exc)

            record_summary = {
                "row_number": idx,
                "url": raw_url,
                "candidate_name": row.get(name_col, "") if name_col else "",
                "candidate_email": row.get(email_col, "") if email_col else "",
                "candidate_phone": row.get(phone_col, "") if phone_col else "",
                "valid": is_valid,
                "error": error_msg,
                "raw": row,
            }
            if idx <= 10:
                preview_rows.append(record_summary)

            if is_valid:
                valid_records.append(record_summary)
            else:
                invalid_records.append(record_summary)

        return {
            "columns": headers,
            "detected_url_column": selected_col,
            "detected_candidate_columns": {
                "name": name_col,
                "email": email_col,
                "phone": phone_col,
            },
            "total_rows": len(rows),
            "valid_count": len(valid_records),
            "invalid_count": len(invalid_records),
            "preview_rows": preview_rows,
            "invalid_records": invalid_records[:50],
        }

    @classmethod
    def prepare_csv_batch(
        cls,
        workspace: RecruitmentWorkspace,
        csv_file: UploadedFile,
        url_column: str | None = None,
        user=None,
    ) -> tuple[ImportBatch, list[dict[str, str]], dict[str, str | None]]:
        """Validate CSV structure immediately and create an IN_PROGRESS ImportBatch."""
        headers, rows = cls.parse_csv_rows(csv_file)
        if not rows:
            raise CSVImportError("CSV file contains no data rows.")

        selected_col = (
            url_column
            if url_column in headers
            else detect_column(headers, URL_COLUMN_CANDIDATES)
        )
        if not selected_col:
            raise CSVImportError(
                "Could not identify the Google Drive URL column. Please specify 'url_column'."
            )

        # Verify Google Drive credentials before starting background batch
        GoogleDriveService.get_client()

        col_map = {
            "url": selected_col,
            "name": detect_column(headers, NAME_COLUMN_CANDIDATES),
            "email": detect_column(headers, EMAIL_COLUMN_CANDIDATES),
            "phone": detect_column(headers, PHONE_COLUMN_CANDIDATES),
        }

        batch_user = user if (user and getattr(user, "is_authenticated", False)) else None
        batch = ImportBatch.objects.create(
            workspace=workspace,
            source_type=SourceType.CSV_IMPORT,
            total_files=len(rows),
            batch_status=BatchStatus.IN_PROGRESS,
            source_metadata={
                "csv_filename": csv_file.name,
                "url_column": selected_col,
                "row_errors": [],
            },
            created_by=batch_user,
        )
        return batch, rows, col_map

    @classmethod
    def process_csv_batch(
        cls,
        batch_id: str,
        workspace_id: str,
        rows: list[dict[str, str]],
        col_map: dict[str, str | None],
        drive_client=None,
        process_inline: bool = True,
    ) -> list[dict[str, Any]]:
        """
        Stream CSV rows one-by-one: download from Google Drive, deduplicate, store,
        and process through DocumentProcessingService so partial failures never
        block the remaining rows.
        """
        from apps.processing.services import DocumentProcessingService
        from apps.processing.tasks import process_document_task

        close_old_connections()
        batch = ImportBatch.objects.get(pk=batch_id)
        workspace = RecruitmentWorkspace.objects.get(pk=workspace_id)
        client = drive_client or GoogleDriveService.get_client()

        url_col = col_map["url"]
        name_col = col_map.get("name")
        email_col = col_map.get("email")
        phone_col = col_map.get("phone")

        results: list[dict[str, Any]] = []
        row_errors: list[dict[str, Any]] = []

        for idx, row in enumerate(rows, start=1):
            raw_url = row.get(url_col, "") if url_col else ""
            extra_metadata = {
                "csv_row": idx,
                "csv_data": row,
                "csv_candidate_name": row.get(name_col, "") if name_col else "",
                "csv_candidate_email": row.get(email_col, "") if email_col else "",
                "csv_candidate_phone": row.get(phone_col, "") if phone_col else "",
            }
            try:
                payload = GoogleDriveService.download_file_by_url(raw_url, client=client)
                res = DocumentIngestionService.ingest_entry_into_batch(
                    batch=batch,
                    entry={
                        "uploaded_file": payload.uploaded_file,
                        "source_type": SourceType.CSV_IMPORT,
                        "source_url": payload.source_url,
                        "source_metadata": extra_metadata,
                        "filename_override": payload.filename,
                    },
                    workspace=workspace,
                    default_source_type=SourceType.CSV_IMPORT,
                    dispatch_task=False,
                )
                results.append(res)

                doc_id = res.get("document_id")
                if res["is_duplicate"]:
                    DocumentProcessingService._refresh_import_batch(batch)
                elif doc_id:
                    if process_inline:
                        DocumentProcessingService.process_document(doc_id)
                    else:
                        process_document_task.delay(doc_id)
                else:
                    batch.rejected_files += 1
                    batch.save(update_fields=["rejected_files"])
                    row_errors.append(
                        {"row": idx, "url": raw_url, "error": res.get("error")}
                    )
                    DocumentProcessingService._refresh_import_batch(batch)

            except Exception as exc:
                logger.warning("CSV row %d failed (%s): %s", idx, raw_url, exc)
                batch.rejected_files += 1
                batch.save(update_fields=["rejected_files"])
                row_errors.append({"row": idx, "url": raw_url, "error": str(exc)})
                results.append(
                    {
                        "document_id": None,
                        "filename": f"Row {idx} ({raw_url or 'empty'})",
                        "status": "failed",
                        "is_duplicate": False,
                        "duplicate_of": None,
                        "error": str(exc),
                    }
                )
                DocumentProcessingService._refresh_import_batch(batch)

        batch.refresh_from_db()
        meta = dict(batch.source_metadata or {})
        meta["row_errors"] = row_errors[:100]
        batch.source_metadata = meta
        batch.save(update_fields=["source_metadata"])
        DocumentProcessingService._refresh_import_batch(batch)
        close_old_connections()
        return results

    @classmethod
    def enqueue_csv_import(
        cls,
        workspace: RecruitmentWorkspace,
        csv_file: UploadedFile,
        url_column: str | None = None,
        user=None,
    ) -> ImportBatch:
        """Start CSV import asynchronously so large batches (300+ rows) never time out."""
        from apps.processing.tasks import process_csv_import_task

        batch, rows, col_map = cls.prepare_csv_batch(
            workspace=workspace,
            csv_file=csv_file,
            url_column=url_column,
            user=user,
        )
        if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
            _LOCAL_CSV_EXECUTOR.submit(
                cls.process_csv_batch,
                str(batch.id),
                str(workspace.id),
                rows,
                col_map,
                None,
                True,
            )
        else:
            try:
                process_csv_import_task.delay(
                    str(batch.id), str(workspace.id), rows, col_map
                )
            except Exception as exc:
                logger.warning(
                    "Celery broker unavailable for CSV batch %s (%s); falling back to local background executor.",
                    batch.id,
                    exc,
                )
                _LOCAL_CSV_EXECUTOR.submit(
                    cls.process_csv_batch,
                    str(batch.id),
                    str(workspace.id),
                    rows,
                    col_map,
                    None,
                    True,
                )
        return batch

    @classmethod
    def execute_import(
        cls,
        workspace: RecruitmentWorkspace,
        csv_file: UploadedFile,
        url_column: str | None = None,
        user=None,
        drive_client=None,
    ) -> tuple[ImportBatch, list[dict[str, Any]]]:
        """Synchronous helper used by tests to execute and await CSV import."""
        batch, rows, col_map = cls.prepare_csv_batch(
            workspace=workspace,
            csv_file=csv_file,
            url_column=url_column,
            user=user,
        )
        results = cls.process_csv_batch(
            batch_id=str(batch.id),
            workspace_id=str(workspace.id),
            rows=rows,
            col_map=col_map,
            drive_client=drive_client,
            process_inline=True,
        )
        batch.refresh_from_db()
        return batch, results
