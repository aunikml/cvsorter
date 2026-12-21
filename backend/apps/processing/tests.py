"""Unit tests for text extraction, normalization, Markdown conversion, and OpenAPI schema."""

import tempfile
from pathlib import Path

import docx
import pymupdf
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from apps.processing.extractors import DocumentExtractor
from apps.processing.markdown_converter import convert_to_markdown, normalize_text


class DocumentExtractorTests(SimpleTestCase):
    def test_extracts_text_from_real_pdf_and_docx(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "sample_cv.pdf"
            pdf = pymupdf.open()
            page = pdf.new_page()
            page.insert_text((72, 72), "John Smith\nTechnical Skills\nPython, PostgreSQL")
            pdf.save(str(pdf_path))
            pdf.close()

            pdf_res = DocumentExtractor.extract(pdf_path, "pdf")
            self.assertEqual(pdf_res.method, "pymupdf")
            self.assertEqual(pdf_res.page_count, 1)
            self.assertIn("John Smith", pdf_res.text)

            docx_path = Path(tmpdir) / "sample_cv.docx"
            doc = docx.Document()
            doc.add_paragraph("Maria Garcia")
            doc.add_paragraph("Education")
            doc.add_paragraph("M.Sc. Data Science")
            doc.save(str(docx_path))

            docx_res = DocumentExtractor.extract(docx_path, "docx")
            self.assertEqual(docx_res.method, "python-docx")
            self.assertIn("Maria Garcia", docx_res.text)
            self.assertIn("M.Sc. Data Science", docx_res.text)


class MarkdownConverterTests(SimpleTestCase):
    def test_normalize_text_cleans_whitespace_and_control_chars(self):
        raw = "Alice   Smith\r\n\x00\r\n\r\n\r\nSummary\t\tLine"
        cleaned = normalize_text(raw)
        self.assertEqual(cleaned, "Alice Smith\n\nSummary Line")

    def test_convert_to_markdown_extracts_sections_and_contact(self):
        raw = (
            "Jane Doe\n"
            "jane.doe@example.com | +1 555-234-5678\n\n"
            "Professional Summary\n"
            "Senior backend engineer with 7 years of Python and Django experience.\n\n"
            "Technical Skills\n"
            "Python, Django, PostgreSQL, Celery, Redis\n\n"
            "Education\n"
            "• B.Sc. Computer Science\n"
        )
        parsed = convert_to_markdown(raw)
        self.assertEqual(parsed.full_name, "Jane Doe")
        self.assertEqual(parsed.email, "jane.doe@example.com")
        self.assertIn("# Jane Doe", parsed.markdown_content)
        self.assertIn("## Professional Summary", parsed.markdown_content)
        self.assertIn("## Technical Skills", parsed.markdown_content)
        self.assertIn("Python", parsed.skills)
        self.assertIn("PostgreSQL", parsed.skills)
        self.assertEqual(parsed.education_entries, ["B.Sc. Computer Science"])

    def test_skips_page_marker_and_extracts_name_from_cv_header(self):
        raw = (
            "(Page 2 of 2)\n"
            "Curriculum Vitae\n"
            "Of\n"
            "Md. Kamruzzaman Chowdhury\n"
            "E-Mail: test@example.com\n"
            "Objective:\n"
            "Seeking growth.\n"
            "Computer Skill : MS Word, Excel\n"
            "Experience (a) Sales Manager\n"
        )
        parsed = convert_to_markdown(raw)
        self.assertEqual(parsed.full_name, "Md. Kamruzzaman Chowdhury")
        self.assertIn("Technical Skills", parsed.sections)
        self.assertIn("Professional Experience", parsed.sections)
        self.assertNotIn("(Page 2 of 2)", parsed.markdown_content)


class OpenAPISchemaTests(SimpleTestCase):
    @override_settings(REQUIRE_API_AUTH=False)
    def test_openapi_schema_renders_phase1_and_phase2_routes(self):
        client = APIClient()
        response = client.get("/api/schema/")
        self.assertEqual(response.status_code, 200)
        expected_paths = [
            b"/api/workspaces/",
            b"/api/workspaces/{workspace_id}/upload/single/",
            b"/api/workspaces/{workspace_id}/upload/bulk/",
            b"/api/workspaces/{workspace_id}/import/google-drive/file/",
            b"/api/workspaces/{workspace_id}/import/google-drive/folder/",
            b"/api/workspaces/{workspace_id}/import/csv/",
            b"/api/workspaces/{workspace_id}/documents/",
            b"/api/documents/{id}/",
            b"/api/documents/{id}/retry/",
            b"/api/documents/{id}/reprocess/",
            b"/api/documents/{id}/markdown/",
            b"/api/documents/{id}/processing-status/",
            b"/api/import-batches/{id}/",
            b"/api/candidates/",
            b"/api/dashboard/statistics/",
            b"/api/recruitment-ai/workspaces/{workspace_id}/analyze-jd/",
            b"/api/recruitment-ai/workspaces/{workspace_id}/cohort-summary/",
            b"/api/recruitment-ai/workspaces/{workspace_id}/conversations/",
            b"/api/recruitment-ai/conversations/{id}/message/",
            b"/api/recruitment-ai/results/{id}/",
            b"/api/recruitment-ai/candidates/{id}/assessment/",
            b"/api/recruitment-ai/candidates/{id}/jd-fit/",
            b"/api/recruitment-ai/candidates/{id}/ask/",
            b"/api/recruitment-ai/candidates/compare/",
        ]
        for expected in expected_paths:
            self.assertIn(expected, response.content)
