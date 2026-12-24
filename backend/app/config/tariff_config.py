"""Configurable electricity tariff slabs, fixed charges, and solar export compensation rules."""

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class TariffSlab(BaseModel):
    up_to_kwh: Optional[float] = None  # None means infinity (remaining units)
    rate_inr_per_kwh: float = Field(ge=0.0)
    label: str = ""


class TariffSchedule(BaseModel):
    key: str
    provider_name: str
    tariff_category: str  # domestic | commercial | industrial
    billing_cycle_days: int = 30
    fixed_charge_per_month_inr: float = 0.0
    demand_charge_per_kw_month_inr: float = 0.0
    electricity_tax_pct: float = 0.0
    # Export compensation for surplus exported solar energy (TNERC net-feed-in / net-metering credit)
    export_compensation_inr_per_kwh: float = 3.10
    net_metering_model: str = "Net Feed-In / Net Metering Credit"
    is_illustrative: bool = False
    note: str = ""
    slabs_monthly: List[TariffSlab]


# Tamil Nadu TANGEDCO (TNPDCL) Domestic LT-IA normalized monthly slabs
# Note: TANGEDCO issues bi-monthly (60-day) bills where first 100 units/cycle (50/month) are subsidized.
# We model normalized monthly slabs for clean month-by-month bill simulation, and also support bi-monthly display.
TANGEDCO_DOMESTIC_MONTHLY = TariffSchedule(
    key="tangedco-domestic",
    provider_name="TANGEDCO (TNPDCL)",
    tariff_category="domestic",
    billing_cycle_days=60,
    fixed_charge_per_month_inr=0.0,
    demand_charge_per_kw_month_inr=0.0,
    electricity_tax_pct=0.0,
    export_compensation_inr_per_kwh=3.10,
    net_metering_model="TNERC Net Feed-In (Residential LT)",
    is_illustrative=False,
    note=(
        "TANGEDCO Domestic LT-IA progressive slab structure normalized to monthly equivalents "
        "(bi-monthly 60-day slabs halved to 30-day equivalents). First 50 kWh/month (100 kWh bi-monthly) zero-tariff slab."
    ),
    slabs_monthly=[
        TariffSlab(up_to_kwh=50, rate_inr_per_kwh=0.0, label="0-50 units/mo (100 bi-monthly)"),
        TariffSlab(up_to_kwh=100, rate_inr_per_kwh=2.35, label="51-100 units/mo"),
        TariffSlab(up_to_kwh=200, rate_inr_per_kwh=4.70, label="101-200 units/mo"),
        TariffSlab(up_to_kwh=250, rate_inr_per_kwh=6.30, label="201-250 units/mo"),
        TariffSlab(up_to_kwh=300, rate_inr_per_kwh=8.40, label="251-300 units/mo"),
        TariffSlab(up_to_kwh=400, rate_inr_per_kwh=9.45, label="301-400 units/mo"),
        TariffSlab(up_to_kwh=500, rate_inr_per_kwh=10.50, label="401-500 units/mo"),
        TariffSlab(up_to_kwh=None, rate_inr_per_kwh=11.55, label="Above 500 units/mo"),
    ],
)

# Tamil Nadu TANGEDCO Commercial LT-V
TANGEDCO_COMMERCIAL_MONTHLY = TariffSchedule(
    key="tangedco-commercial",
    provider_name="TANGEDCO (TNPDCL)",
    tariff_category="commercial",
    billing_cycle_days=30,
    fixed_charge_per_month_inr=110.0,
    demand_charge_per_kw_month_inr=77.0,
    electricity_tax_pct=5.0,
    export_compensation_inr_per_kwh=3.40,
    net_metering_model="Commercial Net Metering / Gross Credit",
    is_illustrative=False,
    note="TANGEDCO LT-V Commercial monthly slab structure with fixed/demand charge separation.",
    slabs_monthly=[
        TariffSlab(up_to_kwh=100, rate_inr_per_kwh=6.45, label="0-100 units/mo"),
        TariffSlab(up_to_kwh=500, rate_inr_per_kwh=8.70, label="101-500 units/mo"),
        TariffSlab(up_to_kwh=None, rate_inr_per_kwh=9.85, label="Above 500 units/mo"),
    ],
)

