"""Configurable solar generation, loss, rooftop placement, and facade engineering parameters."""

from typing import Dict, List
from pydantic import BaseModel, Field


class SolarGenerationConfig(BaseModel):
    location_key: str = "tamil-nadu"
    location_label: str = "Tamil Nadu (Default Planning Profile)"
    latitude_deg: float = 13.08
    # Initial illustrative planning assumption: 4.0 kWh/kW/day (range 3.8 - 4.5)
    daily_generation_kwh_per_kw: float = Field(default=4.0, ge=1.0, le=8.0)
    planning_range_min_kwh_per_kw_day: float = 3.8
    planning_range_max_kwh_per_kw_day: float = 4.5

    baseline_performance_ratio: float = 0.78
    performance_ratio: float = Field(default=0.78, ge=0.40, le=0.95)
    system_losses_pct: float = Field(default=14.0, ge=0.0, le=45.0)
    shading_factor: float = Field(default=1.0, ge=0.5, le=1.0)
    roof_orientation_factor: float = Field(default=1.0, ge=0.6, le=1.05)
    seasonal_variation_factor: float = Field(default=1.0, ge=0.75, le=1.15)

    rooftop_area_min_sqm_per_kw: float = 8.0
    rooftop_area_max_sqm_per_kw: float = 10.0

    comparison_capacities_kw: List[int] = [1, 2, 3, 4, 5]

    on_grid_self_consumption_ratio: float = Field(default=0.65, ge=0.1, le=1.0)
    hybrid_self_consumption_ratio: float = Field(default=0.85, ge=0.1, le=1.0)
    off_grid_self_consumption_ratio: float = Field(default=0.95, ge=0.1, le=1.0)

    # Rooftop & Facade 3D Solar Placement Engineering Defaults
    default_building_height_m: float = 3.2
    default_parapet_height_m: float = 0.9
    default_parapet_thickness_m: float = 0.23
    edge_setback_m: float = 0.45
    obstruction_clearance_m: float = 0.50
    maintenance_aisle_m: float = 0.60
    inter_panel_gap_m: float = 0.03
    default_flat_roof_tilt_deg: float = 13.0
    min_sun_altitude_shading_deg: float = 36.0

    # Vertical / Facade Solar Derating Factors relative to optimal rooftop tilt
    facade_irradiance_factor_south: float = 0.56
    facade_irradiance_factor_east_west: float = 0.46
    facade_irradiance_factor_north: float = 0.22
    facade_mounting_clearance_m: float = 0.25
    facade_opening_clearance_m: float = 0.25


class FinancialAssumptionsConfig(BaseModel):
    analysis_horizon_years: int = 25
    annual_tariff_escalation_pct: float = Field(default=3.5, ge=0.0, le=15.0)
    annual_panel_degradation_pct: float = Field(default=0.55, ge=0.0, le=3.0)
    annual_om_cost_per_kw_inr: float = Field(default=1200.0, ge=0.0, le=10000.0)
    om_escalation_pct: float = Field(default=3.0, ge=0.0, le=15.0)
    inverter_replacement_year: int = Field(default=12, ge=5, le=20)
    inverter_replacement_share_of_initial_pct: float = Field(default=16.0, ge=0.0, le=40.0)


LOCATION_PROFILES: Dict[str, SolarGenerationConfig] = {
    "tamil-nadu": SolarGenerationConfig(
        location_key="tamil-nadu",
        location_label="Tamil Nadu (TANGEDCO Region)",
        latitude_deg=13.08,
        daily_generation_kwh_per_kw=4.0,
        planning_range_min_kwh_per_kw_day=3.8,
        planning_range_max_kwh_per_kw_day=4.5,
        default_flat_roof_tilt_deg=13.0,
    ),
    "chennai": SolarGenerationConfig(
        location_key="chennai",
        location_label="Chennai & Coastal Tamil Nadu",
        latitude_deg=13.08,
        daily_generation_kwh_per_kw=4.0,
        planning_range_min_kwh_per_kw_day=3.8,
        planning_range_max_kwh_per_kw_day=4.4,
        default_flat_roof_tilt_deg=13.0,
    ),
    "coimbatore-madurai": SolarGenerationConfig(
        location_key="coimbatore-madurai",
        location_label="Coimbatore / Madurai / Interior TN",
        latitude_deg=11.02,
        daily_generation_kwh_per_kw=4.2,
        planning_range_min_kwh_per_kw_day=3.9,
        planning_range_max_kwh_per_kw_day=4.5,
        default_flat_roof_tilt_deg=11.0,
    ),
    "karnataka-bescom": SolarGenerationConfig(
        location_key="karnataka-bescom",
        location_label="Bengaluru / Karnataka (BESCOM)",
        latitude_deg=12.97,
        daily_generation_kwh_per_kw=4.0,
        planning_range_min_kwh_per_kw_day=3.8,
        planning_range_max_kwh_per_kw_day=4.4,
        default_flat_roof_tilt_deg=13.0,
    ),
    "maharashtra-msedcl": SolarGenerationConfig(
        location_key="maharashtra-msedcl",
        location_label="Maharashtra (MSEDCL)",
        latitude_deg=19.07,
        daily_generation_kwh_per_kw=4.0,
        planning_range_min_kwh_per_kw_day=3.7,
        planning_range_max_kwh_per_kw_day=4.4,
        default_flat_roof_tilt_deg=18.0,
    ),
    "india-general": SolarGenerationConfig(
        location_key="india-general",
        location_label="India Standard Planning Profile",
        latitude_deg=20.0,
        daily_generation_kwh_per_kw=4.0,
        planning_range_min_kwh_per_kw_day=3.6,
        planning_range_max_kwh_per_kw_day=4.5,
        default_flat_roof_tilt_deg=15.0,
    ),
}


def get_solar_config(location_key: str = "tamil-nadu") -> SolarGenerationConfig:
    profile = LOCATION_PROFILES.get(location_key.lower().strip(), LOCATION_PROFILES["tamil-nadu"])
    return profile.model_copy(deep=True)


def get_financial_config() -> FinancialAssumptionsConfig:
    return FinancialAssumptionsConfig()
