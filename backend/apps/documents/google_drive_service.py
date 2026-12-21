"""Google Drive API v3 integration for individual files, folders, and CSV imports."""

import io
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile

logger = logging.getLogger(__name__)

DRIVE_FILE_PATTERNS = [
    re.compile(r"/file/d/([A-Za-z0-9_-]{10,})"),
    re.compile(r"/document/d/([A-Za-z0-9_-]{10,})"),
    re.compile(r"/uc\?.*id=([A-Za-z0-9_-]{10,})"),
]
DRIVE_FOLDER_PATTERNS = [
    re.compile(r"/folders/([A-Za-z0-9_-]{10,})"),
]

SUPPORTED_DRIVE_MIMES = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}
GOOGLE_DOC_MIME = "application/vnd.google-apps.document"
GOOGLE_FOLDER_MIME = "application/vnd.google-apps.folder"


class GoogleDriveError(Exception):
    """Base error for Google Drive URL parsing, auth, permissions, or downloads."""


class InvalidDriveURLError(GoogleDriveError):
    """Raised when a provided Google Drive URL cannot be parsed."""


class DriveConfigurationError(GoogleDriveError):
    """Raised when Google Drive authentication credentials are missing or invalid."""


class DriveAccessDeniedError(GoogleDriveError):
    """Raised when the configured Google account lacks permission for the file/folder."""


class DriveNotFoundError(GoogleDriveError):
    """Raised when the Drive file/folder does not exist or was deleted/trashed."""


class UnsupportedDriveFileError(GoogleDriveError):
    """Raised when a Drive file is not a supported CV format (PDF/DOCX)."""


@dataclass
class DriveFilePayload:
    file_id: str
    filename: str
    mime_type: str
    source_url: str
    uploaded_file: SimpleUploadedFile


def extract_drive_file_id(url: str) -> str:
    """Extract and validate a Google Drive file ID from common Drive URL formats."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise InvalidDriveURLError("Google Drive URL is empty.")

    parsed = urlparse(cleaned)
    if not parsed.scheme or "google.com" not in (parsed.netloc or "").lower():
        raise InvalidDriveURLError("URL must be a valid Google Drive link (drive.google.com).")

    if "/folders/" in parsed.path:
        raise InvalidDriveURLError(
            "Provided URL points to a Google Drive folder, not an individual file."
        )

    for pattern in DRIVE_FILE_PATTERNS:
        match = pattern.search(cleaned)
        if match:
            return match.group(1)

    query_id = parse_qs(parsed.query).get("id", [])
    if query_id and re.match(r"^[A-Za-z0-9_-]{10,}$", query_id[0]):
        return query_id[0]

    raise InvalidDriveURLError(
        "Could not extract a valid Google Drive file ID from the provided URL."
    )


def extract_drive_folder_id(url: str) -> str:
    """Extract and validate a Google Drive folder ID from a Drive folder URL."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise InvalidDriveURLError("Google Drive folder URL is empty.")

    parsed = urlparse(cleaned)
    if not parsed.scheme or "google.com" not in (parsed.netloc or "").lower():
        raise InvalidDriveURLError("URL must be a valid Google Drive folder link.")

    for pattern in DRIVE_FOLDER_PATTERNS:
        match = pattern.search(cleaned)
        if match:
            return match.group(1)

    query_id = parse_qs(parsed.query).get("id", [])
    if query_id and "/folders" in parsed.path and re.match(r"^[A-Za-z0-9_-]{10,}$", query_id[0]):
        return query_id[0]

    raise InvalidDriveURLError(
        "Could not extract a valid Google Drive folder ID from the provided URL."
    )


def _translate_http_error(exc: Exception, target_label: str) -> GoogleDriveError:
    status_code = getattr(getattr(exc, "resp", None), "status", None)
    if status_code in (401, 403):
        return DriveAccessDeniedError(
            f"Permission denied accessing Google Drive {target_label}. "
            "Ensure the configured Google account has at least Viewer access."
        )
    if status_code == 404:
        return DriveNotFoundError(
            f"Google Drive {target_label} was not found or may have been deleted."
        )
    return GoogleDriveError(f"Google Drive API error for {target_label}: {exc}")


