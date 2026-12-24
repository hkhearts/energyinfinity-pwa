"""Solar estimation, 1-5 kW comparison, and BOQ endpoints."""

from fastapi import APIRouter

from app.config.pricing_config import get_pricing_config
from app.config.solar_config import LOCATION_PROFILES, get_financial_config
from app.config.tariff_config import TARIFF_SCHEDULES
from app.schemas.solar import (
    BoqSummary,
    SolarBoqRequest,
    SolarEstimateRequest,
    SolarEstimateResponse,
)
from app.services.boq_engine import generate_solar_boq
from app.services.solar_engine import run_solar_estimation

router = APIRouter(prefix="/api/solar", tags=["solar"])


@router.get("/config")
async def get_estimation_config():
    """Return available configurable location profiles, tariff schedules, and default financial assumptions."""
    return {
        "locations": [
            {
                "key": k,
                "label": v.location_label,
                "daily_generation_kwh_per_kw": v.daily_generation_kwh_per_kw,
                "range": [v.planning_range_min_kwh_per_kw_day, v.planning_range_max_kwh_per_kw_day],
            }
            for k, v in LOCATION_PROFILES.items()
        ],
        "tariffs": [
            {
                "key": k,
                "provider": v.provider_name,
                "category": v.tariff_category,
                "is_illustrative": v.is_illustrative,
                "export_rate_inr": v.export_compensation_inr_per_kwh,
            }
            for k, v in TARIFF_SCHEDULES.items()
        ],
        "financial_defaults": get_financial_config().model_dump(),
        "default_panel_wattage_wp": get_pricing_config().panel_wattage_wp,
    }


@router.post("/estimate", response_model=SolarEstimateResponse)
async def estimate_solar(payload: SolarEstimateRequest) -> SolarEstimateResponse:
    """Compute 1 kW to 5 kW solar comparison, savings, BOQ, rooftop area, and 25-year ROI."""
    return run_solar_estimation(payload)


@router.post("/boq", response_model=BoqSummary)
async def generate_boq(payload: SolarBoqRequest) -> BoqSummary:
    """Generate a configurable BOQ for a specific solar capacity (1-5 kW) and system configuration."""
    return generate_solar_boq(
        capacity_kw=payload.capacity_kw,
        panel_wattage_wp=payload.panel_wattage_wp,
        inverter_capacity_kw=payload.inverter_capacity_kw,
        system_type=payload.system_type,
        include_optional_items=payload.include_optional_items,
    )
