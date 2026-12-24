"""Interchangeable spatial OCR engine (RapidOCR PP-OCRv4, PyMuPDF word boxes, EasyOCR, Cloud Vision)."""

from abc import ABC, abstractmethod
import base64
from dataclasses import dataclass, field
import io
import logging
import os
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import fitz
import httpx
import numpy as np
from PIL import Image, ImageOps

logger = logging.getLogger("solariq.ocr")

_RAPIDOCR_ENGINE = None
_EASYOCR_READER = None


@dataclass
class OcrToken:
    """Single recognized text box in normalized 0..1000 page coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float
    text: str
    confidence: float
    page: int = 0

    @property
    def x_mid(self) -> float:
        return (self.x1 + self.x2) / 2.0

    @property
    def y_mid(self) -> float:
        return (self.y1 + self.y2) / 2.0

    @property
    def height(self) -> float:
        return max(1.0, self.y2 - self.y1)


@dataclass
class OcrExtractionResult:
    text: str
    provider_name: str
    extraction_method: str
    mean_ocr_confidence: float
    warnings: List[str] = field(default_factory=list)
    tokens: List[OcrToken] = field(default_factory=list)


def _get_rapidocr_engine():
    """Lazily initialize RapidOCR (PP-OCRv4 ONNX) tuned for thermal receipts and dense utility bills."""
    global _RAPIDOCR_ENGINE
    if _RAPIDOCR_ENGINE is not None:
        return _RAPIDOCR_ENGINE

    from rapidocr_onnxruntime import RapidOCR

    _RAPIDOCR_ENGINE = RapidOCR(
        det_db_box_thresh=0.35,
        det_db_unclip_ratio=1.8,
        text_score=0.35,
    )
    return _RAPIDOCR_ENGINE


def _get_easyocr_reader():
    """Fallback EasyOCR reader using cached local weights without network downloads."""
    global _EASYOCR_READER
    if _EASYOCR_READER is not None:
        return _EASYOCR_READER

    import easyocr

    model_dir = Path.home() / ".EasyOCR" / "model"
    tamil_cached = (model_dir / "tamil.pth").exists()
    langs = ["en", "ta"] if tamil_cached else ["en"]
    _EASYOCR_READER = easyocr.Reader(
        langs,
        gpu=False,
        verbose=False,
        download_enabled=not (model_dir / "english_g2.pth").exists(),
    )
    return _EASYOCR_READER


class OcrProvider(ABC):
    """Abstract OCR provider interface for interchangeable backend engines."""

    name: str

    @abstractmethod
    def extract_text(self, file_path: Path, content_type: str) -> OcrExtractionResult:
        raise NotImplementedError


def _deskew_bgr(img_bgr: np.ndarray) -> np.ndarray:
    """Correct small skew angles (-15..+15 deg) common in mobile camera captures."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 180.0,
        threshold=100,
        minLineLength=max(60, gray.shape[1] // 8),
        maxLineGap=20,
    )
    if lines is None:
        return img_bgr

    angles: List[float] = []
    for line in lines[:80]:
        x1, y1, x2, y2 = line[0]
        dx = x2 - x1
        dy = y2 - y1
        if abs(dx) < 20:
            continue
        angle = float(np.degrees(np.arctan2(dy, dx)))
        if -15.0 <= angle <= 15.0:
            angles.append(angle)

    if len(angles) < 3:
        return img_bgr

    median_angle = float(np.median(angles))
    if abs(median_angle) < 0.6:
        return img_bgr

    h, w = img_bgr.shape[:2]
    rot_mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), median_angle, 1.0)
    return cv2.warpAffine(
        img_bgr,
        rot_mat,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )


def preprocess_image_for_ocr(image_bytes: bytes) -> np.ndarray:
    """
    Prepare bill image for spatial OCR:
    1. Apply EXIF orientation
    2. Upscale narrow/low-res receipts so min dimension >= 960px (capped at 3200px max)
    3. Deskew tilted camera photos
    4. Normalize uneven lighting/shadows only when needed (without ringing halos)
    5. Pad borders with quiet white margin
    """
    with Image.open(io.BytesIO(image_bytes)) as pil_img:
        pil_img = ImageOps.exif_transpose(pil_img)
        if pil_img.mode != "RGB":
            pil_img = pil_img.convert("RGB")
        rgb = np.array(pil_img)

    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    h, w = bgr.shape[:2]
    min_dim = min(h, w)
    max_dim = max(h, w)

    if min_dim < 750 or max_dim < 1800:
        scale = max(960.0 / max(1, min_dim), 1800.0 / max(1, max_dim))
        scale = min(scale, 3.8)
        if max_dim * scale > 3400:
            scale = 3400.0 / max(1, max_dim)
        if scale > 1.05:
            bgr = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    elif max_dim > 3400:
        scale = 2800.0 / max_dim
        bgr = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    bgr = _deskew_bgr(bgr)

    # Gently normalize shadows / low dynamic range on uneven camera photos without distorting clean scans
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    p5, p95 = np.percentile(gray, [5, 95])
    dynamic_range = float(p95 - p5)
    bg_blur = cv2.GaussianBlur(gray, (51, 51), 0)
    illum_range = float(np.percentile(bg_blur, 95) - np.percentile(bg_blur, 5))

    if dynamic_range < 110.0 or illum_range > 60.0:
        lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8))
        l_ch = clahe.apply(l_ch)
        bgr = cv2.cvtColor(cv2.merge((l_ch, a_ch, b_ch)), cv2.COLOR_LAB2BGR)

    padded = cv2.copyMakeBorder(bgr, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    return padded


def _tokens_to_reading_text(tokens: List[OcrToken]) -> Tuple[str, float]:
    """Group normalized OcrTokens into reading lines with column separators."""
    if not tokens:
        return "", 0.0

    # Process page by page
    pages = sorted({t.page for t in tokens})
    all_lines: List[str] = []
    for p_idx in pages:
        p_tokens = sorted(
            [t for t in tokens if t.page == p_idx],
            key=lambda t: (t.y_mid, t.x1),
        )
        rows: List[List[OcrToken]] = []
        for tok in p_tokens:
            placed = False
            for row in reversed(rows[-4:]):
                row_y = sum(r.y_mid for r in row) / len(row)
                row_h = sum(r.height for r in row) / len(row)
                if abs(tok.y_mid - row_y) <= 0.55 * max(tok.height, row_h):
                    row.append(tok)
                    placed = True
                    break
            if not placed:
                rows.append([tok])

        for row in rows:
            row.sort(key=lambda r: r.x1)
            parts: List[str] = [row[0].text]
            prev_x2 = row[0].x2
            for tok in row[1:]:
                gap = tok.x1 - prev_x2
                if gap > 55.0:
                    parts.append(f" | {tok.text}")
                else:
                    parts.append(f" {tok.text}")
                prev_x2 = max(prev_x2, tok.x2)
            all_lines.append("".join(parts))

    confs = [t.confidence for t in tokens if t.confidence > 0]
    mean_conf = round(sum(confs) / len(confs), 3) if confs else 0.0
    return "\n".join(all_lines).strip(), mean_conf


class LocalSpatialOcrProvider(OcrProvider):
    """
    Primary local OCR provider:
    - For digital PDFs: extracts exact native word coordinates via PyMuPDF
    - For scanned PDFs & images: preprocesses + runs RapidOCR (PP-OCRv4 ONNX) with EasyOCR fallback
    """

    name = "local-spatial-rapidocr"

    def extract_text(self, file_path: Path, content_type: str) -> OcrExtractionResult:
        warnings: List[str] = []
        if content_type == "application/pdf":
            return self._extract_from_pdf(file_path, warnings)
        raw_bytes = file_path.read_bytes()
        return self._run_image_ocr([raw_bytes], method="rapidocr-image", warnings=warnings)

    def _extract_from_pdf(self, file_path: Path, warnings: List[str]) -> OcrExtractionResult:
        tokens: List[OcrToken] = []
        plain_chunks: List[str] = []
        max_pages = 4

        with fitz.open(file_path) as doc:
            pages_to_read = min(doc.page_count, max_pages)
            for idx in range(pages_to_read):
                page = doc.load_page(idx)
                pw = max(1.0, float(page.rect.width))
                ph = max(1.0, float(page.rect.height))
                words = page.get_text("words") or []
                for w in words:
                    x0, y0, x1, y1, word_txt = float(w[0]), float(w[1]), float(w[2]), float(w[3]), str(w[4]).strip()
                    if word_txt:
                        tokens.append(
                            OcrToken(
                                x1=(x0 / pw) * 1000.0,
                                y1=(y0 / ph) * 1000.0,
                                x2=(x1 / pw) * 1000.0,
                                y2=(y1 / ph) * 1000.0,
                                text=word_txt,
                                confidence=0.98,
                                page=idx,
                            )
                        )
                p_txt = (page.get_text("text") or "").strip()
                if p_txt:
                    plain_chunks.append(p_txt)

            combined = "\n".join(plain_chunks).strip()
            if len(combined) >= 60 and len(tokens) >= 10:
                reading_text, mean_conf = _tokens_to_reading_text(tokens)
                return OcrExtractionResult(
                    text=reading_text or combined,
                    provider_name=self.name,
                    extraction_method="pdf-native-spatial",
                    mean_ocr_confidence=mean_conf or 0.96,
                    warnings=warnings,
                    tokens=tokens,
                )

            warnings.append("PDF appears scanned or image-based; rendered pages for OCR extraction.")
            rendered_images: List[bytes] = []
            for idx in range(min(doc.page_count, 2)):
                pix = doc.load_page(idx).get_pixmap(dpi=230, alpha=False)
                rendered_images.append(pix.tobytes("png"))

        return self._run_image_ocr(
            rendered_images,
            method="pdf-rendered-rapidocr",
            warnings=warnings,
        )

    def _run_image_ocr(
        self,
        image_bytes_list: List[bytes],
        method: str,
        warnings: List[str],
    ) -> OcrExtractionResult:
        all_tokens: List[OcrToken] = []
        used_method = method

        try:
            engine = _get_rapidocr_engine()
            for page_idx, img_bytes in enumerate(image_bytes_list):
                processed = preprocess_image_for_ocr(img_bytes)
                ih, iw = processed.shape[:2]
                result, _ = engine(processed)
                if result:
                    for bbox, text, conf in result:
                        cleaned = str(text or "").strip()
                        if not cleaned:
                            continue
                        xs = [float(pt[0]) for pt in bbox]
                        ys = [float(pt[1]) for pt in bbox]
                        all_tokens.append(
                            OcrToken(
                                x1=(min(xs) / max(1, iw)) * 1000.0,
                                y1=(min(ys) / max(1, ih)) * 1000.0,
                                x2=(max(xs) / max(1, iw)) * 1000.0,
                                y2=(max(ys) / max(1, ih)) * 1000.0,
                                text=cleaned,
                                confidence=float(conf),
                                page=page_idx,
                            )
                        )
        except Exception as exc:
            logger.warning("RapidOCR failed (%s); falling back to EasyOCR", type(exc).__name__)
            all_tokens = []

        # Fallback to EasyOCR if RapidOCR returned nothing
        if not all_tokens:
            used_method = method.replace("rapidocr", "easyocr")
            reader = _get_easyocr_reader()
            for page_idx, img_bytes in enumerate(image_bytes_list):
                processed = preprocess_image_for_ocr(img_bytes)
                gray = cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY)
                ih, iw = gray.shape[:2]
                results = reader.readtext(gray, detail=1, paragraph=False)
                for bbox, text, conf in results:
                    cleaned = str(text or "").strip()
                    if not cleaned:
                        continue
                    xs = [float(pt[0]) for pt in bbox]
                    ys = [float(pt[1]) for pt in bbox]
                    all_tokens.append(
                        OcrToken(
                            x1=(min(xs) / max(1, iw)) * 1000.0,
                            y1=(min(ys) / max(1, ih)) * 1000.0,
                            x2=(max(xs) / max(1, iw)) * 1000.0,
                            y2=(max(ys) / max(1, ih)) * 1000.0,
                            text=cleaned,
                            confidence=float(conf),
                            page=page_idx,
                        )
                    )

        full_text, mean_conf = _tokens_to_reading_text(all_tokens)
        if not full_text:
            warnings.append(
                "No readable text detected in the image. Please verify lighting, focus, or enter bill details manually."
            )
        elif mean_conf < 0.60:
            warnings.append(
                "Image quality or blurriness reduced OCR certainty. Please carefully review extracted fields."
            )

        return OcrExtractionResult(
            text=full_text,
            provider_name=self.name,
            extraction_method=used_method,
            mean_ocr_confidence=mean_conf,
            warnings=warnings,
            tokens=all_tokens,
        )


