"""Bill upload and validation routes."""

import logging
from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.config.settings import get_settings
from app.schemas.bill import BillUploadResponse, BillValidateRequest, BillValidateResponse
from app.services.consumption_engine import validate_and_analyze_consumption
from app.services.file_security import FileValidationError
from app.services.runtime_state import document_store

logger = logging.getLogger("solariq.bill")
router = APIRouter(prefix="/api/bill", tags=["bill"])


@router.post("/upload", response_model=BillUploadResponse)
async def upload_bill(file: UploadFile = File(...)) -> BillUploadResponse:
    """Accept and validate an electricity bill image or PDF into ephemeral storage."""
    settings = get_settings()
    raw_bytes = await file.read()
    try:
        record = document_store.save(
            raw_bytes=raw_bytes,
            filename=file.filename or "electricity-bill",
            declared_content_type=file.content_type,
            max_bytes=settings.max_upload_bytes,
        )
    except FileValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    logger.info("Bill accepted (size=%d bytes, pages=%d)", record.file_size_bytes, record.page_count)
    return BillUploadResponse(
        upload_status="accepted",
        document_id=record.document_id,
        filename=record.filename,
        content_type=record.content_type,
        file_size_bytes=record.file_size_bytes,
        page_count=record.page_count,
        validation_message="Document validated successfully and ready for OCR processing.",
    )


@router.post("/validate", response_model=BillValidateResponse)
async def validate_bill(payload: BillValidateRequest) -> BillValidateResponse:
    """Accept user-confirmed electricity bill fields, delete temp upload if present, and compute consumption."""
    if payload.document_id:
        document_store.delete(payload.document_id)

    is_valid, metrics, warnings = validate_and_analyze_consumption(payload.bill_data)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Please confirm required electricity bill metrics before continuing.",
                "warnings": warnings,
            },
        )

    return BillValidateResponse(
        is_valid=True,
        validated_data=payload.bill_data,
        consumption_metrics=metrics,
        warnings=warnings,
    )
