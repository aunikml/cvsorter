"""Unit tests for CV validation, Google Drive integration, CSV import, and security."""

import io
import zipfile
from unittest.mock import MagicMock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings

from apps.documents.csv_import_service import CSVImportError, CSVImportService
from apps.documents.google_drive_service import (
    DriveAccessDeniedError,
    DriveNotFoundError,
    GoogleDriveService,
    InvalidDriveURLError,
    UnsupportedDriveFileError,
    extract_drive_file_id,
    extract_drive_folder_id,
)
from apps.documents.services import DocumentIngestionService
from apps.documents.validators import (
    DocumentValidationError,
    sanitize_filename,
    validate_uploaded_cv,
)
from config.permissions import ConfiguredAPIPermission


def _build_minimal_docx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>',
        )
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Jane Doe</w:t></w:r></w:p></w:body></w:document>',
        )
    return buf.getvalue()


class DocumentValidationTests(SimpleTestCase):
    def test_valid_pdf_signature_passes(self):
        uploaded = SimpleUploadedFile(
            "resume.pdf",
            b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF",
            content_type="application/pdf",
        )
        file_type, mime_type = validate_uploaded_cv(uploaded)
        self.assertEqual(file_type, "pdf")
        self.assertEqual(mime_type, "application/pdf")

    def test_spoofed_pdf_extension_is_rejected(self):
        uploaded = SimpleUploadedFile(
            "malicious.pdf",
            b"MZ\x90\x00This is not a PDF executable payload",
            content_type="application/pdf",
        )
        with self.assertRaises(DocumentValidationError):
            validate_uploaded_cv(uploaded)

    def test_valid_docx_archive_passes(self):
        uploaded = SimpleUploadedFile(
            "candidate.docx",
            _build_minimal_docx_bytes(),
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        file_type, mime_type = validate_uploaded_cv(uploaded)
        self.assertEqual(file_type, "docx")
        self.assertIn("wordprocessingml.document", mime_type)

    def test_unsupported_extension_is_rejected(self):
        uploaded = SimpleUploadedFile("script.sh", b"#!/bin/sh\necho hi")
        with self.assertRaises(DocumentValidationError):
            validate_uploaded_cv(uploaded)

    @override_settings(MAX_UPLOAD_FILE_SIZE_BYTES=16, MAX_UPLOAD_FILE_SIZE_MB=1)
    def test_oversized_file_is_rejected(self):
        uploaded = SimpleUploadedFile("big.pdf", b"%PDF-1.4\n" + b"0" * 64)
        with self.assertRaises(DocumentValidationError):
            validate_uploaded_cv(uploaded)

    def test_filename_sanitization_strips_traversal(self):
        self.assertEqual(sanitize_filename("../../etc/passwd.pdf"), "passwd.pdf")

    def test_resolve_safe_file_path_blocks_escape(self):
        with self.assertRaises(ValueError):
            DocumentIngestionService.resolve_safe_file_path("../../secret.txt")

    def test_sha256_is_deterministic(self):
        f1 = SimpleUploadedFile("a.pdf", b"%PDF-1.4\nsame-content")
        f2 = SimpleUploadedFile("b.pdf", b"%PDF-1.4\nsame-content")
        self.assertEqual(
            DocumentIngestionService.compute_sha256(f1),
            DocumentIngestionService.compute_sha256(f2),
        )


class GoogleDriveServiceTests(SimpleTestCase):
    def test_extract_drive_file_id_formats(self):
        self.assertEqual(
            extract_drive_file_id("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz/view"),
            "1AbCdEfGhIjKlMnOpQrStUvWxYz",
        )
        self.assertEqual(
            extract_drive_file_id("https://drive.google.com/open?id=1AbCdEfGhIjKlMnOpQrStUvWxYz"),
            "1AbCdEfGhIjKlMnOpQrStUvWxYz",
        )

    def test_extract_drive_folder_id(self):
        self.assertEqual(
            extract_drive_folder_id("https://drive.google.com/drive/folders/1FolderIdAbCdEfGhIjKlMnOp"),
            "1FolderIdAbCdEfGhIjKlMnOp",
        )

    def test_invalid_drive_urls_raise_clear_errors(self):
        with self.assertRaises(InvalidDriveURLError):
            extract_drive_file_id("https://example.com/cv.pdf")
        with self.assertRaises(InvalidDriveURLError):
            extract_drive_file_id("https://drive.google.com/drive/folders/1FolderIdAbCdEfGhIjKlMnOp")

    def test_inaccessible_drive_file_errors(self):
        mock_client = MagicMock()

        class FakeHttpError(Exception):
            def __init__(self, code):
                self.resp = MagicMock(status=code)

        mock_client.files.return_value.get.return_value.execute.side_effect = FakeHttpError(403)
        with self.assertRaises(DriveAccessDeniedError):
            GoogleDriveService.download_file_by_url(
                "https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz/view",
                client=mock_client,
            )

        mock_client.files.return_value.get.return_value.execute.side_effect = FakeHttpError(404)
        with self.assertRaises(DriveNotFoundError):
            GoogleDriveService.download_file_by_url(
                "https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz/view",
                client=mock_client,
            )

    def test_trashed_or_unsupported_drive_file_rejected(self):
        mock_client = MagicMock()
        mock_client.files.return_value.get.return_value.execute.return_value = {
            "id": "1AbCdEfGhIjKlMnOpQrStUvWxYz",
            "name": "deleted.pdf",
            "mimeType": "application/pdf",
            "trashed": True,
        }
        with self.assertRaises(DriveNotFoundError):
            GoogleDriveService.download_file_by_id("1AbCdEfGhIjKlMnOpQrStUvWxYz", client=mock_client)

        mock_client.files.return_value.get.return_value.execute.return_value = {
            "id": "1AbCdEfGhIjKlMnOpQrStUvWxYz",
            "name": "photo.png",
            "mimeType": "image/png",
            "trashed": False,
        }
        with self.assertRaises(UnsupportedDriveFileError):
            GoogleDriveService.download_file_by_id("1AbCdEfGhIjKlMnOpQrStUvWxYz", client=mock_client)

    def test_folder_pagination_separates_supported_and_unsupported(self):
        mock_client = MagicMock()
        mock_client.files.return_value.get.return_value.execute.return_value = {
            "id": "1FolderIdAbCdEfGhIjKlMnOp",
            "name": "CVs",
            "mimeType": "application/vnd.google-apps.folder",
            "trashed": False,
        }
        mock_client.files.return_value.list.return_value.execute.side_effect = [
            {
                "files": [
                    {"id": "f1", "name": "alice.pdf", "mimeType": "application/pdf"},
                    {"id": "f2", "name": "notes.txt", "mimeType": "text/plain"},
                ],
                "nextPageToken": "page2",
            },
            {
                "files": [
                    {
                        "id": "f3",
                        "name": "bob.docx",
                        "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    }
                ],
            },
        ]

        folder_id, supported, unsupported = GoogleDriveService.list_folder_files(
            "https://drive.google.com/drive/folders/1FolderIdAbCdEfGhIjKlMnOp",
            client=mock_client,
        )
        self.assertEqual(folder_id, "1FolderIdAbCdEfGhIjKlMnOp")
        self.assertEqual(len(supported), 2)
        self.assertEqual(len(unsupported), 1)
        self.assertEqual(unsupported[0]["filename"], "notes.txt")


class CSVImportServiceTests(SimpleTestCase):
    def test_csv_preview_detects_columns_limits_to_10_and_flags_invalid_rows(self):
        rows = ["Full Name,Email,Phone,Google Drive Link,Notes"]
        for i in range(1, 12):
            rows.append(
                f"Candidate {i},c{i}@example.com,+1555000{i:02d},"
                f"https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrSt{i:02d}/view,Shortlisted"
            )
        rows.append("Bad Row,bad@example.com,,https://not-google.com/file.pdf,Invalid")
        csv_bytes = "\n".join(rows).encode("utf-8")
        uploaded = SimpleUploadedFile("candidates.csv", csv_bytes, content_type="text/csv")

        preview = CSVImportService.preview_csv(uploaded)
        self.assertEqual(preview["detected_url_column"], "Google Drive Link")
        self.assertEqual(preview["total_rows"], 12)
        self.assertEqual(preview["valid_count"], 11)
        self.assertEqual(preview["invalid_count"], 1)
        self.assertEqual(len(preview["preview_rows"]), 10)
        self.assertEqual(preview["preview_rows"][0]["candidate_name"], "Candidate 1")
        self.assertEqual(preview["invalid_records"][0]["row_number"], 12)

    def test_empty_csv_raises_error(self):
        uploaded = SimpleUploadedFile("empty.csv", b"", content_type="text/csv")
        with self.assertRaises(CSVImportError):
            CSVImportService.preview_csv(uploaded)


class PermissionConfigurationTests(SimpleTestCase):
    @override_settings(REQUIRE_API_AUTH=True)
    def test_configured_api_permission_blocks_anonymous_when_required(self):
        class DummyRequest:
            user = None

        perm = ConfiguredAPIPermission()
        self.assertFalse(perm.has_permission(DummyRequest(), None))

    @override_settings(REQUIRE_API_AUTH=False)
    def test_configured_api_permission_allows_local_dev_when_disabled(self):
        class DummyRequest:
            user = None

        perm = ConfiguredAPIPermission()
        self.assertTrue(perm.has_permission(DummyRequest(), None))
