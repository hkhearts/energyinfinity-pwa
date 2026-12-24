"""Solar generation, tariff-slab savings, rooftop area, and capacity recommendation engine."""

from typing import List, Optional, Tuple

from app.config.pricing_config import (
    SystemType,
    evaluate_pm_surya_ghar_subsidy,
    get_pricing_config,
)
from app.config.solar_config import (
    FinancialAssumptionsConfig,
    SolarGenerationConfig,
    get_financial_config,
    get_solar_config,
)
from app.config.tariff_config import TariffSchedule, resolve_tariff_schedule
from app.schemas.bill import ConsumptionMetrics, StructuredBillData
from app.schemas.solar import (
    RooftopAreaEstimate,
    SavingsBreakdown,
    SolarCapacityEstimate,
    SolarEstimateRequest,
    SolarEstimateResponse,
)
from app.services.boq_engine import generate_solar_boq
from app.services.consumption_engine import validate_and_analyze_consumption
from app.services.roi_engine import compute_roi_projection


def compute_slab_energy_charge(units_kwh: float, schedule: TariffSchedule) -> float:
    """Compute progressive slab energy charges for a given monthly kWh consumption."""
    if units_kwh <= 0:
        return 0.0
    remaining = float(units_kwh)
    prev_limit = 0.0
    total = 0.0
    for slab in schedule.slabs_monthly:
        if remaining <= 0:
            break
        if slab.up_to_kwh is None:
            slab_units = remaining
        else:
            slab_width = max(0.0, slab.up_to_kwh - prev_limit)
            slab_units = min(remaining, slab_width)
            prev_limit = slab.up_to_kwh
        total += slab_units * slab.rate_inr_per_kwh
        remaining -= slab_units
    return round(total, 2)


def compute_monthly_bill(
    grid_import_kwh: float,
    exported_kwh: float,
    schedule: TariffSchedule,
    sanctioned_load_kw: Optional[float] = None,
    fixed_charge_override_monthly: Optional[float] = None,
    demand_charge_override_monthly: Optional[float] = None,
) -> float:
    """
    Calculate monthly electricity bill modeling energy slabs, fixed/demand charges,
    taxes, and solar export credits separately.
    """
    energy_charge = compute_slab_energy_charge(grid_import_kwh, schedule)
    fixed_charge = (
        fixed_charge_override_monthly
        if fixed_charge_override_monthly is not None
        else schedule.fixed_charge_per_month_inr
    )
    if demand_charge_override_monthly is not None:
        demand_charge = demand_charge_override_monthly
    else:
        load_kw = max(0.0, float(sanctioned_load_kw or 0.0))
        demand_charge = load_kw * schedule.demand_charge_per_kw_month_inr

    tax = energy_charge * (schedule.electricity_tax_pct / 100.0)
    export_credit = exported_kwh * schedule.export_compensation_inr_per_kwh

    # Export credits offset energy charges first (and excess cannot turn statutory fixed charges negative in billing cycle)
    net_energy_after_export = max(0.0, energy_charge + tax - export_credit)
    return round(net_energy_after_export + fixed_charge + demand_charge, 2)


def calculate_effective_daily_generation(cfg: SolarGenerationConfig) -> float:
    """
    Combine base daily generation (default 4.0 kWh/kW/day) with configurable engineering factors:
    PR ratio relative to baseline, system losses adjustment, shading, orientation, and seasonal factors.
    """
    pr_ratio = cfg.performance_ratio / cfg.baseline_performance_ratio
    baseline_loss_factor = 1.0 - 0.14  # baseline 14% losses embedded in 4.0 kWh/kW/day
    custom_loss_factor = 1.0 - (cfg.system_losses_pct / 100.0)
    loss_ratio = custom_loss_factor / baseline_loss_factor

    effective = (
        cfg.daily_generation_kwh_per_kw
        * pr_ratio
        * loss_ratio
        * cfg.shading_factor
        * cfg.roof_orientation_factor
        * cfg.seasonal_variation_factor
    )
    return round(max(0.5, effective), 3)


