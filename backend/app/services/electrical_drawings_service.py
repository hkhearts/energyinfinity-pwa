"""Automated Electrical Engineering Drawing Generation Engine (SLD, DC Strings, AC Layout, Earthing/LP).

Generates genuine vector engineering sheets in SVG, A3 Landscape PDF (PyMuPDF), and editable DXF (ezdxf)
using actual 3D rooftop panel coordinates and validated electrical sizing results.
"""

import io
from typing import List, Optional, Tuple

from app.schemas.cad import BuildingPlanModel, PlacedSolarPanel3D
from app.schemas.engineering import ElectricalDesignResult, EngineeringProjectData
from app.services.engineering_drawing_utils import (
    draw_dxf_border_and_title,
    esc,
    new_dxf_document,
    svg_sheet_shell,
    svgs_to_a3_pdf_bytes,
)

STRING_COLORS = ["#0284c7", "#059669", "#d97706", "#7c3aed", "#dc2626", "#0d9488"]


def _project_bbox_transform(
    plan: Optional[BuildingPlanModel],
    panels: List[PlacedSolarPanel3D],
    box_x: float,
    box_y: float,
    box_w: float,
    box_h: float,
):
    xs = [p.center_x_m for p in panels]
    zs = [p.center_z_m for p in panels]
    if plan and plan.footprint_polygon:
        xs.extend(pt.x for pt in plan.footprint_polygon)
        zs.extend(pt.y for pt in plan.footprint_polygon)
    max_x = max(xs) + 1.0 if xs else (plan.building_width_m if plan else 12.0)
    min_x = min(xs) - 1.0 if xs else 0.0
    max_z = max(zs) + 1.0 if zs else (plan.building_length_m if plan else 10.0)
    min_z = min(zs) - 1.0 if zs else 0.0
    span_x = max(max_x - min_x, 4.0)
    span_z = max(max_z - min_z, 4.0)
    scale = min(box_w / span_x, box_h / span_z)
    ox = box_x + (box_w - span_x * scale) / 2.0 - min_x * scale
    oy = box_y + (box_h - span_z * scale) / 2.0 - min_z * scale

    def to_svg(x_m: float, z_m: float) -> Tuple[float, float]:
        return ox + x_m * scale, oy + z_m * scale

    return to_svg, scale, (min_x, min_z, max_x, max_z)


