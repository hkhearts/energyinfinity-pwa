"""Shared architectural geometry normalization, unit parsing, facade synthesis, and calibration helpers."""

import base64
import io
import math
import re
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from app.schemas.cad import (
    BuildingPlanModel,
    CalibrationLineInput,
    DocumentClassification,
    FacadeSurface,
    LengthUnit,
    Point2D,
    RoofRegion,
    RoofType,
    RoomPolygon,
    StructuralElement,
    WallOpening,
    WallSegment,
)

UNIT_TO_METERS: Dict[LengthUnit, float] = {
    "m": 1.0,
    "cm": 0.01,
    "mm": 0.001,
    "ft": 0.3048,
    "in": 0.0254,
}


def to_meters(value: float, unit: LengthUnit) -> float:
    return value * UNIT_TO_METERS[unit]


def parse_architectural_dimension(text: str, default_unit: LengthUnit = "m") -> Optional[Tuple[float, LengthUnit, float]]:
    """
    Parse real-world architectural dimension strings into (raw_value, unit, meters):
    - 37' 6", 37'-6", 37'6"
    - 12.5 m, 12.5m
    - 12500 mm, 12500mm
    - 450 cm
    - 25 ft, 25'
    - 180 in, 180"
    """
    s = (text or "").strip()
    if not s:
        return None

    # Feet + inches: 37' 6" or 37'-6" or 37' 6
    m_fi = re.search(r"(\d+(?:\.\d+)?)\s*['′’]\s*[-\s]?\s*(\d+(?:\.\d+)?)\s*(?:[\"″”]|in)?", s)
    if m_fi:
        feet = float(m_fi.group(1))
        inches = float(m_fi.group(2))
        if 0 <= feet <= 2000 and 0 <= inches < 12:
            total_ft = feet + inches / 12.0
            return round(total_ft, 3), "ft", round(total_ft * 0.3048, 4)

    # Explicit mm / cm / m / ft / in
    m_metric = re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(mm|cm|m|ft|feet|foot|in|inch|inches)\b", s, re.I)
    if m_metric:
        val = float(m_metric.group(1).replace(",", ""))
        u_raw = m_metric.group(2).lower()
        unit_map: Dict[str, LengthUnit] = {
            "mm": "mm",
            "cm": "cm",
            "m": "m",
            "ft": "ft",
            "feet": "ft",
            "foot": "ft",
            "in": "in",
            "inch": "in",
            "inches": "in",
        }
        u = unit_map[u_raw]
        return val, u, round(to_meters(val, u), 4)

    # Feet only: 25'
    m_ft = re.search(r"(\d+(?:\.\d+)?)\s*['′’](?!\d)", s)
    if m_ft:
        val = float(m_ft.group(1))
        if 0.5 <= val <= 2000:
            return val, "ft", round(val * 0.3048, 4)

    # Inches only: 48"
    m_in = re.search(r"(\d+(?:\.\d+)?)\s*[\"″”]", s)
    if m_in:
        val = float(m_in.group(1))
        if 1.0 <= val <= 5000:
            return val, "in", round(val * 0.0254, 4)

    return None


def classify_drawing_text(text: str) -> Tuple[DocumentClassification, str]:
    """Classify architectural document type from text labels and annotations."""
    low = (text or "").lower()
    roof_hits = sum(
        1
        for k in (
            "roof plan", "rooftop", "terrace", "parapet", "water tank", "overhead tank",
            "stair headroom", "oht", "solar", "mumty", "slope", "ridge",
        )
        if k in low
    )
    floor_hits = sum(
        1
        for k in (
            "bedroom", "kitchen", "living", "dining", "toilet", "bath", "wc",
            "hall", "balcony", "floor plan", "ground floor", "first floor", "foyer",
        )
        if k in low
    )
    elev_hits = sum(1 for k in ("elevation", "front view", "side view", "ridge height", "gl", "plinth") if k in low)
    sect_hits = sum(1 for k in ("section", "cross section", "a-a", "b-b") if k in low)
    site_hits = sum(1 for k in ("site plan", "plot boundary", "setback", "road", "north") if k in low)

    if roof_hits >= 2 or ("roof" in low and roof_hits >= floor_hits):
        return (
            "rooftop_plan",
            "Identified as a Rooftop / Terrace Plan with roof boundaries or rooftop features.",
        )
    if elev_hits >= 2 and floor_hits == 0:
        return (
            "building_elevation",
            "Identified as a Building Elevation drawing showing vertical heights and facade geometry.",
        )
    if sect_hits >= 2 and floor_hits == 0:
        return (
            "section_drawing",
            "Identified as an Architectural Section drawing showing vertical levels.",
        )
    if site_hits >= 2 and floor_hits == 0:
        return (
            "site_plan",
            "Identified as a Site / Plot Plan showing external building footprint and boundaries.",
        )
    if floor_hits >= 1:
        return (
            "floor_plan",
            "Identified as an Internal Floor Plan. Roof geometry will be preliminarily derived from exterior wall boundaries once confirmed.",
        )
    return (
        "architectural_layout",
        "Architectural drawing detected; please confirm roof boundary and overall dimensions.",
    )


