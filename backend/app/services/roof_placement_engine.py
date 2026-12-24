"""Parametric 3D rooftop & exterior facade solar placement engine powered by Shapely."""

import math
from typing import Dict, List, Literal, Optional, Tuple

from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

from app.config.pricing_config import (
    PanelModuleSpec,
    get_panel_spec,
    get_pricing_config,
    resolve_govt_scheme,
)
from app.config.solar_config import SolarGenerationConfig, get_financial_config, get_solar_config
from app.schemas.cad import (
    BuildingPlanModel,
    CadPlacementRequest,
    CadPlacementResponse,
    CapacityLayoutOption,
    FacadeSolarResult,
    FacadeSurface,
    PlacedSolarPanel3D,
    Point2D,
    RoofRegion,
    RoofRegionAnalysis,
    StructuralElement,
)
from app.services.boq_engine import generate_solar_boq
from app.services.solar_engine import calculate_effective_daily_generation


def _to_shapely_poly(pts: List[Point2D]) -> Optional[Polygon]:
    if len(pts) < 3:
        return None
    poly = Polygon([(p.x, p.y) for p in pts])
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.is_empty or poly.area < 0.05:
        return None
    if poly.geom_type == "MultiPolygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    return poly


def _extract_polygon_rings(geom) -> List[List[Point2D]]:
    if geom.is_empty:
        return []
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms) if geom.geom_type == "MultiPolygon" else []
    out: List[List[Point2D]] = []
    for p in polys:
        if p.area < 0.5:
            continue
        coords = list(p.exterior.coords)[:-1]
        if len(coords) >= 3:
            out.append([Point2D(x=round(x, 3), y=round(y, 3)) for x, y in coords])
    return out


def _compute_row_pitch(
    panel_tilted_dim_m: float,
    tilt_deg: float,
    roof_type: str,
    solar_cfg: SolarGenerationConfig,
    custom_row_spacing_m: Optional[float],
) -> Tuple[float, float]:
    """
    Compute (projected_depth_m, row_pitch_m) accounting for tilt projection and inter-row shading.
    """
    if roof_type == "sloped":
        proj_depth = panel_tilted_dim_m
        gap = custom_row_spacing_m if custom_row_spacing_m is not None else solar_cfg.inter_panel_gap_m + 0.04
        return proj_depth, round(proj_depth + gap, 4)

    rad_tilt = math.radians(max(0.0, min(45.0, tilt_deg)))
    proj_depth = panel_tilted_dim_m * math.cos(rad_tilt)
    rise = panel_tilted_dim_m * math.sin(rad_tilt)
    sun_rad = math.radians(solar_cfg.min_sun_altitude_shading_deg)
    shadow_gap = (rise / math.tan(sun_rad)) if tilt_deg > 1.0 else 0.0
    min_gap = max(solar_cfg.inter_panel_gap_m, shadow_gap)
    gap = max(min_gap, custom_row_spacing_m) if custom_row_spacing_m is not None else min_gap
    return round(proj_depth, 4), round(proj_depth + gap, 4)


