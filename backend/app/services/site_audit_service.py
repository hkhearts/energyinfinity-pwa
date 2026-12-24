"""Comprehensive Solar Site Audit Report generator (structured model + multi-page A4 PDF).

Explicitly distinguishes desktop feasibility, AI-derived CAD observations, user-confirmed inputs,
site photographs, and physically verified site audit findings — never claims a physical site visit occurred.
"""

from datetime import datetime, timezone
from typing import List

import fitz

from app.services.ei_logo import stamp_ei_logo
from app.schemas.engineering import (
    ElectricalDesignResult,
    EngineeringProjectData,
    RiskObservation,
    SiteAuditReportResult,
    StructuralAssessmentResult,
)


def generate_site_audit_report(
    project: EngineeringProjectData,
    elec: ElectricalDesignResult,
    struct: StructuralAssessmentResult,
) -> SiteAuditReportResult:
    inputs = project.site_inputs
    basis_parts = ["Desktop Feasibility"]
    if project.has_cad_data:
        basis_parts.append("AI/CAD Drawing Analysis")
    if inputs.uploaded_photo_count > 0:
        basis_parts.append(f"Uploaded Photos ({inputs.uploaded_photo_count})")
    if inputs.physical_site_visit_completed:
        basis_parts.append("Physical Site Visit Completed")

    visit_notice = (
        f"Physical site visit marked completed by {inputs.inspector_name or 'inspector'}. Verify all signed measurements on site."
        if inputs.physical_site_visit_completed
        else "DESKTOP PRELIMINARY ASSESSMENT ONLY — No physical site visit has been completed. Do NOT treat this report as a certified on-site inspection."
    )

    project_summary = {
        "Project ID": f"{project.project_id} ({project.revision_label})",
        "Consumer Name": project.consumer_name,
        "Consumer Number": project.consumer_number,
        "Location / Site": project.location_label,
        "Electricity Provider": project.electricity_provider,
        "Tariff Category": project.tariff_category,
        "System Type": project.system_type.replace("_", "-").title(),
        "Proposed Capacity": f"{project.dc_capacity_kwp:.2f} kWp DC ({project.module_count} × {project.module_spec.short_name})",
        "Inverter Selection": f"{elec.inverter.ac_rating_kw:.1f} kW AC ({elec.inverter.phase})",
        "Audit Basis": " + ".join(basis_parts),
    }

    consumption_notes = (
        [
            f"Monthly equivalent consumption: {project.monthly_units_kwh:.1f} kWh/month (Annual estimate: {project.annual_units_kwh:,.0f} kWh/year).",
            f"Recommended bill-based capacity: {project.recommended_capacity_kw} kW | Selected engineering capacity: {project.dc_capacity_kwp:.2f} kWp DC.",
            f"Estimated Year-1 solar generation: {project.estimated_annual_gen_kwh:,.0f} kWh/year (planning assumption — not guaranteed).",
        ]
        if project.has_bill_data and project.monthly_units_kwh is not None
        else ["Electricity bill not yet attached — upload bill to match proposed solar capacity against actual tariff-slab consumption."]
    )

    roof_notes = (
        [
            f"Building footprint: {project.building_width_m:.1f} m × {project.building_length_m:.1f} m (height: {project.building_height_m:.1f} m).",
            f"Total roof area: {project.total_roof_area_sqm:.1f} m² | Usable solar area: {project.usable_roof_area_sqm:.1f} m² (after setbacks & obstructions).",
            f"Max physical rooftop fit: {project.max_physical_roof_kwp:.2f} kWp DC | Selected layout: {project.module_count} panels ({project.dc_capacity_kwp:.2f} kWp DC).",
        ]
        if project.has_cad_data and project.usable_roof_area_sqm is not None
        else ["No calibrated CAD/rooftop plan attached — roof dimensions and exact panel layout require drawing upload or physical tape measurement."]
    )

    facade_notes = [
        f"Supplemental exterior wall / facade solar potential: {project.facade_panel_count} panels ({project.facade_dc_kwp:.2f} kWp DC), tracked separately from rooftop capacity."
        if project.facade_panel_count > 0
        else "No exterior wall/facade solar panels selected or feasible on current surfaces.",
        "Facade installations require dedicated wind-load and structural anchorage verification independent of rooftop design.",
    ]

    shading_notes = [
        "Preliminary shading derating applied based on parapet height and CAD rooftop obstructions (if provided).",
        "On-site solar pathfinder / horizon sun-path measurement is recommended to verify adjacent buildings, trees, and water tanks.",
    ]

    elec_notes = [
        f"Sanctioned load from bill: {project.sanctioned_load_kw} kW." if project.sanctioned_load_kw else "Sanctioned load not confirmed — verify utility meter capacity before net-metering application.",
        f"Proposed inverter: {elec.inverter.ac_rating_kw:.1f} kW {elec.inverter.phase}, {elec.string_count} PV string(s), DC/AC ratio {elec.dc_ac_ratio:.2f}.",
        f"Inverter location: {elec.inverter_location_label} ({'ASSUMED' if elec.inverter_location_is_assumed else 'CONFIRMED'}).",
        f"DC cable: {elec.dc_cable_sizing.size_sqmm:.0f} mm² Cu ({elec.dc_cable_sizing.length_m:.1f} m, ΔV {elec.dc_cable_sizing.voltage_drop_pct}%). AC cable: {elec.ac_cable_sizing.size_sqmm:.0f} mm² Cu ({elec.ac_cable_sizing.length_m:.1f} m, ΔV {elec.ac_cable_sizing.voltage_drop_pct}%).",
        f"Earthing: {elec.earthing_electrode_count} chemical earth pits (IS 3043). Lightning protection: {elec.lightning_protection_status}",
    ]

    struct_notes = [
        f"Roof construction material: {inputs.roof_material or 'NOT SPECIFIED — confirm on site'}.",
        f"Slab thickness: {f'{inputs.slab_thickness_mm:.0f} mm' if inputs.slab_thickness_mm else 'UNVERIFIED'} | Concrete grade: {inputs.concrete_grade or 'UNVERIFIED'}.",
        f"Estimated additional dead load: {struct.estimated_dead_load_kg_per_sqm:.2f} kg/m² ({struct.estimated_dead_load_kn_per_sqm:.3f} kN/m²).",
        f"Wind load status: {struct.wind_load_status}",
        "Do NOT assume the roof structure can safely carry this system solely because modules fit geometrically.",
    ]

    access_notes = [
        "Verify staircase/ladder access width for safe hoisting of 2.28m solar modules and maintenance cleaning crew.",
        "Confirm water supply point on roof for periodic module cleaning and maintain minimum 0.45m edge setback / walkways.",
    ]

    # Risk & Observation Register
    obs: List[RiskObservation] = []
    idx = 1

    def add_obs(sev: str, cat: str, desc: str, ev: str, impact: str, action: str, st: str):
        nonlocal idx
        obs.append(
            RiskObservation(
                obs_id=f"OBS-{idx:02d}",
                severity=sev,  # type: ignore[arg-type]
                category=cat,
                description=desc,
                evidence_source=ev,  # type: ignore[arg-type]
                potential_impact=impact,
                recommended_action=action,
                status=st,  # type: ignore[arg-type]
            )
        )
        idx += 1

    if not inputs.physical_site_visit_completed:
        add_obs(
            "high", "Site Verification",
            "No physical site audit completed yet; findings rely on desktop data / uploaded drawings.",
            "desktop_feasibility", "Hidden roof defects, electrical panel limits, or unmodeled shadows may exist.",
            "Conduct physical site audit before procurement or drilling.", "unverified_assumption",
        )
    if struct.missing_structural_inputs:
        add_obs(
            "high", "Structural",
            f"Missing structural inputs: {', '.join(struct.missing_structural_inputs[:3])}.",
            "desktop_feasibility", "Slab load-bearing capacity and wind anchorage cannot be certified.",
            "Engage licensed structural engineer (PE) to inspect slab & approve mounting/anchor design.", "unverified_assumption",
        )
    if not elec.inverter_location_is_assumed:
        pass
    else:
        add_obs(
            "medium", "Electrical Routing",
            "Inverter location and exact AC cable route are currently assumed.",
            "desktop_feasibility", "Final cable lengths, voltage drop, and conduit quantities may change.",
            "Confirm shaded, ventilated inverter wall location near main DB during site visit.", "unverified_assumption",
        )
    if not project.has_cad_data:
        add_obs(
            "medium", "Rooftop Geometry",
            "Calibrated CAD/rooftop plan not attached to project.",
            "desktop_feasibility", "Layout, mounting rail count, and string routing are estimates only.",
            "Upload CAD/DXF rooftop drawing or measure roof dimensions directly.", "potential_risk",
        )
    if project.max_physical_roof_kwp and project.recommended_capacity_kw and project.max_physical_roof_kwp < project.recommended_capacity_kw:
        add_obs(
            "medium", "Capacity Constraint",
            f"Usable rooftop fits {project.max_physical_roof_kwp:.2f} kWp vs bill recommendation {project.recommended_capacity_kw} kW.",
            "ai_cad_derived", "Partial bill offset unless higher-efficiency modules or facade solar are evaluated.",
            "Review HJT 580 Wp modules or supplemental facade solar options.", "confirmed_issue",
        )
    for note in inputs.site_observations:
        if note.strip():
            add_obs("info", "User Observation", note.strip(), "user_confirmed", "Requires engineering review during detailed design.", "Verify against layout & BOQ.", "confirmed_issue")

    conclusion = (
        f"Project {project.project_id} ({project.dc_capacity_kwp:.2f} kWp DC / {elec.inverter.ac_rating_kw:.1f} kW AC) is "
        f"preliminarily feasible from a solar generation standpoint ({project.estimated_annual_gen_kwh:,.0f} kWh/yr est.), "
        f"subject to physical site audit, DISCOM sanctioned-load verification, certified manufacturer datasheets, and PE structural sign-off."
    )

    next_steps = [
        "1. Complete physical site visit to verify roof condition, slab thickness, and waterproofing.",
        "2. Confirm inverter, DCDB, ACDB, and earth pit locations and exact cable routes.",
        "3. Obtain certified module & inverter datasheets and PE structural wind-load approval.",
        f"4. Submit net-metering feasibility application to {project.govt_scheme.discom}.",
        "5. Regenerate SolarIQ Engineering Package (Rev +1) with confirmed site inputs before execution.",
    ]

    return SiteAuditReportResult(
        project_id=project.project_id,
        revision_label=project.revision_label,
        audit_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        assessment_basis=" + ".join(basis_parts),
        physical_visit_notice=visit_notice,
        project_summary=project_summary,
        consumption_assessment=consumption_notes,
        building_and_rooftop_assessment=roof_notes,
        exterior_wall_assessment=facade_notes,
        shading_and_environment_assessment=shading_notes,
        electrical_infrastructure_assessment=elec_notes,
        structural_feasibility_assessment=struct_notes,
        accessibility_assessment=access_notes,
        observations=obs,
        conclusion_summary=conclusion,
        next_steps=next_steps,
    )