# Tamil Nadu TANGEDCO Industrial LT-IIIB
TANGEDCO_INDUSTRIAL_MONTHLY = TariffSchedule(
    key="tangedco-industrial",
    provider_name="TANGEDCO (TNPDCL)",
    tariff_category="industrial",
    billing_cycle_days=30,
    fixed_charge_per_month_inr=150.0,
    demand_charge_per_kw_month_inr=110.0,
    electricity_tax_pct=5.0,
    export_compensation_inr_per_kwh=3.40,
    net_metering_model="Industrial Net / Captive Offset",
    is_illustrative=False,
    note="TANGEDCO LT Industrial indicative slab schedule.",
    slabs_monthly=[
        TariffSlab(up_to_kwh=500, rate_inr_per_kwh=7.65, label="0-500 units/mo"),
        TariffSlab(up_to_kwh=None, rate_inr_per_kwh=8.60, label="Above 500 units/mo"),
    ],
)

# Generic Illustrative Fallback Tariff (used when DISCOM is unknown/unmatched)
ILLUSTRATIVE_DOMESTIC_MONTHLY = TariffSchedule(
    key="illustrative-domestic",
    provider_name="Illustrative Utility Tariff",
    tariff_category="domestic",
    billing_cycle_days=30,
    fixed_charge_per_month_inr=75.0,
    demand_charge_per_kw_month_inr=0.0,
    electricity_tax_pct=0.0,
    export_compensation_inr_per_kwh=3.00,
    net_metering_model="Illustrative Net Metering Credit",
    is_illustrative=True,
    note=(
        "Illustrative generic domestic tariff slabs used because exact DISCOM slab schedule was not identified. "
        "Confirm provider and tariff category for site-specific accuracy."
    ),
    slabs_monthly=[
        TariffSlab(up_to_kwh=100, rate_inr_per_kwh=4.50, label="0-100 units/mo"),
        TariffSlab(up_to_kwh=300, rate_inr_per_kwh=6.80, label="101-300 units/mo"),
        TariffSlab(up_to_kwh=500, rate_inr_per_kwh=8.50, label="301-500 units/mo"),
        TariffSlab(up_to_kwh=None, rate_inr_per_kwh=9.80, label="Above 500 units/mo"),
    ],
)

ILLUSTRATIVE_COMMERCIAL_MONTHLY = TariffSchedule(
    key="illustrative-commercial",
    provider_name="Illustrative Commercial Tariff",
    tariff_category="commercial",
    billing_cycle_days=30,
    fixed_charge_per_month_inr=150.0,
    demand_charge_per_kw_month_inr=80.0,
    electricity_tax_pct=5.0,
    export_compensation_inr_per_kwh=3.20,
    net_metering_model="Illustrative Commercial Net Metering",
    is_illustrative=True,
    note="Illustrative commercial tariff used when exact DISCOM schedule is not specified.",
    slabs_monthly=[
        TariffSlab(up_to_kwh=200, rate_inr_per_kwh=7.50, label="0-200 units/mo"),
        TariffSlab(up_to_kwh=None, rate_inr_per_kwh=9.40, label="Above 200 units/mo"),
    ],
)

# Karnataka BESCOM Domestic LT-2(a) & Commercial LT-3 indicative monthly slabs
BESCOM_DOMESTIC_MONTHLY = TariffSchedule(
    key="bescom-domestic",
    provider_name="BESCOM (Karnataka)",
    tariff_category="domestic",
    billing_cycle_days=30,
    fixed_charge_per_month_inr=110.0,
    demand_charge_per_kw_month_inr=0.0,
    electricity_tax_pct=5.0,
    export_compensation_inr_per_kwh=3.82,
    net_metering_model="KERC Net Metering (LT Domestic)",
    is_illustrative=False,
    note="BESCOM LT-2(a) indicative monthly slabs (anchored to your actual extracted bill amount when provided).",
    slabs_monthly=[
        TariffSlab(up_to_kwh=100, rate_inr_per_kwh=4.75, label="0-100 units/mo"),
        TariffSlab(up_to_kwh=None, rate_inr_per_kwh=7.00, label="Above 100 units/mo"),
    ],
)

