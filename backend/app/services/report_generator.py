"""Vector PDF Solar Estimation Report Generator powered by PyMuPDF Story."""

from datetime import datetime
import html
import io
import math
from typing import List

import fitz

from app.schemas.bill import StructuredBillData
from app.schemas.cad import BuildingPlanModel, CadPlacementResponse
from app.schemas.solar import SolarCapacityEstimate, SolarEstimateResponse


def _fmt_inr(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"Rs {val:,.0f}"


def _esc(val: object) -> str:
    if val is None or val == "":
        return "Not Specified"
    return html.escape(str(val))


def generate_solar_report_pdf(
    bill_data: StructuredBillData,
    estimate: SolarEstimateResponse,
    selected_capacity_kw: int,
) -> bytes:
    """Render a multi-page, clean SolarIQ branded PDF proposal with all 12 required sections."""
    selected: SolarCapacityEstimate = next(
        (e for e in estimate.estimates if e.capacity_kw == selected_capacity_kw),
        estimate.estimates[0],
    )
    cons = estimate.consumption
    roi = selected.roi
    boq = selected.boq
    sav = selected.savings

    comparison_rows = ""
    for e in estimate.estimates:
        rec_tag = " (Recommended)" if e.is_recommended else ""
        row_bg = "background-color:#ECFDF5;font-weight:bold;" if e.capacity_kw == selected.capacity_kw else ""
        payback_str = f"{e.roi.payback_years:.1f} yrs" if e.roi.payback_achievable and e.roi.payback_years else "N/A"
        roi25_str = f"{e.roi.roi_25yr_pct:.0f}%" if e.roi.roi_25yr_pct is not None else "N/A"
        comparison_rows += (
            f"<tr style='{row_bg}'>"
            f"<td>{e.capacity_kw} kW{rec_tag}</td>"
            f"<td align='right'>{e.monthly_generation_kwh:,.0f} kWh</td>"
            f"<td align='right'>{e.annual_generation_kwh:,.0f} kWh</td>"
            f"<td align='right'>{_fmt_inr(e.installation_cost_inr)}</td>"
            f"<td align='right'>{_fmt_inr(e.savings.monthly_savings_inr)}</td>"
            f"<td align='right'>{_fmt_inr(e.savings.annual_savings_inr)}</td>"
            f"<td align='right'>{_esc(e.rooftop_area.display_range)}</td>"
            f"<td align='right'>{payback_str}</td>"
            f"<td align='right'>{roi25_str}</td>"
            f"</tr>"
        )

    boq_rows = ""
    for item in boq.items:
        opt_label = " (Optional)" if item.is_optional else ""
        boq_rows += (
            f"<tr>"
            f"<td><b>{_esc(item.component_name)}{opt_label}</b></td>"
            f"<td>{_esc(item.specification)}</td>"
            f"<td align='right'>{item.quantity:g} {_esc(item.unit)}</td>"
            f"<td align='right'>{_fmt_inr(item.unit_cost_inr)}</td>"
            f"<td align='right'>{_fmt_inr(item.total_cost_inr)}</td>"
            f"</tr>"
        )

    reasons_li = "".join(f"<li>{_esc(r)}</li>" for r in estimate.recommendation_reasons)
    assumptions_li = "".join(f"<li>{_esc(a)}</li>" for a in (estimate.assumptions_and_disclaimers + roi.assumptions_summary))

    area_rows = "".join(
        f"<tr><td>{e.capacity_kw} kW ({e.panel_count} x {e.panel_wattage_wp}W)</td>"
        f"<td align='right'>{_esc(e.rooftop_area.display_range)}</td>"
        f"<td align='right'>{e.rooftop_area.typical_sqm:.0f} m2</td></tr>"
        for e in estimate.estimates
    )

    generated_date = datetime.now().strftime("%d %b %Y")
    payback_display = (
        f"{roi.payback_years:.1f} Years"
        if roi.payback_achievable and roi.payback_years is not None
        else roi.payback_status_message
    )
    roi25_display = f"{roi.roi_25yr_pct:.1f}%" if roi.roi_25yr_pct is not None else "N/A"
    energy_rate_str = (
        f"Rs {cons.average_energy_cost_per_unit_inr:.2f}/kWh"
        if cons.average_energy_cost_per_unit_inr is not None
        else "Slab-modeled (energy charge not separated)"
    )

    html_content = f"""
    <html>
    <head>
      <style>
        body {{ font-family: sans-serif; font-size: 9.5pt; color: #1E293B; line-height: 1.45; }}
        .header {{ background-color: #065F46; color: #FFFFFF; padding: 14px 18px; border-radius: 6px; margin-bottom: 14px; }}
        .brand {{ font-size: 18pt; font-weight: bold; letter-spacing: -0.3px; }}
        .sub {{ font-size: 9pt; color: #D1FAE5; margin-top: 2px; }}
        h2 {{ color: #065F46; font-size: 12pt; border-bottom: 1.5px solid #D1FAE5; padding-bottom: 3px; margin-top: 14px; margin-bottom: 6px; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 6px; margin-bottom: 10px; font-size: 8.5pt; }}
        th {{ background-color: #065F46; color: #FFFFFF; padding: 6px; text-align: left; }}
        td {{ border-bottom: 1px solid #E2E8F0; padding: 5px 6px; vertical-align: top; }}
        .card {{ background-color: #F8FAFC; border: 1px solid #CBD5E1; border-left: 4px solid #059669; padding: 10px 12px; margin-bottom: 10px; }}
        .highlight {{ color: #065F46; font-weight: bold; font-size: 11pt; }}
        .muted {{ color: #64748B; font-size: 8pt; }}
        ul {{ margin: 4px 0 8px 18px; padding: 0; }}
        li {{ margin-bottom: 3px; }}
      </style>
    </head>
    <body>
      <div class="header">
        <div class="brand">SolarIQ — Solar Estimation &amp; BOQ Report</div>
        <div class="sub">Preliminary Rooftop Solar Proposal | Generated {generated_date} | System Type: {_esc(estimate.system_type.replace('_', ' ').title())}</div>
      </div>

      <h2>1. Extracted Electricity Bill Information</h2>
      <table>
        <tr>
          <td><b>Consumer Name:</b> {_esc(bill_data.consumer_name)}</td>
          <td><b>Consumer Number:</b> {_esc(bill_data.consumer_number)}</td>
        </tr>
        <tr>
          <td><b>Electricity Provider:</b> {_esc(bill_data.electricity_provider)}</td>
          <td><b>Tariff Category:</b> {_esc(bill_data.tariff_category)}</td>
        </tr>
        <tr>
          <td><b>Billing Period:</b> {_esc(bill_data.billing_period)}</td>
          <td><b>Billing Days:</b> {cons.billing_days} days</td>
        </tr>
        <tr>
          <td><b>Billed Units Consumed:</b> {cons.billed_units_kwh:,.1f} kWh</td>
          <td><b>Total Bill Amount:</b> {_fmt_inr(bill_data.total_bill_amount)}</td>
        </tr>
        <tr>
          <td><b>Sanctioned Load:</b> {_esc(f"{bill_data.sanctioned_load} kW" if bill_data.sanctioned_load else None)}</td>
          <td><b>Service Address:</b> {_esc(bill_data.service_address)}</td>
        </tr>
      </table>

      <h2>2. Electricity Consumption Analysis</h2>
      <table>
        <tr>
          <th>Normalized Monthly Usage</th>
          <th>Average Daily Usage</th>
          <th>Estimated Annual Usage</th>
          <th>Avg. Monthly Bill</th>
          <th>Avg. Energy Charge / kWh</th>
        </tr>
        <tr>
          <td><b>{cons.monthly_units_kwh:,.1f} kWh/mo</b></td>
          <td>{cons.daily_consumption_kwh:,.2f} kWh/day</td>
          <td>{cons.estimated_annual_kwh:,.0f} kWh/yr (Est.)</td>
          <td>{_fmt_inr(cons.average_monthly_bill_inr)}</td>
          <td>{_esc(energy_rate_str)}</td>
        </tr>
      </table>
      <div class="muted">{_esc(cons.billing_cycle_note)} {_esc(cons.single_bill_note)}</div>

      <h2>3. Recommended Solar System</h2>
      <div class="card">
        <div class="highlight">Your Recommended Solar System: {_esc(estimate.recommendation_title)}</div>
        <ul>{reasons_li}</ul>
      </div>

      <h2>4. Solar Capacity Comparison (1 kW – 5 kW)</h2>
      <table>
        <tr>
          <th>Capacity</th>
          <th align="right">Monthly Gen.</th>
          <th align="right">Annual Gen.</th>
          <th align="right">Est. Cost</th>
          <th align="right">Monthly Savings</th>
          <th align="right">Annual Savings</th>
          <th align="right">Rooftop Area</th>
          <th align="right">Payback</th>
          <th align="right">25-Yr ROI</th>
        </tr>
        {comparison_rows}
      </table>

      <h2>5. Selected System Financial &amp; Savings Summary ({selected.capacity_kw} kW)</h2>
      <table>
        <tr>
          <td><b>Estimated Installation Cost (incl. GST):</b> {_fmt_inr(selected.installation_cost_inr)}</td>
          <td><b>Subsidy Deducted:</b> {_fmt_inr(selected.subsidy_result.subsidy_amount_inr)}</td>
        </tr>
        <tr>
          <td><b>Monthly Bill Without Solar:</b> {_fmt_inr(sav.monthly_bill_without_solar_inr)}</td>
          <td><b>Monthly Bill With Solar:</b> {_fmt_inr(sav.monthly_bill_with_solar_inr)}</td>
        </tr>
        <tr>
          <td><b>Estimated Monthly Savings:</b> {_fmt_inr(sav.monthly_savings_inr)}</td>
          <td><b>Estimated Annual Savings (Yr 1):</b> {_fmt_inr(sav.annual_savings_inr)}</td>
        </tr>
        <tr>
          <td><b>Annual O&amp;M Assumption (Yr 1):</b> {_fmt_inr(roi.annual_maintenance_assumption_inr)}</td>
          <td><b>Simple Payback Period:</b> {_esc(payback_display)}</td>
        </tr>
        <tr>
          <td><b>5-Year Net Benefit:</b> {_fmt_inr(roi.benefit_5yr_net_inr)}</td>
          <td><b>10-Year Net Benefit:</b> {_fmt_inr(roi.benefit_10yr_net_inr)}</td>
        </tr>
        <tr>
          <td><b>25-Year Net Benefit:</b> {_fmt_inr(roi.benefit_25yr_net_inr)}</td>
          <td><b>25-Year ROI:</b> {_esc(roi25_display)}</td>
        </tr>
      </table>

      <h2>6. Bill of Quantities (BOQ) — {selected.capacity_kw} kW System ({selected.dc_capacity_kwp:.2f} kWp DC / {boq.inverter_capacity_kw:.1f} kW AC)</h2>
      <table>
        <tr>
          <th>Component</th>
          <th>Specification</th>
          <th align="right">Qty</th>
          <th align="right">Unit Cost</th>
          <th align="right">Total Cost</th>
        </tr>
        {boq_rows}
        <tr>
          <td colspan="4" align="right"><b>Core &amp; Optional Subtotal (Pre-Tax):</b></td>
          <td align="right"><b>{_fmt_inr(boq.pre_tax_total_inr)}</b></td>
        </tr>
        <tr>
          <td colspan="4" align="right">Composite Solar GST ({boq.gst_rate_pct:.1f}%):</td>
          <td align="right">{_fmt_inr(boq.gst_amount_inr)}</td>
        </tr>
        <tr style="background-color:#ECFDF5;">
          <td colspan="4" align="right"><b>Overall Estimated Project Cost (Indicative):</b></td>
          <td align="right"><b>{_fmt_inr(boq.total_estimated_cost_inr)}</b></td>
        </tr>
      </table>

      <h2>7. Rooftop Area Requirement Comparison</h2>
      <table>
        <tr>
          <th>System Capacity &amp; Modules</th>
          <th align="right">Estimated Area Range</th>
          <th align="right">Typical Planning Area</th>
        </tr>
        {area_rows}
      </table>
      <div class="muted">{_esc(selected.rooftop_area.note)}</div>

      <h2>8. Calculation Assumptions &amp; Disclaimers</h2>
      <ul>{assumptions_li}</ul>
    </body>
    </html>
    """

    story = fitz.Story(html=html_content)
    writer_buf = io.BytesIO()
    writer = fitz.DocumentWriter(writer_buf)

    mediabox = fitz.paper_rect("a4")
    where = mediabox + (36, 36, -36, -36)
    more = 1
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev, None)
        writer.end_page()
    writer.close()

    return writer_buf.getvalue()


