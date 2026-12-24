"""Configurable Bill of Quantities (BOQ) and indicative installation cost engine."""

import math
from typing import List, Optional

from app.config.pricing_config import PricingConfig, SystemType, get_pricing_config
from app.schemas.solar import BoqItem, BoqSummary


def generate_solar_boq(
    capacity_kw: int,
    panel_wattage_wp: int = 550,
    inverter_capacity_kw: Optional[float] = None,
    system_type: SystemType = "on_grid",
    include_optional_items: bool = True,
    pricing: Optional[PricingConfig] = None,
) -> BoqSummary:
    """
    Generate a transparent, component-level BOQ for 1 kW - 5 kW systems.
    - Default on_grid configuration NEVER includes battery costs.
    - Clearly distinguishes DC panel capacity (kWp) from Inverter AC capacity (kW).
    """
    cfg = pricing or get_pricing_config(system_type=system_type, panel_wattage_wp=panel_wattage_wp)
    panel_wp = cfg.panel_wattage_wp
    panel_count = math.ceil((capacity_kw * 1000) / panel_wp)
    dc_capacity_kwp = round((panel_count * panel_wp) / 1000.0, 2)
    ac_inverter_kw = float(inverter_capacity_kw or capacity_kw)

    items: List[BoqItem] = []

    # 1. Solar Panels
    panel_unit_cost = round(panel_wp * cfg.panel_cost_per_wp_inr, 2)
    items.append(
        BoqItem(
            component_key="solar_panels",
            component_name="Solar Panels",
            specification=f"{panel_wp} Wp Mono PERC / TOPCon PV Module (Total {dc_capacity_kwp:.2f} kWp DC)",
            quantity=panel_count,
            unit="Nos",
            unit_cost_inr=panel_unit_cost,
            total_cost_inr=round(panel_count * panel_unit_cost, 2),
            is_optional=False,
        )
    )

    # 2. Solar Inverter
    inv_label_map = {
        "on_grid": "Grid-Tie String Solar Inverter (MPPT, Anti-Islanding)",
        "off_grid": "Off-Grid Solar PCU / Inverter with Charge Controller",
        "hybrid": "Hybrid Bi-Directional Solar Inverter (Grid + Battery)",
    }
    inverter_cost = round(
        cfg.inverter_base_cost_inr[system_type] + cfg.inverter_cost_per_kw_inr[system_type] * ac_inverter_kw,
        2,
    )
    items.append(
        BoqItem(
            component_key="solar_inverter",
            component_name="Solar Inverter",
            specification=f"{ac_inverter_kw:.1f} kW AC {inv_label_map[system_type]}",
            quantity=1,
            unit="Set",
            unit_cost_inr=inverter_cost,
            total_cost_inr=inverter_cost,
            is_optional=False,
        )
    )

    # Battery storage ONLY for off-grid or hybrid (never on-grid)
    battery_kwh = cfg.battery_kwh_per_kw[system_type] * capacity_kw
    if system_type != "on_grid" and battery_kwh > 0:
        battery_kwh_rounded = round(battery_kwh, 1)
        items.append(
            BoqItem(
                component_key="battery_bank",
                component_name="Battery Storage Bank",
                specification=f"{battery_kwh_rounded:.1f} kWh LiFePO4 / Solar Storage Bank",
                quantity=battery_kwh_rounded,
                unit="kWh",
                unit_cost_inr=cfg.battery_cost_per_kwh_inr,
                total_cost_inr=round(battery_kwh_rounded * cfg.battery_cost_per_kwh_inr, 2),
                is_optional=False,
            )
        )

    # 3. Mounting Structure
    items.append(
        BoqItem(
            component_key="mounting_structure",
            component_name="Mounting Structure",
            specification="Hot-Dip Galvanized / Anodized Aluminum Elevated Rooftop Structure",
            quantity=capacity_kw,
            unit="kW",
            unit_cost_inr=cfg.mounting_structure_per_kw_inr,
            total_cost_inr=round(capacity_kw * cfg.mounting_structure_per_kw_inr, 2),
            is_optional=False,
        )
    )

    # 4. DC Cables
    dc_cable_meters = 15 + capacity_kw * 8
    items.append(
        BoqItem(
            component_key="dc_cables",
            component_name="DC Cables",
            specification="4 sq.mm UV-Resistant TUV-Certified Solar DC Cable (Red/Black)",
            quantity=dc_cable_meters,
            unit="Meters",
            unit_cost_inr=cfg.dc_cable_per_meter_inr,
            total_cost_inr=round(dc_cable_meters * cfg.dc_cable_per_meter_inr, 2),
            is_optional=False,
        )
    )

    # 5. AC Cables
    ac_cable_meters = 10 + capacity_kw * 4
    ac_gauge = "4 sq.mm" if capacity_kw <= 3 else "6 sq.mm"
    items.append(
        BoqItem(
            component_key="ac_cables",
            component_name="AC Cables",
            specification=f"{ac_gauge} Armored/FR Copper AC Power Cable (Inverter to DB)",
            quantity=ac_cable_meters,
            unit="Meters",
            unit_cost_inr=cfg.ac_cable_per_meter_inr,
            total_cost_inr=round(ac_cable_meters * cfg.ac_cable_per_meter_inr, 2),
            is_optional=False,
        )
    )

    # 6. DCDB
    dcdb_cost = cfg.dcdb_cost_by_kw_inr.get(capacity_kw, 3200.0 + capacity_kw * 550.0)
    items.append(
        BoqItem(
            component_key="dcdb",
            component_name="DCDB",
            specification="DC Distribution Box with Type-2 DC SPD & DC Isolator/Fuses",
            quantity=1,
            unit="Unit",
            unit_cost_inr=dcdb_cost,
            total_cost_inr=dcdb_cost,
            is_optional=False,
        )
    )

    # 7. ACDB
    acdb_cost = cfg.acdb_cost_by_kw_inr.get(capacity_kw, 3400.0 + capacity_kw * 580.0)
    items.append(
        BoqItem(
            component_key="acdb",
            component_name="ACDB",
            specification="AC Distribution Box with MCB, Type-2 AC SPD & RCCB Protection",
            quantity=1,
            unit="Unit",
            unit_cost_inr=acdb_cost,
            total_cost_inr=acdb_cost,
            is_optional=False,
        )
    )

    # 8. Earthing
    earthing_qty = 2 if capacity_kw <= 2 else 3
    items.append(
        BoqItem(
            component_key="earthing",
            component_name="Earthing",
            specification="Copper-Bonded Chemical Earthing Electrodes & Earthing Strip/Cable",
            quantity=earthing_qty,
            unit="Sets",
            unit_cost_inr=cfg.earthing_kit_unit_cost_inr,
            total_cost_inr=round(earthing_qty * cfg.earthing_kit_unit_cost_inr, 2),
            is_optional=False,
        )
    )

    # 9. Lightning Protection (marked optional for 1-2 kW low-rise roofs, standard/recommended for >=3 kW)
    la_optional = capacity_kw <= 2
    if include_optional_items or not la_optional:
        items.append(
            BoqItem(
                component_key="lightning_protection",
                component_name="Lightning Protection",
                specification="Conventional / ESE Rooftop Lightning Arrester with Down-Conductor",
                quantity=1,
                unit="Set",
                unit_cost_inr=cfg.lightning_arrester_unit_cost_inr,
                total_cost_inr=cfg.lightning_arrester_unit_cost_inr,
                is_optional=la_optional,
                notes="Optional for small 1-2 kW low-rise roofs; recommended for exposed rooftops." if la_optional else None,
            )
        )

    # 10. Connectors
    connector_pairs = panel_count + 2
    items.append(
        BoqItem(
            component_key="connectors",
            component_name="Connectors",
            specification="IP68 MC4 Solar Connectors, Cable Glands, Lugs & UV Ties",
            quantity=connector_pairs,
            unit="Pairs",
            unit_cost_inr=cfg.mc4_connector_pair_cost_inr,
            total_cost_inr=round(connector_pairs * cfg.mc4_connector_pair_cost_inr, 2),
            is_optional=False,
        )
    )

    # 11. Installation
    install_cost = round(cfg.installation_base_inr + cfg.installation_per_kw_inr * capacity_kw, 2)
    items.append(
        BoqItem(
            component_key="installation",
            component_name="Installation",
            specification="Site Engineering, Mechanical Mounting, DC/AC Wiring & Testing/Commissioning",
            quantity=1,
            unit="Job",
            unit_cost_inr=install_cost,
            total_cost_inr=install_cost,
            is_optional=False,
        )
    )

    # 12. Net Metering (applicable for on_grid and hybrid; optional/not applicable for off_grid)
    if system_type != "off_grid":
        items.append(
            BoqItem(
                component_key="net_metering",
                component_name="Net Metering",
                specification="Bidirectional Meter Supply/Calibration & DISCOM Feasibility/Approval Coordination",
                quantity=1,
                unit="Application",
                unit_cost_inr=cfg.net_metering_approval_inr,
                total_cost_inr=cfg.net_metering_approval_inr,
                is_optional=False,
                notes="Subject to local DISCOM (e.g. TANGEDCO) net-metering/net-feed-in statutory fees.",
            )
        )
    elif include_optional_items:
        items.append(
            BoqItem(
                component_key="net_metering",
                component_name="Net Metering",
                specification="Not required for standalone Off-Grid systems (grid-isolation setup)",
                quantity=0,
                unit="Application",
                unit_cost_inr=0.0,
                total_cost_inr=0.0,
                is_optional=True,
                notes="Excluded from standalone off-grid scope.",
            )
        )

    core_subtotal = round(sum(i.total_cost_inr for i in items if not i.is_optional), 2)
    optional_subtotal = round(sum(i.total_cost_inr for i in items if i.is_optional), 2)
    pre_tax_total = round(core_subtotal + optional_subtotal, 2)
    gst_amount = round(pre_tax_total * (cfg.composite_gst_pct / 100.0), 2)
    total_estimated_cost = round(pre_tax_total + gst_amount, 2)

    return BoqSummary(
        selected_capacity_kw=capacity_kw,
        dc_capacity_kwp=dc_capacity_kwp,
        inverter_capacity_kw=ac_inverter_kw,
        panel_wattage_wp=panel_wp,
        panel_count=panel_count,
        system_type=system_type,
        items=items,
        core_subtotal_inr=core_subtotal,
        optional_subtotal_inr=optional_subtotal,
        pre_tax_total_inr=pre_tax_total,
        gst_rate_pct=cfg.composite_gst_pct,
        gst_amount_inr=gst_amount,
        total_estimated_cost_inr=total_estimated_cost,
        pricing_disclaimer=(
            "All prices are indicative planning estimates excluding site-specific civil/elevated-structure extras "
            "and statutory DISCOM load-enhancement fees. Taxes shown separately using composite solar GST rate."
        ),
    )