BESCOM_COMMERCIAL_MONTHLY = TariffSchedule(
    key="bescom-commercial",
    provider_name="BESCOM (Karnataka)",
    tariff_category="commercial",
    billing_cycle_days=30,
    fixed_charge_per_month_inr=180.0,
    demand_charge_per_kw_month_inr=90.0,
    electricity_tax_pct=5.0,
    export_compensation_inr_per_kwh=3.82,
    net_metering_model="KERC Net Metering (LT Commercial)",
    is_illustrative=False,
    note="BESCOM LT-3 indicative commercial monthly tariff (anchored to your actual extracted bill amount when provided).",
    slabs_monthly=[
        TariffSlab(up_to_kwh=50, rate_inr_per_kwh=7.50, label="0-50 units/mo"),
        TariffSlab(up_to_kwh=None, rate_inr_per_kwh=8.50, label="Above 50 units/mo"),
    ],
)

TARIFF_SCHEDULES: Dict[str, TariffSchedule] = {
    "tangedco-domestic": TANGEDCO_DOMESTIC_MONTHLY,
    "tangedco-commercial": TANGEDCO_COMMERCIAL_MONTHLY,
    "tangedco-industrial": TANGEDCO_INDUSTRIAL_MONTHLY,
    "bescom-domestic": BESCOM_DOMESTIC_MONTHLY,
    "bescom-commercial": BESCOM_COMMERCIAL_MONTHLY,
    "illustrative-domestic": ILLUSTRATIVE_DOMESTIC_MONTHLY,
    "illustrative-commercial": ILLUSTRATIVE_COMMERCIAL_MONTHLY,
}


def resolve_tariff_schedule(
    provider: Optional[str] = None,
    tariff_category: Optional[str] = None,
    tariff_key: Optional[str] = None,
) -> TariffSchedule:
    """Resolve the most appropriate configurable tariff schedule."""
    if tariff_key and tariff_key in TARIFF_SCHEDULES:
        return TARIFF_SCHEDULES[tariff_key].model_copy(deep=True)

    prov_norm = (provider or "").lower()
    cat_norm = (tariff_category or "domestic").lower()

    if any(tok in prov_norm for tok in ("bescom", "hescom", "mescom", "cesc", "karnataka", "bangalore", "bengaluru")):
        if any(k in cat_norm for k in ("comm", "lt3", "lt-3", "lt2a2", "shop", "office", "non")):
            return BESCOM_COMMERCIAL_MONTHLY.model_copy(deep=True)
        return BESCOM_DOMESTIC_MONTHLY.model_copy(deep=True)

    is_tn = any(tok in prov_norm for tok in ("tangedco", "tnpdcl", "tneb", "tamil nadu", "tamilnadu"))
    if is_tn or not provider:
        # Default region is Tamil Nadu TANGEDCO if explicitly matched or default location
        if "comm" in cat_norm or "lt-v" in cat_norm or "shop" in cat_norm or "office" in cat_norm:
            return TANGEDCO_COMMERCIAL_MONTHLY.model_copy(deep=True) if is_tn else ILLUSTRATIVE_COMMERCIAL_MONTHLY.model_copy(deep=True)
        if "ind" in cat_norm or "lt-iii" in cat_norm:
            return TANGEDCO_INDUSTRIAL_MONTHLY.model_copy(deep=True)
        return TANGEDCO_DOMESTIC_MONTHLY.model_copy(deep=True) if is_tn else ILLUSTRATIVE_DOMESTIC_MONTHLY.model_copy(deep=True)

    if "comm" in cat_norm:
        return ILLUSTRATIVE_COMMERCIAL_MONTHLY.model_copy(deep=True)
    return ILLUSTRATIVE_DOMESTIC_MONTHLY.model_copy(deep=True)
