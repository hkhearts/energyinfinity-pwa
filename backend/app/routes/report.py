"""PDF solar estimation report download endpoint."""

from fastapi import APIRouter
from fastapi.responses import Response

from app.schemas.cad import CombinedReportRequest
from app.schemas.solar import ReportGenerateRequest
from app.services.report_generator import generate_combined_solar_report_pdf, generate_solar_report_pdf

router = APIRouter(prefix="/api/report", tags=["report"])


@router.post("/generate")
async def generate_report(payload: ReportGenerateRequest) -> Response:
    """Generate and stream a downloadable PDF solar estimation and BOQ report."""
    pdf_bytes = generate_solar_report_pdf(
        bill_data=payload.bill_data,
        estimate=payload.estimate,
        selected_capacity_kw=payload.selected_capacity_kw,
    )
    filename = f"SolarIQ_Proposal_{payload.selected_capacity_kw}kW.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/combined")
async def generate_combined_report(payload: CombinedReportRequest) -> Response:
    """Generate a combined SolarIQ technical CAD + 3D placement + bill financial PDF proposal."""
    pdf_bytes = generate_combined_solar_report_pdf(
        plan=payload.plan,
        placement=payload.placement,
        bill_data=payload.bill_data,
        estimate=payload.estimate,
        selected_capacity_kw=payload.selected_capacity_kw,
    )
    filename = f"SolarIQ_3D_Rooftop_Proposal_{payload.placement.displayed_dc_kwp:.1f}kWp.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
