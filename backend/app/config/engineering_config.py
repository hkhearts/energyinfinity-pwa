"""Configurable Indian solar engineering standards, inverter/module electrical reference data, and unit rates.

All electrical datasheet parameters are clearly marked as illustrative reference profiles
pending confirmation against the selected manufacturer's certified datasheet.
Never hardcode invented standard clause numbers or claim compliance without engineer review.
"""

from typing import Dict, List, Literal
from pydantic import BaseModel

from app.config.pricing_config import PanelTechnologyId


class StandardReference(BaseModel):
    code: str
    title: str
    discipline: Literal["electrical", "structural", "safety", "grid"]
    note: str


# Configurable standards registry (no fabricated clause numbers)
ENGINEERING_STANDARDS: List[StandardReference] = [
    StandardReference(
        code="IS 875 (Part 1, 2 & 3)",
        title="Code of Practice for Design Loads (Dead, Imposed & Wind Loads)",
        discipline="structural",
        note="Applicable for preliminary rooftop dead and wind load assessment when site wind parameters are confirmed.",
    ),
    StandardReference(
        code="IS 800 / IS 456",
        title="Steel & Reinforced Concrete Design Reference",
        discipline="structural",
        note="For PE-level verification of mounting members and host RCC slab capacity.",
    ),
    StandardReference(
        code="IS 732",
        title="Code of Practice for Electrical Wiring Installations",
        discipline="electrical",
        note="Reference for AC/DC cable routing, conduit protection, and distribution boards.",
    ),
    StandardReference(
        code="IS 3043",
        title="Code of Practice for Earthing",
        discipline="safety",
        note="Reference for chemical earthing electrodes, bonding conductors, and earth pit spacing.",
    ),
    StandardReference(
        code="IEC 62548 / IS 16797",
        title="Photovoltaic Array Design Requirements",
        discipline="electrical",
        note="Reference for string sizing, DC protection, isolation, and overcurrent coordination.",
    ),
    StandardReference(
        code="IEC 62446",
        title="PV Systems — Testing, Documentation & Maintenance",
        discipline="electrical",
        note="Reference for SLD, string layout, labels, and commissioning documentation.",
    ),
    StandardReference(
        code="IEC 62305",
        title="Protection Against Lightning",
        discipline="safety",
        note="Formal lightning risk assessment required before finalizing arrester design.",
    ),
    StandardReference(
        code="CEA Technical Standards (Distributed Generation)",
        title="Connectivity & Safety Regulations for Grid-Connected Rooftop PV",
        discipline="grid",
        note="Anti-islanding, bidirectional metering, and utility interconnection subject to state SERC/DISCOM approval.",
    ),
]


class ModuleElectricalRef(BaseModel):
    panel_tech_id: PanelTechnologyId
    manufacturer_label: str
    model_label: str
    technology_label: str
    voc_v: float
    vmp_v: float
    isc_a: float
    imp_a: float
    temp_coeff_voc_pct_per_c: float
    max_system_voltage_v: int = 1500
    is_illustrative_reference: bool = True


# Linked strictly to existing SOLARIQ_PANEL_CATALOG keys
MODULE_ELECTRICAL_REFS: Dict[PanelTechnologyId, ModuleElectricalRef] = {
    "rigid-topcon": ModuleElectricalRef(
        panel_tech_id="rigid-topcon",
        manufacturer_label="Tier-1 (Brand TBD — Confirm Datasheet)",
        model_label="N-Type TOPCon 550 Wp (Ref. Profile)",
        technology_label="N-Type TOPCon Bifacial",
        voc_v=49.9,
        vmp_v=41.8,
        isc_a=13.95,
        imp_a=13.16,
        temp_coeff_voc_pct_per_c=-0.25,
    ),
    "flexible-cigs": ModuleElectricalRef(
        panel_tech_id="flexible-cigs",
        manufacturer_label="Solar Paai / CIGS (Brand TBD — Confirm Datasheet)",
        model_label="Flexible CIGS 380 Wp (Ref. Profile)",
        technology_label="Thin-Film Flexible CIGS",
        voc_v=58.2,
        vmp_v=46.5,
        isc_a=8.75,
        imp_a=8.18,
        temp_coeff_voc_pct_per_c=-0.28,
    ),
    "mono-perc": ModuleElectricalRef(
        panel_tech_id="mono-perc",
        manufacturer_label="Tier-1 (Brand TBD — Confirm Datasheet)",
        model_label="Mono PERC Half-Cut 540 Wp (Ref. Profile)",
        technology_label="Mono PERC Half-Cut",
        voc_v=49.5,
        vmp_v=41.6,
        isc_a=13.85,
        imp_a=12.98,
        temp_coeff_voc_pct_per_c=-0.27,
    ),
    "bifacial-hjt": ModuleElectricalRef(
        panel_tech_id="bifacial-hjt",
        manufacturer_label="Tier-1 (Brand TBD — Confirm Datasheet)",
        model_label="HJT Bifacial 580 Wp (Ref. Profile)",
        technology_label="Heterojunction (HJT)",
        voc_v=51.8,
        vmp_v=43.5,
        isc_a=14.10,
        imp_a=13.34,
        temp_coeff_voc_pct_per_c=-0.24,
    ),
}


