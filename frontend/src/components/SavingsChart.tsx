import React from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { SolarCapacityEstimate } from '../types/solariq';
import { formatCurrency } from '../utils/format';

interface SavingsChartProps {
  selected: SolarCapacityEstimate;
}

export const SavingsChart: React.FC<SavingsChartProps> = ({ selected }) => {
  const billComparisonData = [
    {
      period: 'Monthly Bill',
      'Without Solar': Math.round(selected.savings.monthly_bill_without_solar_inr),
      'With Solar': Math.round(selected.savings.monthly_bill_with_solar_inr),
      Savings: Math.round(selected.savings.monthly_savings_inr),
    },
    {
      period: 'Annual Bill (Yr 1)',
      'Without Solar': Math.round(selected.savings.annual_bill_without_solar_inr),
      'With Solar': Math.round(selected.savings.annual_bill_with_solar_inr),
      Savings: Math.round(selected.savings.annual_savings_inr),
    },
  ];

  const cashflowData = selected.roi.cashflow_series.map((pt) => ({
    year: `Y${pt.year}`,
    yearNum: pt.year,
    'Cumulative Net Position': Math.round(pt.cumulative_net_cashflow_inr),
    'Annual Gross Savings': Math.round(pt.gross_bill_savings_inr),
  }));

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6 space-y-6">
      <div>
        <h2 className="text-lg font-bold text-slate-900">
          Financial Savings &amp; 25-Year Projection ({selected.capacity_kw} kW System)
        </h2>
        <p className="text-xs text-slate-500">
          Models direct self-consumption ({Math.round(selected.savings.self_consumed_monthly_kwh)} kWh/mo),
          grid export ({Math.round(selected.savings.exported_monthly_kwh)} kWh/mo), and fixed charges separately.
        </p>
      </div>

      {/* Without Solar vs With Solar Highlights */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
          <p className="text-xs font-medium text-slate-500">Without Solar (Annual Bill)</p>
          <p className="mt-1 text-xl font-bold text-slate-900">
            {formatCurrency(selected.savings.annual_bill_without_solar_inr)}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
          <p className="text-xs font-medium text-slate-500">With Solar (Annual Bill)</p>
          <p className="mt-1 text-xl font-bold text-slate-900">
            {formatCurrency(selected.savings.annual_bill_with_solar_inr)}
          </p>
        </div>
        <div className="rounded-xl border border-solar-200 bg-solar-50 p-4">
          <p className="text-xs font-medium text-solar-800">Estimated Annual Savings</p>
          <p className="mt-1 text-xl font-bold text-solar-900">
            {formatCurrency(selected.savings.annual_savings_inr)}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-4">
          <h3 className="mb-3 text-sm font-semibold text-slate-800">
            Electricity Expenditure: Without Solar vs With Solar
          </h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={billComparisonData} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="period" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis
                  tick={{ fontSize: 11, fill: '#64748B' }}
                  tickFormatter={(v: number) => `₹${Math.round(v / 1000)}k`}
                />
                <Tooltip formatter={(value: number) => formatCurrency(value)} />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="Without Solar" fill="#94A3B8" radius={[6, 6, 0, 0]} />
                <Bar dataKey="With Solar" fill="#059669" radius={[6, 6, 0, 0]} />
                <Bar dataKey="Savings" fill="#065F46" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-4">
          <h3 className="mb-3 text-sm font-semibold text-slate-800">
            5, 10 &amp; 25-Year Cumulative Net Financial Benefit
          </h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={cashflowData} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="year" interval={3} tick={{ fontSize: 11, fill: '#475569' }} />
                <YAxis
                  tick={{ fontSize: 11, fill: '#64748B' }}
                  tickFormatter={(v: number) => `₹${Math.round(v / 1000)}k`}
                />
                <Tooltip formatter={(value: number) => formatCurrency(value)} />
                <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 4" />
                <Area
                  type="monotone"
                  dataKey="Cumulative Net Position"
                  stroke="#065F46"
                  strokeWidth={2.2}
                  fill="#D1FAE5"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </section>
  );
};
