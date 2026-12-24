"""Vector PDF, Scanned PDF, and Computer-Vision Architectural Image / Photo Parser."""

import base64
import io
import math
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

import cv2
import fitz
import numpy as np
from PIL import Image, ImageOps
from shapely.geometry import LineString, Polygon

from app.schemas.cad import (
    BuildingPlanModel,
    DimensionAnnotation,
    DimensionConflict,
    DrawingFormat,
    LengthUnit,
    PageInfo,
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
)
from app.services.ocr_engine import LocalSpatialOcrProvider, OcrToken


def _encode_bgr_preview_data_url(bgr: np.ndarray, max_dim: int = 1000) -> Tuple[str, int, int, float]:
    h, w = bgr.shape[:2]
    scale = min(1.0, max_dim / max(1, max(h, w)))
    if scale < 1.0:
        resized = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    else:
        resized = bgr
    rh, rw = resized.shape[:2]
    ok, enc = cv2.imencode(".png", resized)
    if not ok:
        raise ValueError("Failed to encode plan preview image.")
    b64 = base64.b64encode(enc.tobytes()).decode("ascii")
    return f"data:image/png;base64,{b64}", rw, rh, scale


def _detect_scale_notation_factor(text: str) -> Optional[Tuple[float, str]]:
    """
    Detect explicit architectural scale notation like 'Scale 1:100', '1 : 50', '1:200'.
    Returns (paper_to_real_ratio, label) where 1 paper-meter = ratio real meters.
    """
    m = re.search(r"(?:scale\s*[:=]?\s*)?1\s*[:/]\s*(20|25|50|75|100|150|200|250|500)\b", text, re.I)
    if m:
        denom = float(m.group(1))
        return denom, f"scale_1:{int(denom)}"
    return None


