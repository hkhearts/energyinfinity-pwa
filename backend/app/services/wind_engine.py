"""Deterministic Wind Energy Savings Calculator for ENERGY INFINITY PWA.

Computes an indicative wind turbine capacity, estimated monthly/annual energy generation,
realistic system efficiency & capacity factor losses, bill offset, estimated savings,
and revised electricity bill using validated electricity bill consumption.
Never invents anemometer measurements or claims guaranteed savings.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

from pydantic import BaseModel, Field


class WindEstimateRequest(BaseModel):
    monthly_consumption_kwh: float = Field(gt=0)
    current_monthly_bill_inr: float = Field(ge=0)
    fixed_charges_monthly_inr: float = Field(default=0.0, ge=0)
    effective_tariff_inr_per_kwh: float | None = Field(default=None, gt=0)
    sanctioned_load_kw: float | None = Field(default=None, gt=0)
    # Indicative planning capacity factor for distributed/small wind (clearly disclosed as assumption)
    capacity_factor_pct: float = Field(default=18.0, ge=6.0, le=45.0)
    system_efficiency_pct: float = Field(default=85.0, ge=50.0, le=98.0)


class WindEstimateResponse(BaseModel):
    recommended_capacity_kw: float
    turbine_archetype: str
    estimated_monthly_generation_kwh: float
    estimated_annual_generation_kwh: float
    consumption_coverage_pct: float
    effective_tariff_inr_per_kwh: float
    current_monthly_bill_inr: float
    estimated_monthly_savings_inr: float
    estimated_annual_savings_inr: float
    revised_monthly_bill_inr: float
    bill_reduction_pct: float
    estimated_capex_inr: float
    simple_payback_years: float | None
    assumptions: List[str]
    provenance: Dict[str, str]
    disclaimer: str


def estimate_wind_savings(req: WindEstimateRequest) -> WindEstimateResponse:
    """Compute realistic distributed wind generation and bill reduction from validated bill data."""
    monthly_kwh = req.monthly_consumption_kwh
    current_bill = req.current_monthly_bill_inr
    fixed_monthly = min(req.fixed_charges_monthly_inr, current_bill)
    variable_bill = max(0.0, current_bill - fixed_monthly)

    tariff = req.effective_tariff_inr_per_kwh
    if tariff is None or tariff <= 0:
        tariff = round(variable_bill / max(1.0, monthly_kwh), 2) if variable_bill > 0 else 7.0
        tariff_source = "Calculated from validated bill (variable charge ÷ monthly kWh)"
    else:
        tariff_source = "User-provided / tariff schedule"

    cf = req.capacity_factor_pct / 100.0
    eff = req.system_efficiency_pct / 100.0
    # Monthly net kWh per kW of rated wind capacity = 730 * CF * efficiency
    kwh_per_kw_month = 730.0 * cf * eff

    raw_capacity_kw = monthly_kwh / max(1.0, kwh_per_kw_month)
    # Practical distributed wind step sizes
    if raw_capacity_kw <= 1.2:
        rec_kw = 1.0
    elif raw_capacity_kw <= 2.3:
        rec_kw = 2.0
    elif raw_capacity_kw <= 3.5:
        rec_kw = 3.0
    elif raw_capacity_kw <= 6.0:
        rec_kw = 5.0
    elif raw_capacity_kw <= 12.0:
        rec_kw = float(round(raw_capacity_kw))
    else:
        rec_kw = float(math.ceil(raw_capacity_kw / 5.0) * 5.0)

    if req.sanctioned_load_kw and rec_kw > req.sanctioned_load_kw:
        rec_kw = max(1.0, round(req.sanctioned_load_kw, 1))

    if rec_kw <= 3.0:
        archetype = "Small Urban/Micro Wind Turbine (HAWT/VAWT Screening)"
    elif rec_kw <= 10.0:
        archetype = "Distributed Small Wind Turbine Class (Tower-Mounted)"
    else:
        archetype = "Commercial Small/Mid-Scale Wind Turbine Class"

    monthly_gen = round(rec_kw * kwh_per_kw_month, 1)
    annual_gen = round(monthly_gen * 12.0, 1)
    offset_kwh = min(monthly_kwh, monthly_gen)
    coverage_pct = round((offset_kwh / max(1.0, monthly_kwh)) * 100.0, 1)

    # Cap savings strictly at variable portion of the bill (fixed meter charges remain payable)
    monthly_savings = round(min(variable_bill, offset_kwh * tariff), 0)
    annual_savings = round(monthly_savings * 12.0, 0)
    revised_bill = round(max(fixed_monthly, current_bill - monthly_savings), 0)
    reduction_pct = round((monthly_savings / max(1.0, current_bill)) * 100.0, 1) if current_bill > 0 else 0.0

    # Indicative distributed wind installed cost benchmark (~₹95,000/kW small, ~₹78,000/kW >=10 kW)
    rate_per_kw = 95000.0 if rec_kw <= 5.0 else (85000.0 if rec_kw <= 10.0 else 78000.0)
    est_capex = round(rec_kw * rate_per_kw, 0)
    payback = round(est_capex / annual_savings, 1) if annual_savings > 0 else None

    return WindEstimateResponse(
        recommended_capacity_kw=rec_kw,
        turbine_archetype=archetype,
        estimated_monthly_generation_kwh=monthly_gen,
        estimated_annual_generation_kwh=annual_gen,
        consumption_coverage_pct=coverage_pct,
        effective_tariff_inr_per_kwh=round(tariff, 2),
        current_monthly_bill_inr=round(current_bill, 0),
        estimated_monthly_savings_inr=monthly_savings,
        estimated_annual_savings_inr=annual_savings,
        revised_monthly_bill_inr=revised_bill,
        bill_reduction_pct=reduction_pct,
        estimated_capex_inr=est_capex,
        simple_payback_years=payback,
        assumptions=[
            f"Indicative capacity factor: {req.capacity_factor_pct:.1f}% (site-specific anemometer/met-mast study required).",
            f"Net drivetrain, inverter & availability efficiency: {req.system_efficiency_pct:.1f}%.",
            "Fixed meter/demand charges remain payable and are excluded from bill savings.",
            "No anemometer wind logs, soil report, or structural tower certification were supplied.",
        ],
        provenance={
            "consumption": "User-confirmed electricity bill",
            "tariff": tariff_source,
            "wind_resource": "Indicative planning assumption (not measured site anemometer data)",
            "pricing": "Indicative distributed-wind benchmark (not a binding vendor quote)",
        },
        disclaimer="Preliminary wind energy screening estimate only — not guaranteed savings. Actual yield depends heavily on site wind speed, hub height, terrain turbulence, and local approvals.",
    )
