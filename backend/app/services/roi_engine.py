"""25-year solar ROI, simple payback, and cash-flow projection engine."""

from typing import List, Optional

from app.config.solar_config import FinancialAssumptionsConfig
from app.schemas.solar import RoiProjection, YearlyCashflowPoint


def compute_roi_projection(
    capacity_kw: int,
    initial_investment_inr: float,
    subsidy_amount_inr: float,
    year1_monthly_bill_without_solar_inr: float,
    year1_monthly_bill_with_solar_inr: float,
    year1_annual_generation_kwh: float,
    fin_cfg: FinancialAssumptionsConfig,
) -> RoiProjection:
    """
    Compute simple payback, 5/10/25-year cumulative net benefits, and ROI percentage.
    Guards against zero/negative annual net savings without displaying misleading numbers.
    """
    net_investment = max(0.0, round(initial_investment_inr - subsidy_amount_inr, 2))
    year1_bill_without = round(year1_monthly_bill_without_solar_inr * 12.0, 2)
    year1_bill_with = round(year1_monthly_bill_with_solar_inr * 12.0, 2)
    year1_gross_savings = round(max(0.0, year1_bill_without - year1_bill_with), 2)
    year1_monthly_savings = round(year1_gross_savings / 12.0, 2)
    annual_om_year1 = round(capacity_kw * fin_cfg.annual_om_cost_per_kw_inr, 2)
    year1_net_savings = round(year1_gross_savings - annual_om_year1, 2)

    if year1_net_savings <= 0 or net_investment <= 0:
        payback_achievable = False if year1_net_savings <= 0 else True
        payback_years: Optional[float] = None
        payback_msg = (
            "Payback not achievable under the current assumptions"
            if year1_net_savings <= 0
            else "Immediate payback (zero net investment)"
        )
    else:
        payback_achievable = True
        payback_years = round(net_investment / year1_net_savings, 2)
        payback_msg = f"{payback_years:.1f} years (simple payback on net investment)"

    cashflows: List[YearlyCashflowPoint] = []
    cumulative_net_savings = 0.0
    tariff_esc = fin_cfg.annual_tariff_escalation_pct / 100.0
    degradation = fin_cfg.annual_panel_degradation_pct / 100.0
    om_esc = fin_cfg.om_escalation_pct / 100.0
    inv_repl_cost = round(
        initial_investment_inr * (fin_cfg.inverter_replacement_share_of_initial_pct / 100.0),
        2,
    )

    benefit_5yr = 0.0
    benefit_10yr = 0.0
    benefit_25yr = 0.0

    for year in range(1, fin_cfg.analysis_horizon_years + 1):
        gen_factor = (1.0 - degradation) ** (year - 1)
        tariff_factor = (1.0 + tariff_esc) ** (year - 1)
        om_factor = (1.0 + om_esc) ** (year - 1)

        est_gen = round(year1_annual_generation_kwh * gen_factor, 1)
        bill_without = round(year1_bill_without * tariff_factor, 2)
        # Gross bill savings scale with tariff escalation and solar generation retention
        gross_savings = round(year1_gross_savings * tariff_factor * gen_factor, 2)
        bill_with = round(max(0.0, bill_without - gross_savings), 2)

        om_cost = round(annual_om_year1 * om_factor, 2)
        if year == fin_cfg.inverter_replacement_year:
            om_cost = round(om_cost + inv_repl_cost, 2)

        net_annual = round(gross_savings - om_cost, 2)
        cumulative_net_savings = round(cumulative_net_savings + net_annual, 2)
        net_position = round(cumulative_net_savings - net_investment, 2)

        if year == 5:
            benefit_5yr = net_position
        elif year == 10:
            benefit_10yr = net_position
        elif year == 25:
            benefit_25yr = net_position

        cashflows.append(
            YearlyCashflowPoint(
                year=year,
                estimated_generation_kwh=est_gen,
                annual_bill_without_solar_inr=bill_without,
                annual_bill_with_solar_inr=bill_with,
                gross_bill_savings_inr=gross_savings,
                om_and_replacement_cost_inr=om_cost,
                net_annual_savings_inr=net_annual,
                cumulative_net_cashflow_inr=net_position,
            )
        )

    def _roi_pct(net_benefit: float) -> Optional[float]:
        if net_investment <= 0:
            return None
        # ROI = (Cumulative Net Savings - Initial Investment) / Initial Investment * 100
        # Since net_benefit = cumulative_net_savings - net_investment, this matches the formula directly.
        return round((net_benefit / net_investment) * 100.0, 1)

    assumptions_summary = [
        f"Tariff escalation assumed at {fin_cfg.annual_tariff_escalation_pct:.1f}% per year.",
        f"PV module output degradation modeled at {fin_cfg.annual_panel_degradation_pct:.2f}% per year.",
        f"Annual O&M maintenance assumed at Rs {annual_om_year1:,.0f}/year in Year 1 (escalating {fin_cfg.om_escalation_pct:.1f}%/yr).",
        f"One-time inverter replacement provisioned in Year {fin_cfg.inverter_replacement_year} (~Rs {inv_repl_cost:,.0f}).",
        "Projections are indicative engineering estimates and not guaranteed returns.",
    ]

    return RoiProjection(
        initial_investment_inr=round(initial_investment_inr, 2),
        subsidy_applied_inr=round(subsidy_amount_inr, 2),
        net_investment_inr=net_investment,
        year1_gross_savings_inr=year1_gross_savings,
        year1_monthly_savings_inr=year1_monthly_savings,
        annual_maintenance_assumption_inr=annual_om_year1,
        year1_net_savings_inr=year1_net_savings,
        payback_achievable=payback_achievable,
        payback_years=payback_years,
        payback_status_message=payback_msg,
        benefit_5yr_net_inr=benefit_5yr,
        benefit_10yr_net_inr=benefit_10yr,
        benefit_25yr_net_inr=benefit_25yr,
        roi_5yr_pct=_roi_pct(benefit_5yr),
        roi_10yr_pct=_roi_pct(benefit_10yr),
        roi_25yr_pct=_roi_pct(benefit_25yr),
        assumptions_summary=assumptions_summary,
        cashflow_series=cashflows,
    )
