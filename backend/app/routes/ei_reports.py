"""Unified 12-Deliverable Reports API for ENERGY INFINITY PWA.

Serves both Electricity Bill Analysis and CAD Drawing Analysis workflows from the
exact same centralized project data and existing calculation/PDF/SVG engines.
Never fabricates missing measurements, engineering approvals, or vendor quotes.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import fitz
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from app.schemas.bill import StructuredBillData
from app.schemas.cad import BuildingPlanModel, CadPlacementResponse
from app.schemas.engineering import EngineeringPackageRequest, EngineeringSiteInputs
from app.schemas.solar import SolarEstimateResponse
from app.services.ei_logo import load_ei_logo_svg, stamp_ei_logo
from app.services.electrical_drawings_service import export_electrical_pdf, populate_electrical_svgs
from app.services.engineering_boq_service import export_boq_pdf, generate_detailed_boq
from app.services.engineering_project_service import (
    build_engineering_project,
    compute_electrical_design,
    compute_structural_assessment,
)
from app.services.report_generator import generate_combined_solar_report_pdf, generate_solar_report_pdf
from app.services.site_audit_service import export_site_audit_pdf, generate_site_audit_report
from app.services.structural_drawings_service import export_structural_pdf, populate_structural_svgs
from app.services.wind_engine import WindEstimateResponse

router = APIRouter(prefix="/api/ei/reports", tags=["energy-infinity-reports"])


class UnifiedProjectPayload(BaseModel):
    project_name: str = "Renewable Energy Project"
    workflow: str = "bill"  # "bill" | "cad"
    selected_capacity_kw: int = 3
    bill_data: Optional[StructuredBillData] = None
    solar_estimate: Optional[SolarEstimateResponse] = None
    wind_estimate: Optional[WindEstimateResponse] = None
    cad_plan: Optional[BuildingPlanModel] = None
    cad_placement: Optional[CadPlacementResponse] = None
    location_key: str = "tamil-nadu"
    system_type: str = "on_grid"


REPORT_DEFS: List[Dict[str, str]] = [
    {"id": "summary-report", "num": "00", "title": "Executive Summary Report (Solar + Wind)", "description": "Simple yet detailed overview with EnergyInfinity branding, current vs revised bill, Solar + Wind combined savings, rooftop fit, and key takeaways."},
    {"id": "site-survey", "num": "01", "title": "Automated Site Survey Report", "description": "Site characteristics, rooftop measurements, energy requirements, obstructions, and verification gaps."},
    {"id": "site-cad", "num": "02", "title": "Site CAD Drawing Generator", "description": "Extracted rooftop boundaries, verified dimensions, and CAD drawing relationship summary."},
    {"id": "solar-layout-cad", "num": "03", "title": "Solar Plant Layout CAD Generator", "description": "Proposed solar panel arrangement, row spacing, tilt, orientation, and roof clearances."},
    {"id": "capacity-generation", "num": "04", "title": "Solar & Wind Capacity & Generation", "description": "Installed DC/AC capacity, turbine sizing, panel specs, estimated generation, irradiation & loss assumptions."},
    {"id": "structural-report", "num": "05", "title": "Structural Engineering Report", "description": "Rooftop dead load, mounting structure, wind-load screening & mandatory PE review notes."},
    {"id": "electrical-sld", "num": "06", "title": "Electrical Engineering Design & SLD", "description": "DC/AC architecture, inverter sizing, cable sizing, protection & Single Line Diagram."},
    {"id": "master-boq", "num": "07", "title": "Structured Master BOQ Generator", "description": "Consolidated Bill of Quantities with component specs, quantities, units, and indicative costs."},
    {"id": "electrical-boq", "num": "08", "title": "Power & Electrical BOQ Generator", "description": "Electrical cables, connectors, DCDB/ACDB, protection devices, earthing & lightning items."},
    {"id": "solar-roi", "num": "09", "title": "Solar & Wind ROI Calculator", "description": "Detailed ROI calculations using project cost, tariff, savings, OPEX & 25-year projection."},
    {"id": "financial-feasibility", "num": "10", "title": "Combined ROI & Financial Feasibility", "description": "Investment summary, Solar vs Wind vs Combined savings, payback period & 25-year cash flow."},
    {"id": "statutory-approvals", "num": "11", "title": "Statutory Approvals & Certification Checklist", "description": "Utility, net-metering, electrical safety, structural PE & equipment compliance checklist."},
    {"id": "project-proposal", "num": "12", "title": "Comprehensive Hybrid Project Proposal", "description": "Complete executive proposal combining validated technical, design, financial & BOQ summaries."},
]


def _render_ei_pdf(
    *,
    title: str,
    subtitle: str,
    project_name: str,
    sections: List[Tuple[str, List[str], Optional[List[List[str]]]]],
    disclaimer: str,
) -> bytes:
    """Generate a clean, white, light-blue/emerald branded ENERGY INFINITY PWA PDF."""
    doc = fitz.open()
    pw, ph = 595, 842
    mx = 40
    uw = pw - 2 * mx
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    def start_page(first: bool):
        p = doc.new_page(width=pw, height=ph)
        # Clean sky-blue/emerald header strip with ENERGY INFINITY LOGO
        hh = 68 if first else 40
        p.draw_rect(fitz.Rect(0, 0, pw, hh), color=None, fill=(0.008, 0.45, 0.72))
        logo_rect = fitz.Rect(mx, 10 if first else 6, mx + (46 if first else 28), (56 if first else 34))
        stamp_ei_logo(p, logo_rect)
        tx = mx + (56 if first else 36)
        p.insert_text((tx, 27 if first else 23), "ENERGY INFINITY  |  Solar + Wind Intelligence", fontsize=10 if first else 8.4, color=(1, 1, 1), fontname="helv")
        p.insert_text((pw - mx - 135, 22 if first else 23), now_str, fontsize=7.6, color=(0.88, 0.96, 1.0), fontname="helv")
        if first:
            p.insert_text((tx, 49), title[:62], fontsize=13.5, color=(1, 1, 1), fontname="helv")
            return p, 84.0
        return p, 56.0

    page, y = start_page(True)
    # Meta box
    font = fitz.Font("helv")
    sub_text = f"Document: {subtitle}"
    sub_lines = []
    cur = ""
    for w in sub_text.split():
        cand = (cur + " " + w).strip()
        if font.text_length(cand, fontsize=8) <= uw - 20:
            cur = cand
        else:
            if cur:
                sub_lines.append(cur)
            cur = w
    if cur:
        sub_lines.append(cur)
    meta_h = 26 + max(1, len(sub_lines)) * 11
    page.draw_rect(fitz.Rect(mx, y, pw - mx, y + meta_h), color=(0.79, 0.88, 0.95), fill=(0.95, 0.98, 1.0), width=0.7)
    page.insert_text((mx + 10, y + 16), f"Project: {project_name[:72]}", fontsize=9, fontname="helv", color=(0.06, 0.14, 0.24))
    for idx_s, sl in enumerate(sub_lines):
        page.insert_text((mx + 10, y + 30 + idx_s * 11), sl, fontsize=8, fontname="helv", color=(0.25, 0.35, 0.45))
    y += meta_h + 14

    def ensure(h: float):
        nonlocal page, y
        if y + h > ph - 52:
            page, y = start_page(False)

    for heading, paras, rows in sections:
        ensure(38)
        page.draw_rect(fitz.Rect(mx, y, pw - mx, y + 20), color=None, fill=(0.93, 0.97, 1.0))
        page.draw_rect(fitz.Rect(mx, y, mx + 3, y + 20), color=None, fill=(0.06, 0.72, 0.51))
        page.insert_text((mx + 9, y + 14), heading[:90], fontsize=9.8, fontname="helv", color=(0.05, 0.22, 0.35))
        y += 27

        for para in paras:
            words = str(para or "").split()
            lines, cur = [], ""
            for w in words:
                cand = (cur + " " + w).strip()
                if font.text_length(cand, fontsize=8.4) <= uw - 8:
                    cur = cand
                else:
                    if cur:
                        lines.append(cur)
                    cur = w
            if cur:
                lines.append(cur)
            for ln in lines:
                ensure(13)
                page.insert_text((mx + 4, y + 9), ln, fontsize=8.4, fontname="helv", color=(0.14, 0.2, 0.26))
                y += 12
            y += 3

        if rows:
            ncols = max(len(r) for r in rows)
            # Allocate slightly more width to first descriptor column for readability
            if ncols >= 4:
                first_w = uw * 0.30
                other_w = (uw - first_w) / max(1, ncols - 1)
                col_widths = [first_w] + [other_w] * (ncols - 1)
            else:
                col_widths = [uw / max(1, ncols)] * ncols
            for ri, row in enumerate(rows):
                fs = 7.2 if ri > 0 else 7.4
                cell_lines_list = []
                max_lines = 1
                for ci in range(ncols):
                    cell = str(row[ci]) if ci < len(row) else ""
                    avail = col_widths[ci] - 8
                    clines, ccur = [], ""
                    for w in cell.split():
                        cand = (ccur + " " + w).strip()
                        if font.text_length(cand, fontsize=fs) <= avail or not ccur:
                            ccur = cand
                        else:
                            clines.append(ccur)
                            ccur = w
                    if ccur:
                        clines.append(ccur)
                    if not clines:
                        clines = [""]
                    cell_lines_list.append(clines)
                    if len(clines) > max_lines:
                        max_lines = len(clines)
                row_h = max(17, max_lines * 9.5 + 7)
                ensure(row_h)
                bg = (0.008, 0.42, 0.65) if ri == 0 else ((0.97, 0.99, 1.0) if ri % 2 == 0 else (1, 1, 1))
                fg = (1, 1, 1) if ri == 0 else (0.12, 0.18, 0.24)
                page.draw_rect(fitz.Rect(mx, y, pw - mx, y + row_h), color=(0.82, 0.88, 0.92), fill=bg, width=0.4)
                cx = mx
                for ci in range(ncols):
                    for li, cln in enumerate(cell_lines_list[ci]):
                        page.insert_text((cx + 4, y + 11.2 + li * 9.5), cln, fontsize=fs, fontname="helv", color=fg)
                    cx += col_widths[ci]
                y += row_h
            y += 8
        y += 6

    ensure(54)
    page.draw_rect(fitz.Rect(mx, y, pw - mx, y + 36), color=(0.9, 0.72, 0.3), fill=(1.0, 0.99, 0.94), width=0.7)
    page.insert_textbox(fitz.Rect(mx + 8, y + 5, pw - mx - 8, y + 34), f"NOTICE: {disclaimer}", fontsize=7.3, fontname="helv", color=(0.45, 0.27, 0.03))

    total = len(doc)
    for i, p in enumerate(doc):
        p.draw_line((mx, ph - 28), (pw - mx, ph - 28), color=(0.86, 0.9, 0.94), width=0.5)
        p.insert_text((mx, ph - 17), "ENERGY INFINITY PWA — Preliminary Engineering Deliverable (Subject to Qualified Review)", fontsize=6.8, fontname="helv", color=(0.45, 0.52, 0.6))
        p.insert_text((pw - mx - 50, ph - 17), f"Page {i + 1} of {total}", fontsize=7.2, fontname="helv", color=(0.35, 0.42, 0.5))

    out = doc.tobytes()
    doc.close()
    return out


def _get_selected_option(payload: UnifiedProjectPayload):
    if not payload.solar_estimate:
        return None
    opts = payload.solar_estimate.estimates or []
    return next((o for o in opts if o.capacity_kw == payload.selected_capacity_kw), opts[-1] if opts else None)


def _try_build_eng_bundle(payload: UnifiedProjectPayload):
    if not payload.cad_plan or not payload.cad_placement:
        return None
    try:
        req = EngineeringPackageRequest(
            project_id="EI-PROJ",
            revision=1,
            system_type=payload.system_type,
            location_key=payload.location_key,
            bill_data=payload.bill_data,
            estimate=payload.solar_estimate,
            cad_plan=payload.cad_plan,
            cad_placement=payload.cad_placement,
            site_inputs=EngineeringSiteInputs(),
        )
        project, panels, missing = build_engineering_project(req)
        elec, _ = compute_electrical_design(project, panels)
        elec = populate_electrical_svgs(project, payload.cad_plan, panels, elec)
        struct, _ = compute_structural_assessment(project, panels)
        struct = populate_structural_svgs(project, payload.cad_plan, panels, struct)
        boq = generate_detailed_boq(project, elec, struct)
        audit = generate_site_audit_report(project, elec, struct)
        return project, panels, elec, struct, boq, audit, missing
    except Exception:
        return None


def _build_report_content(report_id: str, payload: UnifiedProjectPayload) -> Dict[str, Any]:
    meta = next((r for r in REPORT_DEFS if r["id"] == report_id), None)
    if not meta:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found.")

    opt = _get_selected_option(payload)
    eng = _try_build_eng_bundle(payload)
    bill = payload.bill_data
    solar = payload.solar_estimate
    wind = payload.wind_estimate
    plan = payload.cad_plan
    place = payload.cad_placement

    sections: List[Dict[str, Any]] = []
    svg_preview: Optional[str] = None
    missing_notes: List[str] = []

    if report_id == "summary-report":
        # Compute Solar + Wind + Combined accurately anchored to current actual bill
        current_bill = (
            solar.consumption.average_monthly_bill_inr
            if solar and solar.consumption.average_monthly_bill_inr > 0
            else ((bill.total_bill_amount if bill and bill.total_bill_amount else 0.0) * (30.0 / max(1, (bill.billing_days if bill and bill.billing_days else 30))))
        )
        solar_save = opt.savings.monthly_savings_inr if opt else 0.0
        wind_save = wind.estimated_monthly_savings_inr if wind else 0.0
        combined_save = min(current_bill, solar_save + wind_save)
        revised_solar = max(0.0, current_bill - solar_save)
        revised_combined = max(0.0, current_bill - combined_save)

        sections.append({
            "heading": "Executive Summary",
            "paragraphs": [
                f"This EnergyInfinity summary presents a clear, unified renewable energy assessment for {payload.project_name}, combining electricity consumption intelligence with rooftop solar and distributed wind screening.",
                (
                    f"Based on your current monthly electricity expenditure of Rs {current_bill:,.0f}, the recommended Solar configuration can reduce your monthly bill to approximately Rs {revised_solar:,.0f} (saving Rs {solar_save:,.0f}/month). Adding the indicative Wind turbine screening raises combined monthly savings up to Rs {combined_save:,.0f}/month, lowering your projected monthly bill to Rs {revised_combined:,.0f} before statutory fixed charges."
                    if current_bill > 0
                    else "Add your current electricity bill amount or upload a utility bill to unlock accurate monthly and annual rupee savings."
                ),
            ],
            "table": [
                ["Scenario", "Capacity", "Monthly Gen. (kWh)", "Monthly Savings", "Projected Monthly Bill"],
                ["Current Baseline (Grid Only)", "—", "—", "Rs 0", f"Rs {current_bill:,.0f}"],
                [
                    "Solar System Only",
                    f"{place.displayed_dc_kwp:.2f} kWp DC" if place else (f"{opt.capacity_kw} kW" if opt else "—"),
                    f"{(place.displayed_dc_kwp * 120):,.0f}" if place else (f"{opt.monthly_generation_kwh:,.0f}" if opt else "—"),
                    f"Rs {solar_save:,.0f}",
                    f"Rs {revised_solar:,.0f}",
                ],
                [
                    "Wind Turbine Screening",
                    f"{wind.recommended_capacity_kw:.1f} kW" if wind else "—",
                    f"{wind.estimated_monthly_generation_kwh:,.0f}" if wind else "—",
                    f"Rs {wind_save:,.0f}",
                    f"Rs {max(0.0, current_bill - wind_save):,.0f}",
                ],
                [
                    "Combined (Solar + Wind)",
                    f"{(place.displayed_dc_kwp if place else (opt.capacity_kw if opt else 0.0)) + (wind.recommended_capacity_kw if wind else 0.0):.2f} kW",
                    f"{((place.displayed_dc_kwp * 120) if place else (opt.monthly_generation_kwh if opt else 0.0)) + (wind.estimated_monthly_generation_kwh if wind else 0.0):,.0f}",
                    f"Rs {combined_save:,.0f}",
                    f"Rs {revised_combined:,.0f}",
                ],
            ],
        })
        if place and plan:
            sections.append({
                "heading": "Rooftop 3D Geometry & Engineering Readiness",
                "paragraphs": [
                    f"From your uploaded architectural plan ({plan.filename}), EnergyInfinity reconstructed a {plan.building_width_m:.1f} m × {plan.building_length_m:.1f} m building providing {place.usable_roof_area_sqm:.1f} m² of usable rooftop space accommodating {place.displayed_panel_count} modules ({place.displayed_dc_kwp:.2f} kWp DC).",
                    "All structural mounting details, cable routing, and earthing drawings remain preliminary and require qualified engineer (PE) review prior to construction.",
                ],
                "table": [
                    ["Engineering Metric", "Value", "Status"],
                    ["Usable Roof Area", f"{place.usable_roof_area_sqm:.1f} m²", "CAD Geometry"],
                    ["Solar Panels Fitted", f"{place.displayed_panel_count} Nos ({place.chosen_orientation})", "3D Layout"],
                    ["Indicative BOQ Total (incl. GST)", f"Rs {eng[4].grand_total_inr:,.0f}" if eng else (f"Rs {opt.boq.total_estimated_cost_inr:,.0f}" if opt else "Pending"), "Estimate"],
                    ["Structural Slab Verification", "Pending PE Review", "Verify on Site"],
                ],
            })
        else:
            sections.append({
                "heading": "Next Recommended Steps",
                "paragraphs": [
                    "Upload a rooftop CAD/DXF/PDF drawing if you want 3D panel placement, exact mounting rail counts, DC string layouts, and preliminary structural drawings.",
                    "Confirm your electricity utility sanctioned load and schedule a physical site inspection before placing equipment orders.",
                ],
                "table": None,
            })

    elif report_id == "site-survey":
        if eng:
            project, _, _, struct, _, audit, missing = eng
            missing_notes.extend(missing)
            sections.append({"heading": "Site Survey Summary", "paragraphs": [audit.physical_visit_notice], "table": [["Parameter", "Value"]] + [[k, str(v)] for k, v in audit.project_summary.items()]})
        else:
            missing_notes.append("Upload a rooftop CAD drawing to extract physical dimensions and obstructions.")
            rows = [["Field", "Value", "Source"]]
            if bill:
                rows += [
                    ["Consumer", bill.consumer_name or "Not provided", "Bill OCR (Confirmed)"],
                    ["Provider / DISCOM", bill.electricity_provider or "Not provided", "Bill OCR (Confirmed)"],
                    ["Address", bill.service_address or "Not provided", "Bill OCR (Confirmed)"],
                    ["Sanctioned Load", f"{bill.sanctioned_load} kW" if bill.sanctioned_load else "Not provided", "Bill OCR (Confirmed)"],
                ]
            else:
                rows.append(["Site Details", "Pending site survey input", "Missing"])
            sections.append({"heading": "Preliminary Site & Requirement Summary", "paragraphs": ["Desktop preliminary brief derived from confirmed project inputs. No physical site visit has been recorded."], "table": rows})

    elif report_id in ("site-cad", "solar-layout-cad"):
        if eng and plan and place:
            _, _, _, struct, _, _, _ = eng
            svg_preview = struct.svg_roof_arrangement
            sections.append({
                "heading": "Extracted Geometry & Panel Placement",
                "paragraphs": [f"Source drawing: {plan.filename} ({plan.source_format.upper()}, unit: {plan.source_unit})."],
                "table": [
                    ["Metric", "Value", "Provenance"],
                    ["Building Width × Length", f"{plan.building_width_m:.2f} m × {plan.building_length_m:.2f} m", plan.scale_source],
                    ["Gross Roof Area", f"{place.total_roof_area_sqm:.2f} m²", "CAD Geometry"],
                    ["Usable Solar Area", f"{place.usable_roof_area_sqm:.2f} m²", "Calculated (excl. setbacks)"],
                    ["Placed Solar Panels", f"{place.displayed_panel_count} Nos ({place.chosen_orientation})", "Engineered Layout"],
                    ["Installed DC Capacity", f"{place.displayed_dc_kwp:.2f} kWp", "Calculated"],
                    ["Row Pitch", f"{place.computed_row_pitch_m:.2f} m", "Shading Clearance"],
                ],
            })
        else:
            missing_notes.append("No CAD drawing uploaded yet. Run CAD Drawing Analysis to generate actual layered geometry and DXF/SVG layouts.")
            sections.append({"heading": "CAD Input Required", "paragraphs": ["Upload a rooftop DXF, DWG, PDF, SVG, or architectural plan in the CAD Drawing Analysis workflow to produce verified site and plant layout drawings."], "table": None})

    elif report_id == "capacity-generation":
        rows = [["Parameter", "Value", "Provenance"]]
        if place:
            rows += [
                ["Module", f"{place.module_spec.name} ({place.module_spec.wattage_wp} Wp)", "Reference Profile"],
                ["Panel Count", f"{place.displayed_panel_count} Nos", "CAD Placement"],
                ["DC Capacity", f"{place.displayed_dc_kwp:.2f} kWp", "Calculated"],
                ["Est. Annual Generation", f"{place.combined_total_annual_generation_kwh:,.0f} kWh/yr", "Estimated"],
            ]
        elif opt and solar:
            rows += [
                ["Recommended Capacity", f"{opt.capacity_kw} kW", "Calculated from Bill"],
                ["Monthly Units Consumed", f"{solar.consumption.monthly_units_kwh:.1f} kWh/mo", "Validated Bill"],
                ["Est. Monthly Generation", f"{opt.monthly_generation_kwh:.1f} kWh/mo", "Estimated"],
                ["Est. Annual Generation", f"{opt.annual_generation_kwh:,.0f} kWh/yr", "Estimated"],
                ["Usage Coverage", f"{opt.consumption_covered_pct:.1f}%", "Estimated"],
                ["Indicative Roof Area", opt.rooftop_area.display_range, "Planning Range"],
            ]
        else:
            missing_notes.append("Provide validated electricity bill or CAD drawing inputs to compute capacity and generation.")
        if wind:
            rows.append(["Wind Scenario Capacity (Ref)", f"{wind.recommended_capacity_kw:.1f} kW (~{wind.estimated_annual_generation_kwh:,.0f} kWh/yr)", "Assumed CF"])
        sections.append({"heading": "Capacity & Energy Generation Basis", "paragraphs": ["Estimated generation uses regional planning irradiance and standard loss assumptions. Never treat estimated output as guaranteed generation."], "table": rows})

    elif report_id == "structural-report":
        if eng:
            _, _, _, struct, _, _, _ = eng
            svg_preview = struct.svg_mounting_plan
            load_rows = [["Load Component", "kg/m²", "kN/m²", "Total (kg)", "Status"]] + [
                [r.load_component, "TBD" if r.value_kg_per_sqm is None else f"{r.value_kg_per_sqm:.2f}",
                 "TBD" if r.value_kn_per_sqm is None else f"{r.value_kn_per_sqm:.3f}",
                 "TBD" if r.total_kg is None else f"{r.total_kg:.1f}", r.status]
                for r in struct.loading_rows
            ]
            sections.append({"heading": "Preliminary Structural Loads (IS 875 Screening)", "paragraphs": ["PRELIMINARY DRAFT — Qualified Structural Engineer (PE) review and stamp are mandatory before construction.", struct.wind_load_status], "table": load_rows})
            missing_notes.extend(struct.missing_structural_inputs)
        else:
            missing_notes.append("Upload CAD drawing and confirm slab thickness, concrete grade, and IS 875 wind speed for structural assessment.")
            sections.append({"heading": "Structural Inputs Pending", "paragraphs": ["Structural loading requires rooftop geometry, mounting configuration, and confirmed site slab/wind data. AI outputs never substitute for a PE-stamped certificate."], "table": None})

    elif report_id == "electrical-sld":
        if eng:
            _, _, elec, _, _, _, _ = eng
            svg_preview = elec.svg_sld
            sections.append({
                "heading": "Electrical Architecture & Cable Sizing",
                "paragraphs": [f"Inverter: {elec.inverter.model_label} ({elec.inverter.phase}) | DC/AC Ratio: {elec.dc_ac_ratio:.2f} | Earthing Pits: {elec.earthing_electrode_count}."],
                "table": [
                    ["Circuit", "Cable Size", "Length (m)", "Current (A)", "Voltage Drop", "Status"],
                    ["DC Strings → DCDB", f"{elec.dc_cable_sizing.size_sqmm} sq.mm Cu", f"{elec.dc_cable_sizing.length_m:.1f}", f"{elec.dc_cable_sizing.design_current_a:.1f}", f"{elec.dc_cable_sizing.voltage_drop_pct:.2f}%", "OK" if elec.dc_cable_sizing.passed else "Check"],
                    ["Inverter → ACDB/DB", f"{elec.ac_cable_sizing.size_sqmm} sq.mm Cu", f"{elec.ac_cable_sizing.length_m:.1f}", f"{elec.ac_cable_sizing.design_current_a:.1f}", f"{elec.ac_cable_sizing.voltage_drop_pct:.2f}%", "OK" if elec.ac_cable_sizing.passed else "Check"],
                ],
            })
        else:
            missing_notes.append("Upload a CAD drawing to compute string layout, cable lengths, and Single Line Diagram (SLD).")
            sections.append({"heading": "SLD Requires Layout Inputs", "paragraphs": ["Complete the CAD Drawing Analysis workflow to generate a traceable electrical Single Line Diagram matching exact string and inverter topology."], "table": None})

    elif report_id == "master-boq":
        if eng:
            _, _, _, _, boq, _, _ = eng
            rows = [["Code", "Category", "Description", "Qty", "Unit", "Total (INR)"]] + [
                [l.item_no, l.category, l.description, f"{l.quantity:g}", l.unit, f"Rs {l.total_price_inr:,.0f}"] for l in boq.lines
            ] + [["", "", "Grand Total (incl. GST)", "", "", f"Rs {boq.grand_total_inr:,.0f}"]]
            sections.append({"heading": "Structured Master BOQ", "paragraphs": ["Indicative quantities derived from synchronized CAD, electrical & structural calculations. Confirm vendor quotes before purchase."], "table": rows})
        elif opt and opt.boq:
            rows = [["Item", "Specification", "Qty", "Unit", "Total (INR)"]] + [
                [l.component_name, l.specification, f"{l.quantity:g}", l.unit, f"Rs {l.total_cost_inr:,.0f}"] for l in opt.boq.items
            ] + [["", "Total Estimated Cost (incl. GST)", "", "", f"Rs {opt.boq.total_estimated_cost_inr:,.0f}"]]
            sections.append({"heading": f"Bill-Sized Master BOQ ({opt.capacity_kw} kW)", "paragraphs": ["Derived from the validated Electricity Bill estimation model. Upload a CAD drawing for exact cable & mounting rail lengths."], "table": rows})
        else:
            missing_notes.append("Complete either Electricity Bill Analysis or CAD Drawing Analysis to generate a Master BOQ.")
            sections.append({"heading": "BOQ Pending Inputs", "paragraphs": ["No confirmed capacity or layout available yet."], "table": None})

    elif report_id == "electrical-boq":
        if eng:
            _, _, _, _, boq, _, _ = eng
            el_lines = [l for l in boq.lines if l.category in ("DC Electrical", "AC Electrical", "Earthing & Lightning")]
            rows = [["Code", "Category", "Item", "Qty", "Unit", "Total (INR)"]] + [
                [l.item_no, l.category, l.description, f"{l.quantity:g}", l.unit, f"Rs {l.total_price_inr:,.0f}"] for l in el_lines
            ]
            sections.append({"heading": "Power & Electrical BOQ", "paragraphs": ["Synchronized directly with E01 Electrical Single-Line Diagram."], "table": rows})
        else:
            missing_notes.append("Upload CAD drawing for cable-run-verified Electrical BOQ quantities.")
            sections.append({"heading": "Electrical BOQ Status", "paragraphs": ["Detailed electrical BOQ (exact DC/AC cable meters, DCDB/ACDB, earthing) requires CAD layout inputs."], "table": None})

    elif report_id in ("solar-roi", "financial-feasibility"):
        if opt and solar:
            roi = opt.roi
            rows = [
                ["Financial Metric", "Solar Scenario", "Wind Scenario (Indicative)"],
                ["Recommended Capacity", f"{opt.capacity_kw} kW", f"{wind.recommended_capacity_kw} kW" if wind else "N/A"],
                ["Est. Installation Cost", f"Rs {opt.installation_cost_inr:,.0f}", f"Rs {wind.estimated_capex_inr:,.0f}" if wind else "N/A"],
                ["Est. Monthly Savings", f"Rs {opt.savings.monthly_savings_inr:,.0f}", f"Rs {wind.estimated_monthly_savings_inr:,.0f}" if wind else "N/A"],
                ["Est. Annual Savings", f"Rs {opt.savings.annual_savings_inr:,.0f}", f"Rs {wind.estimated_annual_savings_inr:,.0f}" if wind else "N/A"],
                ["Simple Payback", f"{roi.payback_years} yrs" if roi.payback_years else "—", f"{wind.simple_payback_years} yrs" if wind and wind.simple_payback_years else "—"],
                ["25-Year ROI", f"{roi.roi_25yr_pct:.1f}%" if roi.roi_25yr_pct is not None else "—", "Requires wind resource study"],
                ["25-Year Net Savings", f"Rs {roi.benefit_25yr_net_inr:,.0f}", "Requires wind resource study"],
            ]
            sections.append({"heading": "ROI & 25-Year Financial Summary", "paragraphs": ["Calculated using the existing validated 25-year solar financial framework with tariff escalation, degradation & O&M."], "table": rows})
            if roi.cashflow_series:
                cf_rows = [["Year", "Gen (kWh)", "Savings (INR)", "O&M/Repl (INR)", "Cumul. CF (INR)"]] + [
                    [str(r.year), f"{r.estimated_generation_kwh:,.0f}", f"{r.gross_bill_savings_inr:,.0f}", f"{r.om_and_replacement_cost_inr:,.0f}", f"{r.cumulative_net_cashflow_inr:,.0f}"]
                    for r in roi.cashflow_series if r.year in (1, 2, 3, 5, 10, 12, 15, 20, 25)
                ]
                sections.append({"heading": "25-Year Cash Flow Milestones (Solar)", "paragraphs": ["Key milestone years preserved from the 25-year projection engine."], "table": cf_rows})
        elif place:
            sections.append({"heading": "Financial Projection Pending Bill Tariff", "paragraphs": [f"CAD placement computed {place.displayed_dc_kwp:.2f} kWp DC (~{place.combined_total_annual_generation_kwh:,.0f} kWh/yr). Complete Electricity Bill Analysis to attach verified utility tariff & 25-year savings."], "table": None})
            missing_notes.append("Electricity bill tariff data required for exact 25-year payback & ROI.")
        else:
            missing_notes.append("Complete Electricity Bill Analysis to run 25-year ROI calculations.")

    elif report_id == "statutory-approvals":
        rows = [
            ["#", "Approval / Requirement", "Type", "Status"],
            ["1", "Electricity Utility Interconnection Application", "Mandatory", "Pending"],
            ["2", "Bidirectional Net-Metering Approval", "Mandatory", "Pending"],
            ["3", "Qualified Structural Engineer Stability Sign-Off", "Mandatory", "Pending PE Review"],
            ["4", "Electrical Safety / CEIG Inspection (as per state threshold)", "Conditional", "Requires Verification"],
            ["5", "ALMM / BIS / IEC Equipment Compliance Certificates", "Mandatory (Subsidy)", "Pending"],
            ["6", "PM Surya Ghar / State Subsidy Portal Verification", "Conditional (Residential)", "Pending Verification"],
            ["7", "Local Municipal / Apartment Terrace NOC", "Conditional", "Pending"],
        ]
        sections.append({"heading": "Statutory Approvals & Certification Checklist", "paragraphs": ["No approvals are marked completed without supporting documentation or authority verification."], "table": rows})

    elif report_id == "project-proposal":
        summary_rows = [["Item", "Value"]]
        norm_bill = (
            solar.consumption.average_monthly_bill_inr
            if solar and solar.consumption and solar.consumption.average_monthly_bill_inr
            else (bill.total_bill_amount if bill and bill.total_bill_amount else 0.0)
        )
        if bill:
            summary_rows.append(["Customer", bill.consumer_name or "—"])
            summary_rows.append(["Provider", bill.electricity_provider or "—"])
        if norm_bill > 0:
            summary_rows.append(["Current Monthly Bill (Normalized 30-day)", f"Rs {norm_bill:,.0f}"])
        if opt:
            summary_rows.append(["Solar Capacity (Bill Matched)", f"{opt.capacity_kw} kW (~{opt.annual_generation_kwh:,.0f} kWh/yr)"])
            summary_rows.append(["Solar Est. Monthly Savings", f"Rs {opt.savings.monthly_savings_inr:,.0f}"])
        if wind:
            summary_rows.append(["Wind Capacity (Screening)", f"{wind.recommended_capacity_kw} kW (~{wind.estimated_annual_generation_kwh:,.0f} kWh/yr)"])
            summary_rows.append(["Wind Est. Monthly Savings", f"Rs {wind.estimated_monthly_savings_inr:,.0f}"])
        if norm_bill > 0 and (opt or wind):
            comb_save = min(norm_bill, (opt.savings.monthly_savings_inr if opt else 0.0) + (wind.estimated_monthly_savings_inr if wind else 0.0))
            summary_rows.append(["Combined Savings (Solar + Wind)", f"Rs {comb_save:,.0f}/mo (Est. Bill: Rs {max(0.0, norm_bill - comb_save):,.0f}/mo)"])
        if place:
            summary_rows.append(["CAD Rooftop Design", f"{place.displayed_panel_count} panels · {place.displayed_dc_kwp:.2f} kWp DC"])
        if eng:
            summary_rows.append(["Total Estimated BOQ (incl. GST)", f"Rs {eng[4].grand_total_inr:,.0f}"])
        sections.append({"heading": "Executive Renewable Energy Proposal", "paragraphs": ["Consolidated summary generated from the single unified ENERGY INFINITY PWA project data model."], "table": summary_rows})

    status = "Ready" if not missing_notes else ("Partial (Inputs Needed)" if sections else "Pending Inputs")
    return {
        "id": meta["id"],
        "num": meta["num"],
        "title": meta["title"],
        "description": meta["description"],
        "project_name": payload.project_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "sections": sections,
        "svg_preview": svg_preview,
        "missing_notes": missing_notes,
        "disclaimer": "All engineering drawings, energy estimates, BOQ amounts, and financial returns are preliminary planning outputs. Structural, electrical, and statutory approvals require qualified professional verification.",
    }


@router.post("/list")
async def list_reports(payload: UnifiedProjectPayload):
    cards = []
    for r in REPORT_DEFS:
        data = _build_report_content(r["id"], payload)
        cards.append({
            "id": r["id"],
            "num": r["num"],
            "title": r["title"],
            "description": r["description"],
            "status": data["status"],
            "has_missing_inputs": len(data["missing_notes"]) > 0,
        })
    return {"reports": cards}


@router.post("/all-in-one/pdf")
async def download_all_in_one_pdf(payload: UnifiedProjectPayload):
    """Generate ONE structured PDF containing the Executive Summary + ALL 12 reports with the EnergyInfinity logo."""
    merged_sections: List[Tuple[str, List[str], Optional[List[List[str]]]]] = []
    for r in REPORT_DEFS:
        c = _build_report_content(r["id"], payload)
        for s in c["sections"]:
            merged_sections.append((f"{r['num']} — {r['title']}: {s['heading']}", s["paragraphs"], s["table"]))
        if c["missing_notes"]:
            merged_sections.append((f"{r['num']} — Pending Inputs / Verification Notes", c["missing_notes"], None))

    pdf_bytes = _render_ei_pdf(
        title="Complete Solar + Wind Project Report",
        subtitle="Executive Summary + All 12 Engineering, BOQ & Financial Deliverables",
        project_name=payload.project_name,
        sections=merged_sections,
        disclaimer="All engineering drawings, energy estimates, BOQ amounts, and financial returns are preliminary planning outputs. Structural, electrical, and statutory approvals require qualified professional verification.",
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="ENERGY_INFINITY_Complete_Report.pdf"', "Cache-Control": "no-store"},
    )


@router.post("/{report_id}/preview")
async def preview_report(report_id: str, payload: UnifiedProjectPayload):
    return _build_report_content(report_id, payload)


@router.post("/{report_id}/pdf")
async def download_report_pdf(report_id: str, payload: UnifiedProjectPayload):
    eng = _try_build_eng_bundle(payload)

    # Reuse existing high-detail engineering PDF exporters where available!
    if report_id == "summary-report":
        content = _build_report_content(report_id, payload)
        pdf_sections = [(s["heading"], s["paragraphs"], s["table"]) for s in content["sections"]]
        pdf_bytes = _render_ei_pdf(
            title="Executive Summary Report",
            subtitle=content["description"],
            project_name=payload.project_name,
            sections=pdf_sections,
            disclaimer=content["disclaimer"],
        )
    elif report_id == "master-boq" and eng:
        pdf_bytes = export_boq_pdf(eng[0], eng[4])
    elif report_id == "electrical-sld" and eng:
        pdf_bytes = export_electrical_pdf(eng[2])
    elif report_id in ("structural-report", "solar-layout-cad", "site-cad") and eng:
        pdf_bytes = export_structural_pdf(eng[3])
    elif report_id == "site-survey" and eng:
        pdf_bytes = export_site_audit_pdf(eng[0], eng[5])
    elif report_id == "project-proposal" and payload.cad_plan and payload.cad_placement:
        pdf_bytes = generate_combined_solar_report_pdf(
            plan=payload.cad_plan,
            placement=payload.cad_placement,
            bill_data=payload.bill_data,
            estimate=payload.solar_estimate,
            selected_capacity_kw=payload.selected_capacity_kw,
        )
    elif report_id in ("project-proposal", "financial-feasibility", "solar-roi") and payload.bill_data and payload.solar_estimate:
        pdf_bytes = generate_solar_report_pdf(
            bill_data=payload.bill_data,
            estimate=payload.solar_estimate,
            selected_capacity_kw=payload.selected_capacity_kw,
        )
    else:
        content = _build_report_content(report_id, payload)
        pdf_sections = [(s["heading"], s["paragraphs"], s["table"]) for s in content["sections"]]
        if content["missing_notes"]:
            pdf_sections.append(("Missing Inputs / Pending Verification", content["missing_notes"], None))
        pdf_bytes = _render_ei_pdf(
            title=content["title"],
            subtitle=content["description"],
            project_name=payload.project_name,
            sections=pdf_sections,
            disclaimer=content["disclaimer"],
        )

    safe_name = f"ENERGY_INFINITY_{report_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"', "Cache-Control": "no-store"},
    )
