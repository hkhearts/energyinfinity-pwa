import type { SolarEstimateResponse, StructuredBillData, SystemType } from './solariq';

export type DrawingFormat = 'dxf' | 'dwg' | 'pdf' | 'svg' | 'png' | 'jpg' | 'jpeg' | 'webp';
export type DocumentClassification =
  | 'rooftop_plan'
  | 'floor_plan'
  | 'architectural_layout'
  | 'building_elevation'
  | 'site_plan'
  | 'section_drawing'
  | 'photograph'
  | 'unknown';
export type GeometrySourceState = 'confirmed' | 'ai_detected' | 'uncertain' | 'user_corrected';
export type LengthUnit = 'm' | 'cm' | 'mm' | 'ft' | 'in';
export type DisplayUnit = 'm' | 'cm' | 'ft';
export type RoofType = 'flat' | 'sloped' | 'stepped';
export type PanelTechnologyId = 'rigid-topcon' | 'flexible-cigs' | 'mono-perc' | 'bifacial-hjt';

export interface Point2D {
  x: number;
  y: number;
}

export interface WallOpening {
  id: string;
  kind: 'door' | 'window' | 'balcony' | 'ventilation' | 'opening';
  wall_id: string;
  offset_along_wall_m: number;
  width_m: number;
  sill_height_m: number;
  height_m: number;
  source_state: GeometrySourceState;
  confidence: number;
}

export interface WallSegment {
  id: string;
  start: Point2D;
  end: Point2D;
  thickness_m: number;
  height_m: number;
  is_exterior: boolean;
  layer?: string | null;
  length_m: number;
  source_state: GeometrySourceState;
  confidence: number;
}

export interface RoomPolygon {
  id: string;
  name: string;
  polygon: Point2D[];
  area_sqm: number;
  floor_level: number;
  source_state: GeometrySourceState;
}

export interface StructuralElement {
  id: string;
  kind:
    | 'column'
    | 'staircase'
    | 'stair_headroom'
    | 'water_tank'
    | 'overhead_tank'
    | 'solar_water_heater'
    | 'hvac'
    | 'lift_room'
    | 'parapet'
    | 'obstruction';
  label: string;
  polygon: Point2D[];
  height_m: number;
  elevation_base_m: number;
  area_sqm: number;
  on_roof: boolean;
  source_state: GeometrySourceState;
  confidence: number;
}

export interface RoofRegion {
  id: string;
  name: string;
  polygon: Point2D[];
  roof_type: RoofType;
  elevation_m: number;
  slope_deg: number;
  azimuth_deg: number;
  parapet_height_m: number;
  gross_area_sqm: number;
  source_state: GeometrySourceState;
  confidence: number;
}

export interface DimensionAnnotation {
  id: string;
  text: string;
  value_in_source_unit: number;
  source_unit: LengthUnit;
  value_m: number;
  position: Point2D;
  associated_segment_id?: string | null;
  confidence: number;
}

export interface DimensionConflict {
  id: string;
  description: string;
  measured_value_m: number;
  annotated_value_m: number;
  affected_element_id?: string | null;
}

export interface PageInfo {
  page_index: number;
  classification: DocumentClassification;
  label: string;
  confidence: number;
}

export interface FacadeSurface {
  id: string;
  side: 'front' | 'rear' | 'left' | 'right' | 'elevation';
  azimuth_deg: number;
  direction_label: string;
  start: Point2D;
  end: Point2D;
  width_m: number;
  height_m: number;
  gross_area_sqm: number;
  excluded_openings_area_sqm: number;
  usable_area_sqm: number;
  openings: WallOpening[];
}

export interface BuildingPlanModel {
  plan_id: string;
  version: number;
  filename: string;
  source_format: DrawingFormat;
  classification: DocumentClassification;
  classification_note: string;
  source_unit: LengthUnit;
  scale_calibrated: boolean;
  needs_scale_calibration: boolean;
  scale_source: string;
  scale_meters_per_pixel?: number | null;
  has_explicit_roof_plan: boolean;
  is_floor_plan_inferred_roof: boolean;
  building_width_m: number;
  building_length_m: number;
  building_height_m: number;
  height_is_assumed: boolean;
  floor_count: number;
  selected_page_index: number;
  pages: PageInfo[];
  layers_detected: string[];
  footprint_polygon: Point2D[];
  walls: WallSegment[];
  openings: WallOpening[];
  rooms: RoomPolygon[];
  structural_elements: StructuralElement[];
  roof_regions: RoofRegion[];
  facades: FacadeSurface[];
  dimensions: DimensionAnnotation[];
  conflicts: DimensionConflict[];
  overall_confidence: number;
  warnings: string[];
  preview_image_data_url?: string | null;
  preview_width_px: number;
  preview_height_px: number;
  metric_origin_in_preview_px: [number, number];
  preview_px_per_meter: number;
}

export interface CadUploadResponse {
  upload_status: 'accepted' | 'rejected';
  plan_id: string;
  filename: string;
  source_format: DrawingFormat;
  file_size_bytes: number;
  page_count: number;
  validation_message: string;
}