def _is_likely_photograph(bgr: np.ndarray) -> bool:
    """Distinguish natural camera photographs from CAD exports / crisp line drawings."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    sat_mean = float(np.mean(hsv[:, :, 1]))
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    # Clean architectural drawings have strong white or dark uniform background peaks
    white_frac = float(np.mean(gray > 235))
    dark_frac = float(np.mean(gray < 40))
    return sat_mean > 32.0 and (white_frac + dark_frac) < 0.45


def _extract_structural_lines_cv(bgr: np.ndarray) -> Tuple[List[Tuple[float, float, float, float]], List[Tuple[float, float, float, float]]]:
    """
    Extract wall segments and rectangular roof/obstruction boxes from raster architectural drawings
    using adaptive thresholding, morphological line isolation, HoughLinesP, and contour detection.
    Supports both light and dark backgrounds.
    """
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]

    # Invert automatically if drawing has a dark CAD background
    if float(np.median(gray)) < 110.0:
        gray = 255 - gray

    # Adaptive binary mask of ink lines
    binary = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        21,
        10,
    )

    # Suppress tiny noise speckles
    kernel_clean = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    cleaned = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel_clean)

    min_len = max(25, int(min(h, w) * 0.05))
    lines = cv2.HoughLinesP(
        cleaned,
        rho=1,
        theta=np.pi / 180.0,
        threshold=45,
        minLineLength=min_len,
        maxLineGap=max(8, int(min(h, w) * 0.015)),
    )

    raw_segments: List[Tuple[float, float, float, float]] = []
    if lines is not None:
        for ln in lines[:240]:
            x1, y1, x2, y2 = (float(v) for v in ln[0])
            # Ignore border frame lines hugging the outer 1.5% edge of the sheet
            margin_x, margin_y = w * 0.015, h * 0.015
            if (
                (x1 < margin_x and x2 < margin_x)
                or (x1 > w - margin_x and x2 > w - margin_x)
                or (y1 < margin_y and y2 < margin_y)
                or (y1 > h - margin_y and y2 > h - margin_y)
            ):
                continue
            raw_segments.append((x1, y1, x2, y2))

    # Merge collinear nearby segments roughly into cleaner wall candidates
    merged_segments = _merge_near_parallel_segments(raw_segments, tol_px=max(8.0, min(h, w) * 0.012))

    # Detect closed rectangular contours (rooms / outer building / roof obstacles)
    dilated = cv2.dilate(cleaned, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)), iterations=1)
    contours, _ = cv2.findContours(dilated, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    boxes: List[Tuple[float, float, float, float]] = []
    page_area = float(h * w)
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < page_area * 0.004 or area > page_area * 0.92:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        if bw > 18 and bh > 18:
            boxes.append((float(x), float(y), float(x + bw), float(y + bh)))

    return merged_segments, boxes


def _merge_near_parallel_segments(
    segs: List[Tuple[float, float, float, float]],
    tol_px: float = 10.0,
) -> List[Tuple[float, float, float, float]]:
    if not segs:
        return []
    # Keep distinct longest segments and merge close overlapping horizontal/vertical lines
    horiz: List[Tuple[float, float, float]] = []  # (y, x1, x2)
    vert: List[Tuple[float, float, float]] = []  # (x, y1, y2)
    diag: List[Tuple[float, float, float, float]] = []

    for x1, y1, x2, y2 in segs:
        dx, dy = abs(x2 - x1), abs(y2 - y1)
        if dy <= tol_px * 0.6 and dx > tol_px:
            horiz.append(((y1 + y2) / 2.0, min(x1, x2), max(x1, x2)))
        elif dx <= tol_px * 0.6 and dy > tol_px:
            vert.append(((x1 + x2) / 2.0, min(y1, y2), max(y1, y2)))
        elif math.hypot(dx, dy) > tol_px:
            diag.append((x1, y1, x2, y2))

    out: List[Tuple[float, float, float, float]] = []
    horiz.sort(key=lambda t: (t[0], t[1]))
    for y, x1, x2 in horiz:
        merged = False
        for idx, (oy1, ox1, ox2, oy2) in enumerate(out):
            if abs(oy1 - oy2) < 1.0 and abs(y - oy1) <= tol_px and not (x2 < ox1 - tol_px or x1 > ox2 + tol_px):
                out[idx] = (min(ox1, x1), (oy1 + y) / 2.0, max(ox2, x2), (oy2 + y) / 2.0)
                merged = True
                break
        if not merged:
            out.append((x1, y, x2, y))

    v_out: List[Tuple[float, float, float, float]] = []
    vert.sort(key=lambda t: (t[0], t[1]))
    for x, y1, y2 in vert:
        merged = False
        for idx, (ox1, oy1, ox2, oy2) in enumerate(v_out):
            if abs(ox1 - ox2) < 1.0 and abs(x - ox1) <= tol_px and not (y2 < oy1 - tol_px or y1 > oy2 + tol_px):
                v_out[idx] = ((ox1 + x) / 2.0, min(oy1, y1), (ox1 + x) / 2.0, max(oy2, y2))
                merged = True
                break
        if not merged:
            v_out.append((x, y1, x, y2))

    return out + v_out + diag[:40]


def _calibrate_px_to_meters_from_dimensions(
    dim_items: List[Tuple[str, float, LengthUnit, float, float, float]],  # (txt, raw_v, u, meters, px_x, px_y)
    segments_px: List[Tuple[float, float, float, float]],
    img_w: int,
    img_h: int,
    full_text: str,
    reference_dimension_m: Optional[float] = None,
    reference_span_px: Optional[float] = None,
) -> Tuple[float, LengthUnit, bool, str, List[DimensionConflict]]:
    """
    Determine real-world meters-per-pixel using priority order:
    1. User explicit calibration measurement
    2. Explicit dimension annotations matched to parallel wall segments
    3. Explicit scale notation (for PDFs where physical paper inches/points are known)
    4. Uncalibrated conservative estimate (flagged needs_scale_calibration=True)
    """
    conflicts: List[DimensionConflict] = []

    if reference_dimension_m and reference_span_px and reference_span_px > 5:
        return reference_dimension_m / reference_span_px, "m", True, "user_reference", conflicts

    if reference_dimension_m and segments_px:
        longest_px = max(math.hypot(x2 - x1, y2 - y1) for x1, y1, x2, y2 in segments_px)
        if longest_px > 10:
            return reference_dimension_m / longest_px, "m", True, "user_reference", conflicts

    # Match dimension text to nearest parallel wall segment
    scale_samples: List[Tuple[float, float, LengthUnit, str, float, float]] = []
    for txt, raw_v, u, meters, dx, dy in dim_items:
        if meters < 0.4 or meters > 300.0 or not segments_px:
            continue
        # Find nearest segment within reasonable proximity
        best_seg = min(
            segments_px,
            key=lambda s: LineString([(s[0], s[1]), (s[2], s[3])]).distance(LineString([(dx, dy), (dx + 0.1, dy + 0.1)])),
        )
        seg_px = math.hypot(best_seg[2] - best_seg[0], best_seg[3] - best_seg[1])
        dist_px = LineString([(best_seg[0], best_seg[1]), (best_seg[2], best_seg[3])]).distance(
            LineString([(dx, dy), (dx + 0.1, dy + 0.1)])
        )
        if seg_px > 20.0 and dist_px < max(img_w, img_h) * 0.18:
            ratio = meters / seg_px
            scale_samples.append((ratio, meters, u, txt, seg_px, dist_px))

    if scale_samples:
        ratios = sorted(s[0] for s in scale_samples)
        median_ratio = ratios[len(ratios) // 2]
        chosen_unit = scale_samples[0][2]
        # Check for conflicting dimensions (>15% discrepancy against median scale)
        for ratio, meters, _, txt, seg_px, _ in scale_samples:
            scaled_m = seg_px * median_ratio
            rel = abs(scaled_m - meters) / max(scaled_m, meters)
            if rel > 0.18:
                conflicts.append(
                    DimensionConflict(
                        id=f"conf-{len(conflicts) + 1}",
                        description=f"Dimension '{txt}' ({meters:.2f} m) differs from drawing scale proportion ({scaled_m:.2f} m).",
                        measured_value_m=round(scaled_m, 2),
                        annotated_value_m=round(meters, 2),
                    )
                )
        return median_ratio, chosen_unit, True, "explicit_dimensions", conflicts

    # If dimension text exists even without a close parallel segment, use largest dimension vs outer span
    if dim_items:
        largest = max(dim_items, key=lambda d: d[3])
        if segments_px:
            xs = [p for s in segments_px for p in (s[0], s[2])]
            ys = [p for s in segments_px for p in (s[1], s[3])]
            span_px = max(max(xs) - min(xs), max(ys) - min(ys))
            if span_px > 20:
                return largest[3] / span_px, largest[2], True, "explicit_dimensions_span", conflicts

    # Fallback uncalibrated scale: NEVER present as calibrated accuracy
    span_fallback = max(100.0, float(max(img_w, img_h)) * 0.72)
    return 12.0 / span_fallback, "m", False, "uncalibrated_estimate", conflicts


def _build_plan_from_extracted_geometry(
    plan_id: str,
    filename: str,
    source_format: DrawingFormat,
    bgr_preview: np.ndarray,
    segments_px: List[Tuple[float, float, float, float]],
    boxes_px: List[Tuple[float, float, float, float]],
    ocr_tokens: List[OcrToken],
    full_text: str,
    pages: List[PageInfo],
    selected_page_index: int,
    paper_points_scale: Optional[float] = None,  # If vector PDF has Scale 1:N on known 72pt=1in page
    reference_dimension_m: Optional[float] = None,
    reference_span_px: Optional[float] = None,
    building_height_override_m: Optional[float] = None,
    roof_type_override: Optional[str] = None,
) -> BuildingPlanModel:
    ih, iw = bgr_preview.shape[:2]
    is_photo = source_format in ("png", "jpg", "jpeg", "webp") and _is_likely_photograph(bgr_preview)

    # Parse dimension annotations from OCR/PDF text tokens
    dim_items: List[Tuple[str, float, LengthUnit, float, float, float]] = []
    label_tokens: List[Tuple[str, float, float]] = []
    for tok in ocr_tokens:
        px_x = (tok.x_mid / 1000.0) * iw
        px_y = (tok.y_mid / 1000.0) * ih
        label_tokens.append((tok.text, px_x, px_y))
        pdim = parse_architectural_dimension(tok.text)
        if pdim:
            dim_items.append((tok.text, pdim[0], pdim[1], pdim[2], px_x, px_y))

    # Also check merged multi-token lines for split dimensions like "37'" + "6\""
    for line in full_text.splitlines():
        pdim = parse_architectural_dimension(line)
        if pdim and not any(d[0] == line.strip() for d in dim_items):
            dim_items.append((line.strip()[:30], pdim[0], pdim[1], pdim[2], iw / 2.0, ih / 2.0))

    m_per_px, source_unit, scale_calibrated, scale_source, conflicts = _calibrate_px_to_meters_from_dimensions(
        dim_items=dim_items,
        segments_px=segments_px,
        img_w=iw,
        img_h=ih,
        full_text=full_text,
        reference_dimension_m=reference_dimension_m,
        reference_span_px=reference_span_px,
    )

    # If vector PDF had Scale 1:100 etc. and no explicit dimension overrides
    if not scale_calibrated and paper_points_scale is not None:
        scale_note = _detect_scale_notation_factor(full_text)
        if scale_note:
            denom, label = scale_note
            # 1 PDF point = 1/72 inch = 0.0254/72 m on paper
            m_per_px = paper_points_scale * denom
            scale_calibrated = True
            scale_source = label

    # Build metric wall segments centered cleanly from pixel bounding box
    if not segments_px and boxes_px:
        bx1, by1, bx2, by2 = max(boxes_px, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        segments_px = [
            (bx1, by1, bx2, by1),
            (bx2, by1, bx2, by2),
            (bx2, by2, bx1, by2),
            (bx1, by2, bx1, by1),
        ]
    elif not segments_px:
        # Minimal fallback frame (marked uncalibrated!) so user can inspect & calibrate
        pad_x, pad_y = iw * 0.15, ih * 0.15
        segments_px = [
            (pad_x, pad_y, iw - pad_x, pad_y),
            (iw - pad_x, pad_y, iw - pad_x, ih - pad_y),
            (iw - pad_x, ih - pad_y, pad_x, ih - pad_y),
            (pad_x, ih - pad_y, pad_x, pad_y),
        ]

    all_px_x = [p for s in segments_px for p in (s[0], s[2])]
    all_px_y = [p for s in segments_px for p in (s[1], s[3])]
    min_px_x, max_px_x = min(all_px_x), max(all_px_x)
    min_px_y, max_px_y = min(all_px_y), max(all_px_y)

    # Metric conversion (flip pixel Y so +Y is North)
    def px_to_m(px_x: float, px_y: float) -> Point2D:
        return Point2D(
            x=round((px_x - min_px_x) * m_per_px, 3),
            y=round((max_px_y - px_y) * m_per_px, 3),
        )

    height_m = float(building_height_override_m or 3.2)
    height_assumed = building_height_override_m is None

    walls: List[WallSegment] = []
    for x1, y1, x2, y2 in segments_px:
        p1, p2 = px_to_m(x1, y1), px_to_m(x2, y2)
        slen = math.hypot(p2.x - p1.x, p2.y - p1.y)
        if slen < 0.35:
            continue
        walls.append(
            WallSegment(
                id=f"wall-{len(walls) + 1}",
                start=p1,
                end=p2,
                thickness_m=0.23,
                height_m=height_m,
                is_exterior=False,
                length_m=round(slen, 3),
                source_state="confirmed" if scale_calibrated else "ai_detected",
                confidence=0.84 if scale_calibrated else 0.58,
            )
        )

    footprint = compute_bounding_footprint_from_walls(walls)
    if len(footprint) >= 3 and walls:
        fp_ring = Polygon([(p.x, p.y) for p in footprint]).exterior
        for w in walls:
            mid = LineString([(w.start.x, w.start.y), (w.end.x, w.end.y)]).interpolate(0.5, normalized=True)
            if fp_ring.distance(mid) <= 0.45:
                w.is_exterior = True

    # Detect rooftop obstructions & rooms from label tokens inside inner boxes
    structural_elements: List[StructuralElement] = []
    rooms: List[RoomPolygon] = []
    fp_area, fminx, fminy, fmaxx, fmaxy = polygon_area_and_bounds(footprint)

    for bx1, by1, bx2, by2 in boxes_px:
        p_tl = px_to_m(bx1, by1)
        p_br = px_to_m(bx2, by2)
        poly_pts = [
            Point2D(x=p_tl.x, y=p_br.y),
            Point2D(x=p_br.x, y=p_br.y),
            Point2D(x=p_br.x, y=p_tl.y),
            Point2D(x=p_tl.x, y=p_tl.y),
        ]
        b_area, *_ = polygon_area_and_bounds(poly_pts)
        if b_area < 0.35 or (fp_area > 0 and b_area > fp_area * 0.85):
            continue

        # Check OCR labels falling inside this box
        inside_labels = [
            txt.lower()
            for txt, tx, ty in label_tokens
            if bx1 <= tx <= bx2 and by1 <= ty <= by2
        ]
        joined_inside = " ".join(inside_labels)
        if any(k in joined_inside for k in ("tank", "oht", "water")):
            structural_elements.append(
                StructuralElement(
                    id=f"obs-{len(structural_elements) + 1}",
                    kind="water_tank",
                    label="Water Tank",
                    polygon=poly_pts,
                    height_m=1.6,
                    elevation_base_m=height_m,
                    area_sqm=b_area,
                    on_roof=True,
                    source_state="ai_detected",
                    confidence=0.78,
                )
            )
        elif any(k in joined_inside for k in ("stair", "headroom", "mumty")):
            structural_elements.append(
                StructuralElement(
                    id=f"obs-{len(structural_elements) + 1}",
                    kind="stair_headroom",
                    label="Stair Headroom",
                    polygon=poly_pts,
                    height_m=2.2,
                    elevation_base_m=height_m,
                    area_sqm=b_area,
                    on_roof=True,
                    source_state="ai_detected",
                    confidence=0.78,
                )
            )
        elif any(k in joined_inside for k in ("lift", "hvac", "ahu", "solar water")):
            structural_elements.append(
                StructuralElement(
                    id=f"obs-{len(structural_elements) + 1}",
                    kind="hvac" if "hvac" in joined_inside or "ahu" in joined_inside else "lift_room",
                    label="Roof Equipment / Lift Room",
                    polygon=poly_pts,
                    height_m=1.8,
                    elevation_base_m=height_m,
                    area_sqm=b_area,
                    on_roof=True,
                    source_state="ai_detected",
                    confidence=0.74,
                )
            )
        elif any(k in joined_inside for k in ("bed", "kitchen", "living", "hall", "dining", "bath", "toilet")):
            rooms.append(
                RoomPolygon(
                    id=f"room-{len(rooms) + 1}",
                    name=joined_inside[:32].title(),
                    polygon=poly_pts,
                    area_sqm=b_area,
                    source_state="ai_detected",
                )
            )

    classification, class_note = classify_drawing_text(full_text)
    if is_photo:
        classification = "photograph"
        class_note = (
            "Uploaded image appears to be a photograph rather than a dimensioned architectural CAD plan. "
            "Visual interpretation is available, and scale calibration with a known real-world measurement is required before dimensional placement."
        )

    has_explicit_roof = classification == "rooftop_plan"
    roof_type = roof_type_override or ("sloped" if "slope" in full_text.lower() or "pitch" in full_text.lower() else "flat")
    roof_regions = [
        RoofRegion(
            id="roof-1",
            name="Primary Roof Surface" if has_explicit_roof else "Preliminary Roof (From Building Plan)",
            polygon=footprint,
            roof_type=roof_type,  # type: ignore[arg-type]
            elevation_m=height_m,
            slope_deg=15.0 if roof_type == "sloped" else 0.0,
            azimuth_deg=180.0,
            gross_area_sqm=fp_area,
            source_state="confirmed" if (has_explicit_roof and scale_calibrated) else "ai_detected",
            confidence=0.84 if scale_calibrated else 0.50,
        )
    ]

    dim_models = [
        DimensionAnnotation(
            id=f"dim-{idx + 1}",
            text=txt,
            value_in_source_unit=raw_v,
            source_unit=u,
            value_m=meters,
            position=px_to_m(dx, dy),
            confidence=0.84,
        )
        for idx, (txt, raw_v, u, meters, dx, dy) in enumerate(dim_items[:40])
    ]

    preview_url, pw, ph, prev_scale = _encode_bgr_preview_data_url(bgr_preview)
    # Affine transform mapping metric (x_m, y_m) -> preview PNG pixel coordinates
    # px_x = (min_px_x + x_m / m_per_px) * prev_scale
    # px_y = (max_px_y - y_m / m_per_px) * prev_scale
    px_per_m_preview = prev_scale / max(1e-6, m_per_px)
    origin_px_preview = (round(min_px_x * prev_scale, 2), round(max_px_y * prev_scale, 2))

    warnings: List[str] = []
    if not scale_calibrated:
        warnings.append(
            "No calibrated drawing scale or explicit dimension annotations were detected. "
            "Draw a reference calibration line or enter the overall building width/length before generating final 3D placement."
        )
    if is_photo:
        warnings.append(
            "Photographs cannot provide structural precision without manual scale calibration and site verification."
        )
    if not has_explicit_roof:
        warnings.append(
            "Drawing appears to be a floor/layout plan without an explicit roof layer; roof area is preliminarily derived from exterior walls."
        )
    if height_assumed:
        warnings.append(f"Wall/building height defaulted to {height_m:.1f} m; adjust if multi-storey.")

    facades = build_facades_from_footprint(footprint, walls, [], height_m)
    overall_conf = 0.85 if (scale_calibrated and not is_photo) else (0.58 if scale_calibrated else 0.42)

    return BuildingPlanModel(
        plan_id=plan_id,
        version=1,
        filename=filename,
        source_format=source_format,
        classification=classification,
        classification_note=class_note,
        source_unit=source_unit,
        scale_calibrated=scale_calibrated,
        needs_scale_calibration=not scale_calibrated,
        scale_source=scale_source,
        scale_meters_per_pixel=round(m_per_px, 6),
        has_explicit_roof_plan=has_explicit_roof,
        is_floor_plan_inferred_roof=not has_explicit_roof,
        building_width_m=round(fmaxx - fminx, 2),
        building_length_m=round(fmaxy - fminy, 2),
        building_height_m=height_m,
        height_is_assumed=height_assumed,
        floor_count=1,
        selected_page_index=selected_page_index,
        pages=pages,
        footprint_polygon=footprint,
        walls=walls,
        openings=[],
        rooms=rooms,
        structural_elements=structural_elements,
        roof_regions=roof_regions,
        facades=facades,
        dimensions=dim_models,
        conflicts=conflicts,
        overall_confidence=overall_conf,
        warnings=warnings,
        preview_image_data_url=preview_url,
        preview_width_px=pw,
        preview_height_px=ph,
        metric_origin_in_preview_px=origin_px_preview,
        preview_px_per_meter=round(px_per_m_preview, 3),
    )


def parse_pdf_architectural_plan(
    file_path: Path,
    plan_id: str,
    filename: str,
    page_index: int = 0,
    reference_dimension_m: Optional[float] = None,
    reference_span_px: Optional[float] = None,
    building_height_override_m: Optional[float] = None,
    roof_type_override: Optional[str] = None,
) -> BuildingPlanModel:
    """Inspect multi-page PDF, classify all sheets, and extract vector or scanned geometry from the selected sheet."""
    pages_info: List[PageInfo] = []
    with fitz.open(file_path) as doc:
        for i in range(doc.page_count):
            pg = doc.load_page(i)
            txt = (pg.get_text("text") or "").strip()
            cls, _ = classify_drawing_text(txt)
            pages_info.append(
                PageInfo(
                    page_index=i,
                    classification=cls,
                    label=f"Sheet {i + 1}: {cls.replace('_', ' ').title()}",
                    confidence=0.85 if len(txt) > 30 else 0.50,
                )
            )

        sel_idx = max(0, min(page_index, doc.page_count - 1))
        page = doc.load_page(sel_idx)
        dpi = 180
        zoom = dpi / 72.0
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        img_arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        bgr = cv2.cvtColor(img_arr, cv2.COLOR_RGB2BGR)

        # Extract native vector drawings if available
        drawings = page.get_drawings() or []
        segments_px: List[Tuple[float, float, float, float]] = []
        boxes_px: List[Tuple[float, float, float, float]] = []
        pw_pt, ph_pt = float(page.rect.width), float(page.rect.height)
        page_area_px = (pw_pt * zoom) * (ph_pt * zoom)

        for d in drawings:
            rect = d.get("rect")
            if rect:
                rw, rh = (rect.x1 - rect.x0) * zoom, (rect.y1 - rect.y0) * zoom
                area = rw * rh
                if 225.0 < area < page_area_px * 0.90:
                    boxes_px.append((rect.x0 * zoom, rect.y0 * zoom, rect.x1 * zoom, rect.y1 * zoom))
            for item in d.get("items", []):
                op = item[0]
                if op == "l":
                    p1, p2 = item[1], item[2]
                    if math.hypot(p2.x - p1.x, p2.y - p1.y) * zoom > 18.0:
                        segments_px.append((p1.x * zoom, p1.y * zoom, p2.x * zoom, p2.y * zoom))
                elif op == "re":
                    r = item[1]
                    x0, y0, x1, y1 = r.x0 * zoom, r.y0 * zoom, r.x1 * zoom, r.y1 * zoom
                    if (x1 - x0) > 18 and (y1 - y0) > 18 and (x1 - x0) * (y1 - y0) < page_area_px * 0.92:
                        segments_px.extend(
                            [(x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)]
                        )

        # Native words -> OcrTokens
        words = page.get_text("words") or []
        tokens: List[OcrToken] = []
        for w in words:
            txt = str(w[4]).strip()
            if txt:
                tokens.append(
                    OcrToken(
                        x1=(float(w[0]) / max(1.0, pw_pt)) * 1000.0,
                        y1=(float(w[1]) / max(1.0, ph_pt)) * 1000.0,
                        x2=(float(w[2]) / max(1.0, pw_pt)) * 1000.0,
                        y2=(float(w[3]) / max(1.0, ph_pt)) * 1000.0,
                        text=txt,
                        confidence=0.96,
                        page=0,
                    )
                )
        full_text = (page.get_text("text") or "").strip()

    # If PDF is scanned (few vector segments or few native words), augment with CV + RapidOCR
    if len(segments_px) < 4:
        cv_segs, cv_boxes = _extract_structural_lines_cv(bgr)
        segments_px = cv_segs
        if not boxes_px:
            boxes_px = cv_boxes
    if len(tokens) < 4:
        ocr_res = LocalSpatialOcrProvider()._run_image_ocr([cv2.imencode(".png", bgr)[1].tobytes()], "pdf-cad-ocr", [])
        tokens = ocr_res.tokens
        full_text = ocr_res.text

    # Physical paper meters per pixel on PDF page (1 inch = 0.0254m = 72pt = 72*zoom px)
    paper_m_per_px = 0.0254 / (72.0 * zoom)

    return _build_plan_from_extracted_geometry(
        plan_id=plan_id,
        filename=filename,
        source_format="pdf",
        bgr_preview=bgr,
        segments_px=segments_px,
        boxes_px=boxes_px,
        ocr_tokens=tokens,
        full_text=full_text,
        pages=pages_info,
        selected_page_index=sel_idx,
        paper_points_scale=paper_m_per_px,
        reference_dimension_m=reference_dimension_m,
        reference_span_px=reference_span_px,
        building_height_override_m=building_height_override_m,
        roof_type_override=roof_type_override,
    )


def parse_image_architectural_plan(
    file_path: Path,
    plan_id: str,
    filename: str,
    source_format: DrawingFormat,
    reference_dimension_m: Optional[float] = None,
    reference_span_px: Optional[float] = None,
    building_height_override_m: Optional[float] = None,
    roof_type_override: Optional[str] = None,
) -> BuildingPlanModel:
    """Analyze raster architectural drawings or photographs using CV wall/contour detection + RapidOCR."""
    raw_bytes = file_path.read_bytes()
    with Image.open(io.BytesIO(raw_bytes)) as pil_im:
        pil_im = ImageOps.exif_transpose(pil_im)
        if pil_im.mode != "RGB":
            pil_im = pil_im.convert("RGB")
        bgr = cv2.cvtColor(np.array(pil_im), cv2.COLOR_RGB2BGR)

    segments_px, boxes_px = _extract_structural_lines_cv(bgr)
    ocr_res = LocalSpatialOcrProvider().extract_text(file_path, f"image/{source_format}")

    return _build_plan_from_extracted_geometry(
        plan_id=plan_id,
        filename=filename,
        source_format=source_format,
        bgr_preview=bgr,
        segments_px=segments_px,
        boxes_px=boxes_px,
        ocr_tokens=ocr_res.tokens,
        full_text=ocr_res.text,
        pages=[
            PageInfo(
                page_index=0,
                classification=classify_drawing_text(ocr_res.text)[0],
                label="Uploaded Image",
                confidence=0.80,
            )
        ],
        selected_page_index=0,
        paper_points_scale=None,
        reference_dimension_m=reference_dimension_m,
        reference_span_px=reference_span_px,
        building_height_override_m=building_height_override_m,
        roof_type_override=roof_type_override,
    )