def _render_sld_svg(project: EngineeringProjectData, elec: ElectricalDesignResult) -> str:
    inv = elec.inverter
    body = []

    # PV Strings block on left
    string_gap = min(92.0, 440.0 / max(1, len(elec.strings)))
    start_y = 140.0
    bus_x = 305.0
    bus_y_top = start_y + 20
    bus_y_bot = start_y + 20 + max(0, len(elec.strings) - 1) * string_gap

    for idx, s in enumerate(elec.strings):
        y = start_y + idx * string_gap
        col = STRING_COLORS[idx % len(STRING_COLORS)]
        # PV module array IEC symbol
        body.append(f'<rect x="65" y="{y}" width="115" height="46" rx="4" fill="#eff6ff" stroke="{col}" stroke-width="2"/>')
        body.append(f'<line x1="65" y1="{y+23}" x2="180" y2="{y+23}" stroke="{col}" stroke-width="1"/>')
        body.append(f'<line x1="103" y1="{y}" x2="103" y2="{y+46}" stroke="{col}" stroke-width="1"/>')
        body.append(f'<line x1="142" y1="{y}" x2="142" y2="{y+46}" stroke="{col}" stroke-width="1"/>')
        body.append(f'<text x="122" y="{y+18}" text-anchor="middle" font-size="10" font-weight="bold" fill="#0f172a">{esc(s.string_id)} ({s.module_count} PV)</text>')
        body.append(f'<text x="122" y="{y+36}" text-anchor="middle" font-size="8.5" fill="#1e293b">{s.string_dc_kwp:.2f} kWp</text>')
        body.append(f'<text x="65" y="{y+58}" font-size="8" fill="#475569">Voc:{s.voc_nominal_v}V | Vmp:{s.vmp_nominal_v}V | Isc:{s.isc_a}A | MPPT-{s.mppt_index}</text>')
        # DC wire +/- to DCDB bus
        body.append(f'<line x1="180" y1="{y+23}" x2="{bus_x}" y2="{y+23}" stroke="#dc2626" stroke-width="2"/>')
        body.append(f'<text x="242" y="{y+16}" text-anchor="middle" font-size="7.5" fill="#991b1b">+/- {elec.dc_cable_sizing.size_sqmm:.0f}mm² Cu</text>')

    if len(elec.strings) > 1:
        body.append(f'<line x1="{bus_x}" y1="{bus_y_top}" x2="{bus_x}" y2="{bus_y_bot}" stroke="#dc2626" stroke-width="2.4"/>')

    mid_y = (bus_y_top + bus_y_bot) / 2.0

    # DCDB Box
    body.append(f'<rect x="335" y="{mid_y-68}" width="145" height="136" rx="6" fill="#fef2f2" stroke="#991b1b" stroke-width="1.8" stroke-dasharray="5 3"/>')
    body.append(f'<text x="407" y="{mid_y-50}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#991b1b">DCDB (IP65)</text>')
    body.append(f'<text x="407" y="{mid_y-28}" text-anchor="middle" font-size="8.5" fill="#1e293b">DC Isolator</text>')
    body.append(f'<text x="407" y="{mid_y-14}" text-anchor="middle" font-size="8" fill="#475569">{esc(elec.dc_isolator_rating)}</text>')
    body.append(f'<rect x="372" y="{mid_y}" width="70" height="22" fill="#ffffff" stroke="#991b1b" stroke-width="1"/>')
    body.append(f'<text x="407" y="{mid_y+14}" text-anchor="middle" font-size="8" font-weight="bold" fill="#991b1b">SPD Type-2</text>')
    body.append(f'<text x="407" y="{mid_y+42}" text-anchor="middle" font-size="8" fill="#475569">gPV Fuses (if &gt;1 str)</text>')
    body.append(f'<line x1="{bus_x}" y1="{mid_y}" x2="335" y2="{mid_y}" stroke="#dc2626" stroke-width="2.2"/>')

    # DC link DCDB -> Inverter
    body.append(f'<line x1="480" y1="{mid_y}" x2="535" y2="{mid_y}" stroke="#dc2626" stroke-width="2.5"/>')

    # Inverter Symbol (DC/AC wave)
    body.append(f'<rect x="535" y="{mid_y-68}" width="160" height="136" rx="6" fill="#ecfdf5" stroke="#065f46" stroke-width="2.2"/>')
    body.append(f'<line x1="535" y1="{mid_y+68}" x2="695" y2="{mid_y-68}" stroke="#10b981" stroke-width="1" opacity="0.5"/>')
    body.append(f'<text x="615" y="{mid_y-46}" text-anchor="middle" font-size="11" font-weight="bold" fill="#065f46">SOLAR INVERTER</text>')
    body.append(f'<text x="615" y="{mid_y-28}" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#0f172a">{inv.ac_rating_kw:.1f} kW AC ({inv.phase})</text>')
    body.append(f'<text x="615" y="{mid_y-10}" text-anchor="middle" font-size="8.5" fill="#1e293b">{inv.mppt_count} MPPT | {int(inv.mppt_min_v)}-{int(inv.mppt_max_v)} V</text>')
    body.append(f'<text x="615" y="{mid_y+8}" text-anchor="middle" font-size="8.5" fill="#1e293b">DC/AC Ratio: {elec.dc_ac_ratio:.2f}</text>')
    body.append(f'<text x="615" y="{mid_y+26}" text-anchor="middle" font-size="8" fill="#475569">Max DC: {int(inv.max_dc_voltage_v)} V</text>')
    body.append(f'<text x="615" y="{mid_y+44}" text-anchor="middle" font-size="8" fill="#475569">Eff: {inv.efficiency_pct}% | Anti-Islanding</text>')

    # AC link Inverter -> ACDB
    body.append(f'<line x1="695" y1="{mid_y}" x2="755" y2="{mid_y}" stroke="#059669" stroke-width="2.5"/>')
    body.append(f'<text x="725" y="{mid_y-10}" text-anchor="middle" font-size="7.5" fill="#065f46">{elec.ac_cable_sizing.size_sqmm:.0f}mm²</text>')
    body.append(f'<text x="725" y="{mid_y+14}" text-anchor="middle" font-size="7" fill="#475569">ΔV {elec.ac_cable_sizing.voltage_drop_pct}%</text>')

    # ACDB Box
    body.append(f'<rect x="755" y="{mid_y-68}" width="145" height="136" rx="6" fill="#f0fdf4" stroke="#047857" stroke-width="1.8" stroke-dasharray="5 3"/>')
    body.append(f'<text x="827" y="{mid_y-50}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#047857">ACDB (IP65)</text>')
    body.append(f'<text x="827" y="{mid_y-28}" text-anchor="middle" font-size="7.5" fill="#1e293b">MCB: {esc(elec.ac_mcb_rating)}</text>')
    body.append(f'<text x="827" y="{mid_y-10}" text-anchor="middle" font-size="8" fill="#1e293b">RCCB Protection</text>')
    body.append(f'<rect x="792" y="{mid_y+4}" width="70" height="22" fill="#ffffff" stroke="#047857" stroke-width="1"/>')
    body.append(f'<text x="827" y="{mid_y+18}" text-anchor="middle" font-size="8" font-weight="bold" fill="#047857">SPD Type-2</text>')
    body.append(f'<text x="827" y="{mid_y+44}" text-anchor="middle" font-size="8" fill="#475569">{inv.nominal_ac_voltage_v}V AC {inv.phase}</text>')

    # ACDB -> Bidirectional Meter -> Grid
    body.append(f'<line x1="900" y1="{mid_y}" x2="945" y2="{mid_y}" stroke="#0f172a" stroke-width="2.4"/>')
    body.append(f'<circle cx="972" cy="{mid_y}" r="26" fill="#fef3c7" stroke="#b45309" stroke-width="2"/>')
    body.append(f'<text x="972" y="{mid_y-3}" text-anchor="middle" font-size="8.5" font-weight="bold" fill="#92400e">BI-DIR</text>')
    body.append(f'<text x="972" y="{mid_y+9}" text-anchor="middle" font-size="7.5" fill="#92400e">METER</text>')
    body.append(f'<line x1="998" y1="{mid_y}" x2="1045" y2="{mid_y}" stroke="#0f172a" stroke-width="2.4"/>')
    body.append(f'<rect x="1045" y="{mid_y-36}" width="110" height="72" rx="4" fill="#f1f5f9" stroke="#0f172a" stroke-width="2"/>')
    body.append(f'<text x="1100" y="{mid_y-6}" text-anchor="middle" font-size="10" font-weight="bold" fill="#0f172a">UTILITY GRID</text>')
    body.append(f'<text x="1100" y="{mid_y+10}" text-anchor="middle" font-size="8" fill="#475569">{esc(project.electricity_provider[:16])}</text>')
    body.append(f'<text x="1100" y="{mid_y+24}" text-anchor="middle" font-size="7.5" fill="#475569">Main LT Panel</text>')

    # Earthing Bus below
    earth_y = 605.0
    body.append(f'<line x1="120" y1="{earth_y}" x2="900" y2="{earth_y}" stroke="#15803d" stroke-width="2.2" stroke-dasharray="6 3"/>')
    body.append(f'<text x="120" y="{earth_y-8}" font-size="8.5" font-weight="bold" fill="#15803d">EQUIPOTENTIAL EARTHING BUS (IS 3043) — {elec.earthing_electrode_count} × Chemical Earth Pits</text>')
    for ex, label in [(407, "DCDB"), (615, "INVERTER"), (827, "ACDB")]:
        body.append(f'<line x1="{ex}" y1="{mid_y+68}" x2="{ex}" y2="{earth_y}" stroke="#15803d" stroke-width="1.4" stroke-dasharray="4 3"/>')
        # Earth triangle symbol
        body.append(f'<line x1="{ex-10}" y1="{earth_y+14}" x2="{ex+10}" y2="{earth_y+14}" stroke="#15803d" stroke-width="2"/>')
        body.append(f'<line x1="{ex-6}" y1="{earth_y+19}" x2="{ex+6}" y2="{earth_y+19}" stroke="#15803d" stroke-width="1.6"/>')
        body.append(f'<line x1="{ex-3}" y1="{earth_y+24}" x2="{ex+3}" y2="{earth_y+24}" stroke="#15803d" stroke-width="1.2"/>')
        body.append(f'<line x1="{ex}" y1="{earth_y}" x2="{ex}" y2="{earth_y+14}" stroke="#15803d" stroke-width="1.4"/>')
        body.append(f'<text x="{ex}" y="{earth_y+36}" text-anchor="middle" font-size="7.5" fill="#15803d">E-{label}</text>')

    # Engineering notes box
    body.append('<rect x="65" y="650" width="1090" height="58" rx="4" fill="#fffbeb" stroke="#d97706" stroke-width="1"/>')
    body.append(f'<text x="78" y="668" font-size="9" font-weight="bold" fill="#92400e">ELECTRICAL DESIGN SUMMARY &amp; VERIFICATION STATUS</text>')
    body.append(f'<text x="78" y="683" font-size="8.2" fill="#78350f">Total Array: {project.module_count} × {project.module_spec.wattage_wp} Wp = {project.dc_capacity_kwp:.2f} kWp DC  |  Strings: {elec.string_count}  |  Inverter: {inv.ac_rating_kw:.1f} kW AC  |  DC Route: {elec.dc_cable_sizing.length_m:.1f} m ({elec.dc_cable_sizing.size_sqmm:.0f} mm²)  |  AC Route: {elec.ac_cable_sizing.length_m:.1f} m ({elec.ac_cable_sizing.size_sqmm:.0f} mm²)</text>')
    body.append(f'<text x="78" y="698" font-size="8" fill="#78350f">Inverter Location: {esc(elec.inverter_location_label)}  |  Datasheets &amp; site fault loop impedance require qualified electrical engineer confirmation before execution.</text>')

    return svg_sheet_shell(
        drawing_no="E-01",
        title="SOLAR ELECTRICAL SINGLE LINE DIAGRAM (SLD)",
        project_id=project.project_id,
        revision_label=project.revision_label,
        scale_text="NTS",
        location=project.location_label,
        status_stamp="PRELIMINARY — PE REVIEW REQ.",
        generated_at=project.generated_at_iso,
        body_svg="\n".join(body),
        legend_items=[
            ("#dc2626", "DC Solar Cable (+ / -)"),
            ("#059669", "AC Power Feeder"),
            ("#15803d", "Earthing / Bonding Bus"),
            ("#fef2f2", "DCDB Protection Enclosure"),
            ("#f0fdf4", "ACDB Protection Enclosure"),
            ("#fef3c7", "Bidirectional Utility Meter"),
        ],
    )


