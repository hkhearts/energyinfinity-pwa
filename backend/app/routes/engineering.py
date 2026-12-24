"""FastAPI routes for SolarIQ Complete Solar Engineering Documentation & Automated BOQ Generation."""

import io
import json
import zipfile

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.schemas.engineering import EngineeringPackageRequest, EngineeringPackageResponse
from app.services.electrical_drawings_service import (
    export_electrical_dxf,
    export_electrical_pdf,
    populate_electrical_svgs,
)
from app.services.engineering_boq_service import (
    export_boq_pdf,
    export_boq_xlsx,
    generate_detailed_boq,
)
from app.services.engineering_project_service import (
    build_document_cards,
    build_engineering_project,
    compute_electrical_design,
    compute_structural_assessment,
    run_consistency_checks,
)
from app.services.site_audit_service import export_site_audit_pdf, generate_site_audit_report
from app.services.structural_drawings_service import (
    export_structural_dxf,
    export_structural_pdf,
    populate_structural_svgs,
)

router = APIRouter(prefix="/api/engineering", tags=["engineering"])


def _assemble_package(req: EngineeringPackageRequest):
    project, panels, missing_global = build_engineering_project(req)
    elec, elec_audit = compute_electrical_design(project, panels)
    elec = populate_electrical_svgs(project, req.cad_plan, panels, elec)

    struct, struct_audit = compute_structural_assessment(project, panels)
    struct = populate_structural_svgs(project, req.cad_plan, panels, struct)

    boq = generate_detailed_boq(project, elec, struct)
    audit = generate_site_audit_report(project, elec, struct)

    boq_panel_qty = next((l.quantity for l in boq.lines if l.item_no == "1.1"), 0.0)
    boq_dc_cable_m = next((l.quantity for l in boq.lines if l.item_no == "4.1"), 0.0)
    boq_rail_m = next((l.quantity for l in boq.lines if l.item_no == "3.1"), 0.0)

    checks = run_consistency_checks(
        project=project,
        boq_panel_count=boq_panel_qty,
        boq_inverter_kw=boq.inverter_ac_kw,
        boq_dc_cable_m=boq_dc_cable_m,
        boq_rail_m=boq_rail_m,
        electrical=elec,
        structural=struct,
    )
    cards = build_document_cards(project, elec, struct)

    pkg = EngineeringPackageResponse(
        project=project,
        boq=boq,
        electrical=elec,
        structural=struct,
        site_audit=audit,
        consistency_checks=checks,
        calculation_audit=elec_audit + struct_audit,
        document_cards=cards,
        missing_global_inputs=missing_global,
        all_consistent=all(c.passed for c in checks),
    )
    return pkg, panels


@router.post("/package", response_model=EngineeringPackageResponse)
async def generate_engineering_package(req: EngineeringPackageRequest):
    """Generate the complete synchronized Solar Engineering Package JSON (BOQ, Electrical, Structural, Site Audit)."""
    try:
        pkg, _ = _assemble_package(req)
        return pkg
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Engineering package generation failed: {exc}") from exc


@router.post("/export/boq-pdf")
async def export_boq_pdf_endpoint(req: EngineeringPackageRequest):
    pkg, _ = _assemble_package(req)
    data = export_boq_pdf(pkg.project, pkg.boq)
    fname = f"SolarIQ_{pkg.project.project_id}_{pkg.project.revision_label.replace(' ', '')}_BOQ.pdf"
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/export/boq-xlsx")
async def export_boq_xlsx_endpoint(req: EngineeringPackageRequest):
    pkg, _ = _assemble_package(req)
    data = export_boq_xlsx(pkg.project, pkg.boq)
    fname = f"SolarIQ_{pkg.project.project_id}_{pkg.project.revision_label.replace(' ', '')}_BOQ.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post("/export/electrical-pdf")
async def export_electrical_pdf_endpoint(req: EngineeringPackageRequest):
    pkg, _ = _assemble_package(req)
    data = export_electrical_pdf(pkg.electrical)
    fname = f"SolarIQ_{pkg.project.project_id}_{pkg.project.revision_label.replace(' ', '')}_Electrical_Drawings_A3.pdf"
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/export/electrical-dxf")
async def export_electrical_dxf_endpoint(req: EngineeringPackageRequest):
    pkg, panels = _assemble_package(req)
    data = export_electrical_dxf(pkg.project, req.cad_plan, panels, pkg.electrical)
    fname = f"SolarIQ_{pkg.project.project_id}_{pkg.project.revision_label.replace(' ', '')}_Electrical.dxf"
    return Response(content=data, media_type="application/dxf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/export/electrical-svg")