class InverterElectricalSpec(BaseModel):
    ac_rating_kw: float
    model_label: str
    phase: Literal["1-Phase", "3-Phase"]
    nominal_ac_voltage_v: int
    max_dc_voltage_v: float
    mppt_min_v: float
    mppt_max_v: float
    startup_voltage_v: float
    mppt_count: int
    max_input_current_per_mppt_a: float
    max_isc_per_mppt_a: float
    efficiency_pct: float
    is_illustrative_reference: bool = True


INVERTER_CATALOG: List[InverterElectricalSpec] = [
    InverterElectricalSpec(
        ac_rating_kw=1.0,
        model_label="1.0 kW String Inverter (Ref. Profile)",
        phase="1-Phase",
        nominal_ac_voltage_v=230,
        max_dc_voltage_v=500.0,
        mppt_min_v=60.0,
        mppt_max_v=450.0,
        startup_voltage_v=70.0,
        mppt_count=1,
        max_input_current_per_mppt_a=16.0,
        max_isc_per_mppt_a=20.0,
        efficiency_pct=97.0,
    ),
    InverterElectricalSpec(
        ac_rating_kw=2.0,
        model_label="2.0 kW String Inverter (Ref. Profile)",
        phase="1-Phase",
        nominal_ac_voltage_v=230,
        max_dc_voltage_v=550.0,
        mppt_min_v=80.0,
        mppt_max_v=500.0,
        startup_voltage_v=90.0,
        mppt_count=1,
        max_input_current_per_mppt_a=16.0,
        max_isc_per_mppt_a=20.0,
        efficiency_pct=97.2,
    ),
    InverterElectricalSpec(
        ac_rating_kw=3.0,
        model_label="3.0 kW Dual/Single-MPPT String Inverter (Ref. Profile)",
        phase="1-Phase",
        nominal_ac_voltage_v=230,
        max_dc_voltage_v=600.0,
        mppt_min_v=80.0,
        mppt_max_v=550.0,
        startup_voltage_v=100.0,
        mppt_count=1,
        max_input_current_per_mppt_a=16.0,
        max_isc_per_mppt_a=22.0,
        efficiency_pct=97.5,
    ),
    InverterElectricalSpec(
        ac_rating_kw=4.0,
        model_label="4.0 kW Dual-MPPT String Inverter (Ref. Profile)",
        phase="1-Phase",
        nominal_ac_voltage_v=230,
        max_dc_voltage_v=600.0,
        mppt_min_v=90.0,
        mppt_max_v=550.0,
        startup_voltage_v=100.0,
        mppt_count=2,
        max_input_current_per_mppt_a=16.0,
        max_isc_per_mppt_a=22.0,
        efficiency_pct=97.6,
    ),
    InverterElectricalSpec(
        ac_rating_kw=5.0,
        model_label="5.0 kW Dual-MPPT String Inverter (Ref. Profile)",
        phase="1-Phase",
        nominal_ac_voltage_v=230,
        max_dc_voltage_v=600.0,
        mppt_min_v=90.0,
        mppt_max_v=550.0,
        startup_voltage_v=100.0,
        mppt_count=2,
        max_input_current_per_mppt_a=16.0,
        max_isc_per_mppt_a=22.0,
        efficiency_pct=97.8,
    ),
    InverterElectricalSpec(
        ac_rating_kw=8.0,
        model_label="8.0 kW 3-Phase Dual-MPPT String Inverter (Ref. Profile)",
        phase="3-Phase",
        nominal_ac_voltage_v=415,
        max_dc_voltage_v=1000.0,
        mppt_min_v=160.0,
        mppt_max_v=850.0,
        startup_voltage_v=180.0,
        mppt_count=2,
        max_input_current_per_mppt_a=18.0,
        max_isc_per_mppt_a=24.0,
        efficiency_pct=98.1,
    ),
    InverterElectricalSpec(
        ac_rating_kw=10.0,
        model_label="10.0 kW 3-Phase Dual-MPPT String Inverter (Ref. Profile)",
        phase="3-Phase",
        nominal_ac_voltage_v=415,
        max_dc_voltage_v=1000.0,
        mppt_min_v=160.0,
        mppt_max_v=850.0,
        startup_voltage_v=180.0,
        mppt_count=2,
        max_input_current_per_mppt_a=22.0,
        max_isc_per_mppt_a=28.0,
        efficiency_pct=98.2,
    ),
    InverterElectricalSpec(
        ac_rating_kw=15.0,
        model_label="15.0 kW 3-Phase Dual-MPPT String Inverter (Ref. Profile)",
        phase="3-Phase",
        nominal_ac_voltage_v=415,
        max_dc_voltage_v=1000.0,
        mppt_min_v=200.0,
        mppt_max_v=850.0,
        startup_voltage_v=200.0,
        mppt_count=2,
        max_input_current_per_mppt_a=28.0,
        max_isc_per_mppt_a=36.0,
        efficiency_pct=98.4,
    ),
    InverterElectricalSpec(
        ac_rating_kw=20.0,
        model_label="20.0 kW 3-Phase Multi-MPPT String Inverter (Ref. Profile)",
        phase="3-Phase",
        nominal_ac_voltage_v=415,
        max_dc_voltage_v=1100.0,
        mppt_min_v=200.0,
        mppt_max_v=1000.0,
        startup_voltage_v=200.0,
        mppt_count=3,
        max_input_current_per_mppt_a=28.0,
        max_isc_per_mppt_a=36.0,
        efficiency_pct=98.5,
    ),
]


