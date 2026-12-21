"""Document text extraction services (PyMuPDF, python-docx, and OCR foundation)."""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import docx
import pymupdf
import pytesseract
from django.conf import settings
from PIL import Image

from apps.processing.models import ExtractionMethod

logger = logging.getLogger(__name__)


@dataclass
class ExtractionResult:
    text: str
    method: str
    page_count: int
    used_ocr: bool = False
    page_details: list[dict[str, Any]] = field(default_factory=list)


class ExtractionError(Exception):
    """Raised when text cannot be extracted from a CV document."""


class OCRFoundation:
    """Foundation for OCR extraction on scanned PDFs or image-based pages."""

    @staticmethod
    def is_available() -> bool:
        cmd = getattr(settings, "TESSERACT_CMD", "")
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd
        try:
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            return False

    @staticmethod
    def extract_text_from_pdf(file_path: Path) -> tuple[str, list[dict[str, Any]]]:
        """Render PDF pages to images via PyMuPDF and run Tesseract OCR."""
        cmd = getattr(settings, "TESSERACT_CMD", "")
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd

        text_parts: list[str] = []
        page_details: list[dict[str, Any]] = []
        with pymupdf.open(file_path) as doc:
            for page_index, page in enumerate(doc):
                pix = page.get_pixmap(dpi=200)
                mode = "RGBA" if pix.alpha else "RGB"
                image = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
                page_text = pytesseract.image_to_string(image).strip()
                if page_text:
                    text_parts.append(page_text)
                page_details.append(
                    {
                        "page": page_index + 1,
                        "chars": len(page_text),
                        "used_ocr": True,
                    }
                )
                logger.debug("OCR processed page %d of %s", page_index + 1, file_path.name)
        return "\n\n".join(text_parts), page_details


class DocumentExtractor:
    """Extracts plain text and page-level metadata from PDF and DOCX CV files."""

    MIN_NATIVE_PDF_CHARS = 40

    @classmethod
    def extract(cls, file_path: Path, file_type: str) -> ExtractionResult:
        if file_type == "pdf":
            return cls._extract_pdf(file_path)
        if file_type == "docx":
            return cls._extract_docx(file_path)
        raise ExtractionError(f"Unsupported file type for extraction: {file_type}")

    @classmethod
    def _extract_pdf(cls, file_path: Path) -> ExtractionResult:
        try:
            pages_text: list[str] = []
            page_details: list[dict[str, Any]] = []
            with pymupdf.open(file_path) as pdf_doc:
                page_count = len(pdf_doc)
                for idx, page in enumerate(pdf_doc):
                    page_text = page.get_text("text", sort=True).strip()
                    if page_text:
                        pages_text.append(page_text)
                    page_details.append(
                        {
                            "page": idx + 1,
                            "chars": len(page_text),
                            "used_ocr": False,
                        }
                    )
            combined = "\n\n".join(pages_text)

            # Fallback to OCR foundation when a PDF appears to be scanned/image-only
            if len(combined.strip()) < cls.MIN_NATIVE_PDF_CHARS and page_count > 0:
                if OCRFoundation.is_available():
                    logger.info(
                        "PDF %s has minimal selectable text; invoking OCR foundation.",
                        file_path.name,
                    )
                    ocr_text, ocr_pages = OCRFoundation.extract_text_from_pdf(file_path)
                    if ocr_text.strip():
                        return ExtractionResult(
                            text=ocr_text,
                            method=ExtractionMethod.OCR_TESSERACT,
                            page_count=page_count,
                            used_ocr=True,
                            page_details=ocr_pages,
                        )
                else:
                    logger.warning(
                        "PDF %s appears scanned, but Tesseract OCR binary is unavailable.",
                        file_path.name,
                    )

            return ExtractionResult(
                text=combined,
                method=ExtractionMethod.PYMUPDF,
                page_count=page_count,
                used_ocr=False,
                page_details=page_details,
            )
        except Exception as exc:
            raise ExtractionError(f"Failed to extract text from PDF: {exc}") from exc

    @classmethod
    def _extract_docx(cls, file_path: Path) -> ExtractionResult:
        try:
            document = docx.Document(str(file_path))
            parts: list[str] = []

            for paragraph in document.paragraphs:
                text = paragraph.text.strip()
                if text:
                    parts.append(text)

            for table in document.tables:
                for row in table.rows:
                    row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if row_cells:
                        parts.append(" | ".join(row_cells))

            combined = "\n".join(parts)
            return ExtractionResult(
                text=combined,
                method=ExtractionMethod.PYTHON_DOCX,
                page_count=1,
                used_ocr=False,
                page_details=[{"page": 1, "chars": len(combined), "used_ocr": False}],
            )
        except Exception as exc:
            raise ExtractionError(f"Failed to extract text from DOCX: {exc}") from exc
