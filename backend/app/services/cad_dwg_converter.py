"""Secure CAD/architectural upload validation, ephemeral storage, and replaceable DWG converter."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from typing import Dict, Optional, Tuple
import uuid
import xml.etree.ElementTree as ET

import ezdxf
import fitz

from app.schemas.cad import DrawingFormat
from app.services.file_security import (
    FileValidationError,
    _validate_image_bytes,
    _validate_pdf_bytes,
    detect_magic_mime,
)

CAD_ALLOWED_EXTENSIONS: Dict[str, DrawingFormat] = {
    ".dxf": "dxf",
    ".dwg": "dwg",
    ".pdf": "pdf",
    ".svg": "svg",
    ".png": "png",
    ".jpg": "jpg",
    ".jpeg": "jpeg",
    ".webp": "webp",
}


class DwgConversionUnavailableError(RuntimeError):
    """Raised when a DWG file is uploaded without an external DWG->DXF converter installed."""


class DwgConverterProvider(ABC):
    """Replaceable interface for DWG -> DXF conversion pipelines."""

    name: str

    @abstractmethod
    def is_available(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def convert_to_dxf(self, dwg_path: Path, out_dir: Path) -> Path:
        raise NotImplementedError


class CliDwgConverter(DwgConverterProvider):
    """Supports LibreDWG (dwg2dxf), ODAFileConverter, or custom CAD_CONVERTER_CMD."""

    name = "cli-dwg-converter"

    def __init__(self) -> None:
        self.custom_cmd = os.getenv("CAD_CONVERTER_CMD", "").strip()
        self.dwg2dxf_bin = shutil.which("dwg2dxf")
        self.oda_bin = shutil.which("ODAFileConverter") or shutil.which("TeighaFileConverter")

    def is_available(self) -> bool:
        return bool(self.custom_cmd or self.dwg2dxf_bin or self.oda_bin)

    def convert_to_dxf(self, dwg_path: Path, out_dir: Path) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        out_dxf = out_dir / f"{dwg_path.stem}.dxf"

        if self.dwg2dxf_bin:
            proc = subprocess.run(
                [self.dwg2dxf_bin, "-o", str(out_dxf), str(dwg_path)],
                capture_output=True,
                text=True,
                timeout=45,
                check=False,
            )
            if proc.returncode == 0 and out_dxf.exists():
                return out_dxf
            raise RuntimeError(f"dwg2dxf conversion failed: {proc.stderr[:240]}")

        if self.oda_bin:
            in_dir = dwg_path.parent
            proc = subprocess.run(
                [self.oda_bin, str(in_dir), str(out_dir), "ACAD2018", "DXF", "0", "1", dwg_path.name],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            if proc.returncode == 0 and out_dxf.exists():
                return out_dxf
            raise RuntimeError(f"ODAFileConverter conversion failed: {proc.stderr[:240]}")

        if self.custom_cmd:
            cmd = self.custom_cmd.replace("{input}", str(dwg_path)).replace("{output}", str(out_dxf))
            proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60, check=False)
            if proc.returncode == 0 and out_dxf.exists():
                return out_dxf
            raise RuntimeError(f"Configured DWG converter failed: {proc.stderr[:240]}")

        raise DwgConversionUnavailableError(
            "Native binary .dwg conversion requires an external converter (LibreDWG 'dwg2dxf' or ODAFileConverter) "
            "on the backend server, which is not currently installed. Please export your drawing as DXF or vector PDF "
            "from AutoCAD / LibreCAD / DraftSight and upload again."
        )


def get_dwg_converter() -> DwgConverterProvider:
    return CliDwgConverter()


@dataclass
class CadDocumentRecord:
    plan_id: str
    file_path: Path
    filename: str
    source_format: DrawingFormat
    file_size_bytes: int
    page_count: int
    created_at: float


class EphemeralCadStore:
    """Ephemeral temporary storage for uploaded architectural plans with automatic TTL cleanup."""

    def __init__(self, ttl_seconds: int = 1800) -> None:
        self.ttl_seconds = ttl_seconds
        self.base_dir = Path(tempfile.gettempdir()) / "solariq_pwa_cad_uploads"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._records: Dict[str, CadDocumentRecord] = {}

    def cleanup_expired(self) -> None:
        now = time.time()
        expired = [
            pid
            for pid, rec in self._records.items()
            if (now - rec.created_at) > self.ttl_seconds or not rec.file_path.exists()
        ]
        for pid in expired:
            self.delete(pid)
        if self.base_dir.exists():
            for path in self.base_dir.glob("*"):
                try:
                    if path.is_file() and (now - path.stat().st_mtime) > self.ttl_seconds:
                        path.unlink(missing_ok=True)
                except OSError:
                    pass

    def save(self, raw_bytes: bytes, filename: str, max_bytes: int) -> CadDocumentRecord:
        self.cleanup_expired()
        fmt, ext, page_count = validate_cad_upload(raw_bytes, filename, max_bytes)
        plan_id = uuid.uuid4().hex
        self.base_dir.mkdir(parents=True, exist_ok=True)
        safe_path = self.base_dir / f"{plan_id}{ext}"
        safe_path.write_bytes(raw_bytes)
        clean_name = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(filename or "rooftop-plan"))[:120]
        rec = CadDocumentRecord(
            plan_id=plan_id,
            file_path=safe_path,
            filename=clean_name or "rooftop-plan",
            source_format=fmt,
            file_size_bytes=len(raw_bytes),
            page_count=page_count,
            created_at=time.time(),
        )
        self._records[plan_id] = rec
        return rec

    def get(self, plan_id: str) -> Optional[CadDocumentRecord]:
        self.cleanup_expired()
        if not re.fullmatch(r"[a-f0-9]{32}", plan_id):
            return None
        rec = self._records.get(plan_id)
        if rec and rec.file_path.exists():
            return rec
        return None

    def delete(self, plan_id: str) -> None:
        rec = self._records.pop(plan_id, None)
        if rec and rec.file_path.exists():
            try:
                rec.file_path.unlink(missing_ok=True)
            except OSError:
                pass


def validate_cad_upload(raw_bytes: bytes, filename: str, max_bytes: int) -> Tuple[DrawingFormat, str, int]:
    """Validate uploaded architectural drawing (DXF, DWG, PDF, SVG, PNG, JPG, JPEG, WEBP)."""
    if not raw_bytes:
        raise FileValidationError("Uploaded architectural file is empty.")
    if len(raw_bytes) > max_bytes:
        max_mb = round(max_bytes / (1024 * 1024), 1)
        raise FileValidationError(f"File exceeds the maximum allowed size of {max_mb} MB.")

    ext = Path(filename or "").suffix.lower()
    if ext not in CAD_ALLOWED_EXTENSIONS:
        raise FileValidationError(
            "Unsupported drawing format. Upload DXF, DWG, PDF, SVG, PNG, JPG, JPEG, or WEBP."
        )
    fmt = CAD_ALLOWED_EXTENSIONS[ext]

    if fmt == "dxf":
        _validate_dxf_bytes(raw_bytes)
        return fmt, ".dxf", 1

    if fmt == "dwg":
        if not raw_bytes.startswith(b"AC10"):
            raise FileValidationError("File does not have a valid AutoCAD DWG signature (AC10xx).")
        return fmt, ".dwg", 1

    if fmt == "svg":
        _validate_svg_bytes(raw_bytes)
        return fmt, ".svg", 1

    if fmt == "pdf":
        _, _, page_count = _validate_pdf_bytes_cad(raw_bytes)
        return fmt, ".pdf", page_count

    magic_mime = detect_magic_mime(raw_bytes)
    if not magic_mime or not magic_mime.startswith("image/"):
        raise FileValidationError("Uploaded image file failed magic-byte verification.")
    _validate_image_bytes(raw_bytes, magic_mime)
    return fmt, ext, 1


def _validate_dxf_bytes(raw_bytes: bytes) -> None:
    head = raw_bytes[:512]
    is_binary_dxf = head.startswith(b"AutoCAD Binary DXF")
    if not is_binary_dxf and b"SECTION" not in raw_bytes[:8192] and b"ENTITIES" not in raw_bytes:
        raise FileValidationError("Invalid DXF file: missing SECTION/ENTITIES structure.")
    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tf:
        tf.write(raw_bytes)
        tmp_path = Path(tf.name)
    try:
        ezdxf.readfile(str(tmp_path))
    except Exception as exc:
        raise FileValidationError(f"Corrupted or unreadable DXF file: {exc}") from exc
    finally:
        tmp_path.unlink(missing_ok=True)


def _validate_svg_bytes(raw_bytes: bytes) -> None:
    lower = raw_bytes.lower()
    if b"<!entity" in lower or b"<script" in lower:
        raise FileValidationError("SVG contains disallowed scripting or XML entity declarations.")
    try:
        root = ET.fromstring(raw_bytes.decode("utf-8", errors="strict"))
    except Exception as exc:
        raise FileValidationError("Invalid or corrupted SVG XML document.") from exc
    if not root.tag.lower().endswith("svg"):
        raise FileValidationError("Uploaded XML file is not a valid SVG drawing.")


def _validate_pdf_bytes_cad(raw_bytes: bytes) -> Tuple[str, str, int]:
    # Allow up to 20 pages for multi-sheet architectural drawing sets while keeping script protections
    for token in (b"/JavaScript", b"/JS", b"/Launch", b"/RichMedia"):
        if token in raw_bytes:
            raise FileValidationError("PDF contains active scripting or launch actions and was rejected.")
    try:
        with fitz.open(stream=raw_bytes, filetype="pdf") as doc:
            if doc.is_encrypted:
                raise FileValidationError("Password-protected PDFs cannot be parsed.")
            if doc.page_count < 1:
                raise FileValidationError("PDF contains zero pages.")
            if doc.page_count > 20:
                raise FileValidationError("PDF exceeds the 20-page architectural set limit.")
            _ = doc.load_page(0).rect
            return "application/pdf", ".pdf", doc.page_count
    except FileValidationError:
        raise
    except Exception as exc:
        raise FileValidationError("Corrupted or unreadable PDF document.") from exc
