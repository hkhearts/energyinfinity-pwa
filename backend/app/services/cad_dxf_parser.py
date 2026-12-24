"""Native DXF architectural parser using ezdxf."""

import math
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import ezdxf
from shapely.geometry import LineString, Polygon

from app.schemas.cad import (
    BuildingPlanModel,
    DimensionAnnotation,
    DimensionConflict,
    LengthUnit,
    Point2D,
    RoofRegion,
    RoomPolygon,
    StructuralElement,
    WallOpening,
    WallSegment,
)
from app.services.cad_geometry_helpers import (
    build_facades_from_footprint,
    classify_drawing_text,
    compute_bounding_footprint_from_walls,
    parse_architectural_dimension,
    polygon_area_and_bounds,
    render_vector_plan_preview,
    to_meters,
)

INSUNITS_MAP: Dict[int, LengthUnit] = {
    1: "in",
    2: "ft",
    4: "mm",
    5: "cm",
    6: "m",
}


def _classify_layer(layer_name: str) -> str:
    low = (layer_name or "").lower()
    if any(k in low for k in ("water", "tank", "oht", "solar_water", "solar-water")):
        return "water_tank"
    if any(k in low for k in ("headroom", "mumty")):
        return "stair_headroom"
    if any(k in low for k in ("lift", "elev")):
        return "lift_room"
    if any(k in low for k in ("hvac", "ac_unit", "ahu", "chiller")):
        return "hvac"
    if any(k in low for k in ("obst", "equip", "service")):
        return "obstruction"
    if any(k in low for k in ("parapet",)):
        return "parapet"
    if any(k in low for k in ("roof", "terrace")):
        return "roof"
    if any(k in low for k in ("door", "dr")):
        return "door"
    if any(k in low for k in ("win", "glaz", "balc")):
        return "window"
    if any(k in low for k in ("col", "pillar", "struct")):
        return "column"
    if any(k in low for k in ("stair", "step")):
        return "staircase"
    if any(k in low for k in ("room", "space", "area")):
        return "room"
    if any(k in low for k in ("dim", "anno", "text")):
        return "dim"
    if any(k in low for k in ("ext", "outer", "boundary", "footprint", "outline")):
        return "exterior_wall"
    if any(k in low for k in ("wall", "a-wall", "part")):
        return "wall"
    return "general"


def _iter_expanded_entities(msp) -> Iterable:
    """Iterate modelspace entities and recursively expand INSERT block references."""
    for entity in msp:
        etype = entity.dxftype()
        if etype == "INSERT":
            try:
                for sub in entity.virtual_entities():
                    if sub.dxftype() == "INSERT":
                        for sub2 in sub.virtual_entities():
                            yield sub2
                    else:
                        yield sub
            except Exception:
                continue
        else:
            yield entity


def _infer_unit_from_extents(raw_coords: List[Tuple[float, float]], dim_texts: List[str]) -> Tuple[LengthUnit, str]:
    # First check if explicit dimension text declares mm/cm/m/ft/in
    for txt in dim_texts:
        parsed = parse_architectural_dimension(txt)
        if parsed:
            return parsed[1], f"explicit_dim:{parsed[1]}"

    if not raw_coords:
        return "m", "default_meters"
    xs = [p[0] for p in raw_coords]
    ys = [p[1] for p in raw_coords]
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    if span > 1500:
        return "mm", "inferred_from_extents_mm"
    if span > 180:
        return "cm", "inferred_from_extents_cm"
    return "m", "inferred_from_extents_m"


