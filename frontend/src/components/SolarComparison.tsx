import React from 'react';
import { Award, Check } from 'lucide-react';
import type { SolarCapacityEstimate } from '../types/solariq';
import { formatCurrency, formatNumber } from '../utils/format';

interface SolarComparisonProps {
  estimates: SolarCapacityEstimate[];
  selectedCapacityKw: number;
  onSelectCapacity: (kw: number) => void;
}

export const SolarComparison: React.FC<SolarComparisonProps> = ({
  estimates,
  selectedCapacityKw,
  onSelectCapacity,
}) => {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Solar Capacity Comparison (1 kW – 5 kW)</h2>
          <p className="text-xs text-slate-500">
            Select any capacity below to update the Bill of Quantities (BOQ) and 25-year financial projection.
          </p>
        </div>
      </div>

      {/* Mobile Cards */}
      <div className="grid grid-cols-1 gap-3 md:hidden">
        {estimates.map((est) => {
          const isSelected = est.capacity_kw === selectedCapacityKw;
          return (
            <button
              key={est.capacity_kw}
              type="button"
              onClick={() => onSelectCapacity(est.capacity_kw)}
              className={`w-full rounded-xl border p-4 text-left transition ${
                isSelected
                  ? 'border-solar-700 bg-solar-50/70 ring-1 ring-solar-700'
                  : est.is_recommended
                    ? 'border-solar-300 bg-white'
                    : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="text-base font-bold text-slate-900">{est.capacity_kw} kW</span>
                  {est.is_recommended && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-solar-800 px-2.5 py-0.5 text-[11px] font-semibold text-white">
                      <Award className="h-3 w-3" />
                      Recommended
                    </span>
                  )}
                </div>
                {isSelected && (
                  <span className="inline-flex items-center gap-1 text-xs font-semibold text-solar-800">
                    <Check className="h-4 w-4" />
                    Selected
                  </span>
                )}
              </div>
              <div className="grid grid-cols-2 gap-y-2 gap-x-4 text-xs">
                <div>
                  <span className="text-slate-500">Monthly Gen.</span>
                  <p className="font-semibold text-slate-900">{formatNumber(est.monthly_generation_kwh)} kWh</p>
                </div>
                <div>
                  <span className="text-slate-500">Annual Gen.</span>
                  <p className="font-semibold text-slate-900">{formatNumber(est.annual_generation_kwh)} kWh</p>
                </div>
                <div>
                  <span className="text-slate-500">Installation Cost</span>
                  <p className="font-semibold text-slate-900">{formatCurrency(est.installation_cost_inr)}</p>
                </div>
                <div>
                  <span className="text-slate-500">Monthly Savings</span>
                  <p className="font-semibold text-solar-800">{formatCurrency(est.savings.monthly_savings_inr)}</p>
                </div>
                <div>
                  <span className="text-slate-500">Annual Savings</span>
                  <p className="font-semibold text-solar-800">{formatCurrency(est.savings.annual_savings_inr)}</p>
                </div>
                <div>
                  <span className="text-slate-500">Required Area</span>
                  <p className="font-semibold text-slate-900">{est.rooftop_area.display_range}</p>
                </div>
                <div>
                  <span className="text-slate-500">Payback Period</span>
                  <p className="font-semibold text-slate-900">
                    {est.roi.payback_achievable && est.roi.payback_years !== null
                      ? `${est.roi.payback_years.toFixed(1)} yrs`
                      : 'Not achievable'}
                  </p>
                </div>
                <div>
                  <span className="text-slate-500">25-Yr ROI</span>
                  <p className="font-semibold text-slate-900">
                    {est.roi.roi_25yr_pct !== null ? `${est.roi.roi_25yr_pct.toFixed(0)}%` : 'N/A'}
                  </p>
                </div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Desktop Comparison Table */}
      <div className="hidden overflow-x-auto md:block">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-xs uppercase tracking-wider text-slate-500">
              <th className="py-3 pr-4 text-left font-semibold">Metric</th>
              {estimates.map((est) => {
                const isSelected = est.capacity_kw === selectedCapacityKw;
                return (
                  <th key={est.capacity_kw} className="px-3 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => onSelectCapacity(est.capacity_kw)}
                      className={`inline-flex flex-col items-end rounded-lg px-2.5 py-1.5 transition ${
                        isSelected
                          ? 'bg-solar-800 text-white'
                          : est.is_recommended
                            ? 'bg-solar-50 text-solar-900 hover:bg-solar-100'
                            : 'text-slate-800 hover:bg-slate-100'
                      }`}
                    >
                      <span className="text-sm font-bold">{est.capacity_kw} kW</span>
                      {est.is_recommended && (
                        <span
                          className={`text-[10px] font-semibold ${
                            isSelected ? 'text-solar-100' : 'text-solar-700'
                          }`}
                        >
                          Recommended
                        </span>
                      )}
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 text-slate-700">
            <tr>
              <td className="py-3 pr-4 font-medium">Monthly Generation</td>
              {estimates.map((e) => (
                <td key={e.capacity_kw} className="px-3 py-3 text-right font-medium tabular-nums">
                  {formatNumber(e.monthly_generation_kwh)} kWh
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium">Annual Generation</td>
              {estimates.map((e) => (
                <td key={e.capacity_kw} className="px-3 py-3 text-right tabular-nums">
                  {formatNumber(e.annual_generation_kwh)} kWh
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium">Usage Covered</td>
              {estimates.map((e) => (
                <td key={e.capacity_kw} className="px-3 py-3 text-right tabular-nums">
                  {e.consumption_covered_pct.toFixed(0)}%
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium">Installation Cost (Indicative)</td>
              {estimates.map((e) => (
                <td key={e.capacity_kw} className="px-3 py-3 text-right font-semibold text-slate-900 tabular-nums">
                  {formatCurrency(e.installation_cost_inr)}
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium">Monthly Savings (Yr 1)</td>
              {estimates.map((e) => (
                <td key={e.capacity_kw} className="px-3 py-3 text-right font-semibold text-solar-800 tabular-nums">
                  {formatCurrency(e.savings.monthly_savings_inr)}
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium">Annual Savings (Yr 1)</td>
              {estimates.map((e) => (
                <td key={e.capacity_kw} className="px-3 py-3 text-right font-semibold text-solar-800 tabular-nums">
                  {formatCurrency(e.savings.annual_savings_inr)}
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium">Required Rooftop Area</td>
              {estimates.map((e) => (
                <td key={e.capacity_kw} className="px-3 py-3 text-right tabular-nums">
                  {e.rooftop_area.display_range}
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium">Simple Payback Period</td>
              {estimates.map((e) => (
                <td key={e.capacity_kw} className="px-3 py-3 text-right tabular-nums">
                  {e.roi.payback_achievable && e.roi.payback_years !== null
                    ? `${e.roi.payback_years.toFixed(1)} yrs`
                    : 'Not achievable'}
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium">25-Year ROI</td>
              {estimates.map((e) => (
                <td key={e.capacity_kw} className="px-3 py-3 text-right font-semibold text-slate-900 tabular-nums">
                  {e.roi.roi_25yr_pct !== null ? `${e.roi.roi_25yr_pct.toFixed(0)}%` : 'N/A'}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  );
};
