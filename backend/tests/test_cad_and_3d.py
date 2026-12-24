"""Comprehensive CAD-to-3D architectural ingestion, calibration, placement, facade, and combined PDF tests."""

import io
import math
from pathlib import Path
import tempfile
import unittest

import ezdxf
from fastapi.testclient import TestClient
import fitz
from PIL import Image
from shapely.geometry import Polygon, box

from app.main import app
from app.schemas.bill import StructuredBillData
from app.schemas.cad import CadPlacementRequest
from app.schemas.solar import SolarEstimateRequest
from app.services.cad_dwg_converter import get_dwg_converter
from app.services.roof_placement_engine import run_cad_solar_placement
from app.services.solar_engine import run_solar_estimation

client = TestClient(app)


def _create_dxf_bytes(units_code: int = 4, scale: float = 1000.0) -> bytes:
    """
    Create a dimensioned 12m x 10m multi-layer architectural DXF (with door, window, column,
    roof polygon, water tank, stair headroom) in mm (scale=1000) or feet (units=2, scale=3.28084).
    """
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = units_code
    msp = doc.modelspace()

    w, l = 12.0 * scale, 10.0 * scale
    # Exterior walls
    msp.add_lwpolyline([(0, 0), (w, 0), (w, l), (0, l)], close=True, dxfattribs={"layer": "A-WALL-EXT"})
    # Interior partition wall
    msp.add_line((6.0 * scale, 0), (6.0 * scale, l), dxfattribs={"layer": "WALL"})
    # Door & Window along South (y=0) exterior wall
    msp.add_line((1.2 * scale, 0), (2.2 * scale, 0), dxfattribs={"layer": "DOOR"})
    msp.add_line((7.0 * scale, 0), (9.0 * scale, 0), dxfattribs={"layer": "WINDOW"})
    # Roof region & rooftop obstacles
    msp.add_lwpolyline([(0, 0), (w, 0), (w, l), (0, l)], close=True, dxfattribs={"layer": "ROOF"})
    # Water tank (1.8m x 1.8m) at top-left
    msp.add_lwpolyline(
        [(0.8 * scale, 7.2 * scale), (2.6 * scale, 7.2 * scale), (2.6 * scale, 9.0 * scale), (0.8 * scale, 9.0 * scale)],
        close=True,
        dxfattribs={"layer": "WATER_TANK"},
    )
    # Stair headroom (2.5m x 2.0m) at top-right
    msp.add_lwpolyline(
        [(8.5 * scale, 7.0 * scale), (11.0 * scale, 7.0 * scale), (11.0 * scale, 9.0 * scale), (8.5 * scale, 9.0 * scale)],
        close=True,
        dxfattribs={"layer": "STAIR_HEADROOM"},
    )
    msp.add_text("ROOF PLAN 12.0 m x 10.0 m", dxfattribs={"layer": "TEXT", "insert": (1.0 * scale, 5.0 * scale)})

    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tf:
        p = Path(tf.name)
    try:
        doc.saveas(str(p))
        return p.read_bytes()
    finally:
        p.unlink(missing_ok=True)