class GoogleCloudVisionProvider(OcrProvider):
    """Optional server-side Google Cloud Vision API OCR provider (API key stays server-side)."""

    name = "google-cloud-vision"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def extract_text(self, file_path: Path, content_type: str) -> OcrExtractionResult:
        warnings: List[str] = []
        image_payloads: List[bytes] = []

        if content_type == "application/pdf":
            local_pdf = LocalSpatialOcrProvider()._extract_from_pdf(file_path, [])
            if local_pdf.extraction_method == "pdf-native-spatial" and len(local_pdf.text) >= 60:
                return local_pdf
            with fitz.open(file_path) as doc:
                for i in range(min(doc.page_count, 2)):
                    pix = doc.load_page(i).get_pixmap(dpi=220, alpha=False)
                    image_payloads.append(pix.tobytes("png"))
        else:
            image_payloads.append(file_path.read_bytes())

        url = f"https://vision.googleapis.com/v1/images:annotate?key={self.api_key}"
        requests_body = [
            {
                "image": {"content": base64.b64encode(payload).decode("ascii")},
                "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
            }
            for payload in image_payloads
        ]

        with httpx.Client(timeout=20.0) as client:
            resp = client.post(url, json={"requests": requests_body})
            resp.raise_for_status()
            data = resp.json()

        texts: List[str] = []
        for item in data.get("responses", []):
            if "error" in item:
                raise RuntimeError(item["error"].get("message", "Google Cloud Vision error"))
            annotation = item.get("fullTextAnnotation", {})
            txt = (annotation.get("text") or "").strip()
            if txt:
                texts.append(txt)

        combined = "\n".join(texts).strip()
        return OcrExtractionResult(
            text=combined,
            provider_name=self.name,
            extraction_method="google-vision-document-text",
            mean_ocr_confidence=0.92 if combined else 0.0,
            warnings=warnings,
            tokens=[],
        )


