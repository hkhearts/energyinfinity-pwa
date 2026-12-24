"""Pydantic schemas for architectural CAD/rooftop plan ingestion, calibration, 3D building geometry, and solar placement."""

from typing import Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field

from app.config.pricing_config import GovtSchemeInfo, PanelModuleSpec, PanelTechnologyId, SystemType
from app.schemas.bill import StructuredBillData
from app.schemas.solar import SolarEstimateResponse

DrawingFormat = Literal["dxf", "dwg", "pdf", "svg", "png", "jpg", "jpeg", "webp"]
DocumentClassification = Literal[
    "rooftop_plan",
    "floor_plan",
    "architectural_layout",
    "building_elevation",
    "site_plan",
    "section_drawing",
    "photograph",
    "unknown",
]
GeometrySourceState = Literal["confirmed", "ai_detected", "uncertain", "user_corrected"]
LengthUnit = Literal["m", "cm", "mm", "ft", "in"]
RoofType = Literal["flat", "sloped", "stepped"]


class Point2D(BaseModel):
    x: float
    y: float


class WallOpening(BaseModel):
    id: str
    kind: Literal["door", "window", "balcony", "ventilation", "opening"]
    wall_id: str
    offset_along_wall_m: float = Field(ge=0.0)
    width_m: float = Field(gt=0.0)
    sill_height_m: float = Field(default=0.9, ge=0.0)
    height_m: float = Field(default=1.2, gt=0.0)
    source_state: GeometrySourceState = "ai_detected"
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)


class WallSegment(BaseModel):
    id: str
    start: Point2D
    end: Point2D
    thickness_m: float = Field(default=0.23, ge=0.05, le=1.2)
    height_m: float = Field(default=3.2, ge=1.0, le=30.0)
    is_exterior: bool = True
    layer: Optional[str] = None
    length_m: float = Field(ge=0.0)
    source_state: GeometrySourceState = "ai_detected"
    confidence: float = Field(default=0.80, ge=0.0, le=1.0)


class RoomPolygon(BaseModel):
    id: str
    name: str
    polygon: List[Point2D]
    area_sqm: float = Field(ge=0.0)
    floor_level: int = 0
    source_state: GeometrySourceState = "ai_detected"


class StructuralElement(BaseModel):
    id: str
    kind: Literal[
        "column",
        "staircase",
        "stair_headroom",
        "water_tank",
        "overhead_tank",
        "solar_water_heater",
        "hvac",
        "lift_room",
        "parapet",
        "obstruction",
    ]
    label: str
    polygon: List[Point2D]
    height_m: float = Field(default=1.5, ge=0.1, le=20.0)
    elevation_base_m: float = Field(default=0.0, ge=0.0)
    area_sqm: float = Field(ge=0.0)
    on_roof: bool = False
    source_state: GeometrySourceState = "ai_detected"
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)


class RoofRegion(BaseModel):
    id: str
    name: str
    polygon: List[Point2D]
    roof_type: RoofType = "flat"
    elevation_m: float = Field(default=3.2, ge=0.5, le=60.0)
    slope_deg: float = Field(default=0.0, ge=0.0, le=45.0)
    azimuth_deg: float = Field(default=180.0, ge=0.0, lt=360.0)
    parapet_height_m: float = Field(default=0.9, ge=0.0, le=3.0)
    gross_area_sqm: float = Field(ge=0.0)
    source_state: GeometrySourceState = "ai_detected"
    confidence: float = Field(default=0.80, ge=0.0, le=1.0)


class DimensionAnnotation(BaseModel):
    id: str
    text: str
    value_in_source_unit: float
    source_unit: LengthUnit
    value_m: float
    position: Point2D
    associated_segment_id: Optional[str] = None
    confidence: float = Field(default=0.80, ge=0.0, le=1.0)


class DimensionConflict(BaseModel):
    id: str
    description: str
    measured_value_m: float
    annotated_value_m: float
    affected_element_id: Optional[str] = None


class PageInfo(BaseModel):
    page_index: int
    classification: DocumentClassification
    label: str
    confidence: float


class FacadeSurface(BaseModel):
    id: str
    side: Literal["front", "rear", "left", "right", "elevation"]
    azimuth_deg: float
    direction_label: str
    start: Point2D
    end: Point2D
    width_m: float
    height_m: float
    gross_area_sqm: float
    excluded_openings_area_sqm: float
    usable_area_sqm: float
    openings: List[WallOpening] = Field(default_factory=list)