# Indicative sub-component unit rates used exclusively when expanding PricingConfig totals
# into itemized engineering BOQ lines (all labeled indicative estimates).
ENGINEERING_UNIT_RATES_INR = {
    "rail_per_m": 210.0,
    "leg_column_per_nos": 650.0,
    "mid_clamp_per_nos": 55.0,
    "end_clamp_per_nos": 65.0,
    "anchor_fastener_per_nos": 95.0,
    "conduit_per_m": 65.0,
    "cable_tray_per_m": 240.0,
    "junction_box_per_nos": 780.0,
    "monitoring_gateway_lot": 2800.0,
    "danger_labels_signage_set": 950.0,
    "waterproofing_per_anchor": 140.0,
    "transport_handling_base": 2500.0,
    "transport_per_kw": 650.0,
    "commissioning_testing_lot": 2200.0,
    "earth_pit_chamber_per_nos": 850.0,
    "bonding_strip_per_m": 120.0,
}

# IS 875 Part 3 indicative basic wind speeds by major Indian zones (m/s) — MUST be confirmed by site location
BASIC_WIND_SPEED_REF_MS = {
    "chennai": 50.0,
    "coastal_tn": 50.0,
    "tamil-nadu": 39.0,
    "coimbatore-madurai": 39.0,
    "karnataka-bescom": 33.0,
    "maharashtra-msedcl": 39.0,
    "india-general": 39.0,
}

# Copper resistivity ohm*mm^2/m at ~70C operating temp for voltage drop check
COPPER_RESISTIVITY_70C = 0.0216


def select_inverter_for_dc_kwp(dc_kwp: float, preferred_ac_kw: float | None = None) -> InverterElectricalSpec:
    """Choose the smallest suitable inverter targeting DC/AC ratio ~0.95 - 1.25."""
    if preferred_ac_kw:
        for inv in INVERTER_CATALOG:
            if inv.ac_rating_kw >= preferred_ac_kw:
                return inv
    target_ac = max(1.0, dc_kwp / 1.15)
    for inv in INVERTER_CATALOG:
        if inv.ac_rating_kw >= target_ac:
            return inv
    return INVERTER_CATALOG[-1]