def _build_top_view_svg(plan: BuildingPlanModel, placement: CadPlacementResponse) -> str:
    """Render a crisp vector SVG top-view rooftop layout with dimensions, obstacles, and placed panels."""
    w_m = max(1.0, plan.building_width_m)
    l_m = max(1.0, plan.building_length_m)
    svg_w, svg_h = 520.0, 290.0
    pad = 36.0
    scale = min((svg_w - 2 * pad) / w_m, (svg_h - 2 * pad) / l_m)
    ox = (svg_w - w_m * scale) / 2.0
    oy = (svg_h + l_m * scale) / 2.0

    def tx(x: float) -> float:
        return ox + x * scale

    def ty(y: float) -> float:
        return oy - y * scale

    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{int(svg_w)}" height="{int(svg_h)}" viewBox="0 0 {int(svg_w)} {int(svg_h)}" style="background:#F8FAFC;border:1px solid #CBD5E1;border-radius:6px;">'
    ]

    if len(plan.footprint_polygon) >= 3:
        pts_str = " ".join(f"{tx(p.x):.1f},{ty(p.y):.1f}" for p in plan.footprint_polygon)
        parts.append(f'<polygon points="{pts_str}" fill="#ECFDF5" stroke="#065F46" stroke-width="2" />')

    for el in plan.structural_elements:
        if el.on_roof and len(el.polygon) >= 3:
            pts_str = " ".join(f"{tx(p.x):.1f},{ty(p.y):.1f}" for p in el.polygon)
            parts.append(f'<polygon points="{pts_str}" fill="#FEE2E2" stroke="#B91C1C" stroke-width="1.2" />')

    for p in placement.rooftop_panels:
        pw = p.width_m * scale
        pl = p.length_m * math.cos(math.radians(p.tilt_deg)) * scale
        px = tx(p.center_x_m) - pw / 2.0
        py = ty(p.center_z_m) - pl / 2.0
        parts.append(
            f'<rect x="{px:.1f}" y="{py:.1f}" width="{max(2.0, pw):.1f}" height="{max(2.0, pl):.1f}" '
            f'fill="#1D4ED8" fill-opacity="0.82" stroke="#EFF6FF" stroke-width="0.7" />'
        )

    parts.append(
        f'<text x="{svg_w / 2:.1f}" y="18" text-anchor="middle" font-size="10" fill="#0F172A" font-weight="bold">'
        f'Top View Layout: {w_m:.2f} m x {l_m:.2f} m | {placement.displayed_panel_count} Rooftop Modules ({placement.displayed_dc_kwp:.2f} kWp)'
        f"</text>"
    )
    parts.append("</svg>")
    return "".join(parts)


