"""Electricity consumption and baseline cost analysis engine."""

from typing import List, Optional, Tuple
from app.schemas.bill import ConsumptionMetrics, StructuredBillData


def validate_and_analyze_consumption(
    bill_data: StructuredBillData,
) -> Tuple[bool, ConsumptionMetrics, List[str]]:
    """
    Validate user-confirmed bill fields and compute consumption metrics.
    Never silently fabricates missing critical values.
    """
    warnings: List[str] = []
    is_valid = True

    if bill_data.units_consumed is None:
        is_valid = False
        warnings.append("Units Consumed (kWh) is required before generating solar estimates.")
    if bill_data.total_bill_amount is None:
        is_valid = False
        warnings.append("Total Bill Amount is required before generating solar estimates.")

    billing_days = bill_data.billing_days
    if billing_days is None or billing_days <= 0:
        is_valid = False
        warnings.append("Billing Days must be confirmed (e.g. 30 days monthly or 60 days bi-monthly).")
        billing_days_calc = 30
    else:
        billing_days_calc = billing_days

    billed_units = float(bill_data.units_consumed or 0.0)
    total_bill = float(bill_data.total_bill_amount or 0.0)

    if billed_units == 0 and bill_data.units_consumed is not None:
        warnings.append(
            "Zero electricity consumption was entered. Solar savings and payback may not be achievable under zero load."
        )

    # Daily consumption = billed units / billing days
    daily_consumption = billed_units / billing_days_calc
    # Normalize to a 30-day monthly equivalent so 60-day bi-monthly TANGEDCO bills are not double-counted
    monthly_units = daily_consumption * 30.0
    estimated_annual = monthly_units * 12.0
    average_monthly_bill = total_bill * (30.0 / billing_days_calc)

    # Average energy cost per unit strictly from Energy Charges / Units Consumed when available
    avg_energy_cost_per_unit: Optional[float] = None
    if bill_data.energy_charges is not None and billed_units > 0:
        avg_energy_cost_per_unit = round(float(bill_data.energy_charges) / billed_units, 2)
    elif billed_units > 0 and total_bill > 0:
        warnings.append(
            "Energy Charges were not separately specified; total bill includes fixed/other charges and slab subsidies, so slab tariff modeling is used for savings."
        )

    total_effective_rate: Optional[float] = None
    if billed_units > 0 and total_bill > 0:
        total_effective_rate = round(total_bill / billed_units, 2)

    if billing_days_calc >= 55:
        billing_cycle_note = (
            f"Bi-monthly / multi-day cycle ({billing_days_calc} days, {billed_units:.0f} kWh billed) "
            f"normalized to {monthly_units:.1f} kWh/month."
        )
    else:
        billing_cycle_note = (
            f"Based on a {billing_days_calc}-day billing period ({billed_units:.0f} kWh billed)."
        )

    metrics = ConsumptionMetrics(
        billed_units_kwh=round(billed_units, 2),
        billing_days=billing_days_calc,
        monthly_units_kwh=round(monthly_units, 2),
        daily_consumption_kwh=round(daily_consumption, 2),
        estimated_annual_kwh=round(estimated_annual, 2),
        average_monthly_bill_inr=round(average_monthly_bill, 2),
        average_energy_cost_per_unit_inr=avg_energy_cost_per_unit,
        total_bill_effective_rate_inr=total_effective_rate,
        is_single_bill_estimate=True,
        single_bill_note=(
            "Annual consumption and average monthly figures are estimates extrapolated from a single billing period "
            "and may vary across seasons."
        ),
        billing_cycle_note=billing_cycle_note,
    )
    return is_valid, metrics, warnings