def parse_dxf_file(
    file_path: Path,
    plan_id: str,
    filename: str,
    building_height_override_m: Optional[float] = None,
) -> BuildingPlanModel:
    """Parse native DXF drawing into a metric BuildingPlanModel."""
    doc = ezdxf.readfile(str(file_path))
    msp = doc.modelspace()

    insunits = int(doc.header.get("$INSUNITS", 0) or 0)
    raw_points: List[Tuple[float, float]] = []
    raw_text_items: List[Tuple[str, float, float, str]] = []
    raw_segments: List[Tuple[float, float, float, float, str]] = []
    raw_closed_polys: List[Tuple[List[Tuple[float, float]], str]] = []
    raw_circles: List[Tuple[float, float, float, str]] = []
    raw_dim_entities: List[Tuple[float, float, float, str]] = []  # (x, y, actual_measurement, text)
    layers_seen: set[str] = set()

    for ent in _iter_expanded_entities(msp):
        layer = str(getattr(ent.dxf, "layer", "0") or "0")
        layers_seen.add(layer)
        dxftype = ent.dxftype()

        if dxftype == "LINE":
            s = ent.dxf.start
            e = ent.dxf.end
            raw_segments.append((float(s.x), float(s.y), float(e.x), float(e.y), layer))
            raw_points.extend([(float(s.x), float(s.y)), (float(e.x), float(e.y))])

        elif dxftype == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in ent.get_points("xy")]
            if len(pts) >= 2:
                raw_points.extend(pts)
                if ent.closed or (len(pts) >= 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-3):
                    raw_closed_polys.append((pts, layer))
                for i in range(len(pts) - 1):
                    raw_segments.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], layer))
                if ent.closed and len(pts) >= 3:
                    raw_segments.append((pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], layer))

        elif dxftype == "POLYLINE":
            try:
                pts = [(float(v.dxf.location.x), float(v.dxf.location.y)) for v in ent.vertices]
                if len(pts) >= 2:
                    raw_points.extend(pts)
                    if ent.is_closed:
                        raw_closed_polys.append((pts, layer))
                    for i in range(len(pts) - 1):
                        raw_segments.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], layer))
                    if ent.is_closed and len(pts) >= 3:
                        raw_segments.append((pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], layer))
            except Exception:
                pass

        elif dxftype == "CIRCLE":
            c = ent.dxf.center
            r = float(ent.dxf.radius)
            raw_circles.append((float(c.x), float(c.y), r, layer))
            raw_points.append((float(c.x), float(c.y)))

        elif dxftype == "ARC":
            c = ent.dxf.center
            r = float(ent.dxf.radius)
            a1 = math.radians(float(ent.dxf.start_angle))
            a2 = math.radians(float(ent.dxf.end_angle))
            # Arc on a door layer indicates a door swing
            p1 = (float(c.x + r * math.cos(a1)), float(c.y + r * math.sin(a1)))
            p2 = (float(c.x + r * math.cos(a2)), float(c.y + r * math.sin(a2)))
            raw_points.extend([p1, p2])
            if _classify_layer(layer) == "door":
                raw_segments.append((float(c.x), float(c.y), p1[0], p1[1], layer))

        elif dxftype in ("TEXT", "MTEXT"):
            txt = ent.dxf.text if dxftype == "TEXT" else ent.plain_text()
            txt = str(txt or "").strip()
            ins = getattr(ent.dxf, "insert", None)
            if txt and ins is not None:
                raw_text_items.append((txt, float(ins.x), float(ins.y), layer))

        elif dxftype == "DIMENSION":
            try:
                meas = float(ent.get_measurement())
                txt = str(getattr(ent.dxf, "text", "") or "").strip()
                mp = getattr(ent.dxf, "text_midpoint", None) or getattr(ent.dxf, "defpoint", None)
                px, py = (float(mp.x), float(mp.y)) if mp is not None else (0.0, 0.0)
                raw_dim_entities.append((px, py, meas, txt))
            except Exception:
                pass

    all_texts = [t[0] for t in raw_text_items] + [d[3] for d in raw_dim_entities if d[3]]
    if insunits in INSUNITS_MAP:
        source_unit = INSUNITS_MAP[insunits]
        scale_source = f"cad_insunits_{source_unit}"
        scale_calibrated = True
    else:
        source_unit, scale_source = _infer_unit_from_extents(raw_points, all_texts)
        scale_calibrated = scale_source.startswith("explicit_dim")

    if not raw_points:
        raise ValueError("DXF drawing contains no readable geometric entities in modelspace.")

    min_raw_x = min(p[0] for p in raw_points)
    min_raw_y = min(p[1] for p in raw_points)

    def to_m_pt(rx: float, ry: float) -> Point2D:
        return Point2D(
            x=round(to_meters(rx - min_raw_x, source_unit), 3),
            y=round(to_meters(ry - min_raw_y, source_unit), 3),
        )

    height_m = float(building_height_override_m or 3.2)
    height_assumed = building_height_override_m is None

    # Check if text specifies building/wall height or floor count
    joined_text = "\n".join(all_texts + sorted(layers_seen))
    m_h = parse_architectural_dimension(
        next((t for t in all_texts if any(k in t.lower() for k in ("wall height", "building height", "floor height", "ht="))), "")
    )
    if m_h and building_height_override_m is None and 1.8 <= m_h[2] <= 50.0:
        height_m = round(m_h[2], 2)
        height_assumed = False

    walls: List[WallSegment] = []
    openings: List[WallOpening] = []
    roof_regions: List[RoofRegion] = []
    rooms: List[RoomPolygon] = []
    structural_elements: List[StructuralElement] = []
    dimensions: List[DimensionAnnotation] = []
    warnings: List[str] = []

    # Process closed polylines first (footprint, roof sections, rooms, tanks/obstructions, columns)
    for idx, (pts, layer) in enumerate(raw_closed_polys):
        m_pts = [to_m_pt(px, py) for px, py in pts]
        area, *_ = polygon_area_and_bounds(m_pts)
        if area < 0.04:
            continue
        role = _classify_layer(layer)
        if role in ("roof", "parapet"):
            roof_regions.append(
                RoofRegion(
                    id=f"roof-{len(roof_regions) + 1}",
                    name=f"Roof Region ({layer})",
                    polygon=m_pts,
                    roof_type="flat",
                    elevation_m=height_m,
                    gross_area_sqm=area,
                    source_state="confirmed",
                    confidence=0.95,
                )
            )
        elif role in ("water_tank", "stair_headroom", "lift_room", "hvac", "obstruction"):
            structural_elements.append(
                StructuralElement(
                    id=f"obs-{len(structural_elements) + 1}",
                    kind=role,  # type: ignore[arg-type]
                    label=f"{role.replace('_', ' ').title()} ({layer})",
                    polygon=m_pts,
                    height_m=1.8 if role in ("water_tank", "stair_headroom", "lift_room") else 1.1,
                    elevation_base_m=height_m,
                    area_sqm=area,
                    on_roof=True,
                    source_state="confirmed",
                    confidence=0.92,
                )
            )
        elif role == "column" or (role == "general" and area <= 0.85):
            structural_elements.append(
                StructuralElement(
                    id=f"col-{len(structural_elements) + 1}",
                    kind="column",
                    label=f"Column ({layer})",
                    polygon=m_pts,
                    height_m=height_m,
                    elevation_base_m=0.0,
                    area_sqm=area,
                    on_roof=False,
                    source_state="confirmed",
                    confidence=0.90,
                )
            )
        elif role == "staircase":
            structural_elements.append(
                StructuralElement(
                    id=f"stair-{len(structural_elements) + 1}",
                    kind="staircase",
                    label=f"Staircase ({layer})",
                    polygon=m_pts,
                    height_m=height_m,
                    elevation_base_m=0.0,
                    area_sqm=area,
                    on_roof=False,
                    source_state="confirmed",
                    confidence=0.90,
                )
            )
        elif role == "room" and area >= 1.5:
            rooms.append(
                RoomPolygon(
                    id=f"room-{len(rooms) + 1}",
                    name=layer,
                    polygon=m_pts,
                    area_sqm=area,
                    source_state="confirmed",
                )
            )

    # Process line segments as walls or doors/windows
    pending_openings: List[Tuple[Point2D, Point2D, str, float]] = []
    for x1, y1, x2, y2, layer in raw_segments:
        p1 = to_m_pt(x1, y1)
        p2 = to_m_pt(x2, y2)
        seg_len = math.hypot(p2.x - p1.x, p2.y - p1.y)
        if seg_len < 0.15:
            continue
        role = _classify_layer(layer)
        if role in ("door", "window"):
            pending_openings.append((p1, p2, role, seg_len))
        elif role in ("wall", "exterior_wall", "general", "parapet"):
            walls.append(
                WallSegment(
                    id=f"wall-{len(walls) + 1}",
                    start=p1,
                    end=p2,
                    thickness_m=0.23 if role != "wall" else 0.15,
                    height_m=height_m,
                    is_exterior=(role == "exterior_wall"),
                    layer=layer,
                    length_m=round(seg_len, 3),
                    source_state="confirmed",
                    confidence=0.95,
                )
            )

    # Process circles (circular water tanks or columns)
    for cx, cy, r, layer in raw_circles:
        r_m = to_meters(r, source_unit)
        if r_m < 0.12:
            continue
        center = to_m_pt(cx, cy)
        pts = [
            Point2D(
                x=round(center.x + r_m * math.cos(2 * math.pi * k / 12), 3),
                y=round(center.y + r_m * math.sin(2 * math.pi * k / 12), 3),
            )
            for k in range(12)
        ]
        role = _classify_layer(layer)
        kind = "water_tank" if role == "water_tank" or r_m >= 0.45 else "column"
        structural_elements.append(
            StructuralElement(
                id=f"circ-{len(structural_elements) + 1}",
                kind=kind,  # type: ignore[arg-type]
                label=f"{kind.replace('_', ' ').title()} ({layer})",
                polygon=pts,
                height_m=1.6 if kind == "water_tank" else height_m,
                elevation_base_m=height_m if kind == "water_tank" else 0.0,
                area_sqm=round(math.pi * r_m * r_m, 2),
                on_roof=(kind == "water_tank"),
                source_state="confirmed",
                confidence=0.90,
            )
        )

    # Footprint determination
    footprint: List[Point2D] = []
    if roof_regions:
        # Largest roof region or union gives exterior footprint
        largest_roof = max(roof_regions, key=lambda r: r.gross_area_sqm)
        footprint = largest_roof.polygon
    elif walls:
        footprint = compute_bounding_footprint_from_walls(walls)
    elif raw_closed_polys:
        m_cands = [[to_m_pt(px, py) for px, py in poly] for poly, _ in raw_closed_polys]
        footprint = max(m_cands, key=lambda ps: polygon_area_and_bounds(ps)[0])

    # Mark exterior walls accurately by proximity to footprint boundary
    if len(footprint) >= 3 and walls:
        fp_ring = Polygon([(p.x, p.y) for p in footprint]).exterior
        for w in walls:
            mid = LineString([(w.start.x, w.start.y), (w.end.x, w.end.y)]).interpolate(0.5, normalized=True)
            if fp_ring.distance(mid) <= 0.35:
                w.is_exterior = True
                w.thickness_m = 0.23

    # Associate door/window segments with nearest wall
    for op_p1, op_p2, op_kind, op_len in pending_openings:
        if not walls or op_len > 6.0:
            continue
        op_mid = LineString([(op_p1.x, op_p1.y), (op_p2.x, op_p2.y)]).interpolate(0.5, normalized=True)
        nearest_w = min(
            walls,
            key=lambda w: LineString([(w.start.x, w.start.y), (w.end.x, w.end.y)]).distance(op_mid),
        )
        w_line = LineString([(nearest_w.start.x, nearest_w.start.y), (nearest_w.end.x, nearest_w.end.y)])
        if w_line.distance(op_mid) <= 0.65:
            proj = w_line.project(op_mid)
            offset = max(0.0, round(proj - op_len / 2.0, 3))
            openings.append(
                WallOpening(
                    id=f"open-{len(openings) + 1}",
                    kind=op_kind,  # type: ignore[arg-type]
                    wall_id=nearest_w.id,
                    offset_along_wall_m=offset,
                    width_m=round(min(op_len, nearest_w.length_m), 3),
                    sill_height_m=0.0 if op_kind == "door" else 0.9,
                    height_m=2.1 if op_kind == "door" else 1.2,
                    source_state="confirmed",
                    confidence=0.88,
                )
            )

    # Check text annotations for rooftop obstructions & dimensions
    for txt, rx, ry, layer in raw_text_items:
        pt_m = to_m_pt(rx, ry)
        parsed_dim = parse_architectural_dimension(txt, default_unit=source_unit)
        if parsed_dim:
            raw_v, u, m_v = parsed_dim
            nearest_wall_id: Optional[str] = None
            if walls:
                nw = min(
                    walls,
                    key=lambda w: LineString([(w.start.x, w.start.y), (w.end.x, w.end.y)]).distance(
                        LineString([(pt_m.x, pt_m.y), (pt_m.x + 0.01, pt_m.y + 0.01)])
                    ),
                )
                nearest_wall_id = nw.id
            dimensions.append(
                DimensionAnnotation(
                    id=f"dim-{len(dimensions) + 1}",
                    text=txt,
                    value_in_source_unit=raw_v,
                    source_unit=u,
                    value_m=m_v,
                    position=pt_m,
                    associated_segment_id=nearest_wall_id,
                    confidence=0.92,
                )
            )

    for px, py, meas, txt in raw_dim_entities:
        m_v = round(to_meters(meas, source_unit), 3)
        dimensions.append(
            DimensionAnnotation(
                id=f"cad-dim-{len(dimensions) + 1}",
                text=txt or f"{meas:.2f} {source_unit}",
                value_in_source_unit=round(meas, 3),
                source_unit=source_unit,
                value_m=m_v,
                position=to_m_pt(px, py),
                confidence=0.96,
            )
        )

    # Detect conflicts between annotated text dimensions and associated wall lengths
    conflicts: List[DimensionConflict] = []
    wall_map = {w.id: w for w in walls}
    for d in dimensions:
        if d.associated_segment_id and d.associated_segment_id in wall_map:
            w = wall_map[d.associated_segment_id]
            if w.length_m > 1.0 and d.value_m > 1.0:
                rel_diff = abs(w.length_m - d.value_m) / max(w.length_m, d.value_m)
                if 0.08 < rel_diff <= 0.45:
                    conflicts.append(
                        DimensionConflict(
                            id=f"conf-{len(conflicts) + 1}",
                            description=(
                                f"Annotation '{d.text}' ({d.value_m:.2f} m) differs from CAD segment {w.id} ({w.length_m:.2f} m)."
                            ),
                            measured_value_m=w.length_m,
                            annotated_value_m=d.value_m,
                            affected_element_id=w.id,
                        )
                    )

    classification, class_note = classify_drawing_text(joined_text)
    has_explicit_roof = bool(roof_regions) or classification == "rooftop_plan"
    is_floor_inferred = not has_explicit_roof

    if not roof_regions and len(footprint) >= 3:
        fp_area, *_ = polygon_area_and_bounds(footprint)
        roof_regions.append(
            RoofRegion(
                id="roof-inferred-1",
                name="Preliminary Roof (From Building Footprint)",
                polygon=footprint,
                roof_type="flat",
                elevation_m=height_m,
                gross_area_sqm=fp_area,
                source_state="ai_detected",
                confidence=0.78,
            )
        )
        warnings.append(
            "No explicit ROOF layer polygon was found; roof boundary was preliminarily inferred from exterior building walls. Confirm roof type and obstructions."
        )

    if height_assumed:
        warnings.append(
            f"Building/wall height was not specified in the DXF; defaulted to {height_m:.1f} m for review."
        )
    if not scale_calibrated:
        warnings.append(
            f"DXF $INSUNITS header was unset (0); unit '{source_unit}' was inferred from drawing extents. Please confirm overall building dimensions."
        )

    _, minx, miny, maxx, maxy = polygon_area_and_bounds(footprint)
    width_m = round(maxx - minx, 2)
    length_m = round(maxy - miny, 2)

    facades = build_facades_from_footprint(footprint, walls, openings, height_m)
    preview_url, pw, ph, origin_px, px_per_m = render_vector_plan_preview(
        footprint=footprint,
        walls=walls,
        rooms=rooms,
        structural_elements=structural_elements,
        roof_regions=roof_regions,
        openings=openings,
    )

    return BuildingPlanModel(
        plan_id=plan_id,
        version=1,
        filename=filename,
        source_format="dxf",
        classification=classification,
        classification_note=class_note,
        source_unit=source_unit,
        scale_calibrated=scale_calibrated,
        needs_scale_calibration=not scale_calibrated,
        scale_source=scale_source,
        has_explicit_roof_plan=has_explicit_roof,
        is_floor_plan_inferred_roof=is_floor_inferred,
        building_width_m=width_m,
        building_length_m=length_m,
        building_height_m=height_m,
        height_is_assumed=height_assumed,
        floor_count=1,
        selected_page_index=0,
        layers_detected=sorted(layers_seen),
        footprint_polygon=footprint,
        walls=walls,
        openings=openings,
        rooms=rooms,
        structural_elements=structural_elements,
        roof_regions=roof_regions,
        facades=facades,
        dimensions=dimensions,
        conflicts=conflicts,
        overall_confidence=0.92 if scale_calibrated else 0.72,
        warnings=warnings,
        preview_image_data_url=preview_url,
        preview_width_px=pw,
        preview_height_px=ph,
        metric_origin_in_preview_px=origin_px,
        preview_px_per_meter=px_per_m,
    )