async def export_electrical_svg_endpoint(req: EngineeringPackageRequest):
    pkg, _ = _assemble_package(req)
    fname = f"SolarIQ_{pkg.project.project_id}_{pkg.project.revision_label.replace(' ', '')}_SLD_E01.svg"
    return Response(content=pkg.electrical.svg_sld.encode("utf-8"), media_type="image/svg+xml", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/export/structural-pdf")
async def export_structural_pdf_endpoint(req: EngineeringPackageRequest):
    pkg, _ = _assemble_package(req)
    data = export_structural_pdf(pkg.structural)
    fname = f"SolarIQ_{pkg.project.project_id}_{pkg.project.revision_label.replace(' ', '')}_Structural_Drawings_A3.pdf"
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/export/structural-dxf")
async def export_structural_dxf_endpoint(req: EngineeringPackageRequest):
    pkg, panels = _assemble_package(req)
    data = export_structural_dxf(pkg.project, req.cad_plan, panels, pkg.structural)
    fname = f"SolarIQ_{pkg.project.project_id}_{pkg.project.revision_label.replace(' ', '')}_Structural.dxf"
    return Response(content=data, media_type="application/dxf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/export/structural-svg")
async def export_structural_svg_endpoint(req: EngineeringPackageRequest):
    pkg, _ = _assemble_package(req)
    fname = f"SolarIQ_{pkg.project.project_id}_{pkg.project.revision_label.replace(' ', '')}_Structural_S01.svg"
    return Response(content=pkg.structural.svg_roof_arrangement.encode("utf-8"), media_type="image/svg+xml", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/export/site-audit-pdf")
async def export_site_audit_pdf_endpoint(req: EngineeringPackageRequest):
    pkg, _ = _assemble_package(req)
    data = export_site_audit_pdf(pkg.project, pkg.site_audit)
    fname = f"SolarIQ_{pkg.project.project_id}_{pkg.project.revision_label.replace(' ', '')}_Site_Audit_Report.pdf"
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/export/complete-zip")
async def export_complete_zip_endpoint(req: EngineeringPackageRequest):
    """Download complete synchronized Solar Engineering Documentation Package as a single ZIP archive."""
    pkg, panels = _assemble_package(req)
    pid = pkg.project.project_id
    rev = pkg.project.revision_label.replace(" ", "")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{pid}_{rev}/01_BOQ/Detailed_BOQ.pdf", export_boq_pdf(pkg.project, pkg.boq))
        zf.writestr(f"{pid}_{rev}/01_BOQ/Detailed_BOQ.xlsx", export_boq_xlsx(pkg.project, pkg.boq))

        zf.writestr(f"{pid}_{rev}/02_Electrical_Drawings/Electrical_Drawings_A3.pdf", export_electrical_pdf(pkg.electrical))
        zf.writestr(f"{pid}_{rev}/02_Electrical_Drawings/Electrical_Layout.dxf", export_electrical_dxf(pkg.project, req.cad_plan, panels, pkg.electrical))
        zf.writestr(f"{pid}_{rev}/02_Electrical_Drawings/E01_SLD.svg", pkg.electrical.svg_sld)
        zf.writestr(f"{pid}_{rev}/02_Electrical_Drawings/E02_DC_String_Layout.svg", pkg.electrical.svg_string_layout)
        zf.writestr(f"{pid}_{rev}/02_Electrical_Drawings/E03_AC_Layout.svg", pkg.electrical.svg_ac_layout)
        zf.writestr(f"{pid}_{rev}/02_Electrical_Drawings/E04_Earthing_LP.svg", pkg.electrical.svg_earthing_layout)

        zf.writestr(f"{pid}_{rev}/03_Structural_Drawings/Structural_Drawings_A3.pdf", export_structural_pdf(pkg.structural))
        zf.writestr(f"{pid}_{rev}/03_Structural_Drawings/Structural_Layout.dxf", export_structural_dxf(pkg.project, req.cad_plan, panels, pkg.structural))
        zf.writestr(f"{pid}_{rev}/03_Structural_Drawings/S01_Roof_Arrangement.svg", pkg.structural.svg_roof_arrangement)
        zf.writestr(f"{pid}_{rev}/03_Structural_Drawings/S02_Mounting_Plan.svg", pkg.structural.svg_mounting_plan)
        zf.writestr(f"{pid}_{rev}/03_Structural_Drawings/S03_Elevation_Section.svg", pkg.structural.svg_elevation_section)

        zf.writestr(f"{pid}_{rev}/04_Site_Audit/Site_Audit_Report.pdf", export_site_audit_pdf(pkg.project, pkg.site_audit))

        # Common Project Data JSON (without duplicate SVG blobs to keep compact & readable)
        summary_dict = pkg.model_dump()
        for k in ("svg_sld", "svg_string_layout", "svg_ac_layout", "svg_earthing_layout"):
            summary_dict["electrical"].pop(k, None)
        for k in ("svg_roof_arrangement", "svg_mounting_plan", "svg_elevation_section"):
            summary_dict["structural"].pop(k, None)
        zf.writestr(f"{pid}_{rev}/project_data.json", json.dumps(summary_dict, indent=2))

        readme_text = (
            f"SolarIQ Complete Engineering Documentation Package\n"
            f"Project ID: {pid} ({pkg.project.revision_label})\n"
            f"System: {pkg.project.dc_capacity_kwp:.2f} kWp DC ({pkg.project.module_count} panels) | Inverter: {pkg.electrical.inverter.ac_rating_kw:.1f} kW AC\n"
            f"Consistency Checks Passed: {sum(1 for c in pkg.consistency_checks if c.passed)}/{len(pkg.consistency_checks)}\n\n"
            f"IMPORTANT NOTICE:\n"
            f"- All drawings and loading calculations are PRELIMINARY ENGINEERING OUTPUTS.\n"
            f"- Structural capacity is UNVERIFIED without qualified Structural Engineer (PE) review.\n"
            f"- Electrical drawings require licensed electrical engineer verification before execution.\n"
            f"- Site Audit Report does not certify a completed physical site visit unless explicitly marked.\n"
        )
        zf.writestr(f"{pid}_{rev}/README.txt", readme_text)

    fname = f"SolarIQ_{pid}_{rev}_Complete_Engineering_Package.zip"
    return Response(content=buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{fname}"'})