def _select_recommended_capacity(
    estimates: List[SolarCapacityEstimate],
    monthly_units_kwh: float,
    sanctioned_load_kw: Optional[float],
) -> Tuple[int, List[str]]:
    """
    Recommend the most suitable capacity (1-5 kW) based on monthly consumption coverage,
    avoiding severe over-sizing, and respecting sanctioned load hints.
    """
    if monthly_units_kwh <= 0:
        return 1, [
            "Entered consumption is 0 kWh/month; 1 kW is shown as the minimum baseline capacity.",
            "Confirm historical electricity consumption before finalizing system sizing.",
        ]

    # Target ~80% - 105% annual/monthly generation match without excessive low-tariff export
    best = estimates[0]
    best_score = float("inf")
    for est in estimates:
        ratio = est.monthly_generation_kwh / monthly_units_kwh
        # Slight penalty for oversizing > 1.15x where surplus gets lower export credit
        oversize_penalty = max(0.0, ratio - 1.10) * 1.4
        undersize_penalty = max(0.0, 0.85 - ratio) * 1.1
        distance = abs(1.0 - ratio) + oversize_penalty + undersize_penalty

        # Prefer capacity within sanctioned load if sanctioned load is known and >= 1 kW
        load_penalty = 0.0
        if sanctioned_load_kw and sanctioned_load_kw >= 1.0 and est.capacity_kw > sanctioned_load_kw:
            load_penalty = 0.35 * (est.capacity_kw - sanctioned_load_kw)

        score = distance + load_penalty
        if score < best_score:
            best_score = score
            best = est

    reasons = [
        (
            f"Generates ~{best.monthly_generation_kwh:.0f} kWh/month ({best.annual_generation_kwh:,.0f} kWh/year), "
            f"covering {best.consumption_covered_pct:.0f}% of your {monthly_units_kwh:.0f} kWh/month usage."
        ),
        (
            f"Optimizes high-slab grid electricity offset with an estimated payback of {best.roi.payback_years:.1f} years."
            if best.roi.payback_achievable and best.roi.payback_years is not None
            else "Selected as the closest capacity match to your current load profile."
        ),
        f"Requires approximately {best.rooftop_area.display_range} of shadow-free rooftop area.",
    ]
    if sanctioned_load_kw and sanctioned_load_kw >= 1.0:
        if best.capacity_kw <= sanctioned_load_kw:
            reasons.append(f"Fits within your sanctioned load of {sanctioned_load_kw:.1f} kW without load enhancement.")
        else:
            reasons.append(
                f"Exceeds current sanctioned load ({sanctioned_load_kw:.1f} kW); DISCOM load enhancement may be required."
            )
    return best.capacity_kw, reasons


