"""Automated Preliminary Structural Engineering Drawing Generation Engine (S-01..S-04).

Produces genuine vector engineering sheets in SVG, A3 Landscape PDF (PyMuPDF), and editable DXF (ezdxf).
Explicitly distinguishes preliminary calculations from PE-certified construction drawings.
"""

import io
import math
from typing import List, Optional

from app.schemas.cad import BuildingPlanModel, PlacedSolarPanel3D
from app.schemas.engineering import EngineeringProjectData, StructuralAssessmentResult
from app.services.electrical_drawings_service import _project_bbox_transform
from app.services.engineering_drawing_utils import (
    draw_dxf_border_and_title,
    esc,
    new_dxf_document,
    svg_sheet_shell,
    svgs_to_a3_pdf_bytes,
)


def _ensure_panels(project: EngineeringProjectData, panels: List[PlacedSolarPanel3D]) -> List[PlacedSolarPanel3D]:
    if panels:
        return panels
    cols = 4
    return [
        PlacedSolarPanel3D(
            id=f"PV-{i+1:02d}",
            surface_kind="rooftop",
            surface_id="est",
            center_x_m=1.4 + (i % cols) * (project.module_spec.width_m + 0.12),
            center_y_m=3.2,
            center_z_m=1.6 + (i // cols) * (project.module_spec.length_m + 0.6),
            width_m=project.module_spec.width_m,
            length_m=project.module_spec.length_m,
            thickness_m=0.035,
            tilt_deg=project.tilt_deg,
            azimuth_deg=180.0,
            orientation="portrait",
            wattage_wp=project.module_spec.wattage_wp,
            row_index=i // cols,
            col_index=i % cols,
        )
        for i in range(project.module_count)
    ]


def _render_s01_roof_arrangement(
    project: EngineeringProjectData,
    plan: Optional[BuildingPlanModel],
    panels: List[PlacedSolarPanel3D],
    struct: StructuralAssessmentResult,
) -> str:
    draw_panels = _ensure_panels(project, panels)
    to_svg, scale, _ = _project_bbox_transform(plan, draw_panels, 80, 90, 980, 560)
    body: List[str] = []

    if plan and plan.footprint_polygon:
        pts = " ".join(f"{to_svg(pt.x, pt.y)[0]:.1f},{to_svg(pt.x, pt.y)[1]:.1f}" for pt in plan.footprint_polygon)
        body.append(f'<polygon points="{pts}" fill="#f8fafc" stroke="#0f172a" stroke-width="2.2"/>')
    else:
        x1, y1 = to_svg(0, 0)
        x2, y2 = to_svg(project.building_width_m or 10, project.building_length_m or 8)
        body.append(f'<rect x="{min(x1,x2)}" y="{min(y1,y2)}" width="{abs(x2-x1)}" height="{abs(y2-y1)}" fill="#f8fafc" stroke="#0f172a" stroke-width="2" stroke-dasharray="6 3"/>')

    if plan:
        for el in plan.structural_elements:
            if not el.on_roof or not el.polygon:
                continue
            pts = " ".join(f"{to_svg(pt.x, pt.y)[0]:.1f},{to_svg(pt.x, pt.y)[1]:.1f}" for pt in el.polygon)
            body.append(f'<polygon points="{pts}" fill="#fee2e2" stroke="#dc2626" stroke-width="1.3"/>')

    # Panels + structural rail lines + anchor leg dots
    for p in draw_panels:
        sx, sy = to_svg(p.center_x_m, p.center_z_m)
        pw = max(14.0, p.width_m * scale)
        pl = max(20.0, p.length_m * scale)
        # Parallel mounting rails under each panel
        for ry in (sy - pl * 0.25, sy + pl * 0.25):
            body.append(f'<line x1="{sx-pw/2-4:.1f}" y1="{ry:.1f}" x2="{sx+pw/2+4:.1f}" y2="{ry:.1f}" stroke="#0284c7" stroke-width="2"/>')
        body.append(f'<rect x="{sx-pw/2:.1f}" y="{sy-pl/2:.1f}" width="{pw:.1f}" height="{pl:.1f}" fill="#e2e8f0" fill-opacity="0.45" stroke="#334155" stroke-width="1.3"/>')
        # Support leg markers
        for lx in (sx - pw * 0.35, sx + pw * 0.35):
            for ly in (sy - pl * 0.25, sy + pl * 0.25):
                body.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="2.6" fill="#d97706"/>')

    body.append(f'<text x="80" y="695" font-size="9" fill="#0f172a">Estimated Dead Load: {struct.estimated_dead_load_kg_per_sqm:.1f} kg/m² ({struct.estimated_dead_load_kn_per_sqm:.3f} kN/m²)  |  Rails: {struct.rail_total_length_m:.1f} m  |  Support Legs: {struct.support_column_count}  |  Anchors: {struct.anchor_point_count}</text>')

    return svg_sheet_shell(
        drawing_no="S-01",
        title="STRUCTURAL ROOFTOP ARRANGEMENT & ANCHOR PLAN",
        project_id=project.project_id,
        revision_label=project.revision_label,
        scale_text=f"~1:{max(25, int(1000/max(scale,1)))}",
        location=project.location_label,
        status_stamp="PRELIMINARY — NOT FOR CONSTRUCTION",
        generated_at=project.generated_at_iso,
        body_svg="\n".join(body),
        legend_items=[
            ("#e2e8f0", "PV Module Footprint"),
            ("#0284c7", "Mounting Rails (2 per row)"),
            ("#d97706", "Support Leg / Anchor Pt."),
            ("#fee2e2", "Obstruction / Exclusion"),
        ],
    )


def _render_s02_mounting_plan(project: EngineeringProjectData, struct: StructuralAssessmentResult) -> str:
    body = [
        '<text x="80" y="96" font-size="11" font-weight="bold" fill="#0f172a">TYPICAL MODULE TABLE PLAN VIEW (TOP VIEW — NOT TO FINAL SECTION SCALE)</text>',
        '<rect x="100" y="130" width="600" height="310" fill="#f8fafc" stroke="#334155" stroke-width="1.5"/>',
        # Rails
        '<rect x="115" y="195" width="570" height="10" fill="#0284c7"/>',
        '<rect x="115" y="365" width="570" height="10" fill="#0284c7"/>',
        # 4 representative modules showing mid & end clamps
        '<rect x="130" y="145" width="128" height="280" fill="#dbeafe" fill-opacity="0.45" stroke="#1e3a8a" stroke-width="1.8"/>',
        '<rect x="266" y="145" width="128" height="280" fill="#dbeafe" fill-opacity="0.45" stroke="#1e3a8a" stroke-width="1.8"/>',
        '<rect x="402" y="145" width="128" height="280" fill="#dbeafe" fill-opacity="0.45" stroke="#1e3a8a" stroke-width="1.8"/>',
        '<rect x="538" y="145" width="128" height="280" fill="#dbeafe" fill-opacity="0.45" stroke="#1e3a8a" stroke-width="1.8"/>',
    ]
    # Clamps
    for cx in (126, 262, 398, 534, 670):
        for cy in (200, 370):
            body.append(f'<rect x="{cx-4}" y="{cy-7}" width="8" height="14" fill="#d97706" stroke="#0f172a" stroke-width="0.6"/>')

    body.append('<text x="194" y="458" text-anchor="middle" font-size="9" fill="#0f172a">End Clamp</text>')
    body.append('<text x="262" y="458" text-anchor="middle" font-size="9" fill="#0f172a">Mid Clamp</text>')
    body.append(f'<text x="400" y="492" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#065f46">Module: {project.module_spec.length_m}m × {project.module_spec.width_m}m ({project.module_spec.wattage_wp} Wp)</text>')

    # Right summary card
    body.append('<rect x="750" y="130" width="380" height="310" rx="6" fill="#fffbeb" stroke="#d97706" stroke-width="1.5"/>')
    body.append('<text x="770" y="160" font-size="11" font-weight="bold" fill="#92400e">MOUNTING SYSTEM SCHEDULE</text>')
    rows = [
        f"System: {struct.mounting_type[:38]}",
        f"Total Modules: {struct.module_count} Nos",
        f"Tilt Angle: {struct.tilt_deg}° (Fixed)",
        f"Total Rail Length: {struct.rail_total_length_m:.1f} m",
        f"Support Legs: {struct.support_column_count} Nos",
        f"Anchor Points: {struct.anchor_point_count} Nos (Verify type)",
        "Material: HDG Steel / Anodized Al (Member size TBD)",
        "Fasteners: SS304 + EPDM Sealing Washers",
        "Status: Preliminary — PE Design Required",
    ]
    for i, r in enumerate(rows):
        body.append(f'<text x="770" y="{190 + i * 26}" font-size="9" fill="#1e293b">• {esc(r)}</text>')

    body.append('<rect x="100" y="540" width="1030" height="145" rx="6" fill="#f8fafc" stroke="#334155" stroke-width="1"/>')
    body.append('<text x="120" y="566" font-size="10" font-weight="bold" fill="#0f172a">LOAD TRANSFER PATH</text>')
    for i, step in enumerate(struct.load_transfer_path):
        body.append(f'<text x="120" y="{590 + i * 19}" font-size="9" fill="#334155">{esc(step)}</text>')

    return svg_sheet_shell(
        drawing_no="S-02",
        title="MOUNTING STRUCTURE PLAN & RAIL DETAILS",
        project_id=project.project_id,
        revision_label=project.revision_label,
        scale_text="NTS",
        location=project.location_label,
        status_stamp="PRELIMINARY — NOT FOR CONSTRUCTION",
        generated_at=project.generated_at_iso,
        body_svg="\n".join(body),
        legend_items=[
            ("#dbeafe", "PV Module Table"),
            ("#0284c7", "Longitudinal Support Rail"),
            ("#d97706", "Mid / End Clamps (SS304)"),
        ],
    )


def _render_s03_elevation_section(project: EngineeringProjectData, struct: StructuralAssessmentResult) -> str:
    tilt_rad = math.radians(max(5.0, struct.tilt_deg))
    mod_len_px = 260.0
    dx = mod_len_px * math.cos(tilt_rad)
    dy = mod_len_px * math.sin(tilt_rad)
    slab_y = 480.0
    front_x, front_y = 320.0, slab_y - 105.0
    rear_x, rear_y = front_x + dx, front_y - dy

    slab_label = (
        f"RCC Slab ({project.site_inputs.slab_thickness_mm:.0f} mm — User Entered)"
        if project.site_inputs.slab_thickness_mm
        else "Existing Roof Slab (Thickness & Grade UNVERIFIED)"
    )

    body = [
        '<text x="80" y="96" font-size="11" font-weight="bold" fill="#0f172a">TYPICAL SIDE ELEVATION &amp; STRUCTURAL SECTION (AA)</text>',
        # Roof Slab
        f'<rect x="110" y="{slab_y}" width="660" height="44" fill="#cbd5e1" stroke="#0f172a" stroke-width="2"/>',
        f'<text x="440" y="{slab_y+26}" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#0f172a">{esc(slab_label)}</text>',
        # Parapet Wall on left
        f'<rect x="110" y="{slab_y-95}" width="32" height="95" fill="#94a3b8" stroke="#0f172a" stroke-width="1.8"/>',
        f'<text x="126" y="{slab_y-106}" text-anchor="middle" font-size="8.5" fill="#334155">Parapet {project.parapet_height_m:.2f}m</text>',
        # Front & Rear Legs + Base Plates
        f'<line x1="{front_x+25}" y1="{front_y+8}" x2="{front_x+25}" y2="{slab_y}" stroke="#0284c7" stroke-width="8"/>',
        f'<line x1="{rear_x-25}" y1="{rear_y+8}" x2="{rear_x-25}" y2="{slab_y}" stroke="#0284c7" stroke-width="8"/>',
        f'<line x1="{front_x+25}" y1="{front_y+45}" x2="{rear_x-25}" y2="{rear_y+45}" stroke="#0284c7" stroke-width="4"/>',
        f'<rect x="{front_x+5}" y="{slab_y-8}" width="40" height="8" fill="#d97706" stroke="#0f172a"/>',
        f'<rect x="{rear_x-45}" y="{slab_y-8}" width="40" height="8" fill="#d97706" stroke="#0f172a"/>',
        # Tilted PV Module
        f'<line x1="{front_x}" y1="{front_y}" x2="{rear_x}" y2="{rear_y}" stroke="#1e3a8a" stroke-width="10"/>',
        f'<text x="{(front_x+rear_x)/2-20:.1f}" y="{(front_y+rear_y)/2-24:.1f}" text-anchor="middle" font-size="10" font-weight="bold" fill="#1e3a8a">Tilt: {struct.tilt_deg:.1f}° ({project.module_spec.short_name})</text>',
        # Wind uplift/downward arrow
        f'<line x1="{rear_x-90}" y1="{rear_y-50}" x2="{rear_x-90}" y2="{rear_y+12}" stroke="#dc2626" stroke-width="2"/>',
        f'<text x="{rear_x-90}" y="{rear_y-58}" text-anchor="middle" font-size="8.5" font-weight="bold" fill="#dc2626">IS 875 Wind + Dead Load</text>',
        # Right loading summary panel
        '<rect x="815" y="130" width="320" height="394" rx="6" fill="#fef2f2" stroke="#dc2626" stroke-width="1.5"/>',
        '<text x="833" y="158" font-size="10.5" font-weight="bold" fill="#991b1b">VERIFICATION &amp; LOADING GATES</text>',
        f'<text x="833" y="182" font-size="8.8" fill="#0f172a">Dead Load: {struct.estimated_dead_load_kg_per_sqm:.2f} kg/m² ({struct.estimated_dead_load_kn_per_sqm:.3f} kN/m²)</text>',
        f'<text x="833" y="202" font-size="8.8" fill="#0f172a">Total Added Mass: {struct.total_additional_dead_load_kg:,.1f} kg</text>',
        f'<text x="833" y="222" font-size="8.8" fill="#0f172a">Wind Pressure: {f"{struct.wind_pressure_kpa:.3f} kPa (Prelim)" if struct.wind_pressure_kpa else "PENDING INPUT"}</text>',
        '<text x="833" y="252" font-size="9" font-weight="bold" fill="#991b1b">Missing Verification Inputs:</text>',
    ]
    for i, m in enumerate(struct.missing_structural_inputs[:7]):
        body.append(f'<text x="833" y="{272 + i * 20}" font-size="8" fill="#7f1d1d">• {esc(m[:44])}</text>')

    body.append('<text x="833" y="450" font-size="8.5" font-weight="bold" fill="#991b1b">PE SIGN-OFF REQUIRED:</text>')
    body.append('<text x="833" y="468" font-size="7.8" fill="#7f1d1d">Member sizes, anchor embedment,</text>')
    body.append('<text x="833" y="482" font-size="7.8" fill="#7f1d1d">concrete strength &amp; waterproofing</text>')
    body.append('<text x="833" y="496" font-size="7.8" fill="#7f1d1d">must be certified by a licensed PE.</text>')

    return svg_sheet_shell(
        drawing_no="S-03",
        title="MOUNTING STRUCTURE ELEVATION & SECTION",
        project_id=project.project_id,
        revision_label=project.revision_label,
        scale_text="NTS",
        location=project.location_label,
        status_stamp="PRELIMINARY — PE CERTIFICATION REQ.",
        generated_at=project.generated_at_iso,
        body_svg="\n".join(body),
        legend_items=[
            ("#1e3a8a", "Tilted Solar Module"),
            ("#0284c7", "Support Legs & Bracing"),
            ("#d97706", "Base Plate & Anchors"),
            ("#dc2626", "Design Load / PE Warning"),
        ],
    )


def populate_structural_svgs(
    project: EngineeringProjectData,
    plan: Optional[BuildingPlanModel],
    panels: List[PlacedSolarPanel3D],
    struct: StructuralAssessmentResult,
) -> StructuralAssessmentResult:
    struct.svg_roof_arrangement = _render_s01_roof_arrangement(project, plan, panels, struct)
    struct.svg_mounting_plan = _render_s02_mounting_plan(project, struct)
    struct.svg_elevation_section = _render_s03_elevation_section(project, struct)
    return struct


def export_structural_pdf(struct: StructuralAssessmentResult) -> bytes:
    return svgs_to_a3_pdf_bytes([struct.svg_roof_arrangement, struct.svg_mounting_plan, struct.svg_elevation_section])


def export_structural_dxf(
    project: EngineeringProjectData,
    plan: Optional[BuildingPlanModel],
    panels: List[PlacedSolarPanel3D],
    struct: StructuralAssessmentResult,
) -> bytes:
    doc = new_dxf_document()
    msp = doc.modelspace()
    draw_dxf_border_and_title(msp, "PRELIMINARY STRUCTURAL LAYOUT (S-01..S-03)", "S-01..S-03", project.project_id, project.revision_label)

    draw_panels = _ensure_panels(project, panels)
    ox, oy = 30.0, 55.0
    scale = 6.0

    if plan and plan.footprint_polygon:
        pts = [(ox + p.x * scale, oy + p.y * scale) for p in plan.footprint_polygon]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "ROOF_OUTLINE"})

    for p in draw_panels:
        cx, cy = ox + p.center_x_m * scale, oy + p.center_z_m * scale
        hw, hl = (p.width_m * scale) / 2.0, (p.length_m * scale) / 2.0
        msp.add_lwpolyline([(cx - hw, cy - hl), (cx + hw, cy - hl), (cx + hw, cy + hl), (cx - hw, cy + hl)], close=True, dxfattribs={"layer": "PV_PANELS"})
        for ry in (cy - hl * 0.5, cy + hl * 0.5):
            msp.add_line((cx - hw - 1.5, ry), (cx + hw + 1.5, ry), dxfattribs={"layer": "RAILS"})

    msp.add_text(f"DEAD LOAD: {struct.estimated_dead_load_kg_per_sqm:.2f} kg/sqm ({struct.estimated_dead_load_kn_per_sqm:.3f} kN/sqm) | RAILS: {struct.rail_total_length_m:.1f} m | LEGS: {struct.support_column_count}", dxfattribs={"layer": "TEXT", "height": 3.0, "insert": (25, 265)})
    msp.add_text("PRELIMINARY ONLY — EXISTING ROOF SLAB CAPACITY UNVERIFIED WITHOUT PE REVIEW", dxfattribs={"layer": "TEXT", "height": 3.0, "insert": (25, 258)})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