class BuildingPlanModel(BaseModel):
    """Machine-readable 2D/3D architectural geometry extracted from CAD, PDF, SVG, or image."""

    plan_id: str
    version: int = 1
    filename: str
    source_format: DrawingFormat
    classification: DocumentClassification
    classification_note: str
    source_unit: LengthUnit = "m"
    scale_calibrated: bool = False
    needs_scale_calibration: bool = False
    scale_source: str = "cad_native"  # cad_native | explicit_dimensions | scale_notation | user_calibrated | uncalibrated_estimate
    scale_meters_per_pixel: Optional[float] = None
    has_explicit_roof_plan: bool = False
    is_floor_plan_inferred_roof: bool = False

    building_width_m: float = Field(ge=0.0)
    building_length_m: float = Field(ge=0.0)
    building_height_m: float = Field(default=3.2, ge=1.5, le=60.0)
    height_is_assumed: bool = True
    floor_count: int = Field(default=1, ge=1, le=20)
    selected_page_index: int = 0
    pages: List[PageInfo] = Field(default_factory=list)
    layers_detected: List[str] = Field(default_factory=list)

    footprint_polygon: List[Point2D] = Field(default_factory=list)
    walls: List[WallSegment] = Field(default_factory=list)
    openings: List[WallOpening] = Field(default_factory=list)
    rooms: List[RoomPolygon] = Field(default_factory=list)
    structural_elements: List[StructuralElement] = Field(default_factory=list)
    roof_regions: List[RoofRegion] = Field(default_factory=list)
    facades: List[FacadeSurface] = Field(default_factory=list)
    dimensions: List[DimensionAnnotation] = Field(default_factory=list)
    conflicts: List[DimensionConflict] = Field(default_factory=list)

    overall_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    warnings: List[str] = Field(default_factory=list)
    preview_image_data_url: Optional[str] = None
    preview_width_px: int = 0
    preview_height_px: int = 0
    # Affine transform mapping metric (x_m, y_m) -> preview pixel (px_x, px_y)
    metric_origin_in_preview_px: Tuple[float, float] = (0.0, 0.0)
    preview_px_per_meter: float = 40.0


class CadUploadResponse(BaseModel):
    upload_status: Literal["accepted", "rejected"]
    plan_id: str
    filename: str
    source_format: DrawingFormat
    file_size_bytes: int
    page_count: int = 1
    validation_message: str


class CadAnalyzeRequest(BaseModel):
    plan_id: str
    page_index: int = 0
    reference_dimension_m: Optional[float] = Field(default=None, gt=0.1, le=500.0)
    reference_span_px: Optional[float] = Field(default=None, gt=1.0)
    building_height_m: Optional[float] = Field(default=None, ge=1.8, le=60.0)
    roof_type: Optional[RoofType] = None


class WallCorrectionInput(BaseModel):
    wall_id: str
    new_length_m: Optional[float] = Field(default=None, gt=0.2, le=500.0)
    is_exterior: Optional[bool] = None


class CalibrationLineInput(BaseModel):
    p1_px: Point2D
    p2_px: Point2D
    real_distance_m: float = Field(gt=0.1, le=500.0)


class CadCalibrateRequest(BaseModel):
    plan: BuildingPlanModel
    confirmed_width_m: Optional[float] = Field(default=None, gt=1.0, le=500.0)
    confirmed_length_m: Optional[float] = Field(default=None, gt=1.0, le=500.0)
    confirmed_height_m: Optional[float] = Field(default=None, ge=1.8, le=60.0)
    floor_count: Optional[int] = Field(default=None, ge=1, le=20)
    roof_type: Optional[RoofType] = None
    parapet_height_m: Optional[float] = Field(default=None, ge=0.0, le=3.0)
    calibration_line: Optional[CalibrationLineInput] = None
    wall_corrections: List[WallCorrectionInput] = Field(default_factory=list)
    user_confirmed: bool = True


class RoofRegionAnalysis(BaseModel):
    region_id: str
    region_name: str
    roof_type: RoofType
    gross_area_sqm: float
    setback_restricted_area_sqm: float
    obstruction_occupied_area_sqm: float
    usable_area_sqm: float
    usable_polygons: List[List[Point2D]] = Field(default_factory=list)
    panel_count_fitted: int
    installed_dc_kwp: float
    engineering_notes: List[str] = Field(default_factory=list)