def _pack_panels_in_usable_geom(
    usable_geom,
    region: RoofRegion,
    module: PanelModuleSpec,
    orientation: Literal["portrait", "landscape"],
    tilt_deg: float,
    solar_cfg: SolarGenerationConfig,
    custom_row_spacing_m: Optional[float],
) -> Tuple[List[PlacedSolarPanel3D], float]:
    """
    Pack physically dimensioned solar modules strictly inside `usable_geom` (no wall/edge/obstacle intersections).
    """
    if usable_geom.is_empty:
        return [], 0.0

    # In portrait: width along X = module.width_m, tilted length along Y = module.length_m
    # In landscape: width along X = module.length_m, tilted length along Y = module.width_m
    if orientation == "portrait":
        px_w = module.width_m
        tilted_dim = module.length_m
    else:
        px_w = module.length_m
        tilted_dim = module.width_m

    eff_tilt = region.slope_deg if region.roof_type == "sloped" and region.slope_deg > 0 else tilt_deg
    proj_depth, row_pitch = _compute_row_pitch(
        panel_tilted_dim_m=tilted_dim,
        tilt_deg=eff_tilt,
        roof_type=region.roof_type,
        solar_cfg=solar_cfg,
        custom_row_spacing_m=custom_row_spacing_m,
    )
    col_pitch = px_w + solar_cfg.inter_panel_gap_m

    minx, miny, maxx, maxy = usable_geom.bounds
    placed: List[PlacedSolarPanel3D] = []

    row_idx = 0
    y_cursor = miny
    while y_cursor + proj_depth <= maxy + 1e-6:
        # Insert a maintenance walkway every 4 rows on deep roofs
        if row_idx > 0 and row_idx % 4 == 0 and (maxy - miny) > 10.0:
            y_cursor += solar_cfg.maintenance_aisle_m
            if y_cursor + proj_depth > maxy + 1e-6:
                break

        col_idx = 0
        x_cursor = minx
        row_had_panel = False
        while x_cursor + px_w <= maxx + 1e-6:
            candidate = box(x_cursor, y_cursor, x_cursor + px_w, y_cursor + proj_depth)
            if usable_geom.contains(candidate):
                cx = round(x_cursor + px_w / 2.0, 3)
                cz = round(y_cursor + proj_depth / 2.0, 3)
                # Center height slightly above roof slab for mounting rails
                mount_clearance_z = 0.14 + (tilted_dim * math.sin(math.radians(eff_tilt))) / 2.0
                cy = round(region.elevation_m + mount_clearance_z, 3)

                placed.append(
                    PlacedSolarPanel3D(
                        id=f"{region.id}-p-{len(placed) + 1}",
                        surface_kind="rooftop",
                        surface_id=region.id,
                        center_x_m=cx,
                        center_y_m=cy,
                        center_z_m=cz,
                        width_m=round(px_w, 3),
                        length_m=round(tilted_dim, 3),
                        thickness_m=module.thickness_m,
                        tilt_deg=round(eff_tilt, 1),
                        azimuth_deg=round(region.azimuth_deg, 1),
                        orientation=orientation,
                        wattage_wp=module.wattage_wp,
                        row_index=row_idx,
                        col_index=col_idx,
                    )
                )
                row_had_panel = True
                col_idx += 1
                x_cursor += col_pitch
            else:
                # Advance smoothly by 0.25m to discover clear pockets around obstacles
                x_cursor += 0.25

        if row_had_panel:
            row_idx += 1
            y_cursor += row_pitch
        else:
            y_cursor += 0.25

    return placed, row_pitch


