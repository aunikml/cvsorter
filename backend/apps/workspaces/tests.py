"""
End-to-end PostgreSQL + pgvector integration tests for Phase 2 (18 scenarios).

Requires a running PostgreSQL instance with the pgvector extension enabled.
External Google Drive and Gemini APIs are mocked via unittest.mock.
"""

import io
import os
import tempfile
import zipfile
from unittest.mock import MagicMock, patch

import docx
import pymupdf
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.documents.google_drive_service import DriveAccessDeniedError, DriveFilePayload
from apps.documents.models import Document, ProcessingStatus
from apps.embeddings.models import CVChunk
from apps.recruitment_ai.services.gemini_client import GeminiCallResult
from apps.workspaces.models import RecruitmentWorkspace


def _make_pdf_bytes(text: str) -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), text)
    data = pdf.tobytes()
    pdf.close()
    return data


def _make_docx_bytes(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    doc = docx.Document()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(buf)
    return buf.getvalue()


@override_settings(
    REQUIRE_API_AUTH=False,
    CELERY_TASK_ALWAYS_EAGER=True,
    GEMINI_API_KEY="test-key",
    GEMINI_EMBEDDING_DIMENSIONS=768,
)
class Phase2WorkspaceIntegrationTests(APITestCase):
    def setUp(self):
        self.temp_media = tempfile.TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.temp_media.name)
        self.media_override.enable()

    def tearDown(self):
        self.media_override.disable()
        self.temp_media.cleanup()

    @patch(
        "apps.recruitment_ai.services.gemini_client.GeminiClientService.generate_json",
        return_value=GeminiCallResult(text="", parsed_json=None, used_fallback=True),
    )
    @patch(
        "apps.recruitment_ai.services.gemini_client.GeminiClientService.generate_text",
        return_value=GeminiCallResult(text="", parsed_json=None, used_fallback=True),
    )
    @patch("apps.processing.tasks.process_document_task.delay")
    @patch("apps.embeddings.services.EmbeddingService.generate_embedding")
    def test_full_phase2_workspace_and_ingestion_flows(
        self, mock_embed, mock_delay, mock_gemini_text, mock_gemini_json
    ):
        from apps.processing.services import DocumentProcessingService

        mock_embed.return_value = [0.05] * 768
        mock_delay.side_effect = lambda doc_id, force_reembed=False: DocumentProcessingService.process_document(
            doc_id, force_reembed=force_reembed
        )

        # 1. Create recruitment workspace (job description is mandatory and AI-expanded)
        ws_resp = self.client.post(
            "/api/workspaces/",
            {
                "workspace_name": "Recruitment of Programme Manager",
                "job_title": "Programme Manager",
                "department": "Education",
                "job_description": "Lead education programmes, manage budgets and partner teams.",
                "status": "active",
            },
            format="json",
        )
        self.assertEqual(ws_resp.status_code, 201, ws_resp.data)
        self.assertTrue(ws_resp.data["expanded_job_description"])
        ws_id = ws_resp.data["id"]

        # 2. Upload one PDF CV
        pdf_file = SimpleUploadedFile(
            "alice_cv.pdf",
            _make_pdf_bytes("Alice Wonder\nalice@example.com\nTechnical Skills\nPython, Django"),
            content_type="application/pdf",
        )
        single_resp = self.client.post(
            f"/api/workspaces/{ws_id}/upload/single/",
            {"file": pdf_file},
            format="multipart",
        )
        self.assertEqual(single_resp.status_code, 202)
        alice_doc_id = single_resp.data["results"][0]["document_id"]
        alice_doc = Document.objects.get(pk=alice_doc_id)
        self.assertEqual(alice_doc.processing_status, ProcessingStatus.COMPLETED)

        # 11-14. Verify Markdown, Gemini embeddings stored in pgvector, and workspace associations
        self.assertTrue(alice_doc.contents.exists())
        chunks = CVChunk.objects.filter(document=alice_doc, workspace_id=ws_id)
        self.assertTrue(chunks.exists())
        self.assertIsNotNone(chunks.first().embedding)
        self.assertEqual(str(chunks.first().workspace_id), ws_id)

        # 10. Detect duplicate PDF file via SHA-256
        dup_pdf = SimpleUploadedFile(
            "alice_cv_copy.pdf",
            _make_pdf_bytes("Alice Wonder\nalice@example.com\nTechnical Skills\nPython, Django"),
            content_type="application/pdf",
        )
        # Ensure identical content bytes
        dup_resp = self.client.post(
            f"/api/workspaces/{ws_id}/upload/single/",
            {"file": SimpleUploadedFile("dup.pdf", pdf_file.seek(0) or pdf_file.read(), content_type="application/pdf")},
            format="multipart",
        )
        # Test exact duplicate upload using identical bytes
        raw_same = _make_pdf_bytes("Same Exact CV\nsame@example.com")
        r1 = self.client.post(
            f"/api/workspaces/{ws_id}/upload/single/",
            {"file": SimpleUploadedFile("s1.pdf", raw_same, content_type="application/pdf")},
            format="multipart",
        )
        r2 = self.client.post(
            f"/api/workspaces/{ws_id}/upload/single/",
            {"file": SimpleUploadedFile("s2.pdf", raw_same, content_type="application/pdf")},
            format="multipart",
        )
        self.assertEqual(r1.status_code, 202)
        self.assertTrue(r2.data["results"][0]["is_duplicate"])

        # 3. Upload one DOCX CV
        docx_file = SimpleUploadedFile(
            "bob_cv.docx",
            _make_docx_bytes(["Bob Builder", "bob@example.com", "Education", "BSc Engineering"]),
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        docx_resp = self.client.post(
            f"/api/workspaces/{ws_id}/upload/single/",
            {"file": docx_file},
            format="multipart",
        )
        self.assertEqual(docx_resp.status_code, 202)

        # 5 & 18. Upload 20 CVs in one batch including 1 corrupted PDF (does not stop batch)
        batch_files = [
            SimpleUploadedFile(
                f"cand_{i}.pdf",
                _make_pdf_bytes(f"Candidate {i}\ncand{i}@example.com\nSkills\nPython"),
                content_type="application/pdf",
            )
            for i in range(19)
        ]
        batch_files.append(SimpleUploadedFile("bad.pdf", b"not-a-pdf", content_type="application/pdf"))
        bulk_resp = self.client.post(
            f"/api/workspaces/{ws_id}/upload/bulk/",
            {"files": batch_files},
            format="multipart",
        )
        self.assertEqual(bulk_resp.status_code, 202)
        self.assertEqual(bulk_resp.data["batch"]["total_files"], 20)
        self.assertEqual(bulk_resp.data["batch"]["failed_files"], 1)

        # 4 & 9. Google Drive individual file import + inaccessible link error handling
        with patch("apps.documents.google_drive_service.GoogleDriveService.download_file_by_url") as mock_dl:
            mock_dl.return_value = DriveFilePayload(
                file_id="1DriveFileIdAbCdEfGhIj",
                filename="drive_cv.pdf",
                mime_type="application/pdf",
                source_url="https://drive.google.com/file/d/1DriveFileIdAbCdEfGhIj/view",
                uploaded_file=SimpleUploadedFile(
                    "drive_cv.pdf",
                    _make_pdf_bytes("Drive Candidate\ndrive@example.com"),
                    content_type="application/pdf",
                ),
            )
            gd_resp = self.client.post(
                f"/api/workspaces/{ws_id}/import/google-drive/file/",
                {"drive_url": "https://drive.google.com/file/d/1DriveFileIdAbCdEfGhIj/view"},
                format="json",
            )
            self.assertEqual(gd_resp.status_code, 202)

            mock_dl.side_effect = DriveAccessDeniedError("Permission denied")
            denied_resp = self.client.post(
                f"/api/workspaces/{ws_id}/import/google-drive/file/",
                {"drive_url": "https://drive.google.com/file/d/1DriveFileIdAbCdEfGhIj/view"},
                format="json",
            )
            self.assertEqual(denied_resp.status_code, 403)

        # 6. Import a Google Drive folder
        with (
            patch("apps.documents.google_drive_service.GoogleDriveService.get_client") as mock_gc,
            patch("apps.documents.google_drive_service.GoogleDriveService.list_folder_files") as mock_list,
            patch("apps.documents.google_drive_service.GoogleDriveService.download_file_by_id") as mock_dl_id,
        ):
            mock_gc.return_value = MagicMock()
            mock_list.return_value = (
                "1FolderAbCdEfGhIjKl",
                [{"id": "f_ok", "name": "folder_cv.pdf", "mimeType": "application/pdf"}],
                [{"file_id": "f_bad", "filename": "img.png", "mime_type": "image/png", "reason": "Unsupported"}],
            )
            mock_dl_id.return_value = DriveFilePayload(
                file_id="f_ok",
                filename="folder_cv.pdf",
                mime_type="application/pdf",
                source_url="https://drive.google.com/file/d/f_ok/view",
                uploaded_file=SimpleUploadedFile(
                    "folder_cv.pdf",
                    _make_pdf_bytes("Folder User\nfolder@example.com"),
                    content_type="application/pdf",
                ),
            )
            folder_resp = self.client.post(
                f"/api/workspaces/{ws_id}/import/google-drive/folder/",
                {"folder_url": "https://drive.google.com/drive/folders/1FolderAbCdEfGhIjKl"},
                format="json",
            )
            self.assertEqual(folder_resp.status_code, 202)
            self.assertEqual(folder_resp.data["summary"]["supported_files"], 1)

        # 7 & 8. CSV import preview + confirm + invalid CSV rows
        csv_content = (
            "Full Name,Email,Google Drive Link\n"
            "CSV Person,csv@example.com,https://drive.google.com/file/d/1CsvDriveIdAbCdEfGh/view\n"
            "Invalid Person,bad@example.com,https://invalid-url.example/x.pdf\n"
        ).encode("utf-8")
        csv_preview = self.client.post(
            f"/api/workspaces/{ws_id}/import/csv/",
            {"file": SimpleUploadedFile("batch.csv", csv_content, content_type="text/csv"), "confirm": "false"},
            format="multipart",
        )
        self.assertEqual(csv_preview.status_code, 200)
        self.assertEqual(csv_preview.data["valid_count"], 1)
        self.assertEqual(csv_preview.data["invalid_count"], 1)

        with (
            patch("apps.documents.google_drive_service.GoogleDriveService.get_client") as mock_csv_gc,
            patch("apps.documents.google_drive_service.GoogleDriveService.download_file_by_url") as mock_csv_dl,
            patch("apps.documents.csv_import_service._LOCAL_CSV_EXECUTOR.submit") as mock_submit,
        ):
            from apps.documents.google_drive_service import InvalidDriveURLError

            mock_csv_gc.return_value = MagicMock()

            def _csv_dl_side_effect(url, client=None):
                if "drive.google.com" not in url:
                    raise InvalidDriveURLError("Invalid Drive URL")
                return DriveFilePayload(
                    file_id="1CsvDriveIdAbCdEfGh",
                    filename="csv_person.pdf",
                    mime_type="application/pdf",
                    source_url=url,
                    uploaded_file=SimpleUploadedFile(
                        "csv_person.pdf",
                        _make_pdf_bytes("CSV Person\ncsv@example.com"),
                        content_type="application/pdf",
                    ),
                )

            mock_csv_dl.side_effect = _csv_dl_side_effect
            mock_submit.side_effect = lambda fn, *args: fn(*args)

            csv_confirm = self.client.post(
                f"/api/workspaces/{ws_id}/import/csv/",
                {"file": SimpleUploadedFile("batch.csv", csv_content, content_type="text/csv"), "confirm": "true"},
                format="multipart",
            )
            self.assertEqual(csv_confirm.status_code, 202)
            batch_id = csv_confirm.data["batch"]["id"]
            batch_status_resp = self.client.get(f"/api/import-batches/{batch_id}/")
            self.assertEqual(batch_status_resp.status_code, 200)
            self.assertEqual(batch_status_resp.data["successful_files"], 1)
            self.assertEqual(batch_status_resp.data["failed_files"], 1)

        # 15. Edit candidate information
        patch_resp = self.client.patch(
            f"/api/documents/{alice_doc_id}/",
            {"full_name": "Alice Updated", "location": "London"},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual(patch_resp.data["candidate_name"], "Alice Updated")

        # 17. Retry failed processing
        alice_doc.processing_status = ProcessingStatus.FAILED
        alice_doc.save(update_fields=["processing_status"])
        retry_resp = self.client.post(f"/api/documents/{alice_doc_id}/retry/")
        self.assertEqual(retry_resp.status_code, 202)
        alice_doc.refresh_from_db()
        self.assertEqual(alice_doc.processing_status, ProcessingStatus.COMPLETED)

        # 16. Delete a CV (soft delete & remove vector chunks)
        del_resp = self.client.delete(f"/api/documents/{alice_doc_id}/")
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(CVChunk.objects.filter(document_id=alice_doc_id).count(), 0)


@override_settings(REQUIRE_API_AUTH=False, CELERY_TASK_ALWAYS_EAGER=True, GEMINI_API_KEY="")
class WorkspaceJobDescriptionFlowTests(APITestCase):
    def test_job_description_is_mandatory_on_workspace_creation(self):
        missing = self.client.post(
            "/api/workspaces/",
            {
                "workspace_name": "No JD Workspace",
                "job_title": "Analyst",
                "department": "Operations",
                "status": "active",
            },
            format="json",
        )
        self.assertEqual(missing.status_code, 400)
        self.assertIn("job_description", missing.data)

        blank = self.client.post(
            "/api/workspaces/",
            {
                "workspace_name": "Blank JD Workspace",
                "job_title": "Analyst",
                "department": "Operations",
                "job_description": "   ",
                "status": "active",
            },
            format="json",
        )
        self.assertEqual(blank.status_code, 400)
        self.assertIn("job_description", blank.data)

    def test_create_expands_jd_and_sidebar_edits_drive_sorter_context(self):
        from apps.recruitment_ai.services.jd_analyzer import JDAnalyzerService

        raw_jd = "Lead education programmes, manage budgets and partner teams."
        create_resp = self.client.post(
            "/api/workspaces/",
            {
                "workspace_name": "Programme Manager Intake",
                "job_title": "Programme Manager",
                "department": "Education",
                "job_description": raw_jd,
                "description": "Five-year donor-funded education programme.",
                "status": "active",
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, 201, create_resp.data)
        expanded = create_resp.data["expanded_job_description"]
        self.assertTrue(expanded)
        self.assertGreater(len(expanded), len(raw_jd))
        self.assertIn("Programme Manager", expanded)
        self.assertIn("## Key Responsibilities", expanded)
        self.assertIn("## Screening & Evaluation Focus", expanded)

        workspace = RecruitmentWorkspace.objects.get(pk=create_resp.data["id"])
        self.assertEqual(workspace.job_description, raw_jd)
        self.assertEqual(workspace.expanded_job_description, expanded)

        # JD analysis uses the expanded JD (so the sorter bot gets the richer context)
        analysis = JDAnalyzerService.get_or_analyze(workspace)
        self.assertEqual(analysis.raw_jd_snapshot, expanded)
        old_hash = analysis.jd_hash

        # Sidebar editor saves manual edits to expanded_job_description
        edited_jd = (
            "# Programme Manager\n\n"
            "## Key Responsibilities\n"
            "Manage teacher training, donor reporting, and programme monitoring."
        )
        patch_resp = self.client.patch(
            f"/api/workspaces/{workspace.id}/",
            {"expanded_job_description": edited_jd},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, 200, patch_resp.data)
        self.assertEqual(patch_resp.data["expanded_job_description"], edited_jd)
        self.assertEqual(patch_resp.data["job_description"], raw_jd)

        workspace.refresh_from_db()
        self.assertEqual(workspace.effective_job_description, edited_jd)
        self.assertNotEqual(JDAnalyzerService.compute_jd_hash(workspace), old_hash)

        # Blank manual edits are rejected
        blank_patch = self.client.patch(
            f"/api/workspaces/{workspace.id}/",
            {"expanded_job_description": "   "},
            format="json",
        )
        self.assertEqual(blank_patch.status_code, 400)

        # Regenerate endpoint re-expands from the original inputs
        regen_resp = self.client.post(
            f"/api/workspaces/{workspace.id}/expand-job-description/"
        )
        self.assertEqual(regen_resp.status_code, 200, regen_resp.data)
        self.assertTrue(regen_resp.data["expanded_job_description"])
        self.assertIn("Screening & Evaluation Focus", regen_resp.data["expanded_job_description"])

    @override_settings(GEMINI_API_KEY="mock-key")
    @patch("apps.recruitment_ai.services.gemini_client.GeminiClientService.generate_text")
    def test_expansion_prefers_ai_output_when_gemini_available(self, mock_generate_text):
        from apps.recruitment_ai.services.jd_expansion import JDExpansionService

        ai_text = ("# AI Expanded JD\n\n## Role Overview\n" + "Detailed role context. " * 6).strip()
        mock_generate_text.return_value = GeminiCallResult(
            text=ai_text,
            model_name="gemini-2.5-flash",
            usage_dict={"total_tokens": 100},
        )
        workspace = RecruitmentWorkspace.objects.create(
            workspace_name="AI Expansion Workspace",
            job_title="Data Analyst",
            department="Analytics",
            job_description="Analyze data and build dashboards.",
        )
        expanded = JDExpansionService.expand(workspace, save=True)
        self.assertEqual(expanded, ai_text)
        workspace.refresh_from_db()
        self.assertEqual(workspace.expanded_job_description, ai_text)