def run_solar_estimation(request: SolarEstimateRequest) -> SolarEstimateResponse:
    """Execute end-to-end solar generation, savings, BOQ, rooftop area, and ROI comparison for 1-5 kW."""
    bill = request.bill_data
    if request.consumption_metrics is not None:
        consumption = request.consumption_metrics
    else:
        _, consumption, _ = validate_and_analyze_consumption(bill)

    solar_cfg = get_solar_config(request.solar_assumptions.location_key)
    if request.solar_assumptions.daily_generation_kwh_per_kw is not None:
        solar_cfg.daily_generation_kwh_per_kw = request.solar_assumptions.daily_generation_kwh_per_kw
    if request.solar_assumptions.performance_ratio is not None:
        solar_cfg.performance_ratio = request.solar_assumptions.performance_ratio
    if request.solar_assumptions.system_losses_pct is not None:
        solar_cfg.system_losses_pct = request.solar_assumptions.system_losses_pct
    if request.solar_assumptions.shading_factor is not None:
        solar_cfg.shading_factor = request.solar_assumptions.shading_factor
    if request.solar_assumptions.roof_orientation_factor is not None:
        solar_cfg.roof_orientation_factor = request.solar_assumptions.roof_orientation_factor
    if request.solar_assumptions.seasonal_variation_factor is not None:
        solar_cfg.seasonal_variation_factor = request.solar_assumptions.seasonal_variation_factor

    fin_cfg: FinancialAssumptionsConfig = get_financial_config()
    if request.financial_assumptions.annual_tariff_escalation_pct is not None:
        fin_cfg.annual_tariff_escalation_pct = request.financial_assumptions.annual_tariff_escalation_pct
    if request.financial_assumptions.annual_panel_degradation_pct is not None:
        fin_cfg.annual_panel_degradation_pct = request.financial_assumptions.annual_panel_degradation_pct
    if request.financial_assumptions.annual_om_cost_per_kw_inr is not None:
        fin_cfg.annual_om_cost_per_kw_inr = request.financial_assumptions.annual_om_cost_per_kw_inr
    if request.financial_assumptions.inverter_replacement_year is not None:
        fin_cfg.inverter_replacement_year = request.financial_assumptions.inverter_replacement_year

    schedule = resolve_tariff_schedule(
        provider=bill.electricity_provider,
        tariff_category=bill.tariff_category,
        tariff_key=request.tariff_key,
    )

    effective_daily_gen = calculate_effective_daily_generation(solar_cfg)
    system_type: SystemType = request.system_type
    pricing_cfg = get_pricing_config(
        system_type=system_type,
        panel_wattage_wp=request.solar_assumptions.panel_wattage_wp,
    )

    self_consumption_ratio = {
        "on_grid": solar_cfg.on_grid_self_consumption_ratio,
        "hybrid": solar_cfg.hybrid_self_consumption_ratio,
        "off_grid": solar_cfg.off_grid_self_consumption_ratio,
    }[system_type]

    # Normalize fixed/demand overrides from actual bill if present
    cycle_scale = 30.0 / max(1, consumption.billing_days)
    fixed_override = round(bill.fixed_charges * cycle_scale, 2) if bill.fixed_charges is not None else None
    demand_override = round(bill.demand_charges * cycle_scale, 2) if bill.demand_charges is not None else None

    monthly_units = consumption.monthly_units_kwh
    # Raw tariff-slab baseline (used to measure relative marginal slab reduction)
    raw_slab_without = compute_monthly_bill(
        grid_import_kwh=monthly_units,
        exported_kwh=0.0,
        schedule=schedule,
        sanctioned_load_kw=bill.sanctioned_load,
        fixed_charge_override_monthly=fixed_override,
        demand_charge_override_monthly=demand_override,
    )

    # CRITICAL FIX: Anchor baseline monthly bill strictly to the user's ACTUAL extracted monthly bill
    # when provided so estimated bill AFTER solar is NEVER higher than their actual bill.
    actual_monthly_bill = round(float(consumption.average_monthly_bill_inr or 0.0), 2)
    monthly_bill_without = actual_monthly_bill if actual_monthly_bill > 0 else raw_slab_without
    fixed_floor = min(
        monthly_bill_without,
        max(
            0.0,
            (fixed_override if fixed_override is not None else schedule.fixed_charge_per_month_inr)
            + (demand_override if demand_override is not None else max(0.0, float(bill.sanctioned_load or 0.0)) * schedule.demand_charge_per_kw_month_inr),
        ),
    )
    slab_scale = (
        min(1.0, monthly_bill_without / raw_slab_without)
        if actual_monthly_bill > 0 and raw_slab_without > actual_monthly_bill and raw_slab_without > 0
        else 1.0
    )

    estimates: List[SolarCapacityEstimate] = []
    for cap_kw in solar_cfg.comparison_capacities_kw:
        daily_gen = round(cap_kw * effective_daily_gen, 2)
        monthly_gen = round(cap_kw * effective_daily_gen * 30.0, 2)
        annual_gen = round(cap_kw * effective_daily_gen * 365.0, 2)

        # Self-consumed electricity cannot exceed the consumer's actual monthly consumption
        max_self_consumed = monthly_gen * self_consumption_ratio
        self_consumed = round(min(monthly_units, max_self_consumed), 2)
        # Off-grid excess cannot be exported to the grid
        exported = round(max(0.0, monthly_gen - self_consumed), 2) if system_type != "off_grid" else 0.0
        grid_import = round(max(0.0, monthly_units - self_consumed), 2)

        covered_pct = round(min(100.0, (monthly_gen / monthly_units) * 100.0), 1) if monthly_units > 0 else 0.0

        raw_slab_with = compute_monthly_bill(
            grid_import_kwh=grid_import,
            exported_kwh=exported,
            schedule=schedule,
            sanctioned_load_kw=bill.sanctioned_load,
            fixed_charge_override_monthly=fixed_override,
            demand_charge_override_monthly=demand_override,
        )
        raw_savings = max(0.0, raw_slab_without - raw_slab_with)
        # Scale savings cleanly to actual bill tariff level & cap at variable bill (fixed charges remain payable)
        max_variable_savings = max(0.0, monthly_bill_without - fixed_floor)
        monthly_savings = round(min(max_variable_savings, raw_savings * slab_scale), 2)
        monthly_bill_with = round(max(fixed_floor, monthly_bill_without - monthly_savings), 2)
        annual_savings = round(monthly_savings * 12.0, 2)

        boq = generate_solar_boq(
            capacity_kw=cap_kw,
            panel_wattage_wp=pricing_cfg.panel_wattage_wp,
            system_type=system_type,
            include_optional_items=True,
            pricing=pricing_cfg,
        )

        subsidy_res = evaluate_pm_surya_ghar_subsidy(
            capacity_kw=cap_kw,
            system_type=system_type,
            tariff_category=bill.tariff_category,
            eligibility=request.subsidy_eligibility,
        )
        net_cost = round(max(0.0, boq.total_estimated_cost_inr - subsidy_res.subsidy_amount_inr), 2)

        area_min = round(cap_kw * solar_cfg.rooftop_area_min_sqm_per_kw, 1)
        area_max = round(cap_kw * solar_cfg.rooftop_area_max_sqm_per_kw, 1)
        rooftop = RooftopAreaEstimate(
            min_sqm=area_min,
            max_sqm=area_max,
            typical_sqm=round((area_min + area_max) / 2.0, 1),
            display_range=f"{area_min:.0f}–{area_max:.0f} m²",
            note=(
                "Preliminary estimate assuming 8–10 m²/kW. Actual area depends on module wattage, "
                "dimensions, row spacing, tilt orientation, access walkways, and roof obstacles."
            ),
        )

        roi = compute_roi_projection(
            capacity_kw=cap_kw,
            initial_investment_inr=boq.total_estimated_cost_inr,
            subsidy_amount_inr=subsidy_res.subsidy_amount_inr,
            year1_monthly_bill_without_solar_inr=monthly_bill_without,
            year1_monthly_bill_with_solar_inr=monthly_bill_with,
            year1_annual_generation_kwh=annual_gen,
            fin_cfg=fin_cfg,
        )

        savings = SavingsBreakdown(
            monthly_generation_kwh=monthly_gen,
            annual_generation_kwh=annual_gen,
            self_consumed_monthly_kwh=self_consumed,
            exported_monthly_kwh=exported,
            grid_import_monthly_kwh=grid_import,
            consumption_covered_pct=covered_pct,
            monthly_bill_without_solar_inr=monthly_bill_without,
            monthly_bill_with_solar_inr=monthly_bill_with,
            annual_bill_without_solar_inr=round(monthly_bill_without * 12.0, 2),
            annual_bill_with_solar_inr=round(monthly_bill_with * 12.0, 2),
            monthly_savings_inr=monthly_savings,
            annual_savings_inr=annual_savings,
            tariff_schedule_used=schedule.provider_name + f" ({schedule.tariff_category.title()})",
            is_illustrative_tariff=schedule.is_illustrative,
        )

        estimates.append(
            SolarCapacityEstimate(
                capacity_kw=cap_kw,
                dc_capacity_kwp=boq.dc_capacity_kwp,
                panel_count=boq.panel_count,
                panel_wattage_wp=boq.panel_wattage_wp,
                system_type=system_type,
                is_recommended=False,
                daily_generation_kwh=daily_gen,
                monthly_generation_kwh=monthly_gen,
                annual_generation_kwh=annual_gen,
                consumption_covered_pct=covered_pct,
                installation_cost_inr=boq.total_estimated_cost_inr,
                subsidy_result=subsidy_res,
                net_installation_cost_inr=net_cost,
                savings=savings,
                rooftop_area=rooftop,
                roi=roi,
                boq=boq,
            )
        )

    rec_kw, rec_reasons = _select_recommended_capacity(
        estimates=estimates,
        monthly_units_kwh=monthly_units,
        sanctioned_load_kw=bill.sanctioned_load,
    )
    for est in estimates:
        if est.capacity_kw == rec_kw:
            est.is_recommended = True

    sys_label = {"on_grid": "On-Grid", "off_grid": "Off-Grid", "hybrid": "Hybrid"}[system_type]
    disclaimers = [
        f"Solar generation uses a planning estimate of {effective_daily_gen:.2f} kWh/kW/day ({solar_cfg.location_label}, typical range {solar_cfg.planning_range_min_kwh_per_kw_day}–{solar_cfg.planning_range_max_kwh_per_kw_day} kWh/kW/day); actual output varies with weather, shading, tilt, and maintenance.",
        f"Savings model self-consumption ({int(self_consumption_ratio * 100)}% max direct offset), slab tariffs, fixed charges, and export compensation (Rs {schedule.export_compensation_inr_per_kwh:.2f}/kWh) separately.",
        "All equipment costs and BOQ totals are indicative estimates. Government subsidies are excluded unless eligibility criteria are explicitly verified.",
        consumption.single_bill_note,
    ]

    return SolarEstimateResponse(
        consumption=consumption,
        recommended_capacity_kw=rec_kw,
        recommendation_title=f"{rec_kw} kW {sys_label} Solar System",
        recommendation_reasons=rec_reasons,
        tariff_schedule_name=f"{schedule.provider_name} — {schedule.tariff_category.title()}",
        tariff_note=schedule.note,
        is_illustrative_tariff=schedule.is_illustrative,
        effective_daily_generation_kwh_per_kw=effective_daily_gen,
        system_type=system_type,
        estimates=estimates,
        assumptions_and_disclaimers=disclaimers,
    )
