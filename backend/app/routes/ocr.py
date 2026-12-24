"""OCR processing route (with automatic ephemeral file deletion after extraction)."""

import logging
from fastapi import APIRouter, HTTPException, status

from app.config.settings import get_settings
from app.schemas.bill import BillOcrRequest, BillOcrResponse
from app.services.bill_parser import parse_electricity_bill_text
from app.services.ocr_engine import extract_bill_text
from app.services.runtime_state import document_store

logger = logging.getLogger("solariq.ocr_route")
router = APIRouter(prefix="/api/bill", tags=["ocr"])


@router.post("/ocr", response_model=BillOcrResponse)
async def process_bill_ocr(payload: BillOcrRequest) -> BillOcrResponse:
    """Run server-side OCR on an uploaded bill document, parse fields, and remove the temp file."""
    record = document_store.get(payload.document_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Uploaded bill session expired or not found. Please re-upload your electricity bill.",
        )

    settings = get_settings()
    try:
        ocr_res = extract_bill_text(
            file_path=record.file_path,
            content_type=record.content_type,
            preferred_provider=payload.preferred_provider or settings.ocr_provider,
            google_api_key=settings.google_cloud_vision_api_key,
            client_ocr_text=payload.client_ocr_text,
        )
    except Exception as exc:
        logger.warning("OCR extraction failed for uploaded bill: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to extract text from the uploaded document. Please try a clearer image or enter details manually.",
        ) from exc
    finally:
        # Automatic temporary file deletion immediately after OCR completes
        document_store.delete(payload.document_id)

    structured, field_conf, overall_conf, needs_confirm, parse_warnings = parse_electricity_bill_text(
        raw_text=ocr_res.text,
        mean_ocr_confidence=ocr_res.mean_ocr_confidence,
        tokens=ocr_res.tokens,
    )
    all_warnings = ocr_res.warnings + parse_warnings

    return BillOcrResponse(
        document_id=payload.document_id,
        ocr_provider_used=ocr_res.provider_name,
        extraction_method=ocr_res.extraction_method,
        extracted_text=ocr_res.text,
        structured_data=structured,
        field_confidence=field_conf,
        overall_confidence=overall_conf,
        needs_user_confirmation=needs_confirm,
        validation_warnings=all_warnings,
    )