def export_site_audit_pdf(project: EngineeringProjectData, audit: SiteAuditReportResult) -> bytes:
    doc = fitz.open()
    pw, ph = 595.28, 841.89  # A4 portrait
    m = 42.0

    # Cover Page
    p1 = doc.new_page(width=pw, height=ph)
    p1.draw_rect(fitz.Rect(0, 0, pw, 220), fill=(0.008, 0.45, 0.72))
    stamp_ei_logo(p1, fitz.Rect(m, 34, m + 56, 90))
    p1.insert_text((m + 68, 66), "ENERGY INFINITY", fontsize=16, color=(1, 1, 1))
    p1.insert_text((m + 68, 84), "Solar + Wind Intelligence & Engineering", fontsize=9.5, color=(0.82, 0.96, 1.0))
    p1.insert_text((m, 118), "Comprehensive Solar", fontsize=26, color=(1, 1, 1))
    p1.insert_text((m, 148), "Site Audit Report", fontsize=26, color=(1, 1, 1))
    p1.insert_text((m, 185), f"Project ID: {audit.project_id}  |  {audit.revision_label}  |  Date: {audit.audit_date}", fontsize=10, color=(0.86, 0.98, 0.93))

    p1.draw_rect(fitz.Rect(m, 248, pw - m, 304), fill=(1, 0.98, 0.92), color=(0.85, 0.47, 0.02), width=1)
    p1.insert_textbox(fitz.Rect(m + 10, 256, pw - m - 10, 298), audit.physical_visit_notice, fontsize=9, color=(0.57, 0.25, 0.05))

    y = 330.0
    p1.insert_text((m, y), "PROJECT IDENTIFICATION", fontsize=11, color=(0.024, 0.373, 0.275))
    y += 12
    for k, v in audit.project_summary.items():
        p1.draw_rect(fitz.Rect(m, y, pw - m, y + 22), color=(0.88, 0.91, 0.94), width=0.5)
        p1.insert_text((m + 8, y + 14), k, fontsize=8.5, color=(0.3, 0.35, 0.43))
        p1.insert_text((m + 175, y + 14), str(v)[:55], fontsize=8.5, color=(0.06, 0.09, 0.16))
        y += 22

    # Content Pages
    def new_body_page(title: str):
        pg = doc.new_page(width=pw, height=ph)
        pg.draw_rect(fitz.Rect(0, 0, pw, 42), fill=(0.95, 0.97, 0.98))
        pg.insert_text((m, 26), f"SOLARIQ SITE AUDIT REPORT  |  {audit.project_id} ({audit.revision_label})  |  {title}", fontsize=8.5, color=(0.024, 0.373, 0.275))
        return pg

    p2 = new_body_page("TECHNICAL ASSESSMENTS")
    y = 66.0

    def draw_section(page, heading: str, bullets: List[str], cur_y: float) -> float:
        page.insert_text((m, cur_y), heading, fontsize=10.5, color=(0.024, 0.373, 0.275))
        cur_y += 14
        for b in bullets:
            h_used = page.insert_textbox(fitz.Rect(m + 8, cur_y, pw - m, cur_y + 42), f"• {b}", fontsize=8.5, color=(0.15, 0.2, 0.28))
            cur_y += max(18.0, 42.0 - h_used + 4.0) if h_used >= 0 else 28.0
        return cur_y + 8

    for heading, bullets in [
        ("1. Electricity Consumption Assessment", audit.consumption_assessment),
        ("2. Building & Rooftop Assessment", audit.building_and_rooftop_assessment),
        ("3. Exterior Wall / Facade Potential", audit.exterior_wall_assessment),
        ("4. Shading & Environmental Assessment", audit.shading_and_environment_assessment),
        ("5. Electrical Infrastructure Readiness", audit.electrical_infrastructure_assessment),
        ("6. Structural Feasibility Assessment", audit.structural_feasibility_assessment),
        ("7. Accessibility & Maintenance", audit.accessibility_assessment),
    ]:
        if y > ph - 120:
            p2 = new_body_page("TECHNICAL ASSESSMENTS (CONT.)")
            y = 66.0
        y = draw_section(p2, heading, bullets, y)

    # Risk & Observation Register + Conclusion
    p3 = new_body_page("RISK REGISTER & CONCLUSION")
    y = 66.0
    p3.insert_text((m, y), "8. Risk & Observation Register", fontsize=11, color=(0.024, 0.373, 0.275))
    y += 16
    for o in audit.observations:
        if y > ph - 130:
            p3 = new_body_page("RISK REGISTER (CONT.)")
            y = 66.0
        sev_col = (0.99, 0.92, 0.92) if o.severity == "high" else (1.0, 0.98, 0.92) if o.severity == "medium" else (0.95, 0.97, 0.99)
        p3.draw_rect(fitz.Rect(m, y, pw - m, y + 48), fill=sev_col, color=(0.82, 0.85, 0.89), width=0.6)
        p3.insert_text((m + 6, y + 12), f"{o.obs_id} [{o.severity.upper()}] {o.category}  —  {o.status.replace('_', ' ')} ({o.evidence_source.replace('_', ' ')})", fontsize=7.8, color=(0.06, 0.09, 0.16))
        p3.insert_text((m + 6, y + 26), o.description[:95], fontsize=7.5, color=(0.2, 0.25, 0.33))
        p3.insert_text((m + 6, y + 39), f"Action: {o.recommended_action[:92]}", fontsize=7.3, color=(0.024, 0.373, 0.275))
        y += 54

    y += 10
    p3.insert_text((m, y), "9. Final Site Audit Conclusion", fontsize=11, color=(0.024, 0.373, 0.275))
    y += 14
    p3.insert_textbox(fitz.Rect(m, y, pw - m, y + 60), audit.conclusion_summary, fontsize=8.8, color=(0.12, 0.16, 0.23))
    y += 58
    for step in audit.next_steps:
        p3.insert_text((m + 6, y), step[:95], fontsize=8.2, color=(0.15, 0.2, 0.28))
        y += 14

    y += 22
    p3.draw_rect(fitz.Rect(m, y, pw - m, y + 54), color=(0.6, 0.65, 0.72), width=0.8)
    p3.insert_text((m + 10, y + 18), "Prepared By (Software): SolarIQ Engineering Engine", fontsize=8, color=(0.3, 0.35, 0.43))
    p3.insert_text((m + 10, y + 38), "Reviewed By (PE Electrical / Structural): ________________________    Date: ____________", fontsize=8, color=(0.3, 0.35, 0.43))

    out = doc.tobytes(deflate=True)
    doc.close()
    return out
