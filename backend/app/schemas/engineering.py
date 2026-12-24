"""Common Solar Project Data Model and schemas for BOQ, Electrical Drawings, Structural Drawings, and Site Audit."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from app.config.engineering_config import InverterElectricalSpec, ModuleElectricalRef, StandardReference
from app.config.pricing_config import GovtSchemeInfo, PanelModuleSpec, SystemType
from app.schemas.bill import StructuredBillData
from app.schemas.cad import BuildingPlanModel, CadPlacementResponse
from app.schemas.solar import SolarEstimateResponse

DocumentStatus = Literal[
    "ready",
    "processing",
    "generated",
    "requires_input",
    "pending_verification",
    "failed",
]
BoqLineStatus = Literal["mandatory", "optional", "provisional", "site_confirm"]


class EngineeringSiteInputs(BaseModel):
    """Optional site-specific engineering inputs supplied by user or site audit.

    Missing values are NEVER fabricated; affected checks stay marked 'pending_verification'.
    """

    roof_material: Optional[str] = None  # e.g. "RCC Slab", "PEB Metal Sheet", "Tiled Roof"
    slab_thickness_mm: Optional[float] = Field(default=None, ge=50.0, le=500.0)
    concrete_grade: Optional[str] = None  # e.g. "M20", "M25"
    steel_grade: Optional[str] = None  # e.g. "Fe415", "Fe500"
    structural_drawings_available: bool = False
    wind_zone_speed_ms: Optional[float] = Field(default=None, ge=25.0, le=65.0)
    terrain_category: Optional[Literal["1", "2", "3", "4"]] = None
    inverter_location_confirmed: bool = False
    inverter_location_label: Optional[str] = None
    cable_route_length_override_m: Optional[float] = Field(default=None, ge=2.0, le=200.0)
    ac_route_length_override_m: Optional[float] = Field(default=None, ge=2.0, le=200.0)
    physical_site_visit_completed: bool = False
    inspector_name: Optional[str] = None
    site_observations: List[str] = Field(default_factory=list)
    uploaded_photo_count: int = 0
    selected_panel_count_override: Optional[int] = Field(default=None, ge=1, le=200)
    preferred_inverter_kw: Optional[float] = Field(default=None, ge=1.0, le=100.0)


class EngineeringPackageRequest(BaseModel):
    """Unified request linking existing Bill, CAD Plan, 3D Placement, and optional verification inputs."""

    project_id: Optional[str] = None
    revision: int = Field(default=1, ge=1)
    selected_capacity_kw: Optional[int] = Field(default=None, ge=1, le=5)
    system_type: SystemType = "on_grid"
    location_key: str = "tamil-nadu"
    panel_tech_id: Optional[str] = None
    bill_data: Optional[StructuredBillData] = None
    estimate: Optional[SolarEstimateResponse] = None
    cad_plan: Optional[BuildingPlanModel] = None
    cad_placement: Optional[CadPlacementResponse] = None
    site_inputs: EngineeringSiteInputs = Field(default_factory=EngineeringSiteInputs)


class CalculationAuditEntry(BaseModel):
    key: str
    label: str
    inputs_summary: str
    methodology: str
    result_value: str
    unit: str
    source: str
    status: Literal["calculated", "estimated", "pending_verification"]


class ConsistencyCheck(BaseModel):
    check_id: str
    title: str
    passed: bool
    expected_value: str
    actual_value: str
    message: str


class DetailedBoqLine(BaseModel):
    item_no: str
    category: str
    description: str
    technical_specification: str
    manufacturer_model: str
    unit: str
    quantity: float
    unit_price_inr: float
    total_price_inr: float
    gst_pct: float
    gst_amount_inr: float
    status: BoqLineStatus
    calculation_reference: str
    remarks: str


class DetailedBoqResult(BaseModel):
    project_id: str
    revision_label: str
    system_type: SystemType
    panel_count: int
    dc_capacity_kwp: float
    inverter_ac_kw: float
    lines: List[DetailedBoqLine]
    material_cost_inr: float
    electrical_installation_cost_inr: float
    structural_installation_cost_inr: float
    civil_work_cost_inr: float
    labour_and_commissioning_cost_inr: float
    net_metering_cost_inr: float
    optional_items_total_inr: float
    subtotal_pre_tax_inr: float
    total_tax_inr: float
    grand_total_inr: float
    subsidy_note: str
    disclaimers: List[str]


class PvStringDetail(BaseModel):
    string_id: str
    roof_section: str
    mppt_index: int
    panel_ids: List[str]
    module_count: int
    string_dc_kwp: float
    voc_nominal_v: float
    voc_cold_design_v: float
    vmp_nominal_v: float
    isc_a: float
    imp_a: float
    estimated_route_length_m: float
    voltage_check_passed: bool
    notes: str


class CableSizingResult(BaseModel):
    circuit: str
    conductor_material: str
    size_sqmm: float
    length_m: float
    design_current_a: float
    system_voltage_v: float
    voltage_drop_pct: float
    max_allowed_drop_pct: float
    passed: bool
    routing_basis: str


class ElectricalDesignResult(BaseModel):
    project_id: str
    revision_label: str
    dc_capacity_kwp: float
    inverter: InverterElectricalSpec
    module_electrical: ModuleElectricalRef
    dc_ac_ratio: float
    string_count: int
    strings: List[PvStringDetail]
    dc_cable_sizing: CableSizingResult
    ac_cable_sizing: CableSizingResult
    dc_isolator_rating: str
    dcdb_spec: str
    acdb_spec: str
    ac_mcb_rating: str
    rccb_spec: str
    earthing_electrode_count: int
    lightning_protection_status: str
    inverter_location_label: str
    inverter_location_is_assumed: bool
    validation_warnings: List[str]
    verification_status: Literal["preliminary_verified", "pending_engineering_verification"]
    standards_referenced: List[str]
    svg_sld: str
    svg_string_layout: str
    svg_ac_layout: str
    svg_earthing_layout: str


class StructuralLoadingRow(BaseModel):
    load_component: str
    value_kg_per_sqm: Optional[float] = None
    value_kn_per_sqm: Optional[float] = None
    total_kg: Optional[float] = None
    basis: str
    status: Literal["calculated", "estimated", "pending_verification"]


class StructuralAssessmentResult(BaseModel):
    project_id: str
    revision_label: str
    mounting_type: str
    roof_type: str
    tilt_deg: float
    module_count: int
    array_footprint_sqm: float
    estimated_dead_load_kg_per_sqm: float
    estimated_dead_load_kn_per_sqm: float
    total_additional_dead_load_kg: float
    rail_total_length_m: float
    support_column_count: int
    anchor_point_count: int
    wind_speed_ms: Optional[float] = None
    wind_pressure_kpa: Optional[float] = None
    wind_load_status: str
    load_transfer_path: List[str]
    loading_rows: List[StructuralLoadingRow]
    structural_capacity_status: Literal["preliminary_unverified", "pending_pe_review"]
    missing_structural_inputs: List[str]
    disclaimers: List[str]
    standards_referenced: List[str]
    svg_roof_arrangement: str
    svg_mounting_plan: str
    svg_elevation_section: str


class RiskObservation(BaseModel):
    obs_id: str
    severity: Literal["high", "medium", "low", "info"]
    category: str
    description: str
    evidence_source: Literal["desktop_feasibility", "ai_cad_derived", "user_confirmed", "site_photo", "physical_site_audit"]
    potential_impact: str
    recommended_action: str
    status: Literal["confirmed_issue", "potential_risk", "unverified_assumption"]


class SiteAuditReportResult(BaseModel):
    project_id: str
    revision_label: str
    audit_date: str
    assessment_basis: str
    physical_visit_notice: str
    project_summary: Dict[str, str]
    consumption_assessment: List[str]
    building_and_rooftop_assessment: List[str]
    exterior_wall_assessment: List[str]
    shading_and_environment_assessment: List[str]
    electrical_infrastructure_assessment: List[str]
    structural_feasibility_assessment: List[str]
    accessibility_assessment: List[str]
    observations: List[RiskObservation]
    conclusion_summary: str
    next_steps: List[str]


class DocumentCardInfo(BaseModel):
    doc_key: Literal["boq", "electrical", "structural", "site_audit"]
    title: str
    status: DocumentStatus
    drawing_refs: List[str]
    formats: List[str]
    summary: str
    missing_inputs: List[str]


class EngineeringProjectData(BaseModel):
    """Single Common Solar Project Data Model shared by BOQ, Electrical, Structural, and Site Audit outputs."""

    project_id: str
    revision: int
    revision_label: str
    generated_at_iso: str
    has_bill_data: bool
    has_cad_data: bool
    has_3d_placement: bool
    consumer_name: str
    consumer_number: str
    electricity_provider: str
    location_label: str
    tariff_category: str
    system_type: SystemType
    sanctioned_load_kw: Optional[float] = None
    recommended_capacity_kw: Optional[int] = None
    selected_capacity_kw: float
    module_spec: PanelModuleSpec
    module_count: int
    dc_capacity_kwp: float
    max_physical_roof_kwp: Optional[float] = None
    total_roof_area_sqm: Optional[float] = None
    usable_roof_area_sqm: Optional[float] = None
    facade_panel_count: int = 0
    facade_dc_kwp: float = 0.0
    tilt_deg: float = 13.0
    roof_type: str = "flat"
    parapet_height_m: float = 0.9
    building_width_m: Optional[float] = None
    building_length_m: Optional[float] = None
    building_height_m: Optional[float] = None
    monthly_units_kwh: Optional[float] = None
    annual_units_kwh: Optional[float] = None
    estimated_annual_gen_kwh: float = 0.0
    govt_scheme: GovtSchemeInfo
    standards: List[StandardReference]
    site_inputs: EngineeringSiteInputs


class EngineeringPackageResponse(BaseModel):
    project: EngineeringProjectData
    boq: DetailedBoqResult
    electrical: ElectricalDesignResult
    structural: StructuralAssessmentResult
    site_audit: SiteAuditReportResult
    consistency_checks: List[ConsistencyCheck]
    calculation_audit: List[CalculationAuditEntry]
    document_cards: List[DocumentCardInfo]
    missing_global_inputs: List[str]
    all_consistent: bool