def _analyze_and_place_facades(
    facades: List[FacadeSurface],
    module: PanelModuleSpec,
    solar_cfg: SolarGenerationConfig,
    daily_gen_base: float,
) -> List[FacadeSolarResult]:
    """
    Analyze exterior wall surfaces (excluding windows, doors, balconies) and place
    vertical facade-mounted solar modules strictly within unobstructed wall regions.
    """
    results: List[FacadeSolarResult] = []
    # Vertical facade panel: typically landscape or portrait mounted flush on wall
    fw = module.width_m
    fh = module.length_m
    gap = solar_cfg.inter_panel_gap_m + 0.04

    for fac in facades:
        # Determine directional irradiance derating factor
        az = fac.azimuth_deg
        if 135.0 <= az <= 225.0:
            dir_factor = solar_cfg.facade_irradiance_factor_south
        elif (45.0 <= az < 135.0) or (225.0 < az <= 315.0):
            dir_factor = solar_cfg.facade_irradiance_factor_east_west
        else:
            dir_factor = solar_cfg.facade_irradiance_factor_north

        wall_poly = box(0.0, 0.0, fac.width_m, fac.height_m)
        clear = solar_cfg.facade_mounting_clearance_m
        usable_wall = wall_poly.buffer(-clear, join_style=2)

        # Exclude windows, doors, balconies along wall local coordinates
        open_boxes = []
        for op in fac.openings:
            obuf = solar_cfg.facade_opening_clearance_m
            ox0 = max(0.0, op.offset_along_wall_m - obuf)
            ox1 = min(fac.width_m, op.offset_along_wall_m + op.width_m + obuf)
            oy0 = max(0.0, op.sill_height_m - obuf)
            oy1 = min(fac.height_m, op.sill_height_m + op.height_m + obuf)
            if ox1 > ox0 and oy1 > oy0:
                open_boxes.append(box(ox0, oy0, ox1, oy1))

        if open_boxes and not usable_wall.is_empty:
            usable_wall = usable_wall.difference(unary_union(open_boxes))

        placed_panels: List[PlacedSolarPanel3D] = []
        if not usable_wall.is_empty and dir_factor >= 0.30:
            # Try both vertical portrait (w=fw, h=fh) and horizontal facade (w=fh, h=fw)
            best_coords: List[Tuple[float, float, float, float, int, int]] = []
            for mod_w, mod_h in ((fw, fh), (fh, fw)):
                cand_coords: List[Tuple[float, float, float, float, int, int]] = []
                bminx, bminy, bmaxx, bmaxy = usable_wall.bounds
                v_cur = bminy
                r_i = 0
                while v_cur + mod_h <= bmaxy + 1e-6:
                    u_cur = bminx
                    c_i = 0
                    had = False
                    while u_cur + mod_w <= bmaxx + 1e-6:
                        pbox = box(u_cur, v_cur, u_cur + mod_w, v_cur + mod_h)
                        if usable_wall.contains(pbox):
                            cand_coords.append((u_cur + mod_w / 2.0, v_cur + mod_h / 2.0, mod_w, mod_h, r_i, c_i))
                            had = True
                            c_i += 1
                            u_cur += mod_w + gap
                        else:
                            u_cur += 0.25
                    if had:
                        r_i += 1
                        v_cur += mod_h + gap
                    else:
                        v_cur += 0.25
                if len(cand_coords) > len(best_coords):
                    best_coords = cand_coords

            # Map wall local (u, v) -> 3D world coordinates
            dx = fac.end.x - fac.start.x
            dy = fac.end.y - fac.start.y
            wlen = max(1e-6, math.hypot(dx, dy))
            ux, uy = dx / wlen, dy / wlen
            # Outward normal for CCW polygon ring: (dy/L, -dx/L)
            nx, ny = dy / wlen, -dx / wlen
            wall_offset = 0.08  # mounting rail standoff from exterior face

            for u_m, v_m, mw, mh, r_i, c_i in best_coords:
                wx = round(fac.start.x + ux * u_m + nx * wall_offset, 3)
                wz = round(fac.start.y + uy * u_m + ny * wall_offset, 3)
                wy = round(v_m, 3)
                placed_panels.append(
                    PlacedSolarPanel3D(
                        id=f"{fac.id}-p-{len(placed_panels) + 1}",
                        surface_kind="facade",
                        surface_id=fac.id,
                        center_x_m=wx,
                        center_y_m=wy,
                        center_z_m=wz,
                        width_m=round(mw, 3),
                        length_m=round(mh, 3),
                        thickness_m=module.thickness_m,
                        tilt_deg=90.0,
                        azimuth_deg=fac.azimuth_deg,
                        orientation="vertical_facade",
                        wattage_wp=module.wattage_wp,
                        row_index=r_i,
                        col_index=c_i,
                    )
                )

        dc_kwp = round((len(placed_panels) * module.wattage_wp) / 1000.0, 2)
        annual_gen = round(dc_kwp * daily_gen_base * dir_factor * 365.0, 1)

        if dir_factor < 0.30:
            status: Literal["feasible", "limited", "unsuitable"] = "unsuitable"
            reason = f"{fac.direction_label} receives low direct vertical irradiance in northern-hemisphere locations."
        elif len(placed_panels) == 0:
            status = "unsuitable"
            reason = "Insufficient uninterrupted clear wall area after excluding openings and mounting clearances."
        elif len(placed_panels) < 3:
            status = "limited"
            reason = f"Fits {len(placed_panels)} vertical module(s); subject to facade structural anchoring and shading check."
        else:
            status = "feasible"
            reason = f"Fits {len(placed_panels)} vertical module(s) ({dc_kwp:.2f} kWp) with ~{int(dir_factor * 100)}% vertical irradiance factor."

        results.append(
            FacadeSolarResult(
                facade_id=fac.id,
                side=fac.side,
                direction_label=fac.direction_label,
                azimuth_deg=fac.azimuth_deg,
                gross_wall_area_sqm=fac.gross_area_sqm,
                excluded_openings_area_sqm=fac.excluded_openings_area_sqm,
                usable_wall_area_sqm=round(float(usable_wall.area), 2) if not usable_wall.is_empty else 0.0,
                panel_count_fitted=len(placed_panels),
                dc_capacity_kwp=dc_kwp,
                estimated_annual_generation_kwh=annual_gen,
                suitability_status=status,
                suitability_reason=reason,
                panels=placed_panels,
            )
        )
    return results


