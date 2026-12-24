"""Configurable solar BOQ component pricing, SolarIQ module catalog, and subsidy eligibility parameters."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field

SystemType = Literal["on_grid", "off_grid", "hybrid"]
PanelTechnologyId = Literal["rigid-topcon", "flexible-cigs", "mono-perc", "bifacial-hjt"]


class PanelModuleSpec(BaseModel):
    """Physical and electrical specification sourced from SolarIQ module catalog."""

    id: PanelTechnologyId
    name: str
    short_name: str
    wattage_wp: int = Field(ge=200, le=800)
    length_m: float = Field(gt=0.5, le=3.5)
    width_m: float = Field(gt=0.4, le=2.5)
    thickness_m: float = Field(default=0.035, gt=0.002, le=0.08)
    efficiency_pct: float
    area_sqm: float
    weight_kg_per_sqm: float
    default_cost_per_wp_inr: float
    degradation_pct_yr: float
    recommended_for: str
    is_catalog_reference: bool = True


# Aligned directly with virya-solar-intelligence/shared/solarEngine.ts PANEL_TECHNOLOGIES
SOLARIQ_PANEL_CATALOG: Dict[PanelTechnologyId, PanelModuleSpec] = {
    "rigid-topcon": PanelModuleSpec(
        id="rigid-topcon",
        name="Tier-1 N-Type TOPCon Bifacial (550 Wp)",
        short_name="N-Type TOPCon 550Wp",
        wattage_wp=550,
        length_m=2.28,
        width_m=1.13,
        thickness_m=0.035,
        efficiency_pct=22.5,
        area_sqm=2.58,
        weight_kg_per_sqm=19.5,
        default_cost_per_wp_inr=29.0,
        degradation_pct_yr=0.55,
        recommended_for="RCC flat roofs, open ground mounts, industrial carports",
    ),
    "flexible-cigs": PanelModuleSpec(
        id="flexible-cigs",
        name="Solar Paai — Flexible CIGS Mat (380 Wp)",
        short_name="Solar Paai CIGS 380Wp",
        wattage_wp=380,
        length_m=2.00,
        width_m=1.08,
        thickness_m=0.004,
        efficiency_pct=17.5,
        area_sqm=2.16,
        weight_kg_per_sqm=2.9,
        default_cost_per_wp_inr=36.0,
        degradation_pct_yr=0.70,
        recommended_for="PEB metal sheds, curved roofs, facade walls, weight-sensitive roofs",
    ),
    "mono-perc": PanelModuleSpec(
        id="mono-perc",
        name="Mono PERC Half-Cut Framed (540 Wp)",
        short_name="Mono PERC 540Wp",
        wattage_wp=540,
        length_m=2.26,
        width_m=1.13,
        thickness_m=0.035,
        efficiency_pct=21.4,
        area_sqm=2.55,
        weight_kg_per_sqm=18.8,
        default_cost_per_wp_inr=27.5,
        degradation_pct_yr=0.70,
        recommended_for="Standard residential & commercial RCC rooftops",
    ),
    "bifacial-hjt": PanelModuleSpec(
        id="bifacial-hjt",
        name="Heterojunction (HJT) High-Efficiency (580 Wp)",
        short_name="HJT 580Wp",
        wattage_wp=580,
        length_m=2.28,
        width_m=1.13,
        thickness_m=0.035,
        efficiency_pct=23.4,
        area_sqm=2.58,
        weight_kg_per_sqm=20.2,
        default_cost_per_wp_inr=31.0,
        degradation_pct_yr=0.45,
        recommended_for="Space-constrained roofs needing maximum kWp per m²",
    ),
}


class GovtSchemeInfo(BaseModel):
    key: str
    state: str
    discom: str
    central_scheme: str
    central_subsidy_max_inr: float
    state_topup_subsidy_inr: float = 0.0
    state_scheme_name: str
    net_metering_policy: str
    eligibility_requirements: List[str]
    commercial_incentive: str
    verification_note: str


# Aligned with virya-solar-intelligence/shared/solarEngine.ts DISCOM_TARIFFS
DISCOM_GOVT_SCHEMES: Dict[str, GovtSchemeInfo] = {
    "tamilnadu-tangedco": GovtSchemeInfo(
        key="tamilnadu-tangedco",
        state="Tamil Nadu",
        discom="TANGEDCO (TNPDCL)",
        central_scheme="PM Surya Ghar: Muft Bijli Yojana (Up to Rs 78,000 DBT)",
        central_subsidy_max_inr=78000.0,
        state_topup_subsidy_inr=0.0,
        state_scheme_name="TANGEDCO Rooftop Solar & LT Network Charge Exemption",
        net_metering_policy="Bi-monthly billing net feed-in / net metering with rolling banking credits.",
        eligibility_requirements=[
            "Active LT domestic service connection in Tamil Nadu",
            "ALMM-listed DCR solar panels & BIS-certified inverter",
            "Net metering feasibility approval from TANGEDCO section office",
            "No prior MNRE residential subsidy availed on this meter",
        ],
        commercial_incentive="Section 32 40% Accelerated Depreciation + ToD commercial peak mitigation.",
        verification_note="TANGEDCO net feed-in vs net-metering eligibility depends on connection category and TNERC order.",
    ),
    "karnataka-bescom": GovtSchemeInfo(
        key="karnataka-bescom",
        state="Karnataka",
        discom="BESCOM / HESCOM / MESCOM",
        central_scheme="PM Surya Ghar: Muft Bijli Yojana (Up to Rs 78,000 DBT)",
        central_subsidy_max_inr=78000.0,
        state_topup_subsidy_inr=0.0,
        state_scheme_name="KREDL Soura Belaku & BESCOM Rooftop Solar Policy",
        net_metering_policy="Bidirectional net metering allowed up to 100% of sanctioned contract demand.",
        eligibility_requirements=[
            "Active residential electricity connection with BESCOM/HESCOM/MESCOM/CESC",
            "Grid-connected rooftop PV using ALMM-listed DCR solar modules",
            "Sanctioned load >= proposed solar AC capacity (or load enhancement applied)",
            "No prior MNRE residential subsidy availed on the same meter",
        ],
        commercial_incentive="Section 32 40% Accelerated Depreciation + Green Energy Open Access.",
        verification_note="Verify current KERC/BESCOM sanctioned-load slab order before financial close.",
    ),
    "maharashtra-msedcl": GovtSchemeInfo(
        key="maharashtra-msedcl",
        state="Maharashtra",
        discom="MSEDCL / Adani Electricity / Tata Power",
        central_scheme="PM Surya Ghar: Muft Bijli Yojana (Up to Rs 78,000 DBT)",
        central_subsidy_max_inr=78000.0,
        state_topup_subsidy_inr=0.0,
        state_scheme_name="MEDA Maharashtra Rooftop Solar & Net Metering",
        net_metering_policy="MERC net-metering / gross-metering framework depending on sanctioned load.",
        eligibility_requirements=[
            "Active residential DISCOM connection in Maharashtra",
            "ALMM-listed DCR modules installed by empanelled vendor",
            "No prior MNRE residential subsidy availed on this meter",
        ],
        commercial_incentive="Section 32 40% Accelerated Depreciation.",
        verification_note="Confirm MERC net-metering threshold rules for commercial connections.",
    ),
    "india-general": GovtSchemeInfo(
        key="india-general",
        state="India",
        discom="State DISCOM (Verification Required)",
        central_scheme="PM Surya Ghar: Muft Bijli Yojana (Up to Rs 78,000 DBT)",
        central_subsidy_max_inr=78000.0,
        state_topup_subsidy_inr=0.0,
        state_scheme_name="Central MNRE National Portal Scheme (Check State Top-Up)",
        net_metering_policy="Subject to respective SERC / DISCOM net-metering regulations.",
        eligibility_requirements=[
            "Active residential grid-connected electricity service",
            "ALMM-listed DCR solar modules & empanelled installer",
            "Sanctioned load compatibility with DISCOM feasibility",
        ],
        commercial_incentive="Section 32 40% Accelerated Depreciation for eligible business entities.",
        verification_note="Identify exact DISCOM / state to confirm applicable net-metering and state incentives.",
    ),
}


def resolve_govt_scheme(provider: Optional[str] = None, location_key: Optional[str] = None) -> GovtSchemeInfo:
    prov = (provider or "").lower()
    loc = (location_key or "").lower()
    if any(k in prov for k in ("bescom", "hescom", "mescom")) or "bangalore" in loc or "karnataka" in loc:
        return DISCOM_GOVT_SCHEMES["karnataka-bescom"]
    if any(k in prov for k in ("msedcl", "mahavitaran", "adani", "tata power")) or "maharashtra" in loc:
        return DISCOM_GOVT_SCHEMES["maharashtra-msedcl"]
    if any(k in prov for k in ("tangedco", "tnpdcl", "tneb")) or "tamil" in loc or "chennai" in loc or "coimbatore" in loc:
        return DISCOM_GOVT_SCHEMES["tamilnadu-tangedco"]
    return DISCOM_GOVT_SCHEMES["india-general"]


class PricingConfig(BaseModel):
    system_type: SystemType = "on_grid"
    panel_wattage_wp: int = Field(default=550, ge=300, le=750)
    panel_cost_per_wp_inr: float = 29.0

    inverter_base_cost_inr: Dict[SystemType, float] = {
        "on_grid": 14000.0,
        "off_grid": 20000.0,
        "hybrid": 32000.0,
    }
    inverter_cost_per_kw_inr: Dict[SystemType, float] = {
        "on_grid": 9500.0,
        "off_grid": 13500.0,
        "hybrid": 18000.0,
    }

    battery_kwh_per_kw: Dict[SystemType, float] = {
        "on_grid": 0.0,
        "off_grid": 2.4,
        "hybrid": 1.6,
    }
    battery_cost_per_kwh_inr: float = 16500.0

    mounting_structure_per_kw_inr: float = 4800.0
    dc_cable_per_meter_inr: float = 95.0
    ac_cable_per_meter_inr: float = 135.0
    dcdb_cost_by_kw_inr: Dict[int, float] = {
        1: 3200.0,
        2: 3600.0,
        3: 4200.0,
        4: 4800.0,
        5: 5500.0,
    }
    acdb_cost_by_kw_inr: Dict[int, float] = {
        1: 3400.0,
        2: 3800.0,
        3: 4500.0,
        4: 5200.0,
        5: 5800.0,
    }
    earthing_kit_unit_cost_inr: float = 2800.0
    lightning_arrester_unit_cost_inr: float = 4500.0
    mc4_connector_pair_cost_inr: float = 240.0

    installation_base_inr: float = 6500.0
    installation_per_kw_inr: float = 3500.0
    net_metering_approval_inr: float = 5500.0

    composite_gst_pct: float = 8.9


class SubsidyEligibilityInput(BaseModel):
    apply_subsidy: bool = False
    is_residential_domestic: bool = False
    is_grid_connected_on_grid: bool = False
    uses_dcr_modules: bool = False
    not_previously_availed: bool = False


class SubsidyResult(BaseModel):
    eligible: bool
    subsidy_amount_inr: float
    scheme_name: str
    reason: str


def evaluate_pm_surya_ghar_subsidy(
    capacity_kw: int,
    system_type: SystemType,
    tariff_category: str,
    eligibility: SubsidyEligibilityInput,
) -> SubsidyResult:
    """
    Evaluate central PM Surya Ghar subsidy ONLY if all eligibility checks are verified.
    Never deduct automatically without verified eligibility.
    """
    if not eligibility.apply_subsidy:
        return SubsidyResult(
            eligible=False,
            subsidy_amount_inr=0.0,
            scheme_name="PM Surya Ghar: Muft Bijli Yojana",
            reason="Subsidy not deducted. Eligible residential on-grid consumers may separately qualify after scheme verification.",
        )

    is_domestic = "domestic" in (tariff_category or "").lower()
    if not (
        is_domestic
        and eligibility.is_residential_domestic
        and system_type == "on_grid"
        and eligibility.is_grid_connected_on_grid
        and eligibility.uses_dcr_modules
        and eligibility.not_previously_availed
    ):
        return SubsidyResult(
            eligible=False,
            subsidy_amount_inr=0.0,
            scheme_name="PM Surya Ghar: Muft Bijli Yojana",
            reason=(
                "Subsidy eligibility criteria not met (requires verified residential domestic connection, "
                "on-grid system, ALMM/DCR modules, and no prior MNRE residential subsidy)."
            ),
        )

    if capacity_kw <= 2:
        subsidy = capacity_kw * 30000.0
    else:
        subsidy = min(78000.0, 2 * 30000.0 + (capacity_kw - 2) * 18000.0)

    return SubsidyResult(
        eligible=True,
        subsidy_amount_inr=subsidy,
        scheme_name="PM Surya Ghar: Muft Bijli Yojana",
        reason=f"Indicative central DBT subsidy of Rs {int(subsidy):,} subject to portal approval and DISCOM inspection.",
    )


def get_panel_spec(panel_id: Optional[str] = None, wattage_wp: Optional[int] = None) -> PanelModuleSpec:
    if panel_id and panel_id in SOLARIQ_PANEL_CATALOG:
        return SOLARIQ_PANEL_CATALOG[panel_id]  # type: ignore[index]
    if wattage_wp:
        for spec in SOLARIQ_PANEL_CATALOG.values():
            if spec.wattage_wp == wattage_wp:
                return spec
    return SOLARIQ_PANEL_CATALOG["rigid-topcon"]


def get_pricing_config(
    system_type: SystemType = "on_grid",
    panel_wattage_wp: int = 550,
    panel_tech_id: Optional[str] = None,
) -> PricingConfig:
    if panel_tech_id and panel_tech_id in SOLARIQ_PANEL_CATALOG:
        spec = SOLARIQ_PANEL_CATALOG[panel_tech_id]  # type: ignore[index]
        return PricingConfig(
            system_type=system_type,
            panel_wattage_wp=spec.wattage_wp,
            panel_cost_per_wp_inr=spec.default_cost_per_wp_inr,
        )
    return PricingConfig(system_type=system_type, panel_wattage_wp=panel_wattage_wp)