class GoogleDriveService:
    """Authenticates with Google Drive API v3 and downloads files/folders safely."""

    @staticmethod
    def _build_credentials():
        auth_mode = getattr(settings, "GOOGLE_DRIVE_AUTH_MODE", "service_account")
        scopes = getattr(
            settings,
            "GOOGLE_DRIVE_SCOPES",
            ["https://www.googleapis.com/auth/drive.readonly"],
        )

        if auth_mode == "service_account":
            sa_file = getattr(settings, "GOOGLE_SERVICE_ACCOUNT_FILE", "")
            if not sa_file:
                raise DriveConfigurationError(
                    "GOOGLE_SERVICE_ACCOUNT_FILE is not configured on the backend."
                )
            sa_path = Path(sa_file)
            if not sa_path.exists():
                raise DriveConfigurationError(
                    "Configured GOOGLE_SERVICE_ACCOUNT_FILE does not exist on the server."
                )
            from google.oauth2 import service_account

            return service_account.Credentials.from_service_account_file(
                str(sa_path),
                scopes=scopes,
            )

        if auth_mode == "oauth":
            token_file = getattr(settings, "GOOGLE_DRIVE_OAUTH_TOKEN_FILE", "")
            client_id = getattr(settings, "GOOGLE_CLIENT_ID", "")
            client_secret = getattr(settings, "GOOGLE_CLIENT_SECRET", "")
            if not token_file or not Path(token_file).exists():
                raise DriveConfigurationError(
                    "Google Drive OAuth token file is not configured or not authorized yet."
                )
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials

            token_data = json.loads(Path(token_file).read_text(encoding="utf-8"))
            creds = Credentials.from_authorized_user_info(token_data, scopes=scopes)
            if not creds.valid and creds.expired and creds.refresh_token:
                if client_id and client_secret and not creds.client_id:
                    creds._client_id = client_id
                    creds._client_secret = client_secret
                creds.refresh(Request())
                Path(token_file).write_text(creds.to_json(), encoding="utf-8")
            if not creds.valid:
                raise DriveConfigurationError("Google Drive OAuth credentials are invalid or expired.")
            return creds

        raise DriveConfigurationError(
            f"Unsupported GOOGLE_DRIVE_AUTH_MODE '{auth_mode}'. Use 'service_account' or 'oauth'."
        )

    @classmethod
    def get_client(cls):
        """Return an authenticated Google Drive v3 resource."""
        from googleapiclient.discovery import build

        creds = cls._build_credentials()
        return build("drive", "v3", credentials=creds, cache_discovery=False)

    @classmethod
    def is_configured(cls) -> bool:
        auth_mode = getattr(settings, "GOOGLE_DRIVE_AUTH_MODE", "service_account")
        if auth_mode == "service_account":
            sa_file = getattr(settings, "GOOGLE_SERVICE_ACCOUNT_FILE", "")
            return bool(sa_file and Path(sa_file).exists())
        if auth_mode == "oauth":
            token_file = getattr(settings, "GOOGLE_DRIVE_OAUTH_TOKEN_FILE", "")
            return bool(token_file and Path(token_file).exists())
        return False

    @classmethod
    def download_file_by_url(cls, drive_url: str, client=None) -> DriveFilePayload:
        """Validate URL, verify access/metadata, and download a single CV from Drive."""
        file_id = extract_drive_file_id(drive_url)
        service = client or cls.get_client()
        return cls.download_file_by_id(file_id=file_id, source_url=drive_url, client=service)

    @classmethod
    def download_file_by_id(
        cls,
        file_id: str,
        source_url: str = "",
        client=None,
    ) -> DriveFilePayload:
        from googleapiclient.http import MediaIoBaseDownload

        service = client or cls.get_client()
        try:
            meta = (
                service.files()
                .get(
                    fileId=file_id,
                    fields="id, name, mimeType, size, trashed",
                    supportsAllDrives=True,
                )
                .execute()
            )
        except Exception as exc:
            raise _translate_http_error(exc, f"file '{file_id}'") from exc

        if meta.get("trashed"):
            raise DriveNotFoundError(
                f"Google Drive file '{meta.get('name', file_id)}' is in the trash."
            )

        name = meta.get("name") or f"{file_id}.pdf"
        mime_type = meta.get("mimeType") or ""

        # Support exporting native Google Docs as PDF or rejecting unsupported formats
        is_google_doc = mime_type == GOOGLE_DOC_MIME
        ext = SUPPORTED_DRIVE_MIMES.get(mime_type)
        if not ext and not is_google_doc:
            # Also check filename extension fallback when Drive reports generic octet-stream
            lower_name = name.lower()
            if lower_name.endswith(".pdf") and mime_type == "application/octet-stream":
                ext = ".pdf"
                mime_type = "application/pdf"
            elif lower_name.endswith(".docx") and mime_type == "application/octet-stream":
                ext = ".docx"
                mime_type = (
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                )
            else:
                raise UnsupportedDriveFileError(
                    f"File '{name}' has unsupported MIME type '{mime_type}'. Only PDF and DOCX are supported."
                )

        if is_google_doc:
            export_mime = "application/pdf"
            if not name.lower().endswith(".pdf"):
                name = f"{name}.pdf"
            request = service.files().export_media(fileId=file_id, mimeType=export_mime)
            final_mime = export_mime
        else:
            if not name.lower().endswith(ext):
                name = f"{name}{ext}"
            request = service.files().get_media(fileId=file_id, supportsAllDrives=True)
            final_mime = mime_type

        buffer = io.BytesIO()
        downloader = MediaIoBaseDownload(buffer, request)
        try:
            done = False
            while not done:
                _, done = downloader.next_chunk()
        except Exception as exc:
            raise GoogleDriveError(f"Failed downloading '{name}' from Google Drive: {exc}") from exc

        content = buffer.getvalue()
        uploaded = SimpleUploadedFile(name=name, content=content, content_type=final_mime)
        return DriveFilePayload(
            file_id=file_id,
            filename=name,
            mime_type=final_mime,
            source_url=source_url or f"https://drive.google.com/file/d/{file_id}/view",
            uploaded_file=uploaded,
        )

    @classmethod
    def list_folder_files(
        cls,
        folder_url: str,
        include_nested: bool = False,
        client=None,
    ) -> tuple[str, list[dict[str, Any]], list[dict[str, str]]]:
        """
        Verify folder access and list supported files (with pagination) and unsupported files.

        Returns:
            tuple: (folder_id, supported_file_metas, unsupported_file_reports)
        """
        folder_id = extract_drive_folder_id(folder_url)
        service = client or cls.get_client()

        try:
            folder_meta = (
                service.files()
                .get(
                    fileId=folder_id,
                    fields="id, name, mimeType, trashed",
                    supportsAllDrives=True,
                )
                .execute()
            )
        except Exception as exc:
            raise _translate_http_error(exc, f"folder '{folder_id}'") from exc

        if folder_meta.get("trashed"):
            raise DriveNotFoundError("Google Drive folder is in the trash.")
        if folder_meta.get("mimeType") != GOOGLE_FOLDER_MIME:
            raise InvalidDriveURLError("Provided Google Drive ID does not belong to a folder.")

        supported: list[dict[str, Any]] = []
        unsupported: list[dict[str, str]] = []
        visited_folders: set[str] = set()

        def _scan_folder(current_folder_id: str) -> None:
            if current_folder_id in visited_folders:
                return
            visited_folders.add(current_folder_id)

            page_token = None
            while True:
                try:
                    resp = (
                        service.files()
                        .list(
                            q=f"'{current_folder_id}' in parents and trashed = false",
                            fields="nextPageToken, files(id, name, mimeType, size)",
                            pageSize=100,
                            pageToken=page_token,
                            supportsAllDrives=True,
                            includeItemsFromAllDrives=True,
                        )
                        .execute()
                    )
                except Exception as exc:
                    raise _translate_http_error(
                        exc, f"folder contents '{current_folder_id}'"
                    ) from exc

                for item in resp.get("files", []):
                    mime = item.get("mimeType") or ""
                    item_name = item.get("name") or item.get("id", "unknown")
                    if mime == GOOGLE_FOLDER_MIME:
                        if include_nested:
                            _scan_folder(item["id"])
                        continue

                    is_supported = (
                        mime in SUPPORTED_DRIVE_MIMES
                        or mime == GOOGLE_DOC_MIME
                        or (
                            mime == "application/octet-stream"
                            and item_name.lower().endswith((".pdf", ".docx"))
                        )
                    )
                    if is_supported:
                        supported.append(item)
                    else:
                        unsupported.append(
                            {
                                "file_id": item.get("id", ""),
                                "filename": item_name,
                                "mime_type": mime,
                                "reason": f"Unsupported MIME type '{mime}'.",
                            }
                        )

                page_token = resp.get("nextPageToken")
                if not page_token:
                    break

        _scan_folder(folder_id)
        return folder_id, supported, unsupported
