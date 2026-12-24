"""Comprehensive tests for SolarIQ Engineering Documentation & Automated BOQ Generation System."""

import io
import unittest
import zipfile

import openpyxl
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.bill import ConsumptionMetrics, StructuredBillData
from app.schemas.cad import BuildingPlanModel, PlacedSolarPanel3D, Point2D, RoofRegion
from app.schemas.engineering import EngineeringPackageRequest, EngineeringSiteInputs


def _sample_bill() -> StructuredBillData:
    return StructuredBillData(
        consumer_name="A. Karthik",
        consumer_number="05-123-456-789",
        electricity_provider="TANGEDCO",
        service_address="Chennai, Tamil Nadu",
        tariff_category="Domestic",
        billing_period="Nov-Dec 2026",
        previous_reading=1200.0,
        current_reading=1900.0,
        units_consumed=700.0,
        fixed_charges=0.0,
        energy_charges=4200.0,
        total_bill_amount=4200.0,
        sanctioned_load=5.0,
        billing_days=60,
    )


def _sample_cad_and_panels():
    from app.config.pricing_config import get_panel_spec
    from app.schemas.cad import CadPlacementResponse, RoofRegionAnalysis
    from app.config.pricing_config import resolve_govt_scheme

    plan = BuildingPlanModel(
        plan_id="plan-test-001",
        filename="house_roof.dxf",
        source_format="dxf",
        classification="rooftop_plan",
        classification_note="Explicit DXF roof plan",
        building_width_m=10.0,
        building_length_m=8.0,
        building_height_m=3.5,
        scale_calibrated=True,
        footprint_polygon=[Point2D(x=0, y=0), Point2D(x=10, y=0), Point2D(x=10, y=8), Point2D(x=0, y=8)],
        roof_regions=[
            RoofRegion(
                id="roof-1",
                name="Main Terrace",
                polygon=[Point2D(x=0, y=0), Point2D(x=10, y=0), Point2D(x=10, y=8), Point2D(x=0, y=8)],
                roof_type="flat",
                elevation_m=3.5,
                parapet_height_m=0.9,
                gross_area_sqm=80.0,
            )
        ],
    )
    spec = get_panel_spec("rigid-topcon")
    panels = [
        PlacedSolarPanel3D(
            id=f"RP-{i+1:02d}",
            surface_kind="rooftop",
            surface_id="roof-1",
            center_x_m=1.8 + (i % 3) * 1.25,
            center_y_m=3.5,
            center_z_m=1.8 + (i // 3) * 2.6,
            width_m=spec.width_m,
            length_m=spec.length_m,
            thickness_m=spec.thickness_m,
            tilt_deg=13.0,
            azimuth_deg=180.0,
            orientation="portrait",
            wattage_wp=spec.wattage_wp,
            row_index=i // 3,
            col_index=i % 3,
        )
        for i in range(6)
    ]
    placement = CadPlacementResponse(
        plan_id=plan.plan_id,
        plan_version=1,
        module_spec=spec,
        location_label="Chennai, Tamil Nadu",
        total_roof_area_sqm=80.0,
        usable_roof_area_sqm=62.0,
        occupied_area_sqm=15.5,
        restricted_area_sqm=18.0,
        available_solar_area_sqm=62.0,
        region_analyses=[
            RoofRegionAnalysis(
                region_id="roof-1",
                region_name="Main Terrace",
                roof_type="flat",
                gross_area_sqm=80.0,
                setback_restricted_area_sqm=18.0,
                obstruction_occupied_area_sqm=0.0,
                usable_area_sqm=62.0,
                panel_count_fitted=6,
                installed_dc_kwp=3.3,
            )
        ],
        selected_target_kw=3,
        max_feasible_panels=12,
        max_feasible_dc_kwp=6.6,
        displayed_panel_count=6,
        displayed_dc_kwp=3.3,
        displayed_occupied_area_sqm=15.5,
        computed_row_pitch_m=2.6,
        chosen_orientation="portrait",
        fit_status_message="3 kW fits cleanly on roof.",
        rooftop_panels=panels,
        facade_results=[],
        facade_total_panels=0,
        facade_total_dc_kwp=0.0,
        facade_total_annual_generation_kwh=0.0,
        combined_total_dc_kwp=3.3,
        combined_total_annual_generation_kwh=4818.0,
        capacity_options=[],
        recommended_summary_title="3.3 kWp On-Grid Rooftop System",
        recommendation_explanation=["Matches consumption and fits roof."],
        govt_scheme=resolve_govt_scheme("TANGEDCO"),
        engineering_qualifications=["Preliminary estimate."],
    )
    return plan, placement


class TestEngineeringDocsSystem(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_combined_package_consistency_and_exports(self):
        plan, placement = _sample_cad_and_panels()
        payload = EngineeringPackageRequest(
            selected_capacity_kw=3,
            system_type="on_grid",
            location_key="chennai",
            bill_data=_sample_bill(),
            cad_plan=plan,
            cad_placement=placement,
        ).model_dump()

        # 1. JSON Package
        res = self.client.post("/api/engineering/package", json=payload)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertTrue(data["all_consistent"])
        self.assertEqual(data["project"]["module_count"], 6)
        self.assertAlmostEqual(data["project"]["dc_capacity_kwp"], 3.3, places=2)
        self.assertEqual(data["boq"]["panel_count"], 6)
        self.assertIn("<svg", data["electrical"]["svg_sld"])
        self.assertIn("<svg", data["structural"]["svg_roof_arrangement"])
        self.assertGreater(len(data["site_audit"]["observations"]), 0)
        # Missing structural info flagged cleanly without blocking generation
        self.assertGreater(len(data["structural"]["missing_structural_inputs"]), 0)
        # Desktop report must never claim physical site visit occurred
        self.assertIn("DESKTOP PRELIMINARY", data["site_audit"]["physical_visit_notice"])

        # 2. XLSX BOQ with real formulas
        xres = self.client.post("/api/engineering/export/boq-xlsx", json=payload)
        self.assertEqual(xres.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(xres.content), data_only=False)
        self.assertIn("Summary", wb.sheetnames)
        self.assertIn("Detailed BOQ", wb.sheetnames)
        ws = wb["Detailed BOQ"]
        self.assertEqual(ws["I2"].value, "=G2*H2")

        # 3. PDFs & DXFs
        for ep, magic in [
            ("boq-pdf", b"%PDF"),
            ("electrical-pdf", b"%PDF"),
            ("structural-pdf", b"%PDF"),
            ("site-audit-pdf", b"%PDF"),
        ]:
            r = self.client.post(f"/api/engineering/export/{ep}", json=payload)
            self.assertEqual(r.status_code, 200, ep)
            self.assertTrue(r.content.startswith(magic), f"{ep} invalid PDF header")

        for ep in ("electrical-dxf", "structural-dxf"):
            r = self.client.post(f"/api/engineering/export/{ep}", json=payload)
            self.assertEqual(r.status_code, 200, ep)
            self.assertIn(b"SECTION", r.content)

        # 4. Complete ZIP Package
        zres = self.client.post("/api/engineering/export/complete-zip", json=payload)
        self.assertEqual(zres.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(zres.content), "r") as zf:
            names = zf.namelist()
            self.assertTrue(any(n.endswith("Detailed_BOQ.xlsx") for n in names))
            self.assertTrue(any(n.endswith("Detailed_BOQ.pdf") for n in names))
            self.assertTrue(any(n.endswith("Electrical_Drawings_A3.pdf") for n in names))
            self.assertTrue(any(n.endswith("Electrical_Layout.dxf") for n in names))
            self.assertTrue(any(n.endswith("Structural_Drawings_A3.pdf") for n in names))
            self.assertTrue(any(n.endswith("Structural_Layout.dxf") for n in names))
            self.assertTrue(any(n.endswith("Site_Audit_Report.pdf") for n in names))
            self.assertTrue(any(n.endswith("project_data.json") for n in names))

    def test_bill_only_and_regeneration_on_panel_override(self):
        # Bill-only without CAD still generates cleanly
        payload = EngineeringPackageRequest(
            selected_capacity_kw=3,
            system_type="on_grid",
            bill_data=_sample_bill(),
            site_inputs=EngineeringSiteInputs(selected_panel_count_override=8, wind_zone_speed_ms=50.0, slab_thickness_mm=150.0),
        ).model_dump()
        res = self.client.post("/api/engineering/package", json=payload)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["all_consistent"])
        self.assertEqual(data["project"]["module_count"], 8)
        self.assertEqual(data["boq"]["panel_count"], 8)
        self.assertIsNotNone(data["structural"]["wind_pressure_kpa"])


if __name__ == "__main__":
    unittest.main()
