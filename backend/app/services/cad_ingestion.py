"""Unified architectural CAD / PDF / SVG / Image ingestion dispatcher."""

from pathlib import Path
import tempfile
from typing import Optional

from app.schemas.cad import BuildingPlanModel, DrawingFormat, RoofType
from app.services.cad_dwg_converter import CadDocumentRecord, get_dwg_converter
from app.services.cad_dxf_parser import parse_dxf_file
from app.services.cad_svg_parser import parse_svg_file
from app.services.cad_vision_parser import parse_image_architectural_plan, parse_pdf_architectural_plan


def ingest_architectural_document(
    record: CadDocumentRecord,
    page_index: int = 0,
    reference_dimension_m: Optional[float] = None,
    reference_span_px: Optional[float] = None,
    building_height_m: Optional[float] = None,
    roof_type: Optional[RoofType] = None,
) -> BuildingPlanModel:
    """Route validated CAD/architectural upload to the appropriate geometric + OCR parser."""
    fmt: DrawingFormat = record.source_format
    path: Path = record.file_path

    if fmt == "dxf":
        return parse_dxf_file(
            file_path=path,
            plan_id=record.plan_id,
            filename=record.filename,
            building_height_override_m=building_height_m,
        )

    if fmt == "dwg":
        converter = get_dwg_converter()
        with tempfile.TemporaryDirectory(prefix="solariq_dwg_") as tmp_dir:
            dxf_path = converter.convert_to_dxf(path, Path(tmp_dir))
            plan = parse_dxf_file(
                file_path=dxf_path,
                plan_id=record.plan_id,
                filename=record.filename,
                building_height_override_m=building_height_m,
            )
            plan.source_format = "dwg"
            return plan

    if fmt == "svg":
        return parse_svg_file(
            file_path=path,
            plan_id=record.plan_id,
            filename=record.filename,
            building_height_override_m=building_height_m,
        )

    if fmt == "pdf":
        return parse_pdf_architectural_plan(
            file_path=path,
            plan_id=record.plan_id,
            filename=record.filename,
            page_index=page_index,
            reference_dimension_m=reference_dimension_m,
            reference_span_px=reference_span_px,
            building_height_override_m=building_height_m,
            roof_type_override=roof_type,
        )

    return parse_image_architectural_plan(
        file_path=path,
        plan_id=record.plan_id,
        filename=record.filename,
        source_format=fmt,
        reference_dimension_m=reference_dimension_m,
        reference_span_px=reference_span_px,
        building_height_override_m=building_height_m,
        roof_type_override=roof_type,
    )
