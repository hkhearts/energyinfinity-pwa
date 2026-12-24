"""Pydantic schemas for solar estimation, comparison, BOQ, ROI, and PDF report generation."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field

from app.config.pricing_config import SubsidyEligibilityInput, SubsidyResult, SystemType
from app.schemas.bill import ConsumptionMetrics, StructuredBillData


class SolarAssumptionsInput(BaseModel):
    location_key: str = "tamil-nadu"
    daily_generation_kwh_per_kw: Optional[float] = Field(default=None, ge=1.0, le=8.0)
    performance_ratio: Optional[float] = Field(default=None, ge=0.40, le=0.95)
    system_losses_pct: Optional[float] = Field(default=None, ge=0.0, le=45.0)
    shading_factor: Optional[float] = Field(default=None, ge=0.5, le=1.0)
    roof_orientation_factor: Optional[float] = Field(default=None, ge=0.6, le=1.05)
    seasonal_variation_factor: Optional[float] = Field(default=None, ge=0.75, le=1.15)
    panel_wattage_wp: int = Field(default=550, ge=300, le=750)


class FinancialAssumptionsInput(BaseModel):
    annual_tariff_escalation_pct: Optional[float] = Field(default=None, ge=0.0, le=15.0)
    annual_panel_degradation_pct: Optional[float] = Field(default=None, ge=0.0, le=3.0)
    annual_om_cost_per_kw_inr: Optional[float] = Field(default=None, ge=0.0, le=10000.0)
    inverter_replacement_year: Optional[int] = Field(default=None, ge=5, le=20)


class BoqItem(BaseModel):
    component_key: str
    component_name: str
    specification: str
    quantity: float
    unit: str
    unit_cost_inr: float
    total_cost_inr: float
    is_optional: bool = False
    notes: Optional[str] = None


class BoqSummary(BaseModel):
    selected_capacity_kw: int
    dc_capacity_kwp: float
    inverter_capacity_kw: float
    panel_wattage_wp: int
    panel_count: int
    system_type: SystemType
    items: List[BoqItem]
    core_subtotal_inr: float
    optional_subtotal_inr: float
    pre_tax_total_inr: float
    gst_rate_pct: float
    gst_amount_inr: float
    total_estimated_cost_inr: float
    pricing_disclaimer: str


class YearlyCashflowPoint(BaseModel):
    year: int
    estimated_generation_kwh: float
    annual_bill_without_solar_inr: float
    annual_bill_with_solar_inr: float
    gross_bill_savings_inr: float
    om_and_replacement_cost_inr: float
    net_annual_savings_inr: float
    cumulative_net_cashflow_inr: float


class RoiProjection(BaseModel):
    initial_investment_inr: float
    subsidy_applied_inr: float
    net_investment_inr: float
    year1_gross_savings_inr: float
    year1_monthly_savings_inr: float
    annual_maintenance_assumption_inr: float
    year1_net_savings_inr: float
    payback_achievable: bool
    payback_years: Optional[float] = None
    payback_status_message: str
    benefit_5yr_net_inr: float
    benefit_10yr_net_inr: float
    benefit_25yr_net_inr: float
    roi_5yr_pct: Optional[float] = None
    roi_10yr_pct: Optional[float] = None
    roi_25yr_pct: Optional[float] = None
    assumptions_summary: List[str]
    cashflow_series: List[YearlyCashflowPoint]


class SavingsBreakdown(BaseModel):
    monthly_generation_kwh: float
    annual_generation_kwh: float
    self_consumed_monthly_kwh: float
    exported_monthly_kwh: float
    grid_import_monthly_kwh: float
    consumption_covered_pct: float
    monthly_bill_without_solar_inr: float
    monthly_bill_with_solar_inr: float
    annual_bill_without_solar_inr: float
    annual_bill_with_solar_inr: float
    monthly_savings_inr: float
    annual_savings_inr: float
    tariff_schedule_used: str
    is_illustrative_tariff: bool


class RooftopAreaEstimate(BaseModel):
    min_sqm: float
    max_sqm: float
    typical_sqm: float
    display_range: str
    note: str


class SolarCapacityEstimate(BaseModel):
    capacity_kw: int
    dc_capacity_kwp: float
    panel_count: int
    panel_wattage_wp: int
    system_type: SystemType
    is_recommended: bool = False
    daily_generation_kwh: float
    monthly_generation_kwh: float
    annual_generation_kwh: float
    consumption_covered_pct: float
    installation_cost_inr: float
    subsidy_result: SubsidyResult
    net_installation_cost_inr: float
    savings: SavingsBreakdown
    rooftop_area: RooftopAreaEstimate
    roi: RoiProjection
    boq: BoqSummary


class SolarEstimateRequest(BaseModel):
    bill_data: StructuredBillData
    consumption_metrics: Optional[ConsumptionMetrics] = None
    system_type: SystemType = "on_grid"
    tariff_key: Optional[str] = None
    solar_assumptions: SolarAssumptionsInput = Field(default_factory=SolarAssumptionsInput)
    financial_assumptions: FinancialAssumptionsInput = Field(default_factory=FinancialAssumptionsInput)
    subsidy_eligibility: SubsidyEligibilityInput = Field(default_factory=SubsidyEligibilityInput)


class SolarEstimateResponse(BaseModel):
    consumption: ConsumptionMetrics
    recommended_capacity_kw: int
    recommendation_title: str
    recommendation_reasons: List[str]
    tariff_schedule_name: str
    tariff_note: str
    is_illustrative_tariff: bool
    effective_daily_generation_kwh_per_kw: float
    system_type: SystemType
    estimates: List[SolarCapacityEstimate]
    assumptions_and_disclaimers: List[str]


class SolarBoqRequest(BaseModel):
    capacity_kw: int = Field(ge=1, le=5)
    panel_wattage_wp: int = Field(default=550, ge=300, le=750)
    inverter_capacity_kw: Optional[float] = Field(default=None, gt=0.0)
    system_type: SystemType = "on_grid"
    include_optional_items: bool = True


class ReportGenerateRequest(BaseModel):
    bill_data: StructuredBillData
    estimate: SolarEstimateResponse
    selected_capacity_kw: int = Field(default=3, ge=1, le=5)
