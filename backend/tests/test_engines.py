"""Deterministic unit tests for consumption, BOQ, solar comparison, savings, and ROI engines."""

import unittest

from app.config.pricing_config import SubsidyEligibilityInput
from app.schemas.bill import StructuredBillData
from app.schemas.solar import SolarEstimateRequest
from app.services.boq_engine import generate_solar_boq
from app.services.consumption_engine import validate_and_analyze_consumption
from app.services.solar_engine import run_solar_estimation


class TestSolarEngines(unittest.TestCase):
    def test_consumption_tangedco_bimonthly_normalization(self):
        bill = StructuredBillData(
            consumer_name="Arun Kumar",
            consumer_number="09-123-012-4567",
            electricity_provider="TANGEDCO (TNPDCL)",
            tariff_category="Domestic",
            units_consumed=600.0,
            energy_charges=2700.0,
            fixed_charges=0.0,
            total_bill_amount=2700.0,
            billing_days=60,
        )
        is_valid, metrics, warnings = validate_and_analyze_consumption(bill)
        self.assertTrue(is_valid)
        self.assertEqual(metrics.billed_units_kwh, 600.0)
        self.assertEqual(metrics.daily_consumption_kwh, 10.0)
        self.assertEqual(metrics.monthly_units_kwh, 300.0)
        self.assertEqual(metrics.estimated_annual_kwh, 3600.0)
        self.assertEqual(metrics.average_monthly_bill_inr, 1350.0)
        self.assertEqual(metrics.average_energy_cost_per_unit_inr, 4.5)
        self.assertTrue(metrics.is_single_bill_estimate)
        self.assertIn("60 days", metrics.billing_cycle_note)
        self.assertEqual(len(warnings), 0)

    def test_consumption_missing_required_fields(self):
        bill = StructuredBillData(
            electricity_provider="TANGEDCO (TNPDCL)",
            tariff_category="Domestic",
            units_consumed=None,
            total_bill_amount=None,
            billing_days=None,
        )
        is_valid, _, warnings = validate_and_analyze_consumption(bill)
        self.assertFalse(is_valid)
        self.assertGreaterEqual(len(warnings), 3)

    def test_boq_panel_count_and_no_battery_for_on_grid(self):
        expected_panels = {1: 2, 2: 4, 3: 6, 4: 8, 5: 10}
        for kw, expected_count in expected_panels.items():
            boq = generate_solar_boq(capacity_kw=kw, panel_wattage_wp=550, system_type="on_grid")
            self.assertEqual(boq.panel_count, expected_count)
            self.assertEqual(boq.dc_capacity_kwp, round((expected_count * 550) / 1000.0, 2))
            self.assertEqual(boq.inverter_capacity_kw, float(kw))
            keys = {item.component_key for item in boq.items}
            self.assertNotIn("battery_bank", keys)
            for required_key in (
                "solar_panels",
                "solar_inverter",
                "mounting_structure",
                "dc_cables",
                "ac_cables",
                "dcdb",
                "acdb",
                "earthing",
                "lightning_protection",
                "connectors",
                "installation",
                "net_metering",
            ):
                self.assertIn(required_key, keys)
            self.assertEqual(boq.total_estimated_cost_inr, round(boq.pre_tax_total_inr + boq.gst_amount_inr, 2))

    def test_boq_includes_battery_for_off_grid_and_hybrid(self):
        off_grid = generate_solar_boq(capacity_kw=3, system_type="off_grid")
        hybrid = generate_solar_boq(capacity_kw=3, system_type="hybrid")
        on_grid = generate_solar_boq(capacity_kw=3, system_type="on_grid")
        self.assertTrue(any(i.component_key == "battery_bank" for i in off_grid.items))
        self.assertTrue(any(i.component_key == "battery_bank" for i in hybrid.items))
        self.assertGreater(off_grid.total_estimated_cost_inr, on_grid.total_estimated_cost_inr)

    def test_solar_estimation_five_capacities_and_generation_table(self):
        bill = StructuredBillData(
            electricity_provider="TANGEDCO (TNPDCL)",
            tariff_category="Domestic",
            units_consumed=420.0,
            energy_charges=3100.0,
            total_bill_amount=3100.0,
            sanctioned_load=4.0,
            billing_days=30,
        )
        res = run_solar_estimation(SolarEstimateRequest(bill_data=bill, system_type="on_grid"))
        self.assertEqual(len(res.estimates), 5)
        self.assertEqual([e.capacity_kw for e in res.estimates], [1, 2, 3, 4, 5])
        self.assertEqual(sum(1 for e in res.estimates if e.is_recommended), 1)
        self.assertFalse(res.is_illustrative_tariff)

        for est in res.estimates:
            self.assertAlmostEqual(est.daily_generation_kwh, est.capacity_kw * 4.0, delta=0.05)
            self.assertAlmostEqual(est.monthly_generation_kwh, est.capacity_kw * 120.0, delta=0.5)
            self.assertAlmostEqual(est.annual_generation_kwh, est.capacity_kw * 1460.0, delta=1.0)
            self.assertEqual(est.rooftop_area.min_sqm, est.capacity_kw * 8.0)
            self.assertEqual(est.rooftop_area.max_sqm, est.capacity_kw * 10.0)
            self.assertGreater(est.savings.monthly_savings_inr, 0)
            self.assertTrue(est.roi.payback_achievable)
            self.assertIsNotNone(est.roi.payback_years)
            self.assertGreater(est.roi.payback_years, 0)
            self.assertEqual(len(est.roi.cashflow_series), 25)

    def test_subsidy_not_deducted_unless_verified_and_eligible(self):
        bill = StructuredBillData(
            electricity_provider="TANGEDCO (TNPDCL)",
            tariff_category="Domestic",
            units_consumed=350.0,
            total_bill_amount=2200.0,
            billing_days=30,
        )
        res_no_sub = run_solar_estimation(SolarEstimateRequest(bill_data=bill))
        three_kw_no_sub = next(e for e in res_no_sub.estimates if e.capacity_kw == 3)
        self.assertFalse(three_kw_no_sub.subsidy_result.eligible)
        self.assertEqual(three_kw_no_sub.subsidy_result.subsidy_amount_inr, 0.0)
        self.assertEqual(three_kw_no_sub.net_installation_cost_inr, three_kw_no_sub.installation_cost_inr)

        res_sub = run_solar_estimation(
            SolarEstimateRequest(
                bill_data=bill,
                subsidy_eligibility=SubsidyEligibilityInput(
                    apply_subsidy=True,
                    is_residential_domestic=True,
                    is_grid_connected_on_grid=True,
                    uses_dcr_modules=True,
                    not_previously_availed=True,
                ),
            )
        )
        three_kw_sub = next(e for e in res_sub.estimates if e.capacity_kw == 3)
        self.assertTrue(three_kw_sub.subsidy_result.eligible)
        self.assertEqual(three_kw_sub.subsidy_result.subsidy_amount_inr, 78000.0)
        self.assertLess(three_kw_sub.net_installation_cost_inr, three_kw_sub.installation_cost_inr)

    def test_zero_consumption_edge_case_handles_unachievable_payback(self):
        bill = StructuredBillData(
            electricity_provider="Unknown Regional Utility",
            tariff_category="Domestic",
            units_consumed=0.0,
            total_bill_amount=75.0,
            billing_days=30,
        )
        res = run_solar_estimation(SolarEstimateRequest(bill_data=bill))
        self.assertTrue(res.is_illustrative_tariff)
        for est in res.estimates:
            self.assertGreaterEqual(est.savings.monthly_savings_inr, 0.0)
            if est.roi.year1_net_savings_inr <= 0:
                self.assertFalse(est.roi.payback_achievable)
                self.assertIsNone(est.roi.payback_years)
                self.assertIn(
                    "Payback not achievable under the current assumptions",
                    est.roi.payback_status_message,
                )


if __name__ == "__main__":
    unittest.main()