def polygon_area_and_bounds(pts: List[Point2D]) -> Tuple[float, float, float, float, float]:
    """Return (area_sqm, min_x, min_y, max_x, max_y) using Shapely."""
    if len(pts) < 3:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    poly = Polygon([(p.x, p.y) for p in pts])
    if not poly.is_valid:
        poly = poly.buffer(0)
    minx, miny, maxx, maxy = poly.bounds
    return round(float(poly.area), 2), float(minx), float(miny), float(maxx), float(maxy)


def build_facades_from_footprint(
    footprint: List[Point2D],
    walls: List[WallSegment],
    openings: List[WallOpening],
    building_height_m: float,
) -> List[FacadeSurface]:
    """
    Build Front/Rear/Left/Right exterior facade surfaces from the confirmed building footprint
    and associate openings (windows, doors, balconies) along matching wall edges.
    """
    if len(footprint) < 3:
        return []

    poly = Polygon([(p.x, p.y) for p in footprint])
    if not poly.is_valid:
        poly = poly.buffer(0)
    coords = list(poly.exterior.coords)
    if len(coords) < 4:
        return []

    # Ensure counter-clockwise outer ring so outward normal is right-hand perpendicular
    if not poly.exterior.is_ccw:
        coords = list(reversed(coords))

    facades: List[FacadeSurface] = []
    # Map wall_id -> WallSegment for matching openings
    wall_map = {w.id: w for w in walls}

    for idx in range(len(coords) - 1):
        x1, y1 = coords[idx]
        x2, y2 = coords[idx + 1]
        dx = x2 - x1
        dy = y2 - y1
        seg_len = math.hypot(dx, dy)
        if seg_len < 0.8:
            continue

        # Outward normal for CCW ring in plan (X=East, Y=North): (dy, -dx)
        nx, ny = dy / seg_len, -dx / seg_len
        # Compass azimuth in degrees (0=North, 90=East, 180=South, 270=West)
        azimuth = (math.degrees(math.atan2(nx, ny)) + 360.0) % 360.0

        if 135.0 <= azimuth < 225.0:
            side = "front"
            dir_label = "South-Facing Elevation"
        elif 45.0 <= azimuth < 135.0:
            side = "right"
            dir_label = "East-Facing Elevation"
        elif 225.0 <= azimuth < 315.0:
            side = "left"
            dir_label = "West-Facing Elevation"
        else:
            side = "rear"
            dir_label = "North-Facing Elevation"

        edge_line = LineString([(x1, y1), (x2, y2)])
        matched_openings: List[WallOpening] = []
        for op in openings:
            w = wall_map.get(op.wall_id)
            if not w:
                continue
            w_mid = LineString([(w.start.x, w.start.y), (w.end.x, w.end.y)]).interpolate(0.5, normalized=True)
            if edge_line.distance(w_mid) <= max(0.6, w.thickness_m * 2.0):
                matched_openings.append(op)

        gross_area = round(seg_len * building_height_m, 2)
        excluded_area = round(
            sum(min(op.width_m, seg_len) * min(op.height_m, building_height_m) for op in matched_openings),
            2,
        )
        usable_area = round(max(0.0, gross_area - excluded_area), 2)

        facades.append(
            FacadeSurface(
                id=f"facade-{idx + 1}",
                side=side,  # type: ignore[arg-type]
                azimuth_deg=round(azimuth, 1),
                direction_label=dir_label,
                start=Point2D(x=round(x1, 3), y=round(y1, 3)),
                end=Point2D(x=round(x2, 3), y=round(y2, 3)),
                width_m=round(seg_len, 3),
                height_m=round(building_height_m, 3),
                gross_area_sqm=gross_area,
                excluded_openings_area_sqm=excluded_area,
                usable_area_sqm=usable_area,
                openings=matched_openings,
            )
        )
    return facades


