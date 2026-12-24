"""Secure file validation, magic-byte inspection, and ephemeral temp storage."""

from dataclasses import dataclass
import io
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Dict, Optional, Tuple
import uuid

import fitz
from PIL import Image, UnidentifiedImageError

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "application/pdf",
}

SUSPICIOUS_PDF_TOKENS = (
    b"/JavaScript",
    b"/JS",
    b"/Launch",
    b"/RichMedia",
)


class FileValidationError(ValueError):
    """Raised when an uploaded document fails security or format validation."""


@dataclass
class TempDocumentRecord:
    document_id: str
    file_path: Path
    filename: str
    content_type: str
    file_size_bytes: int
    page_count: int
    created_at: float


class EphemeralDocumentStore:
    """Stores uploaded bills only in isolated temporary files with automatic TTL deletion."""

    def __init__(self, ttl_seconds: int = 900) -> None:
        self.ttl_seconds = ttl_seconds
        self.base_dir = Path(tempfile.gettempdir()) / "solariq_pwa_uploads"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._records: Dict[str, TempDocumentRecord] = {}

    def cleanup_expired(self) -> int:
        now = time.time()
        expired_ids = [
            doc_id
            for doc_id, rec in self._records.items()
            if (now - rec.created_at) > self.ttl_seconds or not rec.file_path.exists()
        ]
        for doc_id in expired_ids:
            self.delete(doc_id)

        # Also sweep any orphan files in temp directory older than TTL
        if self.base_dir.exists():
            for path in self.base_dir.glob("*"):
                try:
                    if path.is_file() and (now - path.stat().st_mtime) > self.ttl_seconds:
                        path.unlink(missing_ok=True)
                except OSError:
                    pass
        return len(expired_ids)

    def save(
        self,
        raw_bytes: bytes,
        filename: str,
        declared_content_type: Optional[str],
        max_bytes: int,
    ) -> TempDocumentRecord:
        self.cleanup_expired()
        canonical_mime, ext, page_count = validate_uploaded_bytes(
            raw_bytes=raw_bytes,
            filename=filename,
            declared_content_type=declared_content_type,
            max_bytes=max_bytes,
        )
        doc_id = uuid.uuid4().hex
        self.base_dir.mkdir(parents=True, exist_ok=True)
        safe_path = self.base_dir / f"{doc_id}{ext}"
        safe_path.write_bytes(raw_bytes)
        record = TempDocumentRecord(
            document_id=doc_id,
            file_path=safe_path,
            filename=_sanitize_filename(filename),
            content_type=canonical_mime,
            file_size_bytes=len(raw_bytes),
            page_count=page_count,
            created_at=time.time(),
        )
        self._records[doc_id] = record
        return record

    def get(self, document_id: str) -> Optional[TempDocumentRecord]:
        self.cleanup_expired()
        if not re.fullmatch(r"[a-f0-9]{32}", document_id):
            return None
        rec = self._records.get(document_id)
        if rec and rec.file_path.exists():
            return rec
        return None

    def delete(self, document_id: str) -> None:
        rec = self._records.pop(document_id, None)
        if rec and rec.file_path.exists():
            try:
                rec.file_path.unlink(missing_ok=True)
            except OSError:
                pass


def _sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "electricity-bill")
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:100] or "electricity-bill"


def detect_magic_mime(raw_bytes: bytes) -> Optional[str]:
    if raw_bytes.startswith(b"%PDF-"):
        return "application/pdf"
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_uploaded_bytes(
    raw_bytes: bytes,
    filename: str,
    declared_content_type: Optional[str],
    max_bytes: int,
) -> Tuple[str, str, int]:
    """Validate file size, extension, magic bytes, MIME type, and structural integrity."""
    if not raw_bytes:
        raise FileValidationError("Uploaded file is empty.")
    if len(raw_bytes) > max_bytes:
        max_mb = round(max_bytes / (1024 * 1024), 1)
        raise FileValidationError(f"File exceeds the maximum allowed size of {max_mb} MB.")

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise FileValidationError(
            "Unsupported file type. Please upload JPG, JPEG, PNG, WEBP, or PDF."
        )

    if declared_content_type:
        norm_mime = declared_content_type.split(";")[0].strip().lower()
        if norm_mime and norm_mime != "application/octet-stream" and norm_mime not in ALLOWED_MIME_TYPES:
            raise FileValidationError(f"Unsupported MIME type: {norm_mime}.")

    magic_mime = detect_magic_mime(raw_bytes)
    if not magic_mime:
        raise FileValidationError(
            "File signature does not match a valid JPG, PNG, WEBP, or PDF document."
        )

    # Verify extension matches detected content
    if ext == ".pdf" and magic_mime != "application/pdf":
        raise FileValidationError("File extension is .pdf, but file contents are not a valid PDF.")
    if ext != ".pdf" and magic_mime == "application/pdf":
        raise FileValidationError("File contents are PDF, but filename does not end in .pdf.")

    if magic_mime == "application/pdf":
        return _validate_pdf_bytes(raw_bytes)

    return _validate_image_bytes(raw_bytes, magic_mime)


def _validate_pdf_bytes(raw_bytes: bytes) -> Tuple[str, str, int]:
    for token in SUSPICIOUS_PDF_TOKENS:
        if token in raw_bytes:
            raise FileValidationError(
                "PDF contains embedded active scripting or launch actions and was rejected for security."
            )
    try:
        with fitz.open(stream=raw_bytes, filetype="pdf") as doc:
            if doc.is_encrypted:
                raise FileValidationError(
                    "Password-protected PDFs cannot be processed automatically. Please upload an unlocked PDF or image."
                )
            page_count = doc.page_count
            if page_count < 1:
                raise FileValidationError("PDF contains zero pages.")
            if page_count > 12:
                raise FileValidationError("PDF exceeds the 12-page processing limit for electricity bills.")
            # Access first page to confirm readable structure
            _ = doc.load_page(0).rect
    except FileValidationError:
        raise
    except Exception as exc:
        raise FileValidationError("Corrupted or unreadable PDF document.") from exc

    return "application/pdf", ".pdf", page_count


def _validate_image_bytes(raw_bytes: bytes, magic_mime: str) -> Tuple[str, str, int]:
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img2:
            width, height = img2.size
            if width < 50 or height < 50:
                raise FileValidationError("Image resolution is too small for OCR extraction.")
            if width * height > 45_000_000:
                raise FileValidationError("Image pixel dimensions exceed safe processing limits.")
    except FileValidationError:
        raise
    except (UnidentifiedImageError, OSError, Exception) as exc:
        raise FileValidationError("Corrupted or unreadable image file.") from exc

    ext_map = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }
    return magic_mime, ext_map[magic_mime], 1
