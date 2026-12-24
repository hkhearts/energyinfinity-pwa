"""Architectural SVG parser supporting lines, rects, polygons, polylines, simple paths, and text dimensions."""

import math
from pathlib import Path
import re
from typing import List, Optional, Tuple
import xml.etree.ElementTree as ET

from app.schemas.cad import (
    BuildingPlanModel,
    DimensionAnnotation,
    LengthUnit,
    Point2D,
    RoofRegion,
    StructuralElement,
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


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1].lower()


def _parse_svg_points(raw: str) -> List[Tuple[float, float]]:
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", raw or "")]
    return [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]


def _parse_simple_path_d(d: str) -> Tuple[List[Tuple[float, float]], bool]:
    tokens = re.findall(r"[MLHVZmlhvz]|-?\d+(?:\.\d+)?", d or "")
    pts: List[Tuple[float, float]] = []
    closed = False
    cmd = "M"
    cx, cy = 0.0, 0.0
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in "MLHVZmlhvz":
            cmd = tok
            if cmd in ("Z", "z"):
                closed = True
            i += 1
            continue
        if cmd in ("M", "L"):
            if i + 1 >= len(tokens):
                break
            cx, cy = float(tokens[i]), float(tokens[i + 1])
            pts.append((cx, cy))
            i += 2
            if cmd == "M":
                cmd = "L"
        elif cmd in ("m", "l"):
            if i + 1 >= len(tokens):
                break
            cx += float(tokens[i])
            cy += float(tokens[i + 1])
            pts.append((cx, cy))
            i += 2
            if cmd == "m":
                cmd = "l"
        elif cmd == "H":
            cx = float(tokens[i])
            pts.append((cx, cy))
            i += 1
        elif cmd == "h":
            cx += float(tokens[i])
            pts.append((cx, cy))
            i += 1
        elif cmd == "V":
            cy = float(tokens[i])
            pts.append((cx, cy))
            i += 1
        elif cmd == "v":
            cy += float(tokens[i])
            pts.append((cx, cy))
            i += 1
        else:
            i += 1
    return pts, closed


