"""Architectural CAD, rooftop plan ingestion, calibration, and 3D solar placement routes."""

import logging
from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.config.pricing_config import DISCOM_GOVT_SCHEMES, SOLARIQ_PANEL_CATALOG
from app.config.settings import get_settings
from app.config.solar_config import LOCATION_PROFILES
from app.schemas.cad import (
    BuildingPlanModel,
    CadAnalyzeRequest,
    CadCalibrateRequest,
    CadPlacementRequest,
    CadPlacementResponse,
    CadUploadResponse,
)
from app.services.cad_dwg_converter import DwgConversionUnavailableError
from app.services.cad_geometry_helpers import apply_calibration_and_corrections
from app.services.cad_ingestion import ingest_architectural_document
from app.services.file_security import FileValidationError
from app.services.roof_placement_engine import run_cad_solar_placement
from app.services.runtime_state import cad_store

logger = logging.getLogger("solariq.cad")
router = APIRouter(prefix="/api/cad", tags=["cad"])


@router.get("/catalog")
async def get_cad_catalog():
    """Return SolarIQ module catalog, DISCOM government schemes, and location profiles."""
    return {
        "modules": [spec.model_dump() for spec in SOLARIQ_PANEL_CATALOG.values()],
        "schemes": {k: v.model_dump() for k, v in DISCOM_GOVT_SCHEMES.items()},
        "locations": [
            {
                "key": k,
                "label": v.location_label,
                "daily_generation_kwh_per_kw": v.daily_generation_kwh_per_kw,
                "default_tilt_deg": v.default_flat_roof_tilt_deg,
            }
            for k, v in LOCATION_PROFILES.items()
        ],
    }


@router.post("/upload", response_model=CadUploadResponse)
async def upload_cad_plan(file: UploadFile = File(...)) -> CadUploadResponse:
    """Validate and accept an architectural drawing (DXF, DWG, PDF, SVG, PNG, JPG, JPEG, WEBP)."""
    settings = get_settings()
    raw_bytes = await file.read()
    # Allow up to 25 MB for architectural drawings while enforcing strict validation
    max_cad_bytes = max(settings.max_upload_bytes, 25 * 1024 * 1024)
    try:
        record = cad_store.save(
            raw_bytes=raw_bytes,
            filename=file.filename or "rooftop-plan",
            max_bytes=max_cad_bytes,
        )
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    logger.info(
        "Architectural file accepted (format=%s, size=%d bytes, pages=%d)",
        record.source_format,
        record.file_size_bytes,
        record.page_count,
    )
    return CadUploadResponse(
        upload_status="accepted",
        plan_id=record.plan_id,
        filename=record.filename,
        source_format=record.source_format,
        file_size_bytes=record.file_size_bytes,
        page_count=record.page_count,
        validation_message="Architectural drawing validated and ready for geometric analysis.",
    )


@router.post("/analyze", response_model=BuildingPlanModel)
async def analyze_cad_plan(payload: CadAnalyzeRequest) -> BuildingPlanModel:
    """Parse CAD entities or PDF/image geometry into a structured BuildingPlanModel."""
    record = cad_store.get(payload.plan_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Architectural upload session expired or not found. Please re-upload your drawing.",
        )

    try:
        plan = ingest_architectural_document(
            record=record,
            page_index=payload.page_index,
            reference_dimension_m=payload.reference_dimension_m,
            reference_span_px=payload.reference_span_px,
            building_height_m=payload.building_height_m,
            roof_type=payload.roof_type,
        )
    except DwgConversionUnavailableError as exc:
        cad_store.delete(payload.plan_id)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:
        logger.warning("CAD analysis failed (%s): %s", record.source_format, exc)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unable to parse architectural drawing: {exc}",
        ) from exc
    finally:
        # Delete single-sheet files immediately; retain multi-page PDF until calibration/TTL so user can switch sheets
        if record.page_count <= 1:
            cad_store.delete(payload.plan_id)

    return plan


@router.post("/calibrate", response_model=BuildingPlanModel)
async def calibrate_cad_plan(payload: CadCalibrateRequest) -> BuildingPlanModel:
    """Apply user calibration, confirmed dimensions, floor/roof selection, and clean up temp upload."""
    cad_store.delete(payload.plan.plan_id)
    return apply_calibration_and_corrections(
        plan=payload.plan,
        confirmed_width_m=payload.confirmed_width_m,
        confirmed_length_m=payload.confirmed_length_m,
        confirmed_height_m=payload.confirmed_height_m,
        floor_count=payload.floor_count,
        roof_type=payload.roof_type,
        parapet_height_m=payload.parapet_height_m,
        calibration_line=payload.calibration_line,
        wall_corrections=payload.wall_corrections,
    )


@router.post("/placement", response_model=CadPlacementResponse)
async def place_solar_panels(payload: CadPlacementRequest) -> CadPlacementResponse:
    """Run Shapely rooftop + exterior wall solar placement and SolarIQ financial reconciliation."""
    return run_cad_solar_placement(payload)