class PlacedSolarPanel3D(BaseModel):
    id: str
    surface_kind: Literal["rooftop", "facade"]
    surface_id: str
    center_x_m: float
    center_y_m: float  # Elevation height (Z-up in building coords, mapped cleanly in Three.js)
    center_z_m: float  # Plan Y coordinate
    width_m: float
    length_m: float
    thickness_m: float
    tilt_deg: float
    azimuth_deg: float
    orientation: Literal["portrait", "landscape", "vertical_facade"]
    wattage_wp: int
    row_index: int
    col_index: int


class FacadeSolarResult(BaseModel):
    facade_id: str
    side: str
    direction_label: str
    azimuth_deg: float
    gross_wall_area_sqm: float
    excluded_openings_area_sqm: float
    usable_wall_area_sqm: float
    panel_count_fitted: int
    dc_capacity_kwp: float
    estimated_annual_generation_kwh: float
    suitability_status: Literal["feasible", "limited", "unsuitable"]
    suitability_reason: str
    panels: List[PlacedSolarPanel3D] = Field(default_factory=list)


class CadPlacementRequest(BaseModel):
    plan: BuildingPlanModel
    panel_tech_id: PanelTechnologyId = "rigid-topcon"
    custom_panel_length_m: Optional[float] = Field(default=None, gt=0.5, le=3.5)
    custom_panel_width_m: Optional[float] = Field(default=None, gt=0.4, le=2.5)
    custom_panel_wattage_wp: Optional[int] = Field(default=None, ge=200, le=800)
    orientation: Literal["auto", "portrait", "landscape"] = "auto"
    tilt_deg: float = Field(default=13.0, ge=0.0, le=45.0)
    row_spacing_m: Optional[float] = Field(default=None, ge=0.02, le=3.0)
    edge_setback_m: float = Field(default=0.45, ge=0.0, le=2.5)
    target_capacity_kw: Optional[int] = Field(default=None, ge=1, le=5)
    include_facade_solar: bool = True
    location_key: str = "tamil-nadu"
    system_type: SystemType = "on_grid"
    bill_data: Optional[StructuredBillData] = None
    bill_estimate: Optional[SolarEstimateResponse] = None


class CapacityLayoutOption(BaseModel):
    target_kw: int
    fits_on_roof: bool
    required_panels: int
    placed_panels: int
    actual_dc_kwp: float
    occupied_area_sqm: float
    available_usable_area_sqm: float
    estimated_monthly_generation_kwh: float
    estimated_annual_generation_kwh: float
    estimated_installation_cost_inr: float
    estimated_monthly_savings_inr: Optional[float] = None
    estimated_annual_savings_inr: Optional[float] = None
    payback_years: Optional[float] = None
    roi_25yr_pct: Optional[float] = None
    limitation_note: Optional[str] = None


class CadPlacementResponse(BaseModel):
    plan_id: str
    plan_version: int
    module_spec: PanelModuleSpec
    location_label: str
    total_roof_area_sqm: float
    usable_roof_area_sqm: float
    occupied_area_sqm: float
    restricted_area_sqm: float
    available_solar_area_sqm: float
    region_analyses: List[RoofRegionAnalysis]

    selected_target_kw: Optional[int] = None
    max_feasible_panels: int
    max_feasible_dc_kwp: float
    displayed_panel_count: int
    displayed_dc_kwp: float
    displayed_occupied_area_sqm: float
    computed_row_pitch_m: float
    chosen_orientation: Literal["portrait", "landscape"]
    fit_status_message: str
    rooftop_panels: List[PlacedSolarPanel3D]

    facade_results: List[FacadeSolarResult]
    facade_total_panels: int
    facade_total_dc_kwp: float
    facade_total_annual_generation_kwh: float
    combined_total_dc_kwp: float
    combined_total_annual_generation_kwh: float

    capacity_options: List[CapacityLayoutOption]
    recommended_summary_title: str
    recommendation_explanation: List[str]
    govt_scheme: GovtSchemeInfo
    engineering_qualifications: List[str]


class CombinedReportRequest(BaseModel):
    plan: BuildingPlanModel
    placement: CadPlacementResponse
    bill_data: Optional[StructuredBillData] = None
    estimate: Optional[SolarEstimateResponse] = None
    selected_capacity_kw: int = Field(default=3, ge=1, le=5)