def generate_combined_solar_report_pdf(
    plan: BuildingPlanModel,
    placement: CadPlacementResponse,
    bill_data: StructuredBillData | None = None,
    estimate: SolarEstimateResponse | None = None,
    selected_capacity_kw: int = 3,
) -> bytes:
    """
    Generate a combined SolarIQ technical + financial PDF proposal containing CAD dimensions,
    top-view SVG layout, rooftop/facade feasibility, BOQ, financial estimates, and government schemes.
    """
    import math  # used in SVG helper scope if needed

    generated_date = datetime.now().strftime("%d %b %Y")
    top_svg = _build_top_view_svg(plan, placement)

    cap_rows = ""
    for opt in placement.capacity_options:
        fit_txt = "Fits" if opt.fits_on_roof else f"Capped ({opt.placed_panels} panels)"
        sav_txt = _fmt_inr(opt.estimated_annual_savings_inr) if opt.estimated_annual_savings_inr is not None else "Bill needed"
        pb_txt = f"{opt.payback_years:.1f} yrs" if opt.payback_years is not None else "N/A"
        cap_rows += (
            f"<tr>"
            f"<td><b>{opt.target_kw} kW</b></td>"
            f"<td>{fit_txt}</td>"
            f"<td align='right'>{opt.placed_panels}</td>"
            f"<td align='right'>{opt.actual_dc_kwp:.2f} kWp</td>"
            f"<td align='right'>{opt.occupied_area_sqm:.1f} m2</td>"
            f"<td align='right'>{opt.estimated_annual_generation_kwh:,.0f} kWh</td>"
            f"<td align='right'>{_fmt_inr(opt.estimated_installation_cost_inr)}</td>"
            f"<td align='right'>{sav_txt}</td>"
            f"<td align='right'>{pb_txt}</td>"
            f"</tr>"
        )

    facade_rows = ""
    for f in placement.facade_results:
        facade_rows += (
            f"<tr>"
            f"<td><b>{_esc(f.direction_label)}</b> ({f.azimuth_deg:.0f} deg)</td>"
            f"<td align='right'>{f.gross_wall_area_sqm:.1f} m2</td>"
            f"<td align='right'>{f.excluded_openings_area_sqm:.1f} m2</td>"
            f"<td align='right'>{f.usable_wall_area_sqm:.1f} m2</td>"
            f"<td align='right'>{f.panel_count_fitted}</td>"
            f"<td align='right'>{f.dc_capacity_kwp:.2f} kWp</td>"
            f"<td align='right'>{f.estimated_annual_generation_kwh:,.0f} kWh/yr</td>"
            f"<td>{_esc(f.suitability_status.title())}</td>"
            f"</tr>"
        )

    bill_section = ""
    if bill_data and estimate:
        sel = next((e for e in estimate.estimates if e.capacity_kw == selected_capacity_kw), estimate.estimates[0])
        bill_section = f"""
        <h2>4. Connected Electricity Bill &amp; Financial Summary ({sel.capacity_kw} kW BOQ)</h2>
        <table>
          <tr>
            <td><b>Provider:</b> {_esc(bill_data.electricity_provider)}</td>
            <td><b>Normalized Usage:</b> {estimate.consumption.monthly_units_kwh:,.1f} kWh/mo</td>
            <td><b>Avg Monthly Bill:</b> {_fmt_inr(estimate.consumption.average_monthly_bill_inr)}</td>
          </tr>
          <tr>
            <td><b>Bill-Based Recommendation:</b> {_esc(estimate.recommendation_title)}</td>
            <td><b>Est. Annual Savings:</b> {_fmt_inr(sel.savings.annual_savings_inr)}</td>
            <td><b>Est. BOQ Cost:</b> {_fmt_inr(sel.installation_cost_inr)}</td>
          </tr>
        </table>
        """

    scheme = placement.govt_scheme
    rec_li = "".join(f"<li>{_esc(x)}</li>" for x in placement.recommendation_explanation)
    qual_li = "".join(f"<li>{_esc(x)}</li>" for x in placement.engineering_qualifications)

    html_content = f"""
    <html>
    <head>
      <style>
        body {{ font-family: sans-serif; font-size: 9pt; color: #1E293B; line-height: 1.42; }}
        .header {{ background-color: #065F46; color: #FFFFFF; padding: 12px 16px; border-radius: 6px; margin-bottom: 12px; }}
        .brand {{ font-size: 16pt; font-weight: bold; }}
        .sub {{ font-size: 8.5pt; color: #D1FAE5; margin-top: 2px; }}
        h2 {{ color: #065F46; font-size: 11.5pt; border-bottom: 1.5px solid #D1FAE5; padding-bottom: 3px; margin-top: 12px; margin-bottom: 6px; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 5px; margin-bottom: 9px; font-size: 8.2pt; }}
        th {{ background-color: #065F46; color: #FFFFFF; padding: 5px; text-align: left; }}
        td {{ border-bottom: 1px solid #E2E8F0; padding: 4.5px 5px; vertical-align: top; }}
        .card {{ background-color: #F8FAFC; border: 1px solid #CBD5E1; border-left: 4px solid #059669; padding: 8px 11px; margin-bottom: 8px; }}
        .svg-wrap {{ text-align: center; margin: 8px 0; }}
        ul {{ margin: 4px 0 6px 16px; padding: 0; }}
        li {{ margin-bottom: 2.5px; }}
      </style>
    </head>
    <body>
      <div class="header">
        <div class="brand">SolarIQ — 3D Rooftop, Facade &amp; Solar Feasibility Proposal</div>
        <div class="sub">Drawing: {_esc(plan.filename)} ({_esc(plan.source_format.upper())}) | Generated {generated_date}</div>
      </div>

      <h2>1. Architectural Geometry &amp; Rooftop Surface Analysis</h2>
      <table>
        <tr>
          <td><b>Classification:</b> {_esc(plan.classification.replace('_', ' ').title())}</td>
          <td><b>Building Footprint:</b> {plan.building_width_m:.2f} m x {plan.building_length_m:.2f} m</td>
          <td><b>Building Height:</b> {plan.building_height_m:.2f} m ({'Assumed' if plan.height_is_assumed else 'Confirmed'})</td>
        </tr>
        <tr>
          <td><b>Calibration:</b> {'Confirmed' if plan.scale_calibrated else 'Uncalibrated Estimate'} ({_esc(plan.scale_source)})</td>
          <td><b>Total Roof Area:</b> {placement.total_roof_area_sqm:.2f} m2</td>
          <td><b>Usable Solar Roof Area:</b> {placement.usable_roof_area_sqm:.2f} m2</td>
        </tr>
        <tr>
          <td><b>Restricted / Setback Area:</b> {placement.restricted_area_sqm:.2f} m2</td>
          <td><b>Obstruction Area:</b> {placement.occupied_area_sqm:.2f} m2</td>
          <td><b>Selected Module:</b> {_esc(placement.module_spec.name)} ({placement.module_spec.length_m:.2f}m x {placement.module_spec.width_m:.2f}m)</td>
        </tr>
      </table>

      <div class="card">
        <b>{_esc(placement.recommended_summary_title)}</b>
        <ul>{rec_li}</ul>
      </div>

      <div class="svg-wrap">{top_svg}</div>

      <h2>2. Parametric Rooftop Placement &amp; Capacity Comparison</h2>
      <table>
        <tr>
          <th>Target</th>
          <th>Roof Fit</th>
          <th align="right">Panels</th>
          <th align="right">DC Cap.</th>
          <th align="right">Occupied</th>
          <th align="right">Annual Gen.</th>
          <th align="right">Est. BOQ Cost</th>
          <th align="right">Annual Savings</th>
          <th align="right">Payback</th>
        </tr>
        {cap_rows}
      </table>

      <h2>3. Exterior Wall / Facade Solar Feasibility (Combined Potential: {placement.combined_total_dc_kwp:.2f} kWp)</h2>
      <table>
        <tr>
          <th>Elevation</th>
          <th align="right">Gross Area</th>
          <th align="right">Openings</th>
          <th align="right">Usable Wall</th>
          <th align="right">Panels</th>
          <th align="right">DC Cap.</th>
          <th align="right">Est. Gen.</th>
          <th>Status</th>
        </tr>
        {facade_rows}
      </table>

      {bill_section}

      <h2>5. Applicable Government Schemes ({_esc(scheme.discom)})</h2>
      <div class="card">
        <b>Central Scheme:</b> {_esc(scheme.central_scheme)}<br/>
        <b>State Policy:</b> {_esc(scheme.state_scheme_name)} — {_esc(scheme.net_metering_policy)}<br/>
        <b>Note:</b> {_esc(scheme.verification_note)}
      </div>

      <h2>6. Engineering Assumptions &amp; Site-Survey Qualifications</h2>
      <ul>{qual_li}</ul>
    </body>
    </html>
    """

    story = fitz.Story(html=html_content)
    writer_buf = io.BytesIO()
    writer = fitz.DocumentWriter(writer_buf)
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (34, 34, -34, -34)
    more = 1
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev, None)
        writer.end_page()
    writer.close()
    return writer_buf.getvalue()
