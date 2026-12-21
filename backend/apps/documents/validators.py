"""Security-focused validation for uploaded CV files (extension, size, and content)."""

import io
import zipfile
from pathlib import Path

import filetype
from django.conf import settings
from django.core.files.uploadedfile import UploadedFile


class DocumentValidationError(Exception):
    """Raised when an uploaded CV fails security, type, or size checks."""


def sanitize_filename(raw_name: str) -> str:
    """Strip directory traversal components and normalize display filename."""
    cleaned = Path(raw_name or "").name.strip()
    if not cleaned:
        raise DocumentValidationError("Uploaded file has an empty or invalid filename.")
    if "\x00" in cleaned:
        raise DocumentValidationError("Filename contains null bytes.")
    return cleaned[:255]


def validate_uploaded_cv(uploaded_file: UploadedFile) -> tuple[str, str]:
    """
    Validate extension, file size, and binary signature/structure for PDF and DOCX files.

    Returns:
        tuple[str, str]: Normalized file_type ('pdf' or 'docx') and detected MIME type.
    """
    filename = sanitize_filename(uploaded_file.name)
    ext = Path(filename).suffix.lower()

    allowed_exts = getattr(settings, "ALLOWED_CV_EXTENSIONS", {".pdf", ".docx"})
    if ext not in allowed_exts:
        raise DocumentValidationError(
            f"Unsupported file extension '{ext}'. Only PDF and DOCX files are allowed."
        )

    size = uploaded_file.size or 0
    max_bytes = getattr(settings, "MAX_UPLOAD_FILE_SIZE_BYTES", 10 * 1024 * 1024)
    if size <= 0:
        raise DocumentValidationError("Uploaded file is empty.")
    if size > max_bytes:
        max_mb = getattr(settings, "MAX_UPLOAD_FILE_SIZE_MB", 10)
        raise DocumentValidationError(
            f"File exceeds maximum allowed size of {max_mb} MB."
        )

    # Read file header / bytes safely for magic-signature inspection
    uploaded_file.seek(0)
    header = uploaded_file.read(8192)
    uploaded_file.seek(0)

    if ext == ".pdf":
        if not header.lstrip(b"\xef\xbb\xbf\r\n\t ").startswith(b"%PDF-"):
            raise DocumentValidationError(
                "Invalid PDF signature. File contents do not match a valid PDF document."
            )
        kind = filetype.guess(header)
        mime_type = kind.mime if kind else "application/pdf"
        if mime_type != "application/pdf":
            raise DocumentValidationError(
                f"Detected MIME type '{mime_type}' is not valid for a PDF document."
            )
        return "pdf", "application/pdf"

    # DOCX validation: must be a valid ZIP archive containing OOXML Word structure
    if not header.startswith(b"PK\x03\x04"):
        raise DocumentValidationError(
            "Invalid DOCX signature. File is not a valid OOXML archive."
        )

    uploaded_file.seek(0)
    raw_bytes = uploaded_file.read()
    uploaded_file.seek(0)

    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            names = set(zf.namelist())
            if "[Content_Types].xml" not in names or not any(
                name.startswith("word/document.xml") for name in names
            ):
                raise DocumentValidationError(
                    "Invalid DOCX archive: missing required Word document XML entries."
                )
            # Guard against extreme zip-bomb decompression ratios
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > max_bytes * 10:
                raise DocumentValidationError(
                    "DOCX uncompressed content exceeds safe processing threshold."
                )
    except zipfile.BadZipFile as exc:
        raise DocumentValidationError("Corrupted DOCX archive.") from exc

    return (
        "docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
