"""Detailed Solar Engineering BOQ Engine (PDF + Multi-Sheet Excel XLSX with live formulas).

Extends existing SolarIQ PricingConfig & module catalog directly — zero duplicated pricing tables.
"""

import io
from typing import List

import fitz
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from app.config.engineering_config import ENGINEERING_UNIT_RATES_INR
from app.config.pricing_config import get_pricing_config
from app.services.ei_logo import stamp_ei_logo
from app.schemas.engineering import (
    DetailedBoqLine,
    DetailedBoqResult,
    ElectricalDesignResult,
    EngineeringProjectData,
    StructuralAssessmentResult,
)


def generate_detailed_boq(
    project: EngineeringProjectData,
    electrical: ElectricalDesignResult,
    structural: StructuralAssessmentResult,
) -> DetailedBoqResult:
    cfg = get_pricing_config(
        system_type=project.system_type,
        panel_wattage_wp=project.module_spec.wattage_wp,
        panel_tech_id=project.module_spec.id,
    )
    rates = ENGINEERING_UNIT_RATES_INR
    gst = cfg.composite_gst_pct
    lines: List[DetailedBoqLine] = []

    def add(
        item_no: str,
        category: str,
        description: str,
        spec: str,
        mfr: str,
        unit: str,
        qty: float,
        unit_price: float,
        status: str,
        calc_ref: str,
        remarks: str = "",
    ):
        total = round(qty * unit_price, 2)
        tax = round(total * (gst / 100.0), 2)
        lines.append(
            DetailedBoqLine(
                item_no=item_no,
                category=category,
                description=description,
                technical_specification=spec,
                manufacturer_model=mfr,
                unit=unit,
                quantity=round(qty, 2),
                unit_price_inr=round(unit_price, 2),
                total_price_inr=total,
                gst_pct=gst,
                gst_amount_inr=tax,
                status=status,  # type: ignore[arg-type]
                calculation_reference=calc_ref,
                remarks=remarks,
            )
        )

    # 1. Solar Modules
    mod_unit_cost = round(project.module_spec.wattage_wp * cfg.panel_cost_per_wp_inr, 2)
    add(
        "1.1", "Solar Modules", "PV Solar Modules",
        f"{project.module_spec.wattage_wp} Wp, {project.module_spec.length_m}m × {project.module_spec.width_m}m, Eff {project.module_spec.efficiency_pct}% ({project.dc_capacity_kwp:.2f} kWp DC)",
        f"{electrical.module_electrical.manufacturer_label} / {project.module_spec.short_name}",
        "Nos", project.module_count, mod_unit_cost, "mandatory",
        f"Exact module count = {project.module_count} × {project.module_spec.wattage_wp} Wp = {project.dc_capacity_kwp:.2f} kWp DC",
        "Confirm ALMM/DCR listing before subsidy application.",
    )

    # 2. Inverter & Battery (battery ONLY for off_grid or hybrid)
    inv_kw = electrical.inverter.ac_rating_kw
    inv_cost = round(cfg.inverter_base_cost_inr[project.system_type] + cfg.inverter_cost_per_kw_inr[project.system_type] * inv_kw, 2)
    add(
        "2.1", "Inverter & Storage", f"{project.system_type.replace('_', '-').title()} Solar Inverter",
        f"{inv_kw:.1f} kW AC, {electrical.inverter.phase} {electrical.inverter.nominal_ac_voltage_v}V, {electrical.inverter.mppt_count} MPPT, max DC {int(electrical.inverter.max_dc_voltage_v)}V",
        electrical.inverter.model_label,
        "Set", 1, inv_cost, "mandatory",
        f"Selected for DC/AC ratio {electrical.dc_ac_ratio:.2f} ({project.dc_capacity_kwp:.2f} kWp / {inv_kw:.1f} kW)",
        "Confirm BIS certification & brand datasheet.",
    )
    if project.system_type != "on_grid":
        bat_kwh = round(cfg.battery_kwh_per_kw[project.system_type] * max(1.0, project.selected_capacity_kw), 1)
        if bat_kwh > 0:
            add(
                "2.2", "Inverter & Storage", "LiFePO4 Battery Storage Bank",
                f"{bat_kwh:.1f} kWh usable solar storage bank with BMS",
                "TBD — Confirm OEM",
                "kWh", bat_kwh, cfg.battery_cost_per_kwh_inr, "mandatory",
                f"Configured ratio {cfg.battery_kwh_per_kw[project.system_type]} kWh/kW × {project.selected_capacity_kw:.1f} kW",
                "Included because system type is non-on-grid.",
            )

    # 3. Mounting Structure (calculated from structural engine)
    rail_m = structural.rail_total_length_m
    legs = structural.support_column_count
    mid_clamps = max(0, (project.module_count - max(1, legs // 4)) * 2)
    end_clamps = max(4, (legs // 2) * 2)
    anchors = structural.anchor_point_count
    add(
        "3.1", "Mounting Structure", "Module Mounting Rails",
        f"Anodized Aluminum / HDG C-Channel ({structural.mounting_type})",
        "Indicative Structural Grade",
        "m", rail_m, rates["rail_per_m"], "mandatory",
        f"Derived from 3D panel rows × 2 parallel rails = {rail_m:.1f} m",
        "Member section subject to PE wind review.",
    )
    add(
        "3.2", "Mounting Structure", "Vertical Support Legs & Bracing",
        f"HDG Support Columns suited for {structural.tilt_deg}° tilt",
        "Indicative Structural Grade",
        "Nos", legs, rates["leg_column_per_nos"], "mandatory",
        f"Computed across {structural.module_count} panels (~1 pair per 3.4m rail span)",
        "Confirm roof clearance & parapet shading.",
    )
    add(
        "3.3", "Mounting Structure", "Mid Clamps (SS304 + EPDM)",
        "Inter-module aluminum clamp assembly",
        "Standard Solar Hardware",
        "Nos", mid_clamps, rates["mid_clamp_per_nos"], "mandatory",
        "2 clamps per interior module-to-module joint",
    )
    add(
        "3.4", "Mounting Structure", "End Clamps (SS304 + EPDM)",
        "Row-end module clamp assembly",
        "Standard Solar Hardware",
        "Nos", end_clamps, rates["end_clamp_per_nos"], "mandatory",
        "4 end clamps per continuous rail end",
    )
    add(
        "3.5", "Mounting Structure", "Chemical / Expansion Roof Anchors",
        "M10/M12 SS304 anchor fasteners / ballast hardware",
        "Site Confirm Type",
        "Nos", anchors, rates["anchor_fastener_per_nos"], "site_confirm",
        f"4 anchors per leg × {legs} legs (adjust if non-penetrating ballast used)",
        "Confirm slab thickness & waterproofing before drilling.",
    )

    # 4. DC Electrical (from Electrical Routing Engine)
    dc_m = electrical.dc_cable_sizing.length_m
    add(
        "4.1", "DC Electrical", "Solar DC Cable (Red / Black)",
        f"{electrical.dc_cable_sizing.size_sqmm:.0f} sq.mm UV-Resistant TUV Copper (PV1-F), ΔV={electrical.dc_cable_sizing.voltage_drop_pct}%",
        "TUV Certified OEM",
        "m", dc_m, cfg.dc_cable_per_meter_inr, "mandatory" if project.has_3d_placement else "provisional",
        electrical.dc_cable_sizing.routing_basis,
        "Includes 12% slack allowance.",
    )
    add(
        "4.2", "DC Electrical", "IP68 MC4 Connectors & Y-Branches",
        "1500V DC rated compatible solar connector pairs",
        "Standard IP68",
        "Pairs", project.module_count + electrical.string_count * 2, cfg.mc4_connector_pair_cost_inr, "mandatory",
        f"{project.module_count} panel links + {electrical.string_count * 2} homerun pairs",
    )
    dcdb_cost = cfg.dcdb_cost_by_kw_inr.get(int(round(inv_kw)), 3200.0 + inv_kw * 550.0)
    add(
        "4.3", "DC Electrical", "DC Distribution Box (DCDB)",
        electrical.dcdb_spec,
        "IP65 Assembly",
        "Nos", 1, dcdb_cost, "mandatory",
        f"Sized for {electrical.string_count} PV string(s) & {electrical.dc_isolator_rating}",
    )

    # 5. AC Electrical
    ac_m = electrical.ac_cable_sizing.length_m
    add(
        "5.1", "AC Electrical", "AC Power Cable (Inverter to DB)",
        f"{electrical.ac_cable_sizing.size_sqmm:.0f} sq.mm FR/Armored Copper ({electrical.inverter.phase}), ΔV={electrical.ac_cable_sizing.voltage_drop_pct}%",
        "ISI Marked Copper OEM",
        "m", ac_m, cfg.ac_cable_per_meter_inr, "provisional" if not project.site_inputs.ac_route_length_override_m else "mandatory",
        electrical.ac_cable_sizing.routing_basis,
    )
    acdb_cost = cfg.acdb_cost_by_kw_inr.get(int(round(inv_kw)), 3400.0 + inv_kw * 580.0)
    add(
        "5.2", "AC Electrical", "AC Distribution Box (ACDB)",
        electrical.acdb_spec,
        "IP65 Assembly",
        "Nos", 1, acdb_cost, "mandatory",
        f"Matched to {electrical.ac_mcb_rating} & {electrical.rccb_spec}",
    )

    # 6. Earthing & Lightning Protection
    ep = electrical.earthing_electrode_count
    bonding_m = round(rail_m * 0.45 + 14.0, 1)
    add(
        "6.1", "Earthing & Lightning", "Chemical Earthing Electrodes",
        "Copper-bonded earth electrode with backfill compound (IS 3043)",
        "BIS Compliant",
        "Sets", ep, cfg.earthing_kit_unit_cost_inr, "mandatory",
        f"{ep} dedicated earth pits (LA / DC Structure / AC Inverter)",
    )
    add(
        "6.2", "Earthing & Lightning", "Earth Pit Chambers & Covers",
        "Heavy-duty inspection chamber",
        "Standard Civil",
        "Nos", ep, rates["earth_pit_chamber_per_nos"], "mandatory",
        "1 chamber per earth electrode",
    )
    add(
        "6.3", "Earthing & Lightning", "GI/Copper Earthing & Equipotential Strip",
        "25×3mm bonding conductor linking rails, DCDB, ACDB & inverter",
        "Standard IS 3043",
        "m", bonding_m, rates["bonding_strip_per_m"], "mandatory",
        f"~0.45 × rail length ({rail_m:.1f}m) + 14m down-lead",
    )
    add(
        "6.4", "Earthing & Lightning", "Lightning Arrester & Down-Conductor",
        "Conventional / ESE rooftop arrester set",
        "TBD — Confirm Risk Level",
        "Set", 1, cfg.lightning_arrester_unit_cost_inr,
        "optional" if inv_kw <= 2.0 else "site_confirm",
        "1 rooftop protection unit (subject to IEC 62305 risk assessment)",
        electrical.lightning_protection_status,
    )

    # 7. Monitoring & Accessories
    conduit_m = round((dc_m * 0.5 + ac_m) * 1.05, 1)
    tray_m = round(max(4.0, rail_m * 0.25), 1)
    add(
        "7.1", "Monitoring & Accessories", "UV Conduit Pipes & Fittings",
        "25mm/32mm UV-stabilized rigid PVC conduit",
        "ISI Marked",
        "m", conduit_m, rates["conduit_per_m"], "mandatory",
        "Follows DC homerun + AC cable routing",
    )
    add(
        "7.2", "Monitoring & Accessories", "Perforated Cable Trays",
        "GI perforated roof cable tray with clamps",
        "Standard GI",
        "m", tray_m, rates["cable_tray_per_m"], "provisional",
        "~25% of mounting rail span along main spine",
    )
    add(
        "7.3", "Monitoring & Accessories", "Array Junction Boxes / Gland Plates",
        "IP65 weatherproof termination boxes",
        "Standard Electrical",
        "Nos", max(1, electrical.string_count), rates["junction_box_per_nos"], "mandatory",
        "1 per PV string zone",
    )
    add(
        "7.4", "Monitoring & Accessories", "Monitoring Gateway / Wi-Fi Logger",
        "Inverter generation monitoring & remote alert module",
        "Inverter OEM Compatible",
        "Lot", 1, rates["monitoring_gateway_lot"], "optional",
        "Optional remote monitoring accessory",
    )
    add(
        "7.5", "Monitoring & Accessories", "Safety Labels, Signage & SLD Plaque",
        "UV engraved DC/AC warning decals & weatherproof SLD board (IEC 62446)",
        "Standard Solar Signage",
        "Set", 1, rates["danger_labels_signage_set"], "mandatory",
        "Required for DISCOM inspection & O&M safety",
    )

    # 8. Civil & Installation
    install_cost = round(cfg.installation_base_inr + cfg.installation_per_kw_inr * max(1.0, project.dc_capacity_kwp), 2)
    transport_cost = round(rates["transport_handling_base"] + rates["transport_per_kw"] * max(1.0, project.dc_capacity_kwp), 2)
    add(
        "8.1", "Civil & Installation", "Roof Waterproofing & Penetration Sealing",
        "Elastomeric / chemical sealant restoration around anchors",
        "Standard Waterproofing",
        "Points", anchors, rates["waterproofing_per_anchor"], "site_confirm",
        f"1 sealing treatment per anchor point ({anchors} anchors)",
        "Omit if non-penetrating ballast approved.",
    )
    add(
        "8.2", "Civil & Installation", "Mechanical & Electrical Installation Labour",
        "Module mounting, DC/AC cabling, earthing & termination labour",
        "Qualified Installer Crew",
        "Lot", 1, install_cost, "mandatory",
        "Base mobilization + kWp-scaled installation effort",
    )
    add(
        "8.3", "Civil & Installation", "Testing & Commissioning",
        "Voc/Isc/IR/Earth resistance testing per IEC 62446",
        "Test Kit Certified",
        "Lot", 1, rates["commissioning_testing_lot"], "mandatory",
        "Standard commissioning test pack",
    )
    add(
        "8.4", "Civil & Installation", "Transportation & Roof Hoisting",
        "Equipment transport & safe manual/crane lifting to roof",
        "Logistics Allowance",
        "Lot", 1, transport_cost, "provisional",
        "Confirm site access & building height",
    )

    # 9. Net Metering
    if project.system_type != "off_grid":
        add(
            "9.1", "Net Metering", "Bidirectional Meter & DISCOM Coordination",
            f"Meter supply/calibration & approval support ({project.govt_scheme.discom})",
            "DISCOM Approved",
            "Application", 1, cfg.net_metering_approval_inr, "mandatory",
            "Grid-connected system net-metering / net-feed-in scope",
            "Statutory utility fees & load enhancement excluded.",
        )

    def sum_cat(cats: List[str], include_opt: bool = False) -> float:
        return round(
            sum(
                l.total_price_inr
                for l in lines
                if l.category in cats and (include_opt or l.status != "optional")
            ),
            2,
        )

    material_cost = sum_cat(["Solar Modules", "Inverter & Storage", "Monitoring & Accessories"])
    elec_cost = sum_cat(["DC Electrical", "AC Electrical", "Earthing & Lightning"])
    struct_cost = sum_cat(["Mounting Structure"])
    civil_cost = round(sum(l.total_price_inr for l in lines if l.item_no in ("8.1", "8.4")), 2)
    labour_cost = round(sum(l.total_price_inr for l in lines if l.item_no in ("8.2", "8.3")), 2)
    nm_cost = sum_cat(["Net Metering"])
    opt_total = round(sum(l.total_price_inr for l in lines if l.status == "optional"), 2)

    subtotal = round(sum(l.total_price_inr for l in lines), 2)
    total_tax = round(sum(l.gst_amount_inr for l in lines), 2)
    grand = round(subtotal + total_tax, 2)

    return DetailedBoqResult(
        project_id=project.project_id,
        revision_label=project.revision_label,
        system_type=project.system_type,
        panel_count=project.module_count,
        dc_capacity_kwp=project.dc_capacity_kwp,
        inverter_ac_kw=inv_kw,
        lines=lines,
        material_cost_inr=material_cost,
        electrical_installation_cost_inr=elec_cost,
        structural_installation_cost_inr=struct_cost,
        civil_work_cost_inr=civil_cost,
        labour_and_commissioning_cost_inr=labour_cost,
        net_metering_cost_inr=nm_cost,
        optional_items_total_inr=opt_total,
        subtotal_pre_tax_inr=subtotal,
        total_tax_inr=total_tax,
        grand_total_inr=grand,
        subsidy_note=(
            f"{project.govt_scheme.central_scheme}. Subsidy is NOT automatically deducted; verify eligibility separately."
        ),
        disclaimers=[
            "Indicative engineering BOQ derived from SolarIQ PricingConfig and current layout calculations.",
            "Items marked 'site_confirm' or 'provisional' require verification during physical site audit.",
            "Composite GST rate shown separately; confirm exact HSN split with tax advisor.",
        ],
    )


def export_boq_xlsx(project: EngineeringProjectData, boq: DetailedBoqResult) -> bytes:
    """Export multi-sheet Excel workbook with real live Excel formulas."""
    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="065F46", end_color="065F46", fill_type="solid")
    sub_fill = PatternFill(start_color="D1FAE5", end_color="D1FAE5", fill_type="solid")
    white_bold = Font(color="FFFFFF", bold=True, size=10)
    bold = Font(bold=True, size=10)

    # Sheet 1: Summary
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.append(["SolarIQ — Detailed Solar Engineering BOQ Summary"])
    ws_sum["A1"].font = Font(bold=True, size=14, color="065F46")
    ws_sum.append(["Project ID", project.project_id, "Revision", project.revision_label])
    ws_sum.append(["Consumer / Site", f"{project.consumer_name} — {project.location_label}", "Date", project.generated_at_iso])
    ws_sum.append(["System Type", project.system_type.upper(), "DC Capacity (kWp)", project.dc_capacity_kwp])
    ws_sum.append(["Module Count", project.module_count, "Inverter Rating (kW AC)", boq.inverter_ac_kw])
    ws_sum.append([])
    ws_sum.append(["Cost Category", "Amount (INR)"])
    ws_sum["A7"].fill = header_fill; ws_sum["A7"].font = white_bold
    ws_sum["B7"].fill = header_fill; ws_sum["B7"].font = white_bold

    summary_rows = [
        ("Modules, Inverter & Accessories (Core)", boq.material_cost_inr),
        ("DC, AC Electrical & Earthing (Core)", boq.electrical_installation_cost_inr),
        ("Mounting Structure", boq.structural_installation_cost_inr),
        ("Civil, Waterproofing & Transport", boq.civil_work_cost_inr),
        ("Installation Labour & Commissioning", boq.labour_and_commissioning_cost_inr),
        ("Net Metering & Utility Coordination", boq.net_metering_cost_inr),
        ("Optional Items Allowance", boq.optional_items_total_inr),
    ]
    for label, val in summary_rows:
        ws_sum.append([label, val])
    ws_sum.append(["Subtotal (Pre-Tax)", "=SUM(B8:B14)"])
    ws_sum.append(["GST (Indicative Composite)", boq.total_tax_inr])
    ws_sum.append(["Grand Total Estimated Project Cost (INR)", "=B15+B16"])
    for r in (15, 17):
        ws_sum[f"A{r}"].font = bold; ws_sum[f"B{r}"].font = bold
        ws_sum[f"A{r}"].fill = sub_fill; ws_sum[f"B{r}"].fill = sub_fill
        ws_sum[f"B{r}"].number_format = '#,##0.00'
    for r in range(8, 17):
        ws_sum[f"B{r}"].number_format = '#,##0.00'
    ws_sum.column_dimensions["A"].width = 44
    ws_sum.column_dimensions["B"].width = 22
    ws_sum.column_dimensions["C"].width = 22
    ws_sum.column_dimensions["D"].width = 22

    # Sheet 2: Detailed BOQ with live formulas
    ws = wb.create_sheet("Detailed BOQ")
    headers = [
        "Item No", "Category", "Description", "Technical Specification",
        "Manufacturer / Model", "Unit", "Qty", "Unit Price (INR)",
        "Total (INR)", "GST %", "GST Amount (INR)", "Status", "Calculation Reference", "Remarks",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = white_bold
        cell.alignment = Alignment(wrap_text=True, vertical="center")

    for i, line in enumerate(boq.lines, start=2):
        ws.append([
            line.item_no, line.category, line.description, line.technical_specification,
            line.manufacturer_model, line.unit, line.quantity, line.unit_price_inr,
            f"=G{i}*H{i}", line.gst_pct, f"=I{i}*J{i}/100", line.status,
            line.calculation_reference, line.remarks,
        ])
        ws.cell(row=i, column=8).number_format = '#,##0.00'
        ws.cell(row=i, column=9).number_format = '#,##0.00'
        ws.cell(row=i, column=11).number_format = '#,##0.00'

    last_row = len(boq.lines) + 1
    tot_row = last_row + 1
    ws.cell(row=tot_row, column=3, value="TOTAL (PRE-TAX & GST)").font = bold
    ws.cell(row=tot_row, column=9, value=f"=SUM(I2:I{last_row})").font = bold
    ws.cell(row=tot_row, column=11, value=f"=SUM(K2:K{last_row})").font = bold
    ws.cell(row=tot_row, column=9).number_format = '#,##0.00'
    ws.cell(row=tot_row, column=11).number_format = '#,##0.00'

    widths = [9, 20, 28, 38, 24, 10, 9, 14, 14, 8, 14, 14, 34, 28]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = w

    # Sheet 3: Assumptions & Notes
    ws_n = wb.create_sheet("Assumptions & Notes")
    ws_n.append(["Engineering Standards & Disclaimers"])
    ws_n["A1"].font = Font(bold=True, size=12, color="065F46")
    ws_n.append([boq.subsidy_note])
    for d in boq.disclaimers:
        ws_n.append([f"• {d}"])
    ws_n.append([])
    ws_n.append(["Referenced Standards"])
    ws_n[f"A{ws_n.max_row}"].font = bold
    for std in project.standards:
        ws_n.append([f"{std.code} — {std.title} ({std.note})"])
    ws_n.column_dimensions["A"].width = 96

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_boq_pdf(project: EngineeringProjectData, boq: DetailedBoqResult) -> bytes:
    """Export crisp A4 Landscape PDF Detailed BOQ with SolarIQ header, itemized table, and totals."""
    doc = fitz.open()
    pw, ph = 841.89, 595.28  # A4 landscape
    margin = 30.0

    def draw_header(page, page_num: int):
        page.draw_rect(fitz.Rect(margin, margin - 10, pw - margin, margin + 40), fill=(0.008, 0.45, 0.72))
        stamp_ei_logo(page, fitz.Rect(margin + 8, margin - 4, margin + 44, margin + 32))
        page.insert_text((margin + 54, margin + 12), "ENERGY INFINITY — DETAILED SOLAR ENGINEERING BOQ", fontsize=12, color=(1, 1, 1), fontname="helv")
        page.insert_text(
            (margin + 54, margin + 28),
            f"Project: {project.project_id} ({project.revision_label})   |   {project.dc_capacity_kwp:.2f} kWp DC ({project.module_count} × {project.module_spec.wattage_wp} Wp)   |   Inverter: {boq.inverter_ac_kw:.1f} kW AC   |   Page {page_num}",
            fontsize=8.5, color=(0.82, 0.98, 0.9), fontname="helv",
        )

    col_x = [margin, margin + 36, margin + 120, margin + 255, margin + 415, margin + 458, margin + 498, margin + 558, margin + 625, margin + 690]
    col_labels = ["No", "Category", "Description", "Specification / Calc Basis", "Unit", "Qty", "Rate", "Total", "Status", "GST"]

    def draw_table_head(page, y: float) -> float:
        page.draw_rect(fitz.Rect(margin, y, pw - margin, y + 18), fill=(0.94, 0.96, 0.98), color=(0.8, 0.84, 0.88))
        for cx, lbl in zip(col_x, col_labels):
            page.insert_text((cx + 3, y + 12), lbl, fontsize=7.5, color=(0.06, 0.09, 0.16), fontname="helv")
        return y + 18

    page_num = 1
    page = doc.new_page(width=pw, height=ph)
    draw_header(page, page_num)
    y = margin + 48
    page.insert_text((margin, y), f"Consumer: {project.consumer_name}  |  Location: {project.location_label}  |  Provider: {project.electricity_provider}", fontsize=8.5, color=(0.2, 0.25, 0.33))
    y += 14
    y = draw_table_head(page, y)

    for line in boq.lines:
        if y > ph - 70:
            page_num += 1
            page = doc.new_page(width=pw, height=ph)
            draw_header(page, page_num)
            y = draw_table_head(page, margin + 48)
        row_h = 20
        page.draw_rect(fitz.Rect(margin, y, pw - margin, y + row_h), color=(0.88, 0.91, 0.94), width=0.5)
        vals = [
            line.item_no,
            line.category[:16],
            line.description[:28],
            f"{line.technical_specification[:34]}",
            line.unit,
            f"{line.quantity:g}",
            f"{line.unit_price_inr:,.0f}",
            f"{line.total_price_inr:,.0f}",
            line.status[:10],
            f"{line.gst_amount_inr:,.0f}",
        ]
        for cx, v in zip(col_x, vals):
            page.insert_text((cx + 3, y + 13), str(v), fontsize=6.7, color=(0.12, 0.16, 0.23))
        y += row_h

    if y > ph - 95:
        page = doc.new_page(width=pw, height=ph)
        draw_header(page, page_num + 1)
        y = margin + 56

    y += 10
    page.draw_rect(fitz.Rect(pw - 290, y, pw - margin, y + 58), fill=(0.92, 0.99, 0.95), color=(0.024, 0.373, 0.275), width=1)
    page.insert_text((pw - 280, y + 16), f"Pre-Tax Subtotal:  Rs {boq.subtotal_pre_tax_inr:,.2f}", fontsize=9, color=(0.06, 0.09, 0.16))
    page.insert_text((pw - 280, y + 32), f"GST (Indicative):  Rs {boq.total_tax_inr:,.2f}", fontsize=9, color=(0.06, 0.09, 0.16))
    page.insert_text((pw - 280, y + 49), f"GRAND TOTAL:       Rs {boq.grand_total_inr:,.2f}", fontsize=10, color=(0.024, 0.373, 0.275))

    page.insert_text((margin, y + 16), "NOTES & VERIFICATION:", fontsize=8, color=(0.06, 0.09, 0.16))
    page.insert_text((margin, y + 30), boq.subsidy_note[:95], fontsize=7, color=(0.25, 0.3, 0.38))
    page.insert_text((margin, y + 43), boq.disclaimers[0][:95], fontsize=7, color=(0.25, 0.3, 0.38))

    out = doc.tobytes(deflate=True)
    doc.close()
    return out