def _create_svg_bytes() -> bytes:
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="12000mm" height="10000mm" viewBox="0 0 1200 1000">
      <g id="ROOF">
        <rect x="0" y="0" width="1200" height="1000" fill="none" stroke="black" />
      </g>
      <g id="WATER_TANK">
        <rect x="100" y="100" width="180" height="180" fill="gray" />
      </g>
      <text x="500" y="500">ROOF TERRACE PLAN</text>
    </svg>"""
    return svg.encode("utf-8")


def _create_multipage_arch_pdf_bytes() -> bytes:
    doc = fitz.open()
    # Page 0: Floor Plan
    p0 = doc.new_page(width=600, height=480)
    p0.insert_text((40, 30), "GROUND FLOOR PLAN - BEDROOM & KITCHEN", fontsize=12)
    p0.draw_rect(fitz.Rect(80, 80, 440, 380), width=2)
    p0.draw_line((260, 80), (260, 380), width=1.5)
    p0.insert_text((230, 405), "12.0 m", fontsize=11)
    p0.insert_text((450, 230), "10.0 m", fontsize=11)

    # Page 1: Rooftop Plan
    p1 = doc.new_page(width=600, height=480)
    p1.insert_text((40, 30), "TERRACE ROOFTOP PLAN - WATER TANK & PARAPET", fontsize=12)
    p1.draw_rect(fitz.Rect(80, 80, 440, 380), width=2)
    p1.draw_rect(fitz.Rect(100, 100, 160, 160), width=1.5)
    p1.insert_text((105, 130), "WATER TANK", fontsize=8)
    p1.insert_text((230, 405), "12.0 m", fontsize=11)
    p1.insert_text((450, 230), "10.0 m", fontsize=11)
    return doc.tobytes()


class TestCadAnd3D(unittest.TestCase):
    def test_dxf_mm_and_ft_consistency_and_collision_free_placement(self):
        # 1. Upload & analyze 12m x 10m DXF in millimetres
        dxf_mm = _create_dxf_bytes(units_code=4, scale=1000.0)
        up = client.post("/api/cad/upload", files={"file": ("house_mm.dxf", dxf_mm, "application/octet-stream")})
        self.assertEqual(up.status_code, 200)
        an = client.post("/api/cad/analyze", json={"plan_id": up.json()["plan_id"]})
        self.assertEqual(an.status_code, 200)
        plan_mm = an.json()
        self.assertTrue(plan_mm["scale_calibrated"])
        self.assertEqual(plan_mm["source_unit"], "mm")
        self.assertAlmostEqual(plan_mm["building_width_m"], 12.0, delta=0.1)
        self.assertAlmostEqual(plan_mm["building_length_m"], 10.0, delta=0.1)
        self.assertGreaterEqual(len(plan_mm["openings"]), 2)

        # 2. Equivalent DXF in feet (~39.37ft x 32.81ft -> 12m x 10m)
        dxf_ft = _create_dxf_bytes(units_code=2, scale=1.0 / 0.3048)
        up_ft = client.post("/api/cad/upload", files={"file": ("house_ft.dxf", dxf_ft, "application/octet-stream")})
        an_ft = client.post("/api/cad/analyze", json={"plan_id": up_ft.json()["plan_id"]})
        self.assertEqual(an_ft.status_code, 200)
        plan_ft = an_ft.json()
        self.assertAlmostEqual(plan_ft["building_width_m"], 12.0, delta=0.15)
        self.assertAlmostEqual(plan_ft["building_length_m"], 10.0, delta=0.15)

        # 3. Run placement & verify zero panel collisions / obstacle intersections
        pl_resp = client.post(
            "/api/cad/placement",
            json={
                "plan": plan_mm,
                "panel_tech_id": "rigid-topcon",
                "orientation": "auto",
                "tilt_deg": 13.0,
                "edge_setback_m": 0.45,
                "include_facade_solar": True,
                "location_key": "tamil-nadu",
                "system_type": "on_grid",
            },
        )
        self.assertEqual(pl_resp.status_code, 200)
        pl = pl_resp.json()
        self.assertAlmostEqual(pl["total_roof_area_sqm"], 120.0, delta=1.0)
        self.assertLess(pl["usable_roof_area_sqm"], pl["total_roof_area_sqm"])
        self.assertGreater(pl["max_feasible_panels"], 10)

        # Verify strictly zero panel overlap with obstacles or pairwise panel overlap
        obs_polys = [Polygon([(pt["x"], pt["y"]) for pt in el["polygon"]]) for el in plan_mm["structural_elements"] if el["on_roof"]]
        panel_boxes = []
        for p in pl["rooftop_panels"]:
            pd = p["length_m"] * math.cos(math.radians(p["tilt_deg"]))
            pb = box(
                p["center_x_m"] - p["width_m"] / 2.0,
                p["center_z_m"] - pd / 2.0,
                p["center_x_m"] + p["width_m"] / 2.0,
                p["center_z_m"] + pd / 2.0,
            )
            for ob in obs_polys:
                self.assertFalse(pb.intersects(ob))
            for prev_pb in panel_boxes:
                self.assertLess(pb.intersection(prev_pb).area, 1e-4)
            panel_boxes.append(pb)

        # 4. Switch module tech to flexible CIGS 380Wp & verify catalog dimensions reflected
        pl_cigs = client.post(
            "/api/cad/placement",
            json={
                "plan": plan_mm,
                "panel_tech_id": "flexible-cigs",
                "orientation": "landscape",
                "tilt_deg": 5.0,
                "edge_setback_m": 0.45,
                "include_facade_solar": True,
                "location_key": "tamil-nadu",
                "system_type": "on_grid",
            },
        )
        self.assertEqual(pl_cigs.status_code, 200)
        self.assertEqual(pl_cigs.json()["module_spec"]["wattage_wp"], 380)
        self.assertEqual(pl_cigs.json()["chosen_orientation"], "landscape")

    def test_svg_and_multipage_pdf_and_combined_report(self):
        # SVG test
        svg_bytes = _create_svg_bytes()
        up_svg = client.post("/api/cad/upload", files={"file": ("roof.svg", svg_bytes, "image/svg+xml")})
        self.assertEqual(up_svg.status_code, 200)
        an_svg = client.post("/api/cad/analyze", json={"plan_id": up_svg.json()["plan_id"]})
        self.assertEqual(an_svg.status_code, 200)
        self.assertAlmostEqual(an_svg.json()["building_width_m"], 12.0, delta=0.5)

        # Multi-page PDF test (select sheet 1 = Rooftop Plan)
        pdf_bytes = _create_multipage_arch_pdf_bytes()
        up_pdf = client.post("/api/cad/upload", files={"file": ("arch_set.pdf", pdf_bytes, "application/pdf")})
        self.assertEqual(up_pdf.status_code, 200)
        self.assertEqual(up_pdf.json()["page_count"], 2)

        an_pdf = client.post("/api/cad/analyze", json={"plan_id": up_pdf.json()["plan_id"], "page_index": 1})
        self.assertEqual(an_pdf.status_code, 200)
        plan_pdf = an_pdf.json()
        self.assertEqual(plan_pdf["classification"], "rooftop_plan")
        self.assertTrue(plan_pdf["scale_calibrated"])
        self.assertAlmostEqual(plan_pdf["building_width_m"], 12.0, delta=0.6)

        # Calibrate building height & generate combined bill + CAD PDF report
        cal = client.post(
            "/api/cad/calibrate",
            json={"plan": plan_pdf, "confirmed_height_m": 6.4, "floor_count": 2, "user_confirmed": True},
        )
        self.assertEqual(cal.status_code, 200)
        confirmed_plan = cal.json()
        self.assertEqual(confirmed_plan["building_height_m"], 6.4)

        bill = StructuredBillData(
            electricity_provider="TANGEDCO (TNPDCL)",
            tariff_category="Domestic",
            units_consumed=420.0,
            total_bill_amount=3100.0,
            billing_days=30,
        )
        bill_est = run_solar_estimation(SolarEstimateRequest(bill_data=bill))
        pl_comb = client.post(
            "/api/cad/placement",
            json={
                "plan": confirmed_plan,
                "panel_tech_id": "rigid-topcon",
                "bill_data": bill.model_dump(),
                "bill_estimate": bill_est.model_dump(),
            },
        )
        self.assertEqual(pl_comb.status_code, 200)
        pl_json = pl_comb.json()

        # Verify financial consistency with existing SolarIQ report
        opt3 = next(o for o in pl_json["capacity_options"] if o["target_kw"] == 3)
        bill3 = next(e for e in bill_est.estimates if e.capacity_kw == 3)
        self.assertEqual(opt3["estimated_installation_cost_inr"], bill3.installation_cost_inr)

        rep = client.post(
            "/api/report/combined",
            json={
                "plan": confirmed_plan,
                "placement": pl_json,
                "bill_data": bill.model_dump(),
                "estimate": bill_est.model_dump(),
                "selected_capacity_kw": 3,
            },
        )
        self.assertEqual(rep.status_code, 200)
        self.assertTrue(rep.content.startswith(b"%PDF-"))
        with fitz.open(stream=rep.content, filetype="pdf") as gen_pdf:
            text = "\n".join(pg.get_text("text") for pg in gen_pdf)
            self.assertIn("SolarIQ", text)
            self.assertIn("Facade Solar Feasibility", text)

    def test_uncalibrated_photo_and_dwg_honest_handling_and_small_roof_cap(self):
        # Uncalibrated photo / image must NOT silently claim calibrated scale
        im = Image.new("RGB", (600, 450), color=(90, 110, 80))
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        up_img = client.post("/api/cad/upload", files={"file": ("roof_photo.png", buf.getvalue(), "image/png")})
        self.assertEqual(up_img.status_code, 200)
        an_img = client.post("/api/cad/analyze", json={"plan_id": up_img.json()["plan_id"]})
        self.assertEqual(an_img.status_code, 200)
        self.assertFalse(an_img.json()["scale_calibrated"])
        self.assertTrue(an_img.json()["needs_scale_calibration"])

        # Calibrate via 2-point line or confirmed width/length -> turns calibrated!
        cal = client.post(
            "/api/cad/calibrate",
            json={
                "plan": an_img.json(),
                "confirmed_width_m": 4.5,
                "confirmed_length_m": 4.0,
                "user_confirmed": True,
            },
        )
        self.assertEqual(cal.status_code, 200)
        small_plan = cal.json()
        self.assertTrue(small_plan["scale_calibrated"])

        # Small 4.5m x 4.0m roof cannot fit 5 kW (10 panels) -> must report roof limit honestly
        pl_small = client.post(
            "/api/cad/placement",
            json={"plan": small_plan, "target_capacity_kw": 5},
        )
        self.assertEqual(pl_small.status_code, 200)
        opt5 = next(o for o in pl_small.json()["capacity_options"] if o["target_kw"] == 5)
        self.assertFalse(opt5["fits_on_roof"])
        self.assertIsNotNone(opt5["limitation_note"])

        # DWG without external converter must fail honestly with 422 (and reject fake AC signature with 400)
        bad_dwg = client.post("/api/cad/upload", files={"file": ("fake.dwg", b"NOTADWG", "application/acad")})
        self.assertEqual(bad_dwg.status_code, 400)

        if not get_dwg_converter().is_available():
            valid_dwg_hdr = client.post(
                "/api/cad/upload",
                files={"file": ("plan.dwg", b"AC1032" + b"\x00" * 64, "application/acad")},
            )
            self.assertEqual(valid_dwg_hdr.status_code, 200)
            an_dwg = client.post("/api/cad/analyze", json={"plan_id": valid_dwg_hdr.json()["plan_id"]})
            self.assertEqual(an_dwg.status_code, 422)
            self.assertIn("dwg", an_dwg.json()["detail"].lower())

    def test_upload_recovers_if_temp_directory_deleted(self):
        import shutil
        from app.services.runtime_state import cad_store, document_store

        shutil.rmtree(cad_store.base_dir, ignore_errors=True)
        shutil.rmtree(document_store.base_dir, ignore_errors=True)

        im = Image.new("RGB", (200, 200), color=(245, 245, 245))
        buf = io.BytesIO()
        im.save(buf, format="JPEG")
        jpg_bytes = buf.getvalue()

        cad_up = client.post("/api/cad/upload", files={"file": ("plan.jpg", jpg_bytes, "image/jpeg")})
        self.assertEqual(cad_up.status_code, 200)
        cad_store.delete(cad_up.json()["plan_id"])

        bill_up = client.post("/api/bill/upload", files={"file": ("bill.jpg", jpg_bytes, "image/jpeg")})
        self.assertEqual(bill_up.status_code, 200)
        document_store.delete(bill_up.json()["document_id"])


if __name__ == "__main__":
    unittest.main()