def resolve_ocr_provider(preferred: Optional[str], google_api_key: str) -> OcrProvider:
    pref = (preferred or os.getenv("OCR_PROVIDER") or "auto").lower().strip()
    if pref in ("google_vision", "auto") and google_api_key:
        return GoogleCloudVisionProvider(api_key=google_api_key)
    return LocalSpatialOcrProvider()


def extract_bill_text(
    file_path: Path,
    content_type: str,
    preferred_provider: Optional[str] = None,
    google_api_key: str = "",
    client_ocr_text: Optional[str] = None,
) -> OcrExtractionResult:
    """Run server-side OCR with graceful fallback to local spatial OCR or client Tesseract.js text."""
    provider = resolve_ocr_provider(preferred_provider, google_api_key)
    try:
        result = provider.extract_text(file_path=file_path, content_type=content_type)
        if not result.text and client_ocr_text and client_ocr_text.strip():
            result.text = client_ocr_text.strip()
            result.extraction_method = f"{result.extraction_method}+client-tesseract-fallback"
            result.mean_ocr_confidence = max(result.mean_ocr_confidence, 0.55)
        return result
    except Exception as exc:
        logger.warning("Primary OCR provider %s failed: %s", provider.name, type(exc).__name__)
        if isinstance(provider, GoogleCloudVisionProvider):
            local_provider = LocalSpatialOcrProvider()
            res = local_provider.extract_text(file_path=file_path, content_type=content_type)
            res.warnings.append("Cloud OCR unavailable; processed using local server OCR engine.")
            return res
        if client_ocr_text and client_ocr_text.strip():
            return OcrExtractionResult(
                text=client_ocr_text.strip(),
                provider_name="client-tesseract-js",
                extraction_method="tesseract-js-fallback",
                mean_ocr_confidence=0.60,
                warnings=["Server OCR fallback used browser Tesseract.js text. Please verify extracted values."],
            )
        raise
