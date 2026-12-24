import React, { useState } from 'react';
import { Award, Box, CheckCircle2, Compass, Download, FileSpreadsheet, RotateCcw, SlidersHorizontal } from 'lucide-react';
import { CadUploader } from '../components/CadUploader';
import { EngineeringDocuments } from '../components/EngineeringDocuments';
import { ROIAnalysis } from '../components/ROIAnalysis';
import { SavingsChart } from '../components/SavingsChart';
import { SolarBOQ } from '../components/SolarBOQ';
import { SolarComparison } from '../components/SolarComparison';
import { downloadSolarReportPdf } from '../services/reportService';
import type { BuildingPlanModel, CadPlacementResponse } from '../types/cad';
import type { SolarEstimateResponse, StructuredBillData } from '../types/solariq';
import { formatCurrency, formatNumber, validateClientCadFile } from '../utils/format';

interface SolarResultsProps {
  billData: StructuredBillData;
  estimate: SolarEstimateResponse;
  cadPlan?: BuildingPlanModel | null;
  cadPlacement?: CadPlacementResponse | null;
  onUploadCadPlan?: (file: File) => void;
  onOpen3DPlanner?: () => void;
  onEditBill: () => void;
  onStartOver: () => void;
}

export const SolarResults: React.FC<SolarResultsProps> = ({
  billData,
  estimate,
  cadPlan,
  cadPlacement,
  onUploadCadPlan,
  onOpen3DPlanner,
  onEditBill,
  onStartOver,
}) => {
  const [selectedCapacityKw, setSelectedCapacityKw] = useState<number>(estimate.recommended_capacity_kw);
  const [isDownloading, setIsDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [cadUploadError, setCadUploadError] = useState<string | null>(null);

  const handleCadSelection = (file: File) => {
    const err = validateClientCadFile(file);
    if (err) {
      setCadUploadError(err);
      return;
    }
    setCadUploadError(null);
    onUploadCadPlan?.(file);
  };

  const selected =
    estimate.estimates.find((e) => e.capacity_kw === selectedCapacityKw) ?? estimate.estimates[0];
  const { consumption } = estimate;

  const handleDownloadPdf = async () => {
    setIsDownloading(true);
    setDownloadError(null);
    try {
      await downloadSolarReportPdf(billData, estimate, selected.capacity_kw);
    } catch (err) {
      setDownloadError(err instanceof Error ? err.message : 'Failed to generate PDF report.');
    } finally {
      setIsDownloading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-14">
      {/* Compact Header */}
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-solar-800 text-white">
              <svg viewBox="0 0 36 36" className="h-5 w-5" fill="none">
                <circle cx="18" cy="18" r="10" stroke="#D1FAE5" strokeWidth="2.2" />
                <path d="M19 8L12 19h5.5l-1 9 7.5-11h-5.5L19 8z" fill="#6EE7B7" />
              </svg>
            </div>
            <div>
              <span className="text-base font-extrabold tracking-tight text-slate-900">SolarIQ</span>
              <span className="ml-2 hidden text-xs text-slate-500 sm:inline">Solar Estimation Report</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onEditBill}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Edit Bill</span>
            </button>
            <button
              type="button"
              onClick={onStartOver}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>New Scan</span>
            </button>
            <button
              type="button"
              onClick={() => void handleDownloadPdf()}
              disabled={isDownloading}
              className="inline-flex items-center gap-1.5 rounded-lg bg-solar-800 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-solar-700 disabled:opacity-60"
            >
              <Download className="h-3.5 w-3.5" />
              <span>{isDownloading ? 'Generating...' : 'Download Solar Report'}</span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 pt-6">
        {downloadError && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {downloadError}
          </div>
        )}

        {/* Section A: Electricity Bill Analysis */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <FileSpreadsheet className="h-5 w-5 text-solar-700" />
              <h2 className="text-lg font-bold text-slate-900">Electricity Bill Analysis</h2>
            </div>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
              {estimate.tariff_schedule_name}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
              <p className="text-[11px] text-slate-500">Consumer</p>
              <p className="mt-0.5 truncate text-sm font-semibold text-slate-900">
                {billData.consumer_name || billData.consumer_number || 'Not Specified'}
              </p>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
              <p className="text-[11px] text-slate-500">Electricity Provider</p>
              <p className="mt-0.5 truncate text-sm font-semibold text-slate-900">
                {billData.electricity_provider || 'Default Profile'}
              </p>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
              <p className="text-[11px] text-slate-500">Monthly Usage</p>
              <p className="mt-0.5 text-sm font-bold text-solar-800">
                {formatNumber(consumption.monthly_units_kwh, 1)} kWh
              </p>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
              <p className="text-[11px] text-slate-500">Avg. Monthly Bill</p>
              <p className="mt-0.5 text-sm font-bold text-slate-900">
                {formatCurrency(consumption.average_monthly_bill_inr)}
              </p>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
              <p className="text-[11px] text-slate-500">Avg. Daily Usage</p>
              <p className="mt-0.5 text-sm font-semibold text-slate-900">
                {formatNumber(consumption.daily_consumption_kwh, 2)} kWh/day
              </p>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
              <p className="text-[11px] text-slate-500">Est. Annual Usage</p>
              <p className="mt-0.5 text-sm font-semibold text-slate-900">
                {formatNumber(consumption.estimated_annual_kwh)} kWh
              </p>
            </div>
          </div>

          <p className="mt-3 text-xs text-slate-500">
            {consumption.billing_cycle_note} {consumption.single_bill_note}
          </p>
        </section>

        {/* Section B: Recommended Solar Capacity */}
        <section className="rounded-2xl border border-solar-200 bg-solar-900 p-6 text-white shadow-card">
          <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
            <div className="space-y-2">
              <div className="inline-flex items-center gap-1.5 rounded-full bg-solar-800 px-3 py-1 text-xs font-semibold text-solar-100">
                <Award className="h-3.5 w-3.5" />
                <span>Your Recommended Solar System</span>
              </div>
              <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">
                {estimate.recommendation_title}
              </h1>
              <ul className="space-y-1.5 pt-1 text-sm text-solar-50">
                {estimate.recommendation_reasons.map((reason, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-solar-300" />
                    <span>{reason}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="shrink-0 rounded-2xl bg-white/10 p-4 backdrop-blur md:min-w-[230px]">
              <p className="text-xs font-medium text-solar-100">Selected Comparison View</p>
              <p className="mt-0.5 text-xl font-bold">{selected.capacity_kw} kW System</p>
              <div className="mt-3 space-y-1 border-t border-white/15 pt-2.5 text-xs text-solar-50">
                <div className="flex justify-between gap-4">
                  <span>Est. Cost</span>
                  <span className="font-semibold">{formatCurrency(selected.installation_cost_inr)}</span>
                </div>
                <div className="flex justify-between gap-4">
                  <span>Monthly Savings</span>
                  <span className="font-semibold">{formatCurrency(selected.savings.monthly_savings_inr)}</span>
                </div>
                <div className="flex justify-between gap-4">
                  <span>Rooftop Area</span>
                  <span className="font-semibold">{selected.rooftop_area.display_range}</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Section C: 1 kW - 5 kW Comparison */}
        <SolarComparison
          estimates={estimate.estimates}
          selectedCapacityKw={selected.capacity_kw}
          onSelectCapacity={setSelectedCapacityKw}
        />

        {/* Section D: Financial Savings & Projections */}
        <SavingsChart selected={selected} />

        {/* Section F + ROI: ROI & Rooftop Area */}
        <ROIAnalysis selected={selected} allEstimates={estimate.estimates} />

        {/* Section E: Bill of Quantities */}
        <SolarBOQ
          boq={selected.boq}
          selectedCapacityKw={selected.capacity_kw}
          capacities={estimate.estimates.map((e) => e.capacity_kw)}
          onSelectCapacity={setSelectedCapacityKw}
        />

        {/* Section G: Download Report & Assumptions */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Download Complete Solar Proposal</h2>
              <p className="text-xs text-slate-500">
                Export a formatted PDF report containing bill analysis, 1–5 kW comparison, BOQ, ROI, rooftop area, and assumptions.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void handleDownloadPdf()}
              disabled={isDownloading}
              className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-solar-800 px-5 py-3 text-sm font-semibold text-white hover:bg-solar-700 disabled:opacity-60"
            >
              <Download className="h-4 w-4" />
              <span>{isDownloading ? 'Generating PDF...' : 'Download Solar Report'}</span>
            </button>
          </div>

          <div className="mt-5 border-t border-slate-100 pt-4">
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">
              Engineering Assumptions &amp; Disclaimers
            </h3>
            <ul className="list-disc space-y-1 pl-4 text-xs text-slate-600">
              {estimate.assumptions_and_disclaimers.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
              {selected.roi.assumptions_summary.map((item, idx) => (
                <li key={`roi-${idx}`}>{item}</li>
              ))}
            </ul>
          </div>
        </section>

        {/* Section H: Integrated 3D Rooftop & CAD Planning */}
        <section className="rounded-2xl border border-solar-200 bg-solar-50/70 p-5 shadow-card sm:p-6">
          <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
            <div className="space-y-1.5">
              <div className="inline-flex items-center gap-1.5 rounded-full bg-solar-800 px-3 py-1 text-xs font-semibold text-white">
                <Box className="h-3.5 w-3.5" />
                <span>3D Building &amp; Rooftop Intelligence</span>
              </div>
              <h2 className="text-lg font-bold text-slate-900">Plan My Rooftop in 3D</h2>
              <p className="text-xs leading-relaxed text-slate-600 max-w-2xl">
                {cadPlan && cadPlacement
                  ? `Connected plan "${cadPlan.filename}" (${cadPlan.building_width_m.toFixed(1)} m × ${cadPlan.building_length_m.toFixed(1)} m): ${cadPlacement.recommended_summary_title}. Usable roof area is ${cadPlacement.usable_roof_area_sqm.toFixed(1)} m² (fits up to ${cadPlacement.max_feasible_panels} panels / ${cadPlacement.max_feasible_dc_kwp.toFixed(2)} kWp).`
                  : 'Upload your architectural drawing (DXF, DWG, PDF, SVG, or plan image) to reconstruct your actual building in 3D, check rooftop obstructions and exterior walls, and verify how many panels physically fit alongside your bill recommendation.'}
              </p>
              {cadUploadError && (
                <p className="text-xs font-medium text-red-700">{cadUploadError}</p>
              )}
            </div>

            <div className="flex flex-col gap-2 sm:flex-row shrink-0">
              {cadPlan && onOpen3DPlanner && (
                <button
                  type="button"
                  onClick={onOpen3DPlanner}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-solar-800 px-5 py-3 text-sm font-semibold text-white hover:bg-solar-700"
                >
                  <Compass className="h-4 w-4" />
                  <span>Plan My Rooftop in 3D</span>
                </button>
              )}
              {onUploadCadPlan && (
                <div className="sm:w-64">
                  <CadUploader
                    onFileSelected={handleCadSelection}
                    label={cadPlan ? 'Upload Different Plan' : 'Plan My Rooftop in 3D'}
                    variant={cadPlan ? 'secondary' : 'primary'}
                  />
                </div>
              )}
            </div>
          </div>
        </section>
        {/* Section I: Automated Solar Engineering Documentation Package */}
        <EngineeringDocuments
          billData={billData}
          estimate={estimate}
          cadPlan={cadPlan ?? null}
          cadPlacement={cadPlacement ?? null}
          selectedCapacityKw={selected.capacity_kw}
          systemType={estimate.system_type}
        />
      </main>
    </div>
  );
};
