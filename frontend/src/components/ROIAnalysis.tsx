import React from 'react';
import { Maximize2, TrendingUp } from 'lucide-react';
import type { SolarCapacityEstimate } from '../types/solariq';
import { formatCurrency } from '../utils/format';

interface ROIAnalysisProps {
  selected: SolarCapacityEstimate;
  allEstimates: SolarCapacityEstimate[];
}

export const ROIAnalysis: React.FC<ROIAnalysisProps> = ({ selected, allEstimates }) => {
  const { roi, rooftop_area, subsidy_result } = selected;
  const maxAreaSqm = Math.max(...allEstimates.map((e) => e.rooftop_area.max_sqm), 50);

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      {/* ROI & Payback Summary */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <div className="mb-4 flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-solar-50 text-solar-700">
            <TrendingUp className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              ROI &amp; Payback Analysis ({selected.capacity_kw} kW)
            </h2>
            <p className="text-xs text-slate-500">Indicative financial projection</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 text-sm">
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
            <span className="text-xs text-slate-500">Initial Investment</span>
            <p className="mt-0.5 text-base font-bold text-slate-900">
              {formatCurrency(roi.initial_investment_inr)}
            </p>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
            <span className="text-xs text-slate-500">Payback Period</span>
            <p className="mt-0.5 text-base font-bold text-solar-800">
              {roi.payback_achievable && roi.payback_years !== null
                ? `${roi.payback_years.toFixed(1)} Years`
                : 'Not achievable'}
            </p>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
            <span className="text-xs text-slate-500">Estimated Monthly Savings</span>
            <p className="mt-0.5 text-base font-bold text-slate-900">
              {formatCurrency(roi.year1_monthly_savings_inr)}
            </p>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
            <span className="text-xs text-slate-500">Annual Maintenance (Yr 1)</span>
            <p className="mt-0.5 text-base font-bold text-slate-900">
              {formatCurrency(roi.annual_maintenance_assumption_inr)}
            </p>
          </div>
        </div>

        {!roi.payback_achievable && (
          <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-900">
            {roi.payback_status_message}
          </div>
        )}

        <div className="mt-4 grid grid-cols-3 gap-2.5 text-center">
          <div className="rounded-xl border border-solar-100 bg-solar-50/60 p-3">
            <span className="text-[11px] font-medium text-slate-600">5-Yr Net Benefit</span>
            <p className="mt-0.5 text-sm font-bold text-solar-900">
              {formatCurrency(roi.benefit_5yr_net_inr)}
            </p>
            <p className="text-[11px] text-solar-700">
              ROI: {roi.roi_5yr_pct !== null ? `${roi.roi_5yr_pct.toFixed(0)}%` : 'N/A'}
            </p>
          </div>
          <div className="rounded-xl border border-solar-100 bg-solar-50/60 p-3">
            <span className="text-[11px] font-medium text-slate-600">10-Yr Net Benefit</span>
            <p className="mt-0.5 text-sm font-bold text-solar-900">
              {formatCurrency(roi.benefit_10yr_net_inr)}
            </p>
            <p className="text-[11px] text-solar-700">
              ROI: {roi.roi_10yr_pct !== null ? `${roi.roi_10yr_pct.toFixed(0)}%` : 'N/A'}
            </p>
          </div>
          <div className="rounded-xl border border-solar-200 bg-solar-50 p-3">
            <span className="text-[11px] font-medium text-solar-800">25-Yr Net Benefit</span>
            <p className="mt-0.5 text-sm font-bold text-solar-950">
              {formatCurrency(roi.benefit_25yr_net_inr)}
            </p>
            <p className="text-[11px] font-semibold text-solar-800">
              ROI: {roi.roi_25yr_pct !== null ? `${roi.roi_25yr_pct.toFixed(0)}%` : 'N/A'}
            </p>
          </div>
        </div>

        <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-600">
          <span className="font-semibold text-slate-800">Subsidy Status: </span>
          {subsidy_result.reason}
        </div>
      </section>

      {/* Rooftop Area Visual Comparison */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <div className="mb-4 flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-solar-50 text-solar-700">
            <Maximize2 className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900">Required Rooftop Area</h2>
            <p className="text-xs text-slate-500">
              Selected {selected.capacity_kw} kW system needs approximately {rooftop_area.display_range}
            </p>
          </div>
        </div>

        <div className="space-y-3">
          {allEstimates.map((est) => {
            const widthPct = Math.round((est.rooftop_area.max_sqm / maxAreaSqm) * 100);
            const isSelected = est.capacity_kw === selected.capacity_kw;
            return (
              <div key={est.capacity_kw} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className={`font-semibold ${isSelected ? 'text-solar-800' : 'text-slate-700'}`}>
                    {est.capacity_kw} kW ({est.panel_count} panels)
                  </span>
                  <span className="font-medium text-slate-700 tabular-nums">
                    {est.rooftop_area.display_range}
                  </span>
                </div>
                <div className="h-3 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className={`h-full rounded-full transition-all ${
                      isSelected ? 'bg-solar-700' : 'bg-solar-300'
                    }`}
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>

        <p className="mt-4 text-xs leading-relaxed text-slate-500">{rooftop_area.note}</p>
      </section>
    </div>
  );
};
