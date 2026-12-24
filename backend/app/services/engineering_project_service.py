"""Unified SolarIQ Engineering Project Data builder, electrical string/cable sizing, structural loading, and consistency validation."""

from datetime import datetime, timezone
import hashlib
import math
from typing import List, Optional, Tuple

from app.config.engineering_config import (
    COPPER_RESISTIVITY_70C,
    ENGINEERING_STANDARDS,
    MODULE_ELECTRICAL_REFS,
    select_inverter_for_dc_kwp,
)
from app.config.pricing_config import get_panel_spec, resolve_govt_scheme
from app.config.solar_config import get_solar_config
from app.schemas.cad import PlacedSolarPanel3D
from app.schemas.engineering import (
    CableSizingResult,
    CalculationAuditEntry,
    ConsistencyCheck,
    DocumentCardInfo,
    ElectricalDesignResult,
    EngineeringPackageRequest,
    EngineeringProjectData,
    PvStringDetail,
    StructuralAssessmentResult,
    StructuralLoadingRow,
)


def _derive_project_id(req: EngineeringPackageRequest) -> str:
    if req.project_id and req.project_id.strip():
        return req.project_id.strip()
    seed = "|".join([
        req.bill_data.consumer_number if req.bill_data and req.bill_data.consumer_number else "",
        req.cad_plan.plan_id if req.cad_plan else "",
        str(req.selected_capacity_kw or ""),
        req.location_key,
    ])
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:6].upper()
    year = datetime.now(timezone.utc).year
    return f"SIQ-{year}-{digest}"


