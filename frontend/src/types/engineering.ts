import type { BuildingPlanModel, CadPlacementResponse } from './cad';
import type { SolarEstimateResponse, StructuredBillData, SystemType } from './solariq';

export type EngineeringDocKey = 'boq' | 'electrical' | 'structural' | 'site_audit';
export type EngineeringDocStatus =
  | 'ready'
  | 'processing'
  | 'generated'
  | 'requires_input'
  | 'pending_verification'
  | 'failed';

export interface EngineeringSiteInputs {
  roof_material?: string | null;
  slab_thickness_mm?: number | null;
  concrete_grade?: string | null;
  steel_grade?: string | null;
  structural_drawings_available: boolean;
  wind_zone_speed_ms?: number | null;
  terrain_category?: '1' | '2' | '3' | '4' | null;
  inverter_location_confirmed: boolean;
  inverter_location_label?: string | null;
  cable_route_length_override_m?: number | null;
  ac_route_length_override_m?: number | null;
  physical_site_visit_completed: boolean;
  inspector_name?: string | null;
  site_observations: string[];
  uploaded_photo_count: number;
  selected_panel_count_override?: number | null;
  preferred_inverter_kw?: number | null;
}

export interface EngineeringPackageRequest {
  project_id?: string | null;
  revision: number;
  selected_capacity_kw?: number | null;
  system_type: SystemType;
  location_key: string;
  panel_tech_id?: string | null;
  bill_data?: StructuredBillData | null;
  estimate?: SolarEstimateResponse | null;
  cad_plan?: BuildingPlanModel | null;
  cad_placement?: CadPlacementResponse | null;
  site_inputs: EngineeringSiteInputs;
}

export interface DetailedBoqLine {
  item_no: string;
  category: string;
  description: string;
  technical_specification: string;
  manufacturer_model: string;
  unit: string;
  quantity: number;
  unit_price_inr: number;
  total_price_inr: number;
  gst_pct: number;
  gst_amount_inr: number;
  status: 'mandatory' | 'optional' | 'provisional' | 'site_confirm';
  calculation_reference: string;
  remarks: string;
}

export interface ConsistencyCheck {
  check_id: string;
  title: string;
  passed: boolean;
  expected_value: string;
  actual_value: string;
  message: string;
}

export interface DocumentCardInfo {
  doc_key: EngineeringDocKey;
  title: string;
  status: EngineeringDocStatus;
  drawing_refs: string[];
  formats: string[];
  summary: string;
  missing_inputs: string[];
}

export interface RiskObservation {
  obs_id: string;
  severity: 'high' | 'medium' | 'low' | 'info';
  category: string;
  description: string;
  evidence_source: string;
  potential_impact: string;
  recommended_action: string;
  status: string;
}

export interface EngineeringPackageResponse {
  project: {
    project_id: string;
    revision: number;
    revision_label: string;
    generated_at_iso: string;
    has_bill_data: boolean;
    has_cad_data: boolean;
    has_3d_placement: boolean;
    dc_capacity_kwp: number;
    module_count: number;
    module_spec: { short_name: string; wattage_wp: number; length_m: number; width_m: number };
    location_label: string;
    estimated_annual_gen_kwh: number;
  };
  boq: {
    project_id: string;
    revision_label: string;
    panel_count: number;
    dc_capacity_kwp: number;
    inverter_ac_kw: number;
    lines: DetailedBoqLine[];
    material_cost_inr: number;
    electrical_installation_cost_inr: number;
    structural_installation_cost_inr: number;
    civil_work_cost_inr: number;
    labour_and_commissioning_cost_inr: number;
    net_metering_cost_inr: number;
    optional_items_total_inr: number;
    subtotal_pre_tax_inr: number;
    total_tax_inr: number;
    grand_total_inr: number;
    subsidy_note: string;
    disclaimers: string[];
  };
  electrical: {
    inverter: { ac_rating_kw: number; phase: string; model_label: string; mppt_count: number };
    dc_ac_ratio: number;
    string_count: number;
    dc_cable_sizing: { size_sqmm: number; length_m: number; voltage_drop_pct: number; passed: boolean };
    ac_cable_sizing: { size_sqmm: number; length_m: number; voltage_drop_pct: number; passed: boolean };
    earthing_electrode_count: number;
    validation_warnings: string[];
    verification_status: string;
    svg_sld: string;
    svg_string_layout: string;
    svg_ac_layout: string;
    svg_earthing_layout: string;
  };
  structural: {
    mounting_type: string;
    estimated_dead_load_kg_per_sqm: number;
    estimated_dead_load_kn_per_sqm: number;
    rail_total_length_m: number;
    support_column_count: number;
    anchor_point_count: number;
    wind_pressure_kpa: number | null;
    wind_load_status: string;
    missing_structural_inputs: string[];
    structural_capacity_status: string;
    svg_roof_arrangement: string;
    svg_mounting_plan: string;
    svg_elevation_section: string;
  };
  site_audit: {
    assessment_basis: string;
    physical_visit_notice: string;
    project_summary: Record<string, string>;
    observations: RiskObservation[];
    conclusion_summary: string;
    next_steps: string[];
  };
  consistency_checks: ConsistencyCheck[];
  document_cards: DocumentCardInfo[];
  missing_global_inputs: string[];
  all_consistent: boolean;
}
