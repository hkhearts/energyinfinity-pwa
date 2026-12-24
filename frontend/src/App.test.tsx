import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import '@testing-library/jest-dom/vitest';
import App from './App';
import { DrawingReview } from './pages/DrawingReview';
import { SolarResults } from './pages/SolarResults';
import type { BuildingPlanModel } from './types/cad';
import type { SolarEstimateResponse, StructuredBillData } from './types/solariq';

describe('SolarIQ Home Screen', () => {
  it('renders minimal home screen with bill and CAD actions plus privacy notice', () => {
    render(<App />);
    expect(screen.getByText('SolarIQ')).toBeInTheDocument();
    expect(screen.getByText('Discover your Solar Savings')).toBeInTheDocument();
    expect(
      screen.getByText(
        'Upload your electricity bill and find out how much you can save by switching to solar.',
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Scan Electricity Bill/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Upload Electricity Bill/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Upload CAD \/ Rooftop Plan/i })).toBeInTheDocument();
    expect(
      screen.getByText('Your electricity bill is used only for solar estimation.'),
    ).toBeInTheDocument();
  });

  it('rejects unsupported file extensions and shows preview for valid PNG', () => {
    const createObjSpy = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:mock-preview');
    const revokeSpy = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});

    const { container } = render(<App />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInput).toBeTruthy();

    const badFile = new File(['abc'], 'bill.txt', { type: 'text/plain' });
    fireEvent.change(fileInput, { target: { files: [badFile] } });
    expect(screen.getByRole('alert')).toHaveTextContent(/Unsupported file format/i);

    const goodFile = new File(['pngbytes'], 'tangedco.png', { type: 'image/png' });
    fireEvent.change(fileInput, { target: { files: [goodFile] } });
    expect(screen.getByAltText('Selected electricity bill preview')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Analyze Electricity Bill/i })).toBeInTheDocument();

    createObjSpy.mockRestore();
    revokeSpy.mockRestore();
  });
});

describe('SolarResults Interactive View', () => {
  it('switches BOQ capacity between 1 kW and 5 kW', () => {
    const billData: StructuredBillData = {
      consumer_name: 'Karthik R',
      consumer_number: '09-101-002-3344',
      electricity_provider: 'TANGEDCO (TNPDCL)',
      service_address: 'Chennai',
      tariff_category: 'Domestic',
      billing_period: 'Oct 2026',
      previous_reading: 1000,
      current_reading: 1360,
      units_consumed: 360,
      fixed_charges: 0,
      energy_charges: 2100,
      demand_charges: 0,
      other_charges: 0,
      total_bill_amount: 2100,
      sanctioned_load: 4,
      billing_days: 30,
    };

    const makeEstimate = (kw: number) => ({
      capacity_kw: kw,
      dc_capacity_kwp: Number(((Math.ceil((kw * 1000) / 550) * 550) / 1000).toFixed(2)),
      panel_count: Math.ceil((kw * 1000) / 550),
      panel_wattage_wp: 550,
      system_type: 'on_grid' as const,
      is_recommended: kw === 3,
      daily_generation_kwh: kw * 4,
      monthly_generation_kwh: kw * 120,
      annual_generation_kwh: kw * 1460,
      consumption_covered_pct: Math.min(100, Math.round(((kw * 120) / 360) * 100)),
      installation_cost_inr: 65000 * kw,
      subsidy_result: {
        eligible: false,
        subsidy_amount_inr: 0,
        scheme_name: 'PM Surya Ghar',
        reason: 'Not deducted',
      },
      net_installation_cost_inr: 65000 * kw,
      savings: {
        monthly_generation_kwh: kw * 120,
        annual_generation_kwh: kw * 1460,
        self_consumed_monthly_kwh: kw * 80,
        exported_monthly_kwh: kw * 40,
        grid_import_monthly_kwh: Math.max(0, 360 - kw * 80),
        consumption_covered_pct: 100,
        monthly_bill_without_solar_inr: 2100,
        monthly_bill_with_solar_inr: 500,
        annual_bill_without_solar_inr: 25200,
        annual_bill_with_solar_inr: 6000,
        monthly_savings_inr: 1600,
        annual_savings_inr: 19200,
        tariff_schedule_used: 'TANGEDCO Domestic',
        is_illustrative_tariff: false,
      },
      rooftop_area: {
        min_sqm: kw * 8,
        max_sqm: kw * 10,
        typical_sqm: kw * 9,
        display_range: `${kw * 8}–${kw * 10} m²`,
        note: 'Preliminary area estimate.',
      },
      roi: {
        initial_investment_inr: 65000 * kw,
        subsidy_applied_inr: 0,
        net_investment_inr: 65000 * kw,
        year1_gross_savings_inr: 19200,
        year1_monthly_savings_inr: 1600,
        annual_maintenance_assumption_inr: kw * 1200,
        year1_net_savings_inr: 19200 - kw * 1200,
        payback_achievable: true,
        payback_years: 4.5,
        payback_status_message: '4.5 years',
        benefit_5yr_net_inr: 10000,
        benefit_10yr_net_inr: 90000,
        benefit_25yr_net_inr: 350000,
        roi_5yr_pct: 10,
        roi_10yr_pct: 60,
        roi_25yr_pct: 210,
        assumptions_summary: ['Indicative projection'],
        cashflow_series: Array.from({ length: 25 }, (_, i) => ({
          year: i + 1,
          estimated_generation_kwh: kw * 1460,
          annual_bill_without_solar_inr: 25200,
          annual_bill_with_solar_inr: 6000,
          gross_bill_savings_inr: 19200,
          om_and_replacement_cost_inr: kw * 1200,
          net_annual_savings_inr: 18000,
          cumulative_net_cashflow_inr: (i + 1) * 18000 - 65000 * kw,
        })),
      },
      boq: {
        selected_capacity_kw: kw,
        dc_capacity_kwp: Number(((Math.ceil((kw * 1000) / 550) * 550) / 1000).toFixed(2)),
        inverter_capacity_kw: kw,
        panel_wattage_wp: 550,
        panel_count: Math.ceil((kw * 1000) / 550),
        system_type: 'on_grid' as const,
        items: [
          {
            component_key: 'solar_panels',
            component_name: 'Solar Panels',
            specification: `550 Wp Module (${kw} kW)`,
            quantity: Math.ceil((kw * 1000) / 550),
            unit: 'Nos',
            unit_cost_inr: 15950,
            total_cost_inr: Math.ceil((kw * 1000) / 550) * 15950,
            is_optional: false,
          },
        ],
        core_subtotal_inr: 60000 * kw,
        optional_subtotal_inr: 0,
        pre_tax_total_inr: 60000 * kw,
        gst_rate_pct: 8.9,
        gst_amount_inr: 5000 * kw,
        total_estimated_cost_inr: 65000 * kw,
        pricing_disclaimer: 'Indicative pricing.',
      },
    });

    const estimate: SolarEstimateResponse = {
      consumption: {
        billed_units_kwh: 360,
        billing_days: 30,
        monthly_units_kwh: 360,
        daily_consumption_kwh: 12,
        estimated_annual_kwh: 4320,
        average_monthly_bill_inr: 2100,
        average_energy_cost_per_unit_inr: 5.83,
        total_bill_effective_rate_inr: 5.83,
        is_single_bill_estimate: true,
        single_bill_note: 'Single billing period estimate.',
        billing_cycle_note: '30-day cycle.',
      },
      recommended_capacity_kw: 3,
      recommendation_title: '3 kW On-Grid Solar System',
      recommendation_reasons: ['Covers 100% of monthly usage'],
      tariff_schedule_name: 'TANGEDCO (TNPDCL) — Domestic',
      tariff_note: 'Domestic LT-IA',
      is_illustrative_tariff: false,
      effective_daily_generation_kwh_per_kw: 4.0,
      system_type: 'on_grid',
      estimates: [1, 2, 3, 4, 5].map(makeEstimate),
      assumptions_and_disclaimers: ['Indicative planning estimate'],
    };

    render(
      <SolarResults
        billData={billData}
        estimate={estimate}
        onEditBill={() => {}}
        onStartOver={() => {}}
      />,
    );

    expect(screen.getByText('3 kW On-Grid Solar System')).toBeInTheDocument();
    expect(screen.getByText(/6 x 550 Wp/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: '5 kW' }));
    expect(screen.getByText(/10 x 550 Wp/i)).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /Download Solar Report/i }).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Plan My Rooftop in 3D')).toBeInTheDocument();
  });
});