def build_engineering_project(req: EngineeringPackageRequest) -> Tuple[EngineeringProjectData, List[PlacedSolarPanel3D], List[str]]:
    """Construct the single Common Solar Project Data Model from existing Bill, CAD, and 3D Placement data."""
    bill = req.bill_data
    est = req.estimate
    plan = req.cad_plan
    placement = req.cad_placement
    inputs = req.site_inputs

    # Module specification (reuse SolarIQ catalog)
    panel_id = req.panel_tech_id or (placement.module_spec.id if placement else "rigid-topcon")
    module_spec = placement.module_spec if placement else get_panel_spec(panel_id=panel_id)

    # Determine panel count & capacity consistently
    rooftop_panels: List[PlacedSolarPanel3D] = list(placement.rooftop_panels) if placement else []
    recommended_kw = est.recommended_capacity_kw if est else None
    target_kw = req.selected_capacity_kw or (placement.selected_target_kw if placement and placement.selected_target_kw else None) or recommended_kw

    if inputs.selected_panel_count_override:
        module_count = inputs.selected_panel_count_override
        if len(rooftop_panels) > module_count:
            rooftop_panels = rooftop_panels[:module_count]
    elif rooftop_panels:
        module_count = len(rooftop_panels)
    else:
        cap_kw = float(target_kw or 3)
        module_count = max(1, math.ceil((cap_kw * 1000.0) / module_spec.wattage_wp))

    dc_capacity_kwp = round((module_count * module_spec.wattage_wp) / 1000.0, 2)
    selected_kw = float(target_kw) if target_kw else round(dc_capacity_kwp, 1)

    solar_cfg = get_solar_config(req.location_key)
    provider = (bill.electricity_provider if bill and bill.electricity_provider else None) or "Not Specified"
    scheme = resolve_govt_scheme(provider=provider if provider != "Not Specified" else None, location_key=req.location_key)

    monthly_units = est.consumption.monthly_units_kwh if est else None
    annual_units = est.consumption.estimated_annual_kwh if est else None
    annual_gen = round(dc_capacity_kwp * solar_cfg.daily_generation_kwh_per_kw * 365.0, 0)
    if est and not placement and target_kw:
        match = next((e for e in est.estimates if e.capacity_kw == int(target_kw)), None)
        if match:
            annual_gen = match.annual_generation_kwh
    elif placement and not inputs.selected_panel_count_override:
        annual_gen = round(placement.displayed_dc_kwp * solar_cfg.daily_generation_kwh_per_kw * 365.0, 0)

    # Parse sanctioned load safely (StructuredBillData.sanctioned_load is Optional[float])
    sanctioned_load_kw: Optional[float] = None
    if bill and bill.sanctioned_load is not None:
        if isinstance(bill.sanctioned_load, (int, float)):
            sanctioned_load_kw = float(bill.sanctioned_load)
        else:
            import re
            m = re.search(r"([0-9]+(?:\.[0-9]+)?)", str(bill.sanctioned_load))
            if m:
                try:
                    sanctioned_load_kw = float(m.group(1))
                except ValueError:
                    sanctioned_load_kw = None

    roof_type = plan.roof_regions[0].roof_type if (plan and plan.roof_regions) else "flat"
    parapet_h = plan.roof_regions[0].parapet_height_m if (plan and plan.roof_regions) else solar_cfg.default_parapet_height_m
    tilt_deg = float(rooftop_panels[0].tilt_deg) if rooftop_panels else (plan.roof_regions[0].slope_deg if (plan and plan.roof_regions and plan.roof_regions[0].slope_deg > 0) else solar_cfg.default_flat_roof_tilt_deg)

    missing_global: List[str] = []
    if not bill:
        missing_global.append("Electricity bill data (optional — needed for tariff-slab savings & consumption match).")
    if not plan:
        missing_global.append("CAD/rooftop architectural plan (needed for exact panel coordinate drawings & roof area verification).")
    if not inputs.roof_material:
        missing_global.append("Roof construction material (e.g., RCC slab, metal sheet) for structural verification.")

    project = EngineeringProjectData(
        project_id=_derive_project_id(req),
        revision=req.revision,
        revision_label=f"Rev {req.revision:02d}",
        generated_at_iso=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        has_bill_data=bill is not None,
        has_cad_data=plan is not None,
        has_3d_placement=bool(rooftop_panels),
        consumer_name=(bill.consumer_name if bill and bill.consumer_name else "Not Provided"),
        consumer_number=(bill.consumer_number if bill and bill.consumer_number else "Not Provided"),
        electricity_provider=provider,
        location_label=(bill.service_address if bill and bill.service_address else solar_cfg.location_label),
        tariff_category=(bill.tariff_category if bill and bill.tariff_category else "Domestic"),
        system_type=req.system_type,
        sanctioned_load_kw=sanctioned_load_kw,
        recommended_capacity_kw=recommended_kw,
        selected_capacity_kw=selected_kw,
        module_spec=module_spec,
        module_count=module_count,
        dc_capacity_kwp=dc_capacity_kwp,
        max_physical_roof_kwp=placement.max_feasible_dc_kwp if placement else None,
        total_roof_area_sqm=placement.total_roof_area_sqm if placement else None,
        usable_roof_area_sqm=placement.usable_roof_area_sqm if placement else None,
        facade_panel_count=placement.facade_total_panels if placement else 0,
        facade_dc_kwp=placement.facade_total_dc_kwp if placement else 0.0,
        tilt_deg=round(tilt_deg, 1),
        roof_type=roof_type,
        parapet_height_m=round(parapet_h, 2),
        building_width_m=plan.building_width_m if plan else None,
        building_length_m=plan.building_length_m if plan else None,
        building_height_m=plan.building_height_m if plan else None,
        monthly_units_kwh=monthly_units,
        annual_units_kwh=annual_units,
        estimated_annual_gen_kwh=annual_gen,
        govt_scheme=scheme,
        standards=ENGINEERING_STANDARDS,
        site_inputs=inputs,
    )
    return project, rooftop_panels, missing_global


def _pick_cable_size_sqmm(current_a: float, length_m: float, voltage_v: float, max_drop_pct: float) -> Tuple[float, float]:
    """Select smallest standard copper cable keeping two-way DC/AC voltage drop within target %."""
    candidates = [4.0, 6.0, 10.0, 16.0, 25.0, 35.0]
    safe_v = max(voltage_v, 1.0)
    for sqmm in candidates:
        # Simplified single-phase / DC 2-conductor drop: 2 * I * L * rho / A
        v_drop = (2.0 * current_a * length_m * COPPER_RESISTIVITY_70C) / sqmm
        pct = (v_drop / safe_v) * 100.0
        # Rough thermal ampacity floor in conduit
        amp_limit = {4.0: 27.0, 6.0: 35.0, 10.0: 48.0, 16.0: 64.0, 25.0: 85.0, 35.0: 105.0}[sqmm]
        if pct <= max_drop_pct and current_a * 1.25 <= amp_limit:
            return sqmm, round(pct, 2)
    last = candidates[-1]
    pct = ((2.0 * current_a * length_m * COPPER_RESISTIVITY_70C) / last / safe_v) * 100.0
    return last, round(pct, 2)