def render_vector_plan_preview(
    footprint: List[Point2D],
    walls: List[WallSegment],
    rooms: List[RoomPolygon],
    structural_elements: List[StructuralElement],
    roof_regions: List[RoofRegion],
    openings: List[WallOpening],
    canvas_size: Tuple[int, int] = (900, 680),
) -> Tuple[str, int, int, Tuple[float, float], float]:
    """
    Render a crisp vector architectural plan preview as PNG data URL + exact affine transform
    so interactive overlays align cleanly in the Drawing Review screen.
    """
    cw, ch = canvas_size
    img = Image.new("RGB", (cw, ch), (248, 250, 252))
    draw = ImageDraw.Draw(img)

    all_pts: List[Tuple[float, float]] = [(p.x, p.y) for p in footprint]
    for w in walls:
        all_pts.extend([(w.start.x, w.start.y), (w.end.x, w.end.y)])
    for r in roof_regions:
        all_pts.extend([(p.x, p.y) for p in r.polygon])

    if not all_pts:
        all_pts = [(0.0, 0.0), (10.0, 8.0)]

    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(1.0, max_x - min_x)
    span_y = max(1.0, max_y - min_y)

    margin = 56.0
    px_per_m = min((cw - 2 * margin) / span_x, (ch - 2 * margin) / span_y)
    origin_px_x = (cw - span_x * px_per_m) / 2.0 - min_x * px_per_m
    # Flip Y so North (+Y) is top of preview image
    origin_px_y = (ch + span_y * px_per_m) / 2.0 + min_y * px_per_m

    def to_px(pt: Point2D) -> Tuple[float, float]:
        return (origin_px_x + pt.x * px_per_m, origin_px_y - pt.y * px_per_m)

    # Subtle architectural grid
    grid_step_m = 1.0 if span_x <= 25 else 2.0
    gx = math.floor(min_x)
    while gx <= math.ceil(max_x):
        px_x = origin_px_x + gx * px_per_m
        draw.line([(px_x, margin / 2), (px_x, ch - margin / 2)], fill=(226, 232, 240), width=1)
        gx += grid_step_m
    gy = math.floor(min_y)
    while gy <= math.ceil(max_y):
        px_y = origin_px_y - gy * px_per_m
        draw.line([(margin / 2, px_y), (cw - margin / 2, px_y)], fill=(226, 232, 240), width=1)
        gy += grid_step_m

    # Roof / Footprint fill
    if len(footprint) >= 3:
        draw.polygon([to_px(p) for p in footprint], fill=(236, 253, 245), outline=(6, 95, 70))

    for rr in roof_regions:
        if len(rr.polygon) >= 3:
            draw.polygon([to_px(p) for p in rr.polygon], fill=(209, 250, 229), outline=(4, 120, 87))

    for rm in rooms:
        if len(rm.polygon) >= 3:
            draw.polygon([to_px(p) for p in rm.polygon], outline=(148, 163, 184))

    for el in structural_elements:
        if len(el.polygon) >= 3:
            fill_col = (254, 226, 226) if el.on_roof else (226, 232, 240)
            out_col = (185, 28, 28) if el.on_roof else (71, 85, 105)
            draw.polygon([to_px(p) for p in el.polygon], fill=fill_col, outline=out_col)

    for w in walls:
        col = (15, 23, 42) if w.is_exterior else (100, 116, 139)
        width_px = max(2, int(round(w.thickness_m * px_per_m)))
        draw.line([to_px(w.start), to_px(w.end)], fill=col, width=width_px)

    # Highlight openings
    wall_lookup = {w.id: w for w in walls}
    for op in openings:
        w = wall_lookup.get(op.wall_id)
        if not w or w.length_m <= 0:
            continue
        t0 = max(0.0, min(1.0, op.offset_along_wall_m / w.length_m))
        t1 = max(0.0, min(1.0, (op.offset_along_wall_m + op.width_m) / w.length_m))
        p0 = Point2D(
            x=w.start.x + (w.end.x - w.start.x) * t0,
            y=w.start.y + (w.end.y - w.start.y) * t0,
        )
        p1 = Point2D(
            x=w.start.x + (w.end.x - w.start.x) * t1,
            y=w.start.y + (w.end.y - w.start.y) * t1,
        )
        op_col = (14, 165, 233) if op.kind == "window" else (217, 119, 6)
        draw.line([to_px(p0), to_px(p1)], fill=op_col, width=4)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}", cw, ch, (round(origin_px_x, 2), round(origin_px_y, 2)), round(px_per_m, 3)


