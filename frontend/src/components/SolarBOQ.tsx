import React from 'react';
import type { BoqSummary } from '../types/solariq';
import { formatCurrency } from '../utils/format';

interface SolarBOQProps {
  boq: BoqSummary;
  selectedCapacityKw: number;
  capacities: number[];
  onSelectCapacity: (kw: number) => void;
}

export const SolarBOQ: React.FC<SolarBOQProps> = ({
  boq,
  selectedCapacityKw,
  capacities,
  onSelectCapacity,
}) => {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Bill-Based Solar Bill of Quantities (BOQ)</h2>
          <p className="text-xs text-slate-500">
            DC Array: {boq.dc_capacity_kwp.toFixed(2)} kWp ({boq.panel_count} x {boq.panel_wattage_wp} Wp) | Inverter AC Rating: {boq.inverter_capacity_kw.toFixed(1)} kW
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Select BOQ capacity">
          {capacities.map((kw) => (
            <button
              key={kw}
              type="button"
              role="tab"
              aria-selected={kw === selectedCapacityKw}
              onClick={() => onSelectCapacity(kw)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                kw === selectedCapacityKw
                  ? 'bg-solar-800 text-white'
                  : 'border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
              }`}
            >
              {kw} kW
            </button>
          ))}
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-left text-xs uppercase tracking-wider text-slate-600">
              <th className="px-3 py-3 font-semibold">Component</th>
              <th className="px-3 py-3 font-semibold">Specification</th>
              <th className="px-3 py-3 text-right font-semibold">Qty</th>
              <th className="px-3 py-3 text-right font-semibold">Est. Unit Cost</th>
              <th className="px-3 py-3 text-right font-semibold">Est. Total</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {boq.items.map((item) => (
              <tr key={item.component_key} className="hover:bg-slate-50/70">
                <td className="px-3 py-3 font-semibold text-slate-900 align-top">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span>{item.component_name}</span>
                    {item.is_optional && (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                        Optional
                      </span>
                    )}
                  </div>
                </td>
                <td className="px-3 py-3 text-xs text-slate-600 align-top">
                  <p>{item.specification}</p>
                  {item.notes && <p className="mt-0.5 text-[11px] text-slate-400">{item.notes}</p>}
                </td>
                <td className="px-3 py-3 text-right text-slate-800 tabular-nums whitespace-nowrap align-top">
                  {item.quantity} {item.unit}
                </td>
                <td className="px-3 py-3 text-right text-slate-700 tabular-nums whitespace-nowrap align-top">
                  {formatCurrency(item.unit_cost_inr)}
                </td>
                <td className="px-3 py-3 text-right font-semibold text-slate-900 tabular-nums whitespace-nowrap align-top">
                  {formatCurrency(item.total_cost_inr)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-4">
        <div className="space-y-1.5 text-sm">
          <div className="flex justify-between text-slate-600">
            <span>Core System Components</span>
            <span className="font-medium tabular-nums">{formatCurrency(boq.core_subtotal_inr)}</span>
          </div>
          {boq.optional_subtotal_inr > 0 && (
            <div className="flex justify-between text-slate-600">
              <span>Optional Components</span>
              <span className="font-medium tabular-nums">{formatCurrency(boq.optional_subtotal_inr)}</span>
            </div>
          )}
          <div className="flex justify-between text-slate-600">
            <span>Composite Solar GST ({boq.gst_rate_pct.toFixed(1)}%)</span>
            <span className="font-medium tabular-nums">{formatCurrency(boq.gst_amount_inr)}</span>
          </div>
          <div className="border-t border-slate-200 pt-2 flex justify-between text-base font-bold text-solar-900">
            <span>Estimated Solar Installation Cost</span>
            <span className="tabular-nums">{formatCurrency(boq.total_estimated_cost_inr)}</span>
          </div>
        </div>
        <p className="mt-2.5 text-[11px] text-slate-500">{boq.pricing_disclaimer}</p>
      </div>
    </section>
  );
};
