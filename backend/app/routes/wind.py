"""Wind energy savings estimation endpoint."""

from fastapi import APIRouter

from app.services.wind_engine import WindEstimateRequest, WindEstimateResponse, estimate_wind_savings

router = APIRouter(prefix="/api/wind", tags=["wind"])


@router.post("/estimate", response_model=WindEstimateResponse)
async def estimate_wind(payload: WindEstimateRequest) -> WindEstimateResponse:
    """Estimate distributed wind turbine capacity, generation, savings, and revised bill."""
    return estimate_wind_savings(payload)