def apply_calibration_and_corrections(
    plan: BuildingPlanModel,
    confirmed_width_m: Optional[float] = None,
    confirmed_length_m: Optional[float] = None,
    confirmed_height_m: Optional[float] = None,
    floor_count: Optional[int] = None,
    roof_type: Optional[RoofType] = None,
    parapet_height_m: Optional[float] = None,
    calibration_line: Optional[CalibrationLineInput] = None,
    wall_corrections: Optional[List] = None,
) -> BuildingPlanModel:
    """
    Scale and update confirmed BuildingPlanModel geometry from user calibration,
    confirmed overall dimensions, floor count, roof type, and wall length edits.
    """
    updated = plan.model_copy(deep=True)
    updated.version += 1

    scale_x = 1.0
    scale_y = 1.0

    # 1. If user drew a 2-point calibration line on an uncalibrated image/PDF
    if calibration_line and updated.preview_px_per_meter > 0:
        px_dist = math.hypot(
            calibration_line.p2_px.x - calibration_line.p1_px.x,
            calibration_line.p2_px.y - calibration_line.p1_px.y,
        )
        if px_dist > 2.0:
            current_dist_m = px_dist / updated.preview_px_per_meter
            if current_dist_m > 0:
                uniform_scale = calibration_line.real_distance_m / current_dist_m
                scale_x = uniform_scale
                scale_y = uniform_scale
                updated.scale_calibrated = True
                updated.needs_scale_calibration = False
                updated.scale_source = "user_calibrated"

    # 2. If user edited overall width or length directly
    if confirmed_width_m and updated.building_width_m > 0:
        scale_x = confirmed_width_m / updated.building_width_m
        updated.scale_calibrated = True
        updated.needs_scale_calibration = False
        updated.scale_source = "user_calibrated"
    if confirmed_length_m and updated.building_length_m > 0:
        scale_y = confirmed_length_m / updated.building_length_m
        updated.scale_calibrated = True
        updated.needs_scale_calibration = False
        updated.scale_source = "user_calibrated"

    if abs(scale_x - 1.0) > 1e-4 or abs(scale_y - 1.0) > 1e-4:
        # Normalize coordinates around footprint min_x, min_y before scaling
        base_x = min((p.x for p in updated.footprint_polygon), default=0.0)
        base_y = min((p.y for p in updated.footprint_polygon), default=0.0)

        def scale_pt(pt: Point2D) -> Point2D:
            return Point2D(
                x=round((pt.x - base_x) * scale_x, 3),
                y=round((pt.y - base_y) * scale_y, 3),
            )

        updated.footprint_polygon = [scale_pt(p) for p in updated.footprint_polygon]
        for w in updated.walls:
            w.start = scale_pt(w.start)
            w.end = scale_pt(w.end)
            w.length_m = round(math.hypot(w.end.x - w.start.x, w.end.y - w.start.y), 3)
            w.source_state = "user_corrected"
        for rm in updated.rooms:
            rm.polygon = [scale_pt(p) for p in rm.polygon]
            rm.area_sqm, *_ = polygon_area_and_bounds(rm.polygon)
            rm.source_state = "user_corrected"
        for el in updated.structural_elements:
            el.polygon = [scale_pt(p) for p in el.polygon]
            el.area_sqm, *_ = polygon_area_and_bounds(el.polygon)
            el.source_state = "user_corrected"
        for rr in updated.roof_regions:
            rr.polygon = [scale_pt(p) for p in rr.polygon]
            rr.gross_area_sqm, *_ = polygon_area_and_bounds(rr.polygon)
            rr.source_state = "user_corrected"
        for op in updated.openings:
            op.width_m = round(op.width_m * ((scale_x + scale_y) / 2.0), 3)
            op.offset_along_wall_m = round(op.offset_along_wall_m * ((scale_x + scale_y) / 2.0), 3)

    # 3. Individual wall corrections
    if wall_corrections:
        corr_map = {c.wall_id: c for c in wall_corrections}
        for w in updated.walls:
            c = corr_map.get(w.id)
            if not c:
                continue
            if c.is_exterior is not None:
                w.is_exterior = c.is_exterior
            if c.new_length_m is not None and w.length_m > 0:
                ratio = c.new_length_m / w.length_m
                w.end = Point2D(
                    x=round(w.start.x + (w.end.x - w.start.x) * ratio, 3),
                    y=round(w.start.y + (w.end.y - w.start.y) * ratio, 3),
                )
                w.length_m = round(c.new_length_m, 3)
            w.source_state = "user_corrected"
            w.confidence = 1.0

    # 4. Floors, Height, Roof Type, Parapet
    if floor_count is not None:
        updated.floor_count = floor_count
    if confirmed_height_m is not None:
        updated.building_height_m = round(confirmed_height_m, 2)
        updated.height_is_assumed = False
    elif floor_count is not None and updated.height_is_assumed:
        updated.building_height_m = round(floor_count * 3.1, 2)

    for w in updated.walls:
        w.height_m = updated.building_height_m

    if not updated.roof_regions and len(updated.footprint_polygon) >= 3:
        area, *_ = polygon_area_and_bounds(updated.footprint_polygon)
        updated.roof_regions = [
            RoofRegion(
                id="roof-1",
                name="Primary Roof Surface",
                polygon=updated.footprint_polygon,
                roof_type=roof_type or "flat",
                elevation_m=updated.building_height_m,
                slope_deg=15.0 if roof_type == "sloped" else 0.0,
                azimuth_deg=180.0,
                parapet_height_m=parapet_height_m if parapet_height_m is not None else 0.9,
                gross_area_sqm=area,
                source_state="user_corrected",
                confidence=0.95,
            )
        ]
    else:
        for rr in updated.roof_regions:
            rr.elevation_m = updated.building_height_m
            if roof_type is not None:
                rr.roof_type = roof_type
                if roof_type == "sloped" and rr.slope_deg == 0.0:
                    rr.slope_deg = 15.0
                elif roof_type == "flat":
                    rr.slope_deg = 0.0
            if parapet_height_m is not None:
                rr.parapet_height_m = parapet_height_m
            rr.source_state = "confirmed"

    for el in updated.structural_elements:
        if el.on_roof:
            el.elevation_base_m = updated.building_height_m

    _, minx, miny, maxx, maxy = polygon_area_and_bounds(updated.footprint_polygon)
    updated.building_width_m = round(maxx - minx, 2)
    updated.building_length_m = round(maxy - miny, 2)
    updated.facades = build_facades_from_footprint(
        footprint=updated.footprint_polygon,
        walls=updated.walls,
        openings=updated.openings,
        building_height_m=updated.building_height_m,
    )
    updated.overall_confidence = max(updated.overall_confidence, 0.92 if updated.scale_calibrated else 0.70)
    return updated