describe('DrawingReview Calibration UI', () => {
  it('renders detected building dimensions, legend, and calibration controls', () => {
    const mockPlan: BuildingPlanModel = {
      plan_id: 'abc123',
      version: 1,
      filename: 'villa_roof.dxf',
      source_format: 'dxf',
      classification: 'rooftop_plan',
      classification_note: 'Identified as Rooftop Plan.',
      source_unit: 'm',
      scale_calibrated: true,
      needs_scale_calibration: false,
      scale_source: 'cad_insunits_m',
      has_explicit_roof_plan: true,
      is_floor_plan_inferred_roof: false,
      building_width_m: 12.0,
      building_length_m: 10.0,
      building_height_m: 3.2,
      height_is_assumed: true,
      floor_count: 1,
      selected_page_index: 0,
      pages: [],
      layers_detected: ['ROOF', 'WALL'],
      footprint_polygon: [
        { x: 0, y: 0 },
        { x: 12, y: 0 },
        { x: 12, y: 10 },
        { x: 0, y: 10 },
      ],
      walls: [
        {
          id: 'wall-1',
          start: { x: 0, y: 0 },
          end: { x: 12, y: 0 },
          thickness_m: 0.23,
          height_m: 3.2,
          is_exterior: true,
          length_m: 12.0,
          source_state: 'confirmed',
          confidence: 0.95,
        },
      ],
      openings: [],
      rooms: [],
      structural_elements: [],
      roof_regions: [
        {
          id: 'roof-1',
          name: 'Main Roof',
          polygon: [
            { x: 0, y: 0 },
            { x: 12, y: 0 },
            { x: 12, y: 10 },
            { x: 0, y: 10 },
          ],
          roof_type: 'flat',
          elevation_m: 3.2,
          slope_deg: 0,
          azimuth_deg: 180,
          parapet_height_m: 0.9,
          gross_area_sqm: 120,
          source_state: 'confirmed',
          confidence: 0.95,
        },
      ],
      facades: [],
      dimensions: [],
      conflicts: [],
      overall_confidence: 0.92,
      warnings: [],
      preview_width_px: 900,
      preview_height_px: 680,
      metric_origin_in_preview_px: [50, 600],
      preview_px_per_meter: 45,
    };

    const onConfirm = vi.fn();
    render(
      <DrawingReview
        plan={mockPlan}
        isSubmitting={false}
        errorMessage={null}
        onConfirmAndReconstruct={onConfirm}
        onBack={() => {}}
      />,
    );

    expect(screen.getByText('Drawing Review & Calibration')).toBeInTheDocument();
    expect(screen.getByText('120.0 m²')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Reconstruct 3D Building & Place Solar/i }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });
});