def _render_string_layout_svg(
    project: EngineeringProjectData,
    plan: Optional[BuildingPlanModel],
    panels: List[PlacedSolarPanel3D],
    elec: ElectricalDesignResult,
) -> str:
    to_svg, scale, (min_x, min_z, max_x, max_z) = _project_bbox_transform(plan, panels, 80, 90, 980, 560)
    body: List[str] = []

    # Roof footprint polygon
    if plan and plan.footprint_polygon:
        pts = " ".join(f"{to_svg(pt.x, pt.y)[0]:.1f},{to_svg(pt.x, pt.y)[1]:.1f}" for pt in plan.footprint_polygon)
        body.append(f'<polygon points="{pts}" fill="#f8fafc" stroke="#334155" stroke-width="2"/>')
    else:
        x1, y1 = to_svg(0, 0)
        x2, y2 = to_svg(project.building_width_m or 10, project.building_length_m or 8)
        body.append(f'<rect x="{min(x1,x2)}" y="{min(y1,y2)}" width="{abs(x2-x1)}" height="{abs(y2-y1)}" fill="#f8fafc" stroke="#334155" stroke-width="2" stroke-dasharray="6 4"/>')
        body.append(f'<text x="560" y="78" text-anchor="middle" font-size="9.5" fill="#b45309">Illustrative roof envelope — upload calibrated CAD plan for exact dimensions</text>')

    # Obstructions
    if plan:
        for el in plan.structural_elements:
            if not el.on_roof or not el.polygon:
                continue
            pts = " ".join(f"{to_svg(pt.x, pt.y)[0]:.1f},{to_svg(pt.x, pt.y)[1]:.1f}" for pt in el.polygon)
            body.append(f'<polygon points="{pts}" fill="#fee2e2" stroke="#dc2626" stroke-width="1.2"/>')

    # Map panel_id -> string color & label
    panel_to_str = {}
    for idx, s in enumerate(elec.strings):
        col = STRING_COLORS[idx % len(STRING_COLORS)]
        for pid in s.panel_ids:
            panel_to_str[pid] = (s.string_id, col)

    # Inverter anchor point
    inv_x, inv_y = to_svg((project.building_width_m or 10) * 0.95, (project.building_length_m or 8) * 0.95)

    # Plot actual 3D panels OR synthetic grid if no CAD
    draw_panels = panels
    if not draw_panels:
        cols = 4
        draw_panels = [
            PlacedSolarPanel3D(
                id=f"PV-{i+1:02d}",
                surface_kind="rooftop",
                surface_id="est",
                center_x_m=1.2 + (i % cols) * (project.module_spec.width_m + 0.15),
                center_y_m=3.2,
                center_z_m=1.6 + (i // cols) * (project.module_spec.length_m + 0.65),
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

    by_id = {p.id: p for p in draw_panels}
    for p in draw_panels:
        sx, sy = to_svg(p.center_x_m, p.center_z_m)
        pw = max(14.0, p.width_m * scale)
        pl = max(20.0, p.length_m * scale)
        s_label, s_col = panel_to_str.get(p.id, ("S1", "#0284c7"))
        body.append(f'<rect x="{sx-pw/2:.1f}" y="{sy-pl/2:.1f}" width="{pw:.1f}" height="{pl:.1f}" fill="{s_col}" fill-opacity="0.22" stroke="{s_col}" stroke-width="1.6"/>')
        body.append(f'<text x="{sx:.1f}" y="{sy+3:.1f}" text-anchor="middle" font-size="7.5" font-weight="bold" fill="#0f172a">{esc(s_label)}</text>')

    # String routing polylines to inverter riser
    for idx, s in enumerate(elec.strings):
        col = STRING_COLORS[idx % len(STRING_COLORS)]
        pts = []
        for pid in s.panel_ids:
            if pid in by_id:
                p = by_id[pid]
                px, py = to_svg(p.center_x_m, p.center_z_m)
                pts.append(f"{px:.1f},{py:.1f}")
        if pts:
            # Route orthogonally along roof edge toward inverter
            last_x, last_y = map(float, pts[-1].split(","))
            pts.append(f"{inv_x:.1f},{last_y:.1f}")
            pts.append(f"{inv_x:.1f},{inv_y:.1f}")
            body.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{col}" stroke-width="2" stroke-dasharray="5 3"/>')

    # Inverter marker
    body.append(f'<rect x="{inv_x-22:.1f}" y="{inv_y-16:.1f}" width="44" height="32" rx="4" fill="#065f46" stroke="#0f172a" stroke-width="1.5"/>')
    body.append(f'<text x="{inv_x:.1f}" y="{inv_y+3:.1f}" text-anchor="middle" font-size="8.5" font-weight="bold" fill="#ffffff">INV</text>')
    body.append(f'<text x="{inv_x:.1f}" y="{inv_y+27:.1f}" text-anchor="middle" font-size="7.5" fill="#065f46">{"Assumed Riser" if elec.inverter_location_is_assumed else "Confirmed INV"}</text>')

    return svg_sheet_shell(
        drawing_no="E-02",
        title="DC STRING LAYOUT & ROOFTOP CABLING PLAN",
        project_id=project.project_id,
        revision_label=project.revision_label,
        scale_text=f"~1:{max(25, int(1000/max(scale,1)))}",
        location=project.location_label,
        status_stamp="PRELIMINARY — VERIFY ROUTING",
        generated_at=project.generated_at_iso,
        body_svg="\n".join(body),
        legend_items=[(STRING_COLORS[i % len(STRING_COLORS)], f"{s.string_id}: {s.module_count} panels ({s.estimated_route_length_m}m)") for i, s in enumerate(elec.strings[:5])] + [("#fee2e2", "Roof Obstruction (Avoid)")],
    )


def _render_ac_layout_svg(
    project: EngineeringProjectData,
    plan: Optional[BuildingPlanModel],
    panels: List[PlacedSolarPanel3D],
    elec: ElectricalDesignResult,
) -> str:
    to_svg, scale, _ = _project_bbox_transform(plan, panels, 80, 100, 980, 540)
    body: List[str] = []
    w_m = project.building_width_m or 10.0
    l_m = project.building_length_m or 8.0
    x1, y1 = to_svg(0, 0)
    x2, y2 = to_svg(w_m, l_m)
    body.append(f'<rect x="{min(x1,x2)}" y="{min(y1,y2)}" width="{abs(x2-x1)}" height="{abs(y2-y1)}" fill="#f8fafc" stroke="#334155" stroke-width="2"/>')
    body.append(f'<text x="{(x1+x2)/2:.1f}" y="{min(y1,y2)-10:.1f}" text-anchor="middle" font-size="10" font-weight="bold" fill="#334155">Building Footprint ({w_m:.1f} m × {l_m:.1f} m)</text>')

    inv_x, inv_y = to_svg(w_m * 0.92, l_m * 0.85)
    acdb_x, acdb_y = to_svg(w_m * 0.92, l_m * 0.55)
    mdb_x, mdb_y = to_svg(w_m * 0.92, l_m * 0.25)

    # AC conduit trunk
    body.append(f'<line x1="{inv_x}" y1="{inv_y}" x2="{mdb_x}" y2="{mdb_y}" stroke="#059669" stroke-width="3"/>')
    body.append(f'<text x="{inv_x-12}" y="{(inv_y+mdb_y)/2}" text-anchor="end" font-size="8.5" fill="#065f46">{elec.ac_cable_sizing.size_sqmm:.0f} mm² Cu AC — {elec.ac_cable_sizing.length_m:.1f} m (ΔV {elec.ac_cable_sizing.voltage_drop_pct}%)</text>')

    for bx, by, title, sub, fill in [
        (inv_x, inv_y, "INVERTER", f"{elec.inverter.ac_rating_kw:.1f} kW", "#065f46"),
        (acdb_x, acdb_y, "ACDB", elec.ac_mcb_rating[:10], "#047857"),
        (mdb_x, mdb_y, "MAIN DB / METER", "Grid Tie", "#b45309"),
    ]:
        body.append(f'<rect x="{bx-45}" y="{by-20}" width="90" height="40" rx="5" fill="{fill}" stroke="#0f172a" stroke-width="1.2"/>')
        body.append(f'<text x="{bx}" y="{by-2}" text-anchor="middle" font-size="8.5" font-weight="bold" fill="#ffffff">{esc(title)}</text>')
        body.append(f'<text x="{bx}" y="{by+12}" text-anchor="middle" font-size="7.5" fill="#f1f5f9">{esc(sub)}</text>')

    body.append(f'<text x="90" y="675" font-size="8.5" fill="#334155">Inverter Location Status: {esc(elec.inverter_location_label)} ({"ASSUMED — confirm on site" if elec.inverter_location_is_assumed else "USER CONFIRMED"})</text>')
    return svg_sheet_shell(
        drawing_no="E-03",
        title="AC ELECTRICAL & EQUIPMENT LAYOUT",
        project_id=project.project_id,
        revision_label=project.revision_label,
        scale_text="NTS / PLAN",
        location=project.location_label,
        status_stamp="PRELIMINARY — VERIFY ON SITE",
        generated_at=project.generated_at_iso,
        body_svg="\n".join(body),
        legend_items=[
            ("#065f46", "Solar Inverter"),
            ("#047857", "AC Distribution Board (ACDB)"),
            ("#b45309", "Main DB & Bidirectional Meter"),
            ("#059669", "AC Armored/FR Cable Route"),
        ],
    )


def _render_earthing_svg(project: EngineeringProjectData, elec: ElectricalDesignResult) -> str:
    body = [
        '<rect x="110" y="130" width="640" height="390" fill="#f8fafc" stroke="#334155" stroke-width="2"/>',
        '<text x="430" y="118" text-anchor="middle" font-size="11" font-weight="bold" fill="#334155">PV ARRAY STRUCTURE (EQUIPOTENTIAL BONDING GRID — IS 3043)</text>',
        '<rect x="160" y="175" width="540" height="290" fill="#eff6ff" stroke="#0284c7" stroke-width="1.5" stroke-dasharray="6 4"/>',
        '<line x1="160" y1="245" x2="700" y2="245" stroke="#15803d" stroke-width="2.2"/>',
        '<line x1="160" y1="390" x2="700" y2="390" stroke="#15803d" stroke-width="2.2"/>',
        '<line x1="700" y1="245" x2="700" y2="570" stroke="#15803d" stroke-width="2.2"/>',
        '<circle cx="430" cy="318" r="24" fill="#fee2e2" stroke="#dc2626" stroke-width="2"/>',
        '<text x="430" y="322" text-anchor="middle" font-size="9" font-weight="bold" fill="#991b1b">LA</text>',
        '<text x="430" y="356" text-anchor="middle" font-size="8.5" fill="#991b1b">Lightning Arrester (Provisional — IEC 62305 Risk Check Req.)</text>',
    ]
    pit_positions = [(220, 610, "E-1 (LA Pit)"), (560, 610, "E-2 (DC Structure)"), (860, 610, "E-3 (AC / Inverter)")]
    for px, py, lbl in pit_positions[: elec.earthing_electrode_count]:
        body.append(f'<circle cx="{px}" cy="{py}" r="22" fill="#dcfce7" stroke="#15803d" stroke-width="2.2"/>')
        body.append(f'<text x="{px}" y="{py+3}" text-anchor="middle" font-size="8" font-weight="bold" fill="#14532d">PIT</text>')
        body.append(f'<text x="{px}" y="{py+36}" text-anchor="middle" font-size="8.5" fill="#14532d">{esc(lbl)}</text>')
    body.append('<line x1="220" y1="588" x2="860" y2="588" stroke="#15803d" stroke-width="2"/>')
    body.append('<rect x="820" y="190" width="260" height="175" rx="6" fill="#f0fdf4" stroke="#15803d" stroke-width="1.5"/>')
    body.append('<text x="836" y="216" font-size="10" font-weight="bold" fill="#14532d">EARTHING &amp; LP NOTES</text>')
    body.append(f'<text x="836" y="238" font-size="8.5" fill="#1e293b">• Earth Electrodes: {elec.earthing_electrode_count} Sets (IS 3043)</text>')
    body.append('<text x="836" y="256" font-size="8.5" fill="#1e293b">• Strip: 25×3mm GI / Cu bonding</text>')
    body.append('<text x="836" y="274" font-size="8.5" fill="#1e293b">• Maintain separation per IS 3043</text>')
    body.append('<text x="836" y="292" font-size="8.5" fill="#1e293b">• Target pit resistance: verify &lt;2 Ω</text>')
    body.append('<text x="836" y="314" font-size="8" fill="#991b1b">• Formal IEC 62305 lightning risk</text>')
    body.append('<text x="836" y="328" font-size="8" fill="#991b1b">  assessment required prior to build.</text>')

    return svg_sheet_shell(
        drawing_no="E-04",
        title="EARTHING & LIGHTNING PROTECTION LAYOUT",
        project_id=project.project_id,
        revision_label=project.revision_label,
        scale_text="NTS",
        location=project.location_label,
        status_stamp="PRELIMINARY — IEC 62305 CHECK REQ.",
        generated_at=project.generated_at_iso,
        body_svg="\n".join(body),
        legend_items=[
            ("#15803d", "Equipotential Bonding Strip"),
            ("#dcfce7", "Chemical Earth Pit Chamber"),
            ("#fee2e2", "Provisional Lightning Arrester"),
        ],
    )


def populate_electrical_svgs(
    project: EngineeringProjectData,
    plan: Optional[BuildingPlanModel],
    panels: List[PlacedSolarPanel3D],
    elec: ElectricalDesignResult,
) -> ElectricalDesignResult:
    elec.svg_sld = _render_sld_svg(project, elec)
    elec.svg_string_layout = _render_string_layout_svg(project, plan, panels, elec)
    elec.svg_ac_layout = _render_ac_layout_svg(project, plan, panels, elec)
    elec.svg_earthing_layout = _render_earthing_svg(project, elec)
    return elec


def export_electrical_pdf(elec: ElectricalDesignResult) -> bytes:
    return svgs_to_a3_pdf_bytes([elec.svg_sld, elec.svg_string_layout, elec.svg_ac_layout, elec.svg_earthing_layout])


def export_electrical_dxf(
    project: EngineeringProjectData,
    plan: Optional[BuildingPlanModel],
    panels: List[PlacedSolarPanel3D],
    elec: ElectricalDesignResult,
) -> bytes:
    """Export editable R2010 DXF containing roof outline, actual PV panels, string buslines, and inverter marker."""
    doc = new_dxf_document()
    msp = doc.modelspace()
    draw_dxf_border_and_title(msp, "ELECTRICAL LAYOUT & STRINGS (E-01/E-02)", "E-01..E-04", project.project_id, project.revision_label)

    ox, oy = 30.0, 55.0
    scale = 6.0  # fit typical residential building comfortably inside A3 DXF frame

    if plan and plan.footprint_polygon:
        pts = [(ox + p.x * scale, oy + p.y * scale) for p in plan.footprint_polygon]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "ROOF_OUTLINE"})

    for p in panels:
        cx, cy = ox + p.center_x_m * scale, oy + p.center_z_m * scale
        hw, hl = (p.width_m * scale) / 2.0, (p.length_m * scale) / 2.0
        msp.add_lwpolyline(
            [(cx - hw, cy - hl), (cx + hw, cy - hl), (cx + hw, cy + hl), (cx - hw, cy + hl)],
            close=True,
            dxfattribs={"layer": "PV_PANELS"},
        )
        msp.add_text(p.id, dxfattribs={"layer": "TEXT", "height": 1.6, "insert": (cx - hw + 0.5, cy)})

    # Summary annotations block
    ty = 265.0
    msp.add_text(f"SLD SUMMARY: {project.module_count}x {project.module_spec.wattage_wp}Wp = {project.dc_capacity_kwp:.2f} kWp DC", dxfattribs={"layer": "TEXT", "height": 3.5, "insert": (25, ty)})
    msp.add_text(f"INVERTER: {elec.inverter.ac_rating_kw:.1f} kW {elec.inverter.phase} | {elec.string_count} STRINGS | DC/AC={elec.dc_ac_ratio:.2f}", dxfattribs={"layer": "TEXT", "height": 3.0, "insert": (25, ty - 7)})
    msp.add_text(f"DC CABLE: {elec.dc_cable_sizing.size_sqmm:.0f} sq.mm Cu ({elec.dc_cable_sizing.length_m:.1f} m) | AC CABLE: {elec.ac_cable_sizing.size_sqmm:.0f} sq.mm Cu ({elec.ac_cable_sizing.length_m:.1f} m)", dxfattribs={"layer": "TEXT", "height": 3.0, "insert": (25, ty - 14)})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