def parse_svg_file(
    file_path: Path,
    plan_id: str,
    filename: str,
    building_height_override_m: Optional[float] = None,
) -> BuildingPlanModel:
    """Parse architectural SVG drawing into a metric BuildingPlanModel."""
    tree = ET.parse(str(file_path))
    root = tree.getroot()

    width_attr = root.attrib.get("width", "")
    source_unit: LengthUnit = "m"
    scale_calibrated = False
    scale_source = "uncalibrated_svg"
    unit_factor_to_m = 1.0

    m_unit = re.search(r"(mm|cm|m|in)\b", width_attr, re.I)
    viewbox = root.attrib.get("viewBox", "")
    vb_nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", viewbox)]

    if m_unit and len(vb_nums) == 4 and vb_nums[2] > 0:
        u_raw = m_unit.group(1).lower()
        source_unit = u_raw  # type: ignore[assignment]
        w_val = float(re.findall(r"\d+(?:\.\d+)?", width_attr)[0])
        # physical width / viewbox width
        unit_factor_to_m = to_meters(w_val, source_unit) / vb_nums[2]
        scale_calibrated = True
        scale_source = f"svg_physical_{source_unit}"

    raw_segments: List[Tuple[float, float, float, float, str]] = []
    raw_closed: List[Tuple[List[Tuple[float, float]], str]] = []
    texts: List[Tuple[str, float, float]] = []
    layers_seen: set[str] = set()

    def walk(node: ET.Element, parent_layer: str) -> None:
        layer = node.attrib.get("data-layer") or node.attrib.get("id") or parent_layer
        if layer:
            layers_seen.add(layer)
        tag = _strip_ns(node.tag)

        if tag == "line":
            x1 = float(node.attrib.get("x1", 0))
            y1 = float(node.attrib.get("y1", 0))
            x2 = float(node.attrib.get("x2", 0))
            y2 = float(node.attrib.get("y2", 0))
            raw_segments.append((x1, y1, x2, y2, layer))
        elif tag == "rect":
            x = float(node.attrib.get("x", 0))
            y = float(node.attrib.get("y", 0))
            w = float(node.attrib.get("width", 0))
            h = float(node.attrib.get("height", 0))
            if w > 0 and h > 0:
                pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
                raw_closed.append((pts, layer))
                for i in range(4):
                    p1, p2 = pts[i], pts[(i + 1) % 4]
                    raw_segments.append((p1[0], p1[1], p2[0], p2[1], layer))
        elif tag in ("polygon", "polyline"):
            pts = _parse_svg_points(node.attrib.get("points", ""))
            if len(pts) >= 2:
                if tag == "polygon" and len(pts) >= 3:
                    raw_closed.append((pts, layer))
                for i in range(len(pts) - 1):
                    raw_segments.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], layer))
                if tag == "polygon" and len(pts) >= 3:
                    raw_segments.append((pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], layer))
        elif tag == "path":
            pts, closed = _parse_simple_path_d(node.attrib.get("d", ""))
            if len(pts) >= 2:
                if closed and len(pts) >= 3:
                    raw_closed.append((pts, layer))
                for i in range(len(pts) - 1):
                    raw_segments.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], layer))
                if closed and len(pts) >= 3:
                    raw_segments.append((pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], layer))
        elif tag == "text":
            txt = "".join(node.itertext()).strip()
            if txt:
                texts.append((txt, float(node.attrib.get("x", 0)), float(node.attrib.get("y", 0))))

        for child in node:
            walk(child, layer)

    walk(root, "svg")

    all_raw_pts = [(x, y) for x1, y1, x2, y2, _ in raw_segments for (x, y) in ((x1, y1), (x2, y2))]
    for poly, _ in raw_closed:
        all_raw_pts.extend(poly)
    if not all_raw_pts:
        raise ValueError("SVG contains no vector geometry.")

    min_x = min(p[0] for p in all_raw_pts)
    max_x = max(p[0] for p in all_raw_pts)
    min_y = min(p[1] for p in all_raw_pts)
    max_y = max(p[1] for p in all_raw_pts)

    # Check explicit dimension labels to calibrate SVG drawing units if needed
    dimensions: List[DimensionAnnotation] = []
    parsed_dims: List[Tuple[str, float, LengthUnit, float, float, float]] = []
    for txt, tx, ty in texts:
        pdim = parse_architectural_dimension(txt)
        if pdim:
            parsed_dims.append((txt, pdim[0], pdim[1], pdim[2], tx, ty))

    if not scale_calibrated and parsed_dims:
        # Calibrate using largest dimension vs drawing span
        largest = max(parsed_dims, key=lambda d: d[3])
        span_raw = max(max_x - min_x, max_y - min_y)
        if span_raw > 1.0:
            unit_factor_to_m = largest[3] / span_raw
            source_unit = largest[2]
            scale_calibrated = True
            scale_source = "explicit_dimensions"
    elif not scale_calibrated:
        # Check for Scale 1:100 etc. or default conservative estimate requiring user calibration
        span_raw = max(max_x - min_x, max_y - min_y)
        unit_factor_to_m = 12.0 / max(1.0, span_raw)  # Placeholder until user confirms scale

    def to_m(rx: float, ry: float) -> Point2D:
        # Flip SVG Y so +Y is North
        return Point2D(
            x=round((rx - min_x) * unit_factor_to_m, 3),
            y=round((max_y - ry) * unit_factor_to_m, 3),
        )

    height_m = float(building_height_override_m or 3.2)
    walls: List[WallSegment] = []
    roof_regions: List[RoofRegion] = []
    structural_elements: List[StructuralElement] = []

    for x1, y1, x2, y2, layer in raw_segments:
        p1, p2 = to_m(x1, y1), to_m(x2, y2)
        slen = math.hypot(p2.x - p1.x, p2.y - p1.y)
        if slen < 0.2:
            continue
        walls.append(
            WallSegment(
                id=f"wall-{len(walls) + 1}",
                start=p1,
                end=p2,
                thickness_m=0.23,
                height_m=height_m,
                is_exterior=True,
                layer=layer,
                length_m=round(slen, 3),
                source_state="confirmed" if scale_calibrated else "ai_detected",
                confidence=0.90 if scale_calibrated else 0.65,
            )
        )

    for pts, layer in raw_closed:
        m_pts = [to_m(px, py) for px, py in pts]
        area, *_ = polygon_area_and_bounds(m_pts)
        low = layer.lower()
        if any(k in low for k in ("tank", "obst", "stair", "headroom", "hvac", "lift")) and area >= 0.15:
            kind = "water_tank" if "tank" in low else ("stair_headroom" if "stair" in low else "obstruction")
            structural_elements.append(
                StructuralElement(
                    id=f"obs-{len(structural_elements) + 1}",
                    kind=kind,  # type: ignore[arg-type]
                    label=layer,
                    polygon=m_pts,
                    height_m=1.6,
                    elevation_base_m=height_m,
                    area_sqm=area,
                    on_roof=True,
                    source_state="confirmed" if scale_calibrated else "ai_detected",
                    confidence=0.88,
                )
            )
        elif "roof" in low and area >= 4.0:
            roof_regions.append(
                RoofRegion(
                    id=f"roof-{len(roof_regions) + 1}",
                    name=layer,
                    polygon=m_pts,
                    roof_type="flat",
                    elevation_m=height_m,
                    gross_area_sqm=area,
                    source_state="confirmed" if scale_calibrated else "ai_detected",
                    confidence=0.90,
                )
            )

    footprint = compute_bounding_footprint_from_walls(walls)
    if not roof_regions and len(footprint) >= 3:
        area, *_ = polygon_area_and_bounds(footprint)
        roof_regions.append(
            RoofRegion(
                id="roof-1",
                name="Primary Roof Surface",
                polygon=footprint,
                roof_type="flat",
                elevation_m=height_m,
                gross_area_sqm=area,
                source_state="ai_detected",
                confidence=0.78 if scale_calibrated else 0.55,
            )
        )

    for txt, raw_v, u, m_v, tx, ty in parsed_dims:
        dimensions.append(
            DimensionAnnotation(
                id=f"dim-{len(dimensions) + 1}",
                text=txt,
                value_in_source_unit=raw_v,
                source_unit=u,
                value_m=m_v,
                position=to_m(tx, ty),
                confidence=0.88,
            )
        )

    classification, class_note = classify_drawing_text("\n".join(t[0] for t in texts) + "\n" + "\n".join(layers_seen))
    _, fminx, fminy, fmaxx, fmaxy = polygon_area_and_bounds(footprint)
    facades = build_facades_from_footprint(footprint, walls, [], height_m)
    preview_url, pw, ph, origin_px, px_per_m = render_vector_plan_preview(
        footprint=footprint,
        walls=walls,
        rooms=[],
        structural_elements=structural_elements,
        roof_regions=roof_regions,
        openings=[],
    )

    warnings: List[str] = []
    if not scale_calibrated:
        warnings.append(
            "SVG drawing lacks physical scale units or explicit dimension annotations; calibrate with a known measurement before 3D placement."
        )

    return BuildingPlanModel(
        plan_id=plan_id,
        version=1,
        filename=filename,
        source_format="svg",
        classification=classification,
        classification_note=class_note,
        source_unit=source_unit,
        scale_calibrated=scale_calibrated,
        needs_scale_calibration=not scale_calibrated,
        scale_source=scale_source,
        has_explicit_roof_plan=(classification == "rooftop_plan"),
        is_floor_plan_inferred_roof=(classification != "rooftop_plan"),
        building_width_m=round(fmaxx - fminx, 2),
        building_length_m=round(fmaxy - fminy, 2),
        building_height_m=height_m,
        height_is_assumed=(building_height_override_m is None),
        floor_count=1,
        layers_detected=sorted(layers_seen),
        footprint_polygon=footprint,
        walls=walls,
        rooms=[],
        structural_elements=structural_elements,
        roof_regions=roof_regions,
        facades=facades,
        dimensions=dimensions,
        overall_confidence=0.88 if scale_calibrated else 0.50,
        warnings=warnings,
        preview_image_data_url=preview_url,
        preview_width_px=pw,
        preview_height_px=ph,
        metric_origin_in_preview_px=origin_px,
        preview_px_per_meter=px_per_m,
    )
