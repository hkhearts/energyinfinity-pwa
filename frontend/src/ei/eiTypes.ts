import type { BuildingPlanModel, CadPlacementResponse } from '../types/cad';
import type { SolarEstimateResponse, StructuredBillData, SystemType } from '../types/solariq';

export interface WindEstimateResponse {
  recommended_capacity_kw: number;
  turbine_archetype: string;
  estimated_monthly_generation_kwh: number;
  estimated_annual_generation_kwh: number;
  consumption_coverage_pct: number;
  effective_tariff_inr_per_kwh: number;
  current_monthly_bill_inr: number;
  estimated_monthly_savings_inr: number;
  estimated_annual_savings_inr: number;
  revised_monthly_bill_inr: number;
  bill_reduction_pct: number;
  estimated_capex_inr: number;
  simple_payback_years: number | null;
  assumptions: string[];
  provenance: Record<string, string>;
  disclaimer: string;
}

export interface UnifiedProjectState {
  id: string;
  project_name: string;
  workflow: 'bill' | 'cad';
  selected_capacity_kw: number;
  location_key: string;
  system_type: SystemType;
  bill_data: StructuredBillData | null;
  solar_estimate: SolarEstimateResponse | null;
  wind_estimate: WindEstimateResponse | null;
  cad_plan: BuildingPlanModel | null;
  cad_placement: CadPlacementResponse | null;
  total_boq_amount_inr: number | null;
  updated_at: string;
}

export interface ReportCardMeta {
  id: string;
  num: string;
  title: string;
  description: string;
  status: string;
  has_missing_inputs: boolean;
}

export interface ReportPreviewData {
  id: string;
  num: string;
  title: string;
  description: string;
  project_name: string;
  generated_at: string;
  status: string;
  sections: Array<{
    heading: string;
    paragraphs: string[];
    table: string[][] | null;
  }>;
  svg_preview: string | null;
  missing_notes: string[];
  disclaimer: string;
}