export interface PanelModuleSpec {
  id: PanelTechnologyId;
  name: string;
  short_name: string;
  wattage_wp: number;
  length_m: number;
  width_m: number;
  thickness_m: number;
  efficiency_pct: number;
  area_sqm: number;
  weight_kg_per_sqm: number;
  default_cost_per_wp_inr: number;
  degradation_pct_yr: number;
  recommended_for: string;
  is_catalog_reference: boolean;
}

export interface GovtSchemeInfo {
  key: string;
  state: string;
  discom: string;
  central_scheme: string;
  central_subsidy_max_inr: number;
  state_topup_subsidy_inr: number;
  state_scheme_name: string;
  net_metering_policy: string;
  eligibility_requirements: string[];
  commercial_incentive: string;
  verification_note: string;
}

export interface PlacedSolarPanel3D {
  id: string;
  surface_kind: 'rooftop' | 'facade';
  surface_id: string;
  center_x_m: number;
  center_y_m: number;
  center_z_m: number;
  width_m: number;
  length_m: number;
  thickness_m: number;
  tilt_deg: number;
  azimuth_deg: number;
  orientation: 'portrait' | 'landscape' | 'vertical_facade';
  wattage_wp: number;
  row_index: number;
  col_index: number;
}

export interface RoofRegionAnalysis {
  region_id: string;
  region_name: string;
  roof_type: RoofType;
  gross_area_sqm: number;
  setback_restricted_area_sqm: number;
  obstruction_occupied_area_sqm: number;
  usable_area_sqm: number;
  usable_polygons: Point2D[][];
  panel_count_fitted: number;
  installed_dc_kwp: number;
  engineering_notes: string[];
}

export interface FacadeSolarResult {
  facade_id: string;
  side: string;
  direction_label: string;
  azimuth_deg: number;
  gross_wall_area_sqm: number;
  excluded_openings_area_sqm: number;
  usable_wall_area_sqm: number;
  panel_count_fitted: number;
  dc_capacity_kwp: number;
  estimated_annual_generation_kwh: number;
  suitability_status: 'feasible' | 'limited' | 'unsuitable';
  suitability_reason: string;
  panels: PlacedSolarPanel3D[];
}

export interface CapacityLayoutOption {
  target_kw: number;
  fits_on_roof: boolean;
  required_panels: number;
  placed_panels: number;
  actual_dc_kwp: number;
  occupied_area_sqm: number;
  available_usable_area_sqm: number;
  estimated_monthly_generation_kwh: number;
  estimated_annual_generation_kwh: number;
  estimated_installation_cost_inr: number;
  estimated_monthly_savings_inr?: number | null;
  estimated_annual_savings_inr?: number | null;
  payback_years?: number | null;
  roi_25yr_pct?: number | null;
  limitation_note?: string | null;
}

export interface CadPlacementResponse {
  plan_id: string;
  plan_version: number;
  module_spec: PanelModuleSpec;
  location_label: string;
  total_roof_area_sqm: number;
  usable_roof_area_sqm: number;
  occupied_area_sqm: number;
  restricted_area_sqm: number;
  available_solar_area_sqm: number;
  region_analyses: RoofRegionAnalysis[];
  selected_target_kw?: number | null;
  max_feasible_panels: number;
  max_feasible_dc_kwp: number;
  displayed_panel_count: number;
  displayed_dc_kwp: number;
  displayed_occupied_area_sqm: number;
  computed_row_pitch_m: number;
  chosen_orientation: 'portrait' | 'landscape';
  fit_status_message: string;
  rooftop_panels: PlacedSolarPanel3D[];
  facade_results: FacadeSolarResult[];
  facade_total_panels: number;
  facade_total_dc_kwp: number;
  facade_total_annual_generation_kwh: number;
  combined_total_dc_kwp: number;
  combined_total_annual_generation_kwh: number;
  capacity_options: CapacityLayoutOption[];
  recommended_summary_title: string;
  recommendation_explanation: string[];
  govt_scheme: GovtSchemeInfo;
  engineering_qualifications: string[];
}

export interface CadCatalogResponse {
  modules: PanelModuleSpec[];
  schemes: Record<string, GovtSchemeInfo>;
  locations: Array<{
    key: string;
    label: string;
    daily_generation_kwh_per_kw: number;
    default_tilt_deg: number;
  }>;
}

export interface CadCalibratePayload {
  plan: BuildingPlanModel;
  confirmed_width_m?: number;
  confirmed_length_m?: number;
  confirmed_height_m?: number;
  floor_count?: number;
  roof_type?: RoofType;
  parapet_height_m?: number;
  calibration_line?: {
    p1_px: Point2D;
    p2_px: Point2D;
    real_distance_m: number;
  };
  wall_corrections?: Array<{
    wall_id: string;
    new_length_m?: number;
    is_exterior?: boolean;
  }>;
  user_confirmed: boolean;
}

export interface CadPlacementPayload {
  plan: BuildingPlanModel;
  panel_tech_id: PanelTechnologyId;
  custom_panel_length_m?: number;
  custom_panel_width_m?: number;
  custom_panel_wattage_wp?: number;
  orientation: 'auto' | 'portrait' | 'landscape';
  tilt_deg: number;
  row_spacing_m?: number;
  edge_setback_m: number;
  target_capacity_kw?: number | null;
  include_facade_solar: boolean;
  location_key: string;
  system_type: SystemType;
  bill_data?: StructuredBillData | null;
  bill_estimate?: SolarEstimateResponse | null;
}