def compute_electrical_design(
    project: EngineeringProjectData,
    rooftop_panels: List[PlacedSolarPanel3D],
) -> Tuple[ElectricalDesignResult, List[CalculationAuditEntry]]:
    """Deterministic PV stringing, Voc/MPPT validation, routing-based cable sizing, and protection specs."""
    mod_ref = MODULE_ELECTRICAL_REFS[project.module_spec.id]
    inv = select_inverter_for_dc_kwp(project.dc_capacity_kwp, project.site_inputs.preferred_inverter_kw)
    dc_ac_ratio = round(project.dc_capacity_kwp / max(inv.ac_rating_kw, 0.5), 2)

    # Cold-temperature Voc correction (assume 10°C ambient minimum for Indian plains vs 25°C STC)
    delta_t = 10.0 - 25.0
    voc_cold_mod = mod_ref.voc_v * (1.0 + (mod_ref.temp_coeff_voc_pct_per_c / 100.0) * delta_t)

    # Maximum series modules allowed by inverter max DC voltage (5% safety margin)
    max_series_by_voc = max(1, int((inv.max_dc_voltage_v * 0.95) // voc_cold_mod))
    # Minimum series modules to stay comfortably above MPPT minimum at 60°C cell (~83% Vmp)
    vmp_hot_mod = mod_ref.vmp_v * 0.83
    min_series_by_mppt = max(1, math.ceil(inv.mppt_min_v / max(vmp_hot_mod, 1.0)))

    total_n = project.module_count
    # Partition panels into balanced strings respecting roof section & inverter limits
    num_strings = max(1, math.ceil(total_n / max_series_by_voc))
    if inv.mppt_count >= 2 and total_n >= min_series_by_mppt * 2 and num_strings == 1:
        num_strings = 2

    # Order panels cleanly by surface_id then row/col so strings follow physical routing
    ordered_panels = sorted(
        rooftop_panels,
        key=lambda p: (p.surface_id, p.row_index, p.col_index),
    )
    panel_ids = [p.id for p in ordered_panels] if ordered_panels else [f"PV-{i+1:02d}" for i in range(total_n)]

    # Split evenly
    base, rem = divmod(len(panel_ids), num_strings)
    strings: List[PvStringDetail] = []
    warnings: List[str] = []
    cursor = 0
    inv_anchor_x = (project.building_width_m or 10.0) * 0.95
    inv_anchor_z = (project.building_length_m or 10.0) * 0.95
    total_dc_route_m = 0.0

    for s_idx in range(num_strings):
        cnt = base + (1 if s_idx < rem else 0)
        chunk = panel_ids[cursor:cursor + cnt]
        chunk_panels = ordered_panels[cursor:cursor + cnt] if ordered_panels else []
        cursor += cnt

        roof_section = chunk_panels[0].surface_id if chunk_panels else "Roof Region (Estimated)"
        voc_nom = round(cnt * mod_ref.voc_v, 1)
        voc_cold = round(cnt * voc_cold_mod, 1)
        vmp_nom = round(cnt * mod_ref.vmp_v, 1)
        mppt_idx = (s_idx % inv.mppt_count) + 1

        # Routing distance derived from physical coordinates if available
        if chunk_panels:
            # Intra-string jumpers + Manhattan distance from farthest/nearest end to inverter riser
            intra = sum(
                abs(chunk_panels[i].center_x_m - chunk_panels[i - 1].center_x_m)
                + abs(chunk_panels[i].center_z_m - chunk_panels[i - 1].center_z_m)
                for i in range(1, len(chunk_panels))
            )
            home = min(
                abs(chunk_panels[0].center_x_m - inv_anchor_x) + abs(chunk_panels[0].center_z_m - inv_anchor_z),
                abs(chunk_panels[-1].center_x_m - inv_anchor_x) + abs(chunk_panels[-1].center_z_m - inv_anchor_z),
            )
            drop_to_inv = (project.building_height_m or 3.2) * 0.75 + 2.0
            route_m = round(max(8.0, (intra + home + drop_to_inv) * 1.12), 1)
        else:
            route_m = round(10.0 + cnt * 2.1 + (project.building_height_m or 3.2), 1)

        total_dc_route_m += route_m
        v_ok = voc_cold <= inv.max_dc_voltage_v and vmp_nom >= inv.mppt_min_v and vmp_nom <= inv.mppt_max_v
        note = "Within MPPT & max DC voltage window."
        if voc_cold > inv.max_dc_voltage_v:
            note = f"OVER-VOLTAGE WARNING: cold Voc ({voc_cold} V) exceeds inverter max {inv.max_dc_voltage_v} V."
            warnings.append(f"String S{s_idx+1}: {note}")
        elif vmp_nom < inv.mppt_min_v:
            note = f"Below nominal MPPT start ({inv.mppt_min_v} V); verify string grouping."
            warnings.append(f"String S{s_idx+1}: {note}")

        strings.append(
            PvStringDetail(
                string_id=f"S{s_idx + 1}",
                roof_section=roof_section,
                mppt_index=mppt_idx,
                panel_ids=chunk,
                module_count=cnt,
                string_dc_kwp=round((cnt * project.module_spec.wattage_wp) / 1000.0, 2),
                voc_nominal_v=voc_nom,
                voc_cold_design_v=voc_cold,
                vmp_nominal_v=vmp_nom,
                isc_a=mod_ref.isc_a,
                imp_a=mod_ref.imp_a,
                estimated_route_length_m=route_m,
                voltage_check_passed=v_ok,
                notes=note,
            )
        )

    if project.site_inputs.cable_route_length_override_m:
        dc_len_total = round(project.site_inputs.cable_route_length_override_m, 1)
        dc_route_basis = "User-confirmed site DC cable route length."
    else:
        dc_len_total = round(total_dc_route_m * 2.0, 1)  # + and - conductors
        dc_route_basis = "Calculated from 3D panel coordinates, Manhattan roof routing, and vertical drop (×2 for +/-)." if rooftop_panels else "Preliminary estimate pending 3D panel layout coordinates."

    avg_vmp = sum(s.vmp_nominal_v for s in strings) / max(1, len(strings))
    dc_sqmm, dc_drop_pct = _pick_cable_size_sqmm(mod_ref.imp_a, dc_len_total / max(2.0, 2.0 * num_strings), avg_vmp, 2.0)

    # AC current & cable sizing
    if inv.phase == "3-Phase":
        ac_current = round((inv.ac_rating_kw * 1000.0) / (math.sqrt(3) * inv.nominal_ac_voltage_v * 0.95), 2)
    else:
        ac_current = round((inv.ac_rating_kw * 1000.0) / (inv.nominal_ac_voltage_v * 0.95), 2)

    ac_len_m = round(
        project.site_inputs.ac_route_length_override_m
        if project.site_inputs.ac_route_length_override_m
        else (10.0 + (project.building_height_m or 3.2) * 1.5),
        1,
    )
    ac_sqmm, ac_drop_pct = _pick_cable_size_sqmm(ac_current, ac_len_m, float(inv.nominal_ac_voltage_v), 2.5)

    mcb_a = next((r for r in [10, 16, 20, 25, 32, 40, 50, 63] if r >= ac_current * 1.25), 63)
    dc_iso_a = next((r for r in [16, 20, 25, 32, 40] if r >= mod_ref.isc_a * 1.25), 40)

    if dc_ac_ratio > 1.35:
        warnings.append(f"High DC/AC ratio ({dc_ac_ratio:.2f}) — review inverter clipping or upgrade inverter rating.")
    if mod_ref.is_illustrative_reference or inv.is_illustrative_reference:
        warnings.append("Module & inverter electrical parameters use reference profiles — confirm final brand datasheets before procurement.")
    if not project.site_inputs.inverter_location_confirmed:
        warnings.append("Inverter installation location is assumed near building service riser until confirmed by site audit.")
    if not project.has_3d_placement:
        warnings.append("3D rooftop panel coordinates not attached — DC string routing is estimated rather than coordinate-derived.")

    earthing_pits = 2 if inv.ac_rating_kw <= 2.5 else 3
    lp_status = (
        "Pending formal IEC 62305 site risk assessment & roof height verification."
        if inv.ac_rating_kw <= 2.0
        else "Recommended conventional/ESE arrester included provisionally; confirm IEC 62305 risk zone."
    )

    inv_loc = project.site_inputs.inverter_location_label or "Assumed: Ground/Utility Wall near Main DB"
    verification_status = "pending_engineering_verification" if warnings else "preliminary_verified"

    audit = [
        CalculationAuditEntry(
            key="dc_ac_ratio",
            label="Inverter DC/AC Ratio",
            inputs_summary=f"DC={project.dc_capacity_kwp:.2f} kWp, AC={inv.ac_rating_kw:.1f} kW",
            methodology="DC kWp / Inverter AC kW",
            result_value=f"{dc_ac_ratio:.2f}",
            unit="ratio",
            source="engineering_config.py + module catalog",
            status="calculated",
        ),
        CalculationAuditEntry(
            key="dc_cable_route",
            label="Total DC Cable (+ / -)",
            inputs_summary=f"{num_strings} string(s), {dc_route_basis}",
            methodology="Intra-string jumper + Manhattan roof path to riser + vertical drop",
            result_value=f"{dc_len_total:.1f}",
            unit="m",
            source="3D panel coordinates" if rooftop_panels else "preliminary estimate",
            status="calculated" if rooftop_panels or project.site_inputs.cable_route_length_override_m else "estimated",
        ),
        CalculationAuditEntry(
            key="ac_cable_drop",
            label="AC Voltage Drop Check",
            inputs_summary=f"I={ac_current:.1f} A, L={ac_len_m:.1f} m, {ac_sqmm:.0f} sq.mm Cu",
            methodology="2 * I * L * rho(70C) / A / V * 100",
            result_value=f"{ac_drop_pct:.2f}",
            unit="%",
            source="engineering_project_service.py",
            status="calculated",
        ),
    ]

    result = ElectricalDesignResult(
        project_id=project.project_id,
        revision_label=project.revision_label,
        dc_capacity_kwp=project.dc_capacity_kwp,
        inverter=inv,
        module_electrical=mod_ref,
        dc_ac_ratio=dc_ac_ratio,
        string_count=num_strings,
        strings=strings,
        dc_cable_sizing=CableSizingResult(
            circuit="PV Strings to DCDB / Inverter",
            conductor_material="TUV UV-Resistant Annealed Copper (PV1-F / EN50618)",
            size_sqmm=dc_sqmm,
            length_m=dc_len_total,
            design_current_a=round(mod_ref.imp_a, 2),
            system_voltage_v=round(avg_vmp, 1),
            voltage_drop_pct=dc_drop_pct,
            max_allowed_drop_pct=2.0,
            passed=dc_drop_pct <= 2.0,
            routing_basis=dc_route_basis,
        ),
        ac_cable_sizing=CableSizingResult(
            circuit="Inverter to ACDB / Main DB",
            conductor_material="FR/Armored Copper Cable (IS 732)",
            size_sqmm=ac_sqmm,
            length_m=ac_len_m,
            design_current_a=ac_current,
            system_voltage_v=float(inv.nominal_ac_voltage_v),
            voltage_drop_pct=ac_drop_pct,
            max_allowed_drop_pct=2.5,
            passed=ac_drop_pct <= 2.5,
            routing_basis="User-confirmed AC route." if project.site_inputs.ac_route_length_override_m else "Assumed route from inverter riser to main DB.",
        ),
        dc_isolator_rating=f"{int(inv.max_dc_voltage_v)} V DC / {dc_iso_a} A ({num_strings}-String)",
        dcdb_spec=f"IP65 Polycarbonate DCDB ({num_strings} in / {num_strings} out), Type-2 DC SPD, {dc_iso_a}A gPV Fuses & Isolator",
        acdb_spec=f"IP65 ACDB ({inv.phase} {inv.nominal_ac_voltage_v}V), {mcb_a}A MCB, Type-2 AC SPD & 30mA/100mA RCCB",
        ac_mcb_rating=f"{mcb_a} A ({inv.phase}, Curve C)",
        rccb_spec=f"{max(25, mcb_a)} A / 100 mA Type-A RCCB (pending OEM confirmation)",
        earthing_electrode_count=earthing_pits,
        lightning_protection_status=lp_status,
        inverter_location_label=inv_loc,
        inverter_location_is_assumed=not project.site_inputs.inverter_location_confirmed,
        validation_warnings=warnings,
        verification_status=verification_status,
        standards_referenced=[s.code for s in ENGINEERING_STANDARDS if s.discipline in ("electrical", "safety", "grid")],
        svg_sld="",
        svg_string_layout="",
        svg_ac_layout="",
        svg_earthing_layout="",
    )
    return result, audit


def compute_structural_assessment(
    project: EngineeringProjectData,
    rooftop_panels: List[PlacedSolarPanel3D],
) -> Tuple[StructuralAssessmentResult, List[CalculationAuditEntry]]:
    """Preliminary structural load & mounting quantity calculation (never certifies existing roof safety)."""
    spec = project.module_spec
    n = project.module_count
    panel_area_total = round(n * spec.area_sqm, 2)
    panel_weight_kg = round(panel_area_total * spec.weight_kg_per_sqm, 1)

    # Mounting rail geometry derived from actual panel orientation & count
    if rooftop_panels:
        rows = {(p.surface_id, p.row_index) for p in rooftop_panels}
        row_count = max(1, len(rows))
        # Each panel row uses 2 parallel rails running across panel widths
        rail_m = round(sum(p.width_m * 2.0 + 0.08 for p in rooftop_panels), 1)
    else:
        row_count = max(1, math.ceil(n / 4))
        rail_m = round(n * spec.width_m * 2.0 * 1.05, 1)

    # Support columns (approx 2 legs per ~1.8 panel span + 2 end legs per row)
    leg_count = max(row_count * 4, math.ceil(rail_m / 3.4) * 2)
    anchor_count = leg_count * 4 if (project.site_inputs.roof_material or "rcc").lower().startswith("rcc") else leg_count * 2

    mounting_weight_kg = round(rail_m * 1.9 + leg_count * 3.8, 1)
    misc_weight_kg = round(n * 1.2, 1)  # clamps, cables, junction boxes
    total_dead_kg = round(panel_weight_kg + mounting_weight_kg + misc_weight_kg, 1)

    eff_area = max(panel_area_total, 1.0)
    dead_kg_m2 = round(total_dead_kg / eff_area, 2)
    dead_kn_m2 = round(dead_kg_m2 * 0.00981, 3)

    # Wind load: compute basic pressure ONLY when user confirms site wind speed (IS 875 Part 3: pz = 0.6 * Vz^2)
    wind_speed = project.site_inputs.wind_zone_speed_ms
    wind_pressure_kpa: Optional[float] = None
    if wind_speed is not None:
        vz = wind_speed * 1.0  # Preliminary k1=k2=k3=k4=1.0 placeholder until PE determines factors
        wind_pressure_kpa = round((0.6 * vz * vz) / 1000.0, 3)
        wind_status = (
            f"Preliminary IS 875 Part 3 velocity pressure qz = {wind_pressure_kpa:.3f} kPa using Vb={wind_speed:.0f} m/s "
            "(k1/k2/k3/k4 & Cp factors require PE review)."
        )
    else:
        wind_status = "PENDING VERIFICATION — site basic wind speed (IS 875 Part 3) and terrain category not yet supplied."

    missing: List[str] = []
    if not project.site_inputs.roof_material:
        missing.append("Roof slab/sheet construction material")
    if project.site_inputs.slab_thickness_mm is None:
        missing.append("Roof slab thickness (mm)")
    if not project.site_inputs.concrete_grade:
        missing.append("Concrete grade (e.g., M20 / M25) & reinforcement details")
    if not project.site_inputs.steel_grade:
        missing.append("Steel reinforcement / mounting grade")
    if not project.site_inputs.structural_drawings_available:
        missing.append("Existing building structural drawings / foundation details")
    if wind_speed is None:
        missing.append("Confirmed site basic wind speed (IS 875 Part 3) & terrain category")

    mounting_type = (
        "Sloped-Roof Co-Planar Rail Mounting"
        if project.roof_type == "sloped"
        else "Flat-Roof Elevated Tilted Structure (HDG / Anodized Al)"
    )

    loading_rows = [
        StructuralLoadingRow(
            load_component="PV Solar Modules",
            value_kg_per_sqm=spec.weight_kg_per_sqm,
            value_kn_per_sqm=round(spec.weight_kg_per_sqm * 0.00981, 3),
            total_kg=panel_weight_kg,
            basis=f"{n} × {spec.short_name} ({spec.area_sqm} m² each)",
            status="calculated",
        ),
        StructuralLoadingRow(
            load_component="Mounting Rails, Legs & Fasteners",
            value_kg_per_sqm=round(mounting_weight_kg / eff_area, 2),
            value_kn_per_sqm=round((mounting_weight_kg / eff_area) * 0.00981, 3),
            total_kg=mounting_weight_kg,
            basis=f"{rail_m:.1f} m rails + {leg_count} support legs (indicative unit weights)",
            status="estimated",
        ),
        StructuralLoadingRow(
            load_component="Cables, Trays & Junction Boxes",
            value_kg_per_sqm=round(misc_weight_kg / eff_area, 2),
            value_kn_per_sqm=round((misc_weight_kg / eff_area) * 0.00981, 3),
            total_kg=misc_weight_kg,
            basis="1.2 kg/panel allowance",
            status="estimated",
        ),
        StructuralLoadingRow(
            load_component="Wind Pressure (IS 875 Part 3)",
            value_kg_per_sqm=None,
            value_kn_per_sqm=wind_pressure_kpa,
            total_kg=None,
            basis=wind_status,
            status="pending_verification" if wind_pressure_kpa is None else "estimated",
        ),
        StructuralLoadingRow(
            load_component="Maintenance Live Load",
            value_kg_per_sqm=None,
            value_kn_per_sqm=None,
            total_kg=None,
            basis="Verify imposed load allowance under IS 875 Part 2 during PE review.",
            status="pending_verification",
        ),
    ]

    audit = [
        CalculationAuditEntry(
            key="struct_dead_load",
            label="Estimated Additional Dead Load",
            inputs_summary=f"Modules={panel_weight_kg} kg, Frame={mounting_weight_kg} kg, Misc={misc_weight_kg} kg",
            methodology="Total Weight / Array Gross Area",
            result_value=f"{dead_kg_m2:.2f} ({dead_kn_m2:.3f})",
            unit="kg/m² (kN/m²)",
            source="SOLARIQ_PANEL_CATALOG + rail/leg count",
            status="estimated",
        ),
    ]

    res = StructuralAssessmentResult(
        project_id=project.project_id,
        revision_label=project.revision_label,
        mounting_type=mounting_type,
        roof_type=project.roof_type,
        tilt_deg=project.tilt_deg,
        module_count=n,
        array_footprint_sqm=panel_area_total,
        estimated_dead_load_kg_per_sqm=dead_kg_m2,
        estimated_dead_load_kn_per_sqm=dead_kn_m2,
        total_additional_dead_load_kg=total_dead_kg,
        rail_total_length_m=rail_m,
        support_column_count=leg_count,
        anchor_point_count=anchor_count,
        wind_speed_ms=wind_speed,
        wind_pressure_kpa=wind_pressure_kpa,
        wind_load_status=wind_status,
        load_transfer_path=[
            "1. PV Module glass/frame receives dead + wind uplift/downforce.",
            "2. Mid/End clamps transfer loads into longitudinal aluminum/HDG rails.",
            "3. Rails transfer reactions into front/rear vertical support legs.",
            "4. Support legs transfer shear/tension/compression to base plates & anchors/ballast.",
            "5. Base anchors transfer loads to host roof slab/purlins (capacity UNVERIFIED without structural drawings).",
        ],
        loading_rows=loading_rows,
        structural_capacity_status="pending_pe_review" if missing else "preliminary_unverified",
        missing_structural_inputs=missing,
        disclaimers=[
            "PRELIMINARY DESIGN ONLY — NOT FOR CONSTRUCTION.",
            "Do NOT assume the existing rooftop slab can safely support this solar system without qualified Structural Engineer (PE) verification.",
            "Member cross-sections, anchor embedment depth, and waterproofing details require site-specific structural design.",
        ],
        standards_referenced=[s.code for s in ENGINEERING_STANDARDS if s.discipline == "structural"],
        svg_roof_arrangement="",
        svg_mounting_plan="",
        svg_elevation_section="",
    )
    return res, audit


def run_consistency_checks(
    project: EngineeringProjectData,
    boq_panel_count: float,
    boq_inverter_kw: float,
    boq_dc_cable_m: float,
    boq_rail_m: float,
    electrical: ElectricalDesignResult,
    structural: StructuralAssessmentResult,
) -> List[ConsistencyCheck]:
    total_string_panels = sum(s.module_count for s in electrical.strings)
    checks = [
        ConsistencyCheck(
            check_id="panel_count_boq_vs_layout",
            title="Panel Count (BOQ vs 3D Layout)",
            passed=int(boq_panel_count) == project.module_count,
            expected_value=f"{project.module_count} Nos",
            actual_value=f"{int(boq_panel_count)} Nos",
            message="BOQ solar module count matches confirmed project panel count.",
        ),
        ConsistencyCheck(
            check_id="panel_count_sld_vs_layout",
            title="Panel Count (SLD Strings vs Layout)",
            passed=total_string_panels == project.module_count,
            expected_value=f"{project.module_count} Nos",
            actual_value=f"{total_string_panels} Nos",
            message="Sum of PV string module counts matches total installed array.",
        ),
        ConsistencyCheck(
            check_id="inverter_match",
            title="Inverter Rating (BOQ vs Electrical SLD)",
            passed=abs(boq_inverter_kw - electrical.inverter.ac_rating_kw) < 0.01,
            expected_value=f"{electrical.inverter.ac_rating_kw:.1f} kW AC",
            actual_value=f"{boq_inverter_kw:.1f} kW AC",
            message="BOQ inverter line matches Electrical SLD rating.",
        ),
        ConsistencyCheck(
            check_id="dc_cable_match",
            title="DC Cable Length (BOQ vs Routing Engine)",
            passed=abs(boq_dc_cable_m - electrical.dc_cable_sizing.length_m) < 0.5,
            expected_value=f"{electrical.dc_cable_sizing.length_m:.1f} m",
            actual_value=f"{boq_dc_cable_m:.1f} m",
            message="BOQ DC cable quantity matches routing engine length.",
        ),
        ConsistencyCheck(
            check_id="rail_match",
            title="Mounting Rails (BOQ vs Structural Plan)",
            passed=abs(boq_rail_m - structural.rail_total_length_m) < 0.5,
            expected_value=f"{structural.rail_total_length_m:.1f} m",
            actual_value=f"{boq_rail_m:.1f} m",
            message="BOQ mounting rail length matches structural arrangement.",
        ),
    ]
    return checks


def build_document_cards(
    project: EngineeringProjectData,
    electrical: ElectricalDesignResult,
    structural: StructuralAssessmentResult,
) -> List[DocumentCardInfo]:
    elec_missing = []
    if not project.has_3d_placement:
        elec_missing.append("3D panel coordinates (using estimated string routing)")
    if not project.site_inputs.inverter_location_confirmed:
        elec_missing.append("Confirmed inverter installation location")

    return [
        DocumentCardInfo(
            doc_key="boq",
            title="Detailed Solar BOQ",
            status="generated",
            drawing_refs=[f"BOQ-{project.project_id}-{project.revision_label}"],
            formats=["PDF", "XLSX"],
            summary=f"Itemized engineering BOQ for {project.module_count} × {project.module_spec.wattage_wp} Wp ({project.dc_capacity_kwp:.2f} kWp DC) with calculation references, GST, and Excel formulas.",
            missing_inputs=[] if project.has_3d_placement else ["Exact 3D routing coordinates (DC cable length estimated)"],
        ),
        DocumentCardInfo(
            doc_key="electrical",
            title="Electrical Engineering Drawings",
            status="pending_verification" if electrical.validation_warnings else "generated",
            drawing_refs=["E-01 SLD", "E-02 DC Strings", "E-03 AC Layout", "E-04 Earthing & LP"],
            formats=["PDF", "DXF", "SVG"],
            summary=f"{electrical.string_count} PV string(s), {electrical.inverter.ac_rating_kw:.1f} kW {electrical.inverter.phase} inverter, DC/AC cable sizing & protection.",
            missing_inputs=elec_missing,
        ),
        DocumentCardInfo(
            doc_key="structural",
            title="Structural Engineering Drawings",
            status="pending_verification" if structural.missing_structural_inputs else "generated",
            drawing_refs=["S-01 Roof Arrangement", "S-02 Mounting Plan", "S-03 Section & Elev.", "S-04 Loading Summary"],
            formats=["PDF", "DXF", "SVG"],
            summary=f"Est. dead load {structural.estimated_dead_load_kg_per_sqm:.1f} kg/m² ({structural.estimated_dead_load_kn_per_sqm:.3f} kN/m²), {structural.support_column_count} legs, {structural.anchor_point_count} anchor pts (Preliminary — PE review required).",
            missing_inputs=structural.missing_structural_inputs[:4],
        ),
        DocumentCardInfo(
            doc_key="site_audit",
            title="Comprehensive Site Audit Report",
            status="generated" if project.site_inputs.physical_site_visit_completed else "pending_verification",
            drawing_refs=[f"SAR-{project.project_id}-{project.revision_label}"],
            formats=["PDF"],
            summary=(
                "Complete project-specific feasibility & risk register distinguishing desktop/AI CAD findings from physical site inspection."
            ),
            missing_inputs=(
                []
                if project.site_inputs.physical_site_visit_completed
                else ["Physical site inspection sign-off required before installation"]
            ),
        ),
    ]
