export type FieldConfidenceStatus = 'high' | 'medium' | 'low' | 'missing';

export interface ExtractedField {
  value: string | number | null;
  confidence: number;
  status: FieldConfidenceStatus;
  source_snippet?: string | null;
}

export interface StructuredBillData {
  consumer_name: string | null;
  consumer_number: string | null;
  electricity_provider: string | null;
  service_address: string | null;
  tariff_category: string;
  billing_period: string | null;
  previous_reading: number | null;
  current_reading: number | null;
  units_consumed: number | null;
  fixed_charges: number | null;
  energy_charges: number | null;
  demand_charges: number | null;
  other_charges: number | null;
  total_bill_amount: number | null;
  sanctioned_load: number | null;
  billing_days: number | null;
}

export interface BillUploadResponse {
  upload_status: 'accepted' | 'rejected';
  document_id: string;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  page_count: number;
  validation_message: string;
}

export interface BillOcrResponse {
  document_id: string;
  ocr_provider_used: string;
  extraction_method: string;
  extracted_text: string;
  structured_data: StructuredBillData;
  field_confidence: Record<string, ExtractedField>;
  overall_confidence: number;
  needs_user_confirmation: boolean;
  validation_warnings: string[];
}

export interface ConsumptionMetrics {
  billed_units_kwh: number;
  billing_days: number;
  monthly_units_kwh: number;
  daily_consumption_kwh: number;
  estimated_annual_kwh: number;
  average_monthly_bill_inr: number;
  average_energy_cost_per_unit_inr: number | null;
  total_bill_effective_rate_inr: number | null;
  is_single_bill_estimate: boolean;
  single_bill_note: string;
  billing_cycle_note: string;
}

export interface BillValidateResponse {
  is_valid: boolean;
  validated_data: StructuredBillData;
  consumption_metrics: ConsumptionMetrics;
  warnings: string[];
}

export type SystemType = 'on_grid' | 'off_grid' | 'hybrid';

export interface SubsidyEligibilityInput {
  apply_subsidy: boolean;
  is_residential_domestic: boolean;
  is_grid_connected_on_grid: boolean;
  uses_dcr_modules: boolean;
  not_previously_availed: boolean;
}

export interface SubsidyResult {
  eligible: boolean;
  subsidy_amount_inr: number;
  scheme_name: string;
  reason: string;
}

export interface BoqItem {
  component_key: string;
  component_name: string;
  specification: string;
  quantity: number;
  unit: string;
  unit_cost_inr: number;
  total_cost_inr: number;
  is_optional: boolean;
  notes?: string | null;
}

export interface BoqSummary {
  selected_capacity_kw: number;
  dc_capacity_kwp: number;
  inverter_capacity_kw: number;
  panel_wattage_wp: number;
  panel_count: number;
  system_type: SystemType;
  items: BoqItem[];
  core_subtotal_inr: number;
  optional_subtotal_inr: number;
  pre_tax_total_inr: number;
  gst_rate_pct: number;
  gst_amount_inr: number;
  total_estimated_cost_inr: number;
  pricing_disclaimer: string;
}

export interface YearlyCashflowPoint {
  year: number;
  estimated_generation_kwh: number;
  annual_bill_without_solar_inr: number;
  annual_bill_with_solar_inr: number;
  gross_bill_savings_inr: number;
  om_and_replacement_cost_inr: number;
  net_annual_savings_inr: number;
  cumulative_net_cashflow_inr: number;
}

export interface RoiProjection {
  initial_investment_inr: number;
  subsidy_applied_inr: number;
  net_investment_inr: number;
  year1_gross_savings_inr: number;
  year1_monthly_savings_inr: number;
  annual_maintenance_assumption_inr: number;
  year1_net_savings_inr: number;
  payback_achievable: boolean;
  payback_years: number | null;
  payback_status_message: string;
  benefit_5yr_net_inr: number;
  benefit_10yr_net_inr: number;
  benefit_25yr_net_inr: number;
  roi_5yr_pct: number | null;
  roi_10yr_pct: number | null;
  roi_25yr_pct: number | null;
  assumptions_summary: string[];
  cashflow_series: YearlyCashflowPoint[];
}

export interface SavingsBreakdown {
  monthly_generation_kwh: number;
  annual_generation_kwh: number;
  self_consumed_monthly_kwh: number;
  exported_monthly_kwh: number;
  grid_import_monthly_kwh: number;
  consumption_covered_pct: number;
  monthly_bill_without_solar_inr: number;
  monthly_bill_with_solar_inr: number;
  annual_bill_without_solar_inr: number;
  annual_bill_with_solar_inr: number;
  monthly_savings_inr: number;
  annual_savings_inr: number;
  tariff_schedule_used: string;
  is_illustrative_tariff: boolean;
}

export interface RooftopAreaEstimate {
  min_sqm: number;
  max_sqm: number;
  typical_sqm: number;
  display_range: string;
  note: string;
}

export interface SolarCapacityEstimate {
  capacity_kw: number;
  dc_capacity_kwp: number;
  panel_count: number;
  panel_wattage_wp: number;
  system_type: SystemType;
  is_recommended: boolean;
  daily_generation_kwh: number;
  monthly_generation_kwh: number;
  annual_generation_kwh: number;
  consumption_covered_pct: number;
  installation_cost_inr: number;
  subsidy_result: SubsidyResult;
  net_installation_cost_inr: number;
  savings: SavingsBreakdown;
  rooftop_area: RooftopAreaEstimate;
  roi: RoiProjection;
  boq: BoqSummary;
}

export interface SolarEstimateResponse {
  consumption: ConsumptionMetrics;
  recommended_capacity_kw: number;
  recommendation_title: string;
  recommendation_reasons: string[];
  tariff_schedule_name: string;
  tariff_note: string;
  is_illustrative_tariff: boolean;
  effective_daily_generation_kwh_per_kw: number;
  system_type: SystemType;
  estimates: SolarCapacityEstimate[];
  assumptions_and_disclaimers: string[];
}

export interface SolarEstimateRequestPayload {
  bill_data: StructuredBillData;
  consumption_metrics?: ConsumptionMetrics;
  system_type: SystemType;
  tariff_key?: string;
  solar_assumptions?: {
    location_key?: string;
    daily_generation_kwh_per_kw?: number;
    performance_ratio?: number;
    system_losses_pct?: number;
    shading_factor?: number;
    roof_orientation_factor?: number;
    seasonal_variation_factor?: number;
    panel_wattage_wp?: number;
  };
  subsidy_eligibility?: SubsidyEligibilityInput;
}