def compute_bounding_footprint_from_walls(walls: List[WallSegment]) -> List[Point2D]:
    """Derive a clean polygonal building footprint from exterior wall segments using Shapely."""
    ext_walls = [w for w in walls if w.is_exterior] or walls
    if not ext_walls:
        return []
    lines = [LineString([(w.start.x, w.start.y), (w.end.x, w.end.y)]) for w in ext_walls if w.length_m > 0.1]
    if not lines:
        return []
    # Buffer wall lines slightly and take outer exterior polygon simplified cleanly
    merged = unary_union([ln.buffer(0.25, cap_style=2, join_style=2) for ln in lines])
    if merged.geom_type == "MultiPolygon":
        merged = max(merged.geoms, key=lambda g: g.area)
    if merged.geom_type == "Polygon":
        # Remove inner wall holes by taking the exterior ring and simplifying slightly
        outer = Polygon(merged.exterior.coords).simplify(0.12, preserve_topology=True)
        coords = list(outer.exterior.coords)[:-1]
        if len(coords) >= 3:
            return [Point2D(x=round(x, 3), y=round(y, 3)) for x, y in coords]

    xs = [p for w in ext_walls for p in (w.start.x, w.end.x)]
    ys = [p for w in ext_walls for p in (w.start.y, w.end.y)]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    return [
        Point2D(x=round(min_x, 3), y=round(min_y, 3)),
        Point2D(x=round(max_x, 3), y=round(min_y, 3)),
        Point2D(x=round(max_x, 3), y=round(max_y, 3)),
        Point2D(x=round(min_x, 3), y=round(max_y, 3)),
    ]