def run_cad_solar_placement(req: CadPlacementRequest) -> CadPlacementResponse:
    """
    Execute complete parametric rooftop + exterior facade placement and integrate
    with existing SolarIQ solar generation, BOQ, tariff, ROI, and government scheme engines.
    """
    plan: BuildingPlanModel = req.plan
    solar_cfg = get_solar_config(req.location_key)
    effective_daily_gen = calculate_effective_daily_generation(solar_cfg)

    base_spec = get_panel_spec(panel_id=req.panel_tech_id)
    module = base_spec.model_copy(
        update={
            "length_m": req.custom_panel_length_m or base_spec.length_m,
            "width_m": req.custom_panel_width_m or base_spec.width_m,
            "wattage_wp": req.custom_panel_wattage_wp or base_spec.wattage_wp,
        }
    )
    module.area_sqm = round(module.length_m * module.width_m, 2)

    roof_regions = plan.roof_regions
    if not roof_regions and len(plan.footprint_polygon) >= 3:
        area, *_ = polygon_area_and_bounds(plan.footprint_polygon)
        roof_regions = [
            RoofRegion(
                id="roof-1",
                name="Primary Roof Surface",
                polygon=plan.footprint_polygon,
                roof_type="flat",
                elevation_m=plan.building_height_m,
                gross_area_sqm=area,
                source_state="ai_detected",
                confidence=0.75,
            )
        ]

    # Collect rooftop obstructions
    roof_obs_polys = []
    for el in plan.structural_elements:
        if el.on_roof:
            poly = _to_shapely_poly(el.polygon)
            if poly:
                roof_obs_polys.append(poly.buffer(solar_cfg.obstruction_clearance_m, join_style=2))
    obs_union = unary_union(roof_obs_polys) if roof_obs_polys else None

    # Evaluate Portrait vs Landscape across all roof regions to select optimal (or user-forced) orientation
    def evaluate_orientation(orient: Literal["portrait", "landscape"]):
        all_panels: List[PlacedSolarPanel3D] = []
        region_analyses: List[RoofRegionAnalysis] = []
        tot_gross = 0.0
        tot_usable = 0.0
        tot_obs = 0.0
        tot_setback = 0.0
        pitch_used = 0.0

        for rr in roof_regions:
            r_poly = _to_shapely_poly(rr.polygon)
            if not r_poly:
                continue
            gross_area = float(r_poly.area)
            inset_poly = r_poly.buffer(-req.edge_setback_m, join_style=2)
            setback_area = max(0.0, gross_area - (float(inset_poly.area) if not inset_poly.is_empty else 0.0))

            if inset_poly.is_empty:
                usable_geom = Polygon()
                obs_area = 0.0
            elif obs_union is not None:
                obs_inside = inset_poly.intersection(obs_union)
                obs_area = float(obs_inside.area) if not obs_inside.is_empty else 0.0
                usable_geom = inset_poly.difference(obs_union)
            else:
                obs_area = 0.0
                usable_geom = inset_poly

            usable_area = float(usable_geom.area) if not usable_geom.is_empty else 0.0
            panels_in_region, r_pitch = _pack_panels_in_usable_geom(
                usable_geom=usable_geom,
                region=rr,
                module=module,
                orientation=orient,
                tilt_deg=req.tilt_deg,
                solar_cfg=solar_cfg,
                custom_row_spacing_m=req.row_spacing_m,
            )
            if r_pitch > pitch_used:
                pitch_used = r_pitch

            notes: List[str] = []
            if setback_area > 0:
                notes.append(f"Excluded {setback_area:.1f} m² for {req.edge_setback_m:.2f} m roof-edge/parapet setback.")
            if obs_area > 0:
                notes.append(f"Excluded {obs_area:.1f} m² for rooftop obstructions and maintenance clearances.")
            if rr.source_state == "ai_detected":
                notes.append("Roof boundary preliminarily derived; verify structural load capacity on site.")

            tot_gross += gross_area
            tot_usable += usable_area
            tot_obs += obs_area
            tot_setback += setback_area
            all_panels.extend(panels_in_region)
            region_analyses.append(
                RoofRegionAnalysis(
                    region_id=rr.id,
                    region_name=rr.name,
                    roof_type=rr.roof_type,
                    gross_area_sqm=round(gross_area, 2),
                    setback_restricted_area_sqm=round(setback_area, 2),
                    obstruction_occupied_area_sqm=round(obs_area, 2),
                    usable_area_sqm=round(usable_area, 2),
                    usable_polygons=_extract_polygon_rings(usable_geom),
                    panel_count_fitted=len(panels_in_region),
                    installed_dc_kwp=round((len(panels_in_region) * module.wattage_wp) / 1000.0, 2),
                    engineering_notes=notes,
                )
            )
        return all_panels, region_analyses, tot_gross, tot_usable, tot_obs, tot_setback, pitch_used

    if req.orientation == "auto":
        p_res = evaluate_orientation("portrait")
        l_res = evaluate_orientation("landscape")
        chosen_orient: Literal["portrait", "landscape"] = "portrait" if len(p_res[0]) >= len(l_res[0]) else "landscape"
        max_panels, region_analyses, tot_gross, tot_usable, tot_obs, tot_setback, pitch_used = (
            p_res if chosen_orient == "portrait" else l_res
        )
    else:
        chosen_orient = req.orientation
        max_panels, region_analyses, tot_gross, tot_usable, tot_obs, tot_setback, pitch_used = evaluate_orientation(
            chosen_orient
        )

    max_count = len(max_panels)
    max_dc_kwp = round((max_count * module.wattage_wp) / 1000.0, 2)
    restricted_total = round(tot_setback + tot_obs, 2)

    # Apply target capacity filter (1..5 kW) or Max Fit without exceeding roof limit
    if req.target_capacity_kw is not None:
        req_count = math.ceil((req.target_capacity_kw * 1000) / module.wattage_wp)
        if req_count <= max_count:
            displayed_panels = max_panels[:req_count]
            fit_msg = (
                f"{req.target_capacity_kw} kW target fits on the usable rooftop ({req_count} x {module.wattage_wp} Wp = "
                f"{(req_count * module.wattage_wp) / 1000:.2f} kWp DC)."
            )
        else:
            displayed_panels = max_panels
            fit_msg = (
                f"Requested {req.target_capacity_kw} kW ({req_count} panels) exceeds usable rooftop capacity; "
                f"showing maximum physical fit of {max_count} panels ({max_dc_kwp:.2f} kWp)."
            )
    else:
        displayed_panels = max_panels
        fit_msg = f"Maximum physical rooftop layout fits {max_count} panels ({max_dc_kwp:.2f} kWp DC)."

    displayed_count = len(displayed_panels)
    displayed_dc_kwp = round((displayed_count * module.wattage_wp) / 1000.0, 2)
    displayed_occupied_sqm = round(displayed_count * module.area_sqm, 2)

    # Exterior Wall / Facade Solar Placement
    if req.include_facade_solar and plan.facades:
        facade_results = _analyze_and_place_facades(
            facades=plan.facades,
            module=module,
            solar_cfg=solar_cfg,
            daily_gen_base=effective_daily_gen,
        )
    else:
        facade_results = []

    facade_total_panels = sum(f.panel_count_fitted for f in facade_results)
    facade_total_dc_kwp = round(sum(f.dc_capacity_kwp for f in facade_results), 2)
    facade_total_annual_gen = round(sum(f.estimated_annual_generation_kwh for f in facade_results), 1)
    combined_dc_kwp = round(max_dc_kwp + facade_total_dc_kwp, 2)
    rooftop_max_annual_gen = round(max_dc_kwp * effective_daily_gen * 365.0, 1)
    combined_annual_gen = round(rooftop_max_annual_gen + facade_total_annual_gen, 1)

    # Build 1 kW - 5 kW comparison table consistent with SolarIQ BOQ + Bill Estimate (when available)
    pricing_cfg = get_pricing_config(
        system_type=req.system_type,
        panel_wattage_wp=module.wattage_wp,
        panel_tech_id=module.id,
    )
    bill_est_by_kw = (
        {e.capacity_kw: e for e in req.bill_estimate.estimates} if req.bill_estimate else {}
    )

    capacity_options: List[CapacityLayoutOption] = []
    for kw in solar_cfg.comparison_capacities_kw:
        req_p = math.ceil((kw * 1000) / module.wattage_wp)
        fits = req_p <= max_count
        placed_p = req_p if fits else max_count
        actual_dc = round((placed_p * module.wattage_wp) / 1000.0, 2)
        occ_area = round(placed_p * module.area_sqm, 2)
        boq = generate_solar_boq(
            capacity_kw=kw,
            panel_wattage_wp=module.wattage_wp,
            system_type=req.system_type,
            pricing=pricing_cfg,
        )
        m_gen = round(actual_dc * effective_daily_gen * 30.0, 1)
        a_gen = round(actual_dc * effective_daily_gen * 365.0, 1)

        bill_match = bill_est_by_kw.get(kw)
        limitation = (
            None
            if fits
            else f"Usable roof area ({tot_usable:.1f} m²) fits at most {max_count} panels ({max_dc_kwp:.2f} kWp)."
        )

        capacity_options.append(
            CapacityLayoutOption(
                target_kw=kw,
                fits_on_roof=fits,
                required_panels=req_p,
                placed_panels=placed_p,
                actual_dc_kwp=actual_dc,
                occupied_area_sqm=occ_area,
                available_usable_area_sqm=round(tot_usable, 2),
                estimated_monthly_generation_kwh=m_gen,
                estimated_annual_generation_kwh=a_gen,
                estimated_installation_cost_inr=boq.total_estimated_cost_inr,
                estimated_monthly_savings_inr=bill_match.savings.monthly_savings_inr if (bill_match and fits) else None,
                estimated_annual_savings_inr=bill_match.savings.annual_savings_inr if (bill_match and fits) else None,
                payback_years=bill_match.roi.payback_years if (bill_match and fits) else None,
                roi_25yr_pct=bill_match.roi.roi_25yr_pct if (bill_match and fits) else None,
                limitation_note=limitation,
            )
        )

    # Reconcile Demand Recommendation vs Physical Roof Limit
    explanations: List[str] = []
    if req.bill_estimate:
        demand_kw = req.bill_estimate.recommended_capacity_kw
        if max_dc_kwp + 0.05 < demand_kw:
            rec_title = f"Max Feasible Rooftop Capacity: {max_dc_kwp:.2f} kWp ({max_count} Panels)"
            explanations.append(
                f"Your electricity bill supports a {demand_kw} kW system, but usable rooftop area ({tot_usable:.1f} m²) physically fits {max_count} x {module.wattage_wp} Wp panels ({max_dc_kwp:.2f} kWp)."
            )
            if facade_total_dc_kwp > 0:
                explanations.append(
                    f"Exterior walls offer up to {facade_total_dc_kwp:.2f} kWp ({facade_total_panels} panels) of supplemental facade capacity subject to structural/shading verification."
                )
        else:
            rec_title = f"Recommended Combined System: {demand_kw} kW (Demand-Matched)"
            explanations.append(
                f"Based on your electricity bill, a {demand_kw} kW system balances demand and tariff savings, and fits comfortably on your roof."
            )
            if max_dc_kwp >= demand_kw + 1.0:
                explanations.append(
                    f"Additional physical roof potential available: your roof can accommodate up to {max_dc_kwp:.2f} kWp ({max_count} panels) if demand increases."
                )
    else:
        rec_title = f"Maximum Feasible Rooftop Solar: {max_dc_kwp:.2f} kWp ({max_count} Panels)"
        explanations.append(
            f"Based on your validated drawing geometry, {max_count} modules ({module.short_name}) fit on {tot_usable:.1f} m² of usable roof space."
        )
        explanations.append(
            "Connect an electricity bill to reconcile physical capacity with your actual monthly consumption and savings."
        )

    provider = req.bill_data.electricity_provider if req.bill_data else None
    govt_scheme = resolve_govt_scheme(provider=provider, location_key=req.location_key)

    qualifications = [
        "Preliminary solar feasibility design derived from uploaded architectural geometry; final installation requires an on-site structural, wind-load, and electrical survey.",
        "Flat-roof row spacing accounts for inter-row shading at minimum design solar altitude; nearby off-site trees or adjacent tall buildings are not modeled unless drawn as obstructions.",
        "Exterior wall / facade panels require structural facade anchoring approval and site shading validation and are reported separately from rooftop potential.",
    ]

    return CadPlacementResponse(
        plan_id=plan.plan_id,
        plan_version=plan.version,
        module_spec=module,
        location_label=solar_cfg.location_label,
        total_roof_area_sqm=round(tot_gross, 2),
        usable_roof_area_sqm=round(tot_usable, 2),
        occupied_area_sqm=round(tot_obs, 2),
        restricted_area_sqm=restricted_total,
        available_solar_area_sqm=round(tot_usable, 2),
        region_analyses=region_analyses,
        selected_target_kw=req.target_capacity_kw,
        max_feasible_panels=max_count,
        max_feasible_dc_kwp=max_dc_kwp,
        displayed_panel_count=displayed_count,
        displayed_dc_kwp=displayed_dc_kwp,
        displayed_occupied_area_sqm=displayed_occupied_sqm,
        computed_row_pitch_m=round(pitch_used, 3),
        chosen_orientation=chosen_orient,
        fit_status_message=fit_msg,
        rooftop_panels=displayed_panels,
        facade_results=facade_results,
        facade_total_panels=facade_total_panels,
        facade_total_dc_kwp=facade_total_dc_kwp,
        facade_total_annual_generation_kwh=facade_total_annual_gen,
        combined_total_dc_kwp=combined_dc_kwp,
        combined_total_annual_generation_kwh=combined_annual_gen,
        capacity_options=capacity_options,
        recommended_summary_title=rec_title,
        recommendation_explanation=explanations,
        govt_scheme=govt_scheme,
        engineering_qualifications=qualifications,
    )
