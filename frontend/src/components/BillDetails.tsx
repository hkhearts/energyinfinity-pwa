import React from 'react';
import { AlertTriangle, CheckCircle2, HelpCircle } from 'lucide-react';
import type {
  ExtractedField,
  FieldConfidenceStatus,
  StructuredBillData,
  SubsidyEligibilityInput,
  SystemType,
} from '../types/solariq';

interface BillDetailsProps {
  billData: StructuredBillData;
  fieldConfidence: Record<string, ExtractedField>;
  overallConfidence: number;
  warnings: string[];
  systemType: SystemType;
  subsidyEligibility: SubsidyEligibilityInput;
  isSubmitting: boolean;
  errorMessage: string | null;
  onChangeField: <K extends keyof StructuredBillData>(key: K, value: StructuredBillData[K]) => void;
  onChangeSystemType: (systemType: SystemType) => void;
  onChangeSubsidy: (next: SubsidyEligibilityInput) => void;
  onSubmit: (e: React.FormEvent) => void;
  onStartOver: () => void;
}

function ConfidenceBadge({ field }: { field?: ExtractedField }) {
  const status: FieldConfidenceStatus = field?.status ?? 'missing';
  if (status === 'high') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-solar-50 px-2 py-0.5 text-[11px] font-medium text-solar-800">
        <CheckCircle2 className="h-3 w-3" />
        Verified OCR
      </span>
    );
  }
  if (status === 'medium') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800">
        <HelpCircle className="h-3 w-3" />
        Review
      </span>
    );
  }
  if (status === 'low') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-orange-50 px-2 py-0.5 text-[11px] font-medium text-orange-800">
        <AlertTriangle className="h-3 w-3" />
        Low Confidence
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
      Not Found
    </span>
  );
}

export const BillDetails: React.FC<BillDetailsProps> = ({
  billData,
  fieldConfidence,
  overallConfidence,
  warnings,
  systemType,
  subsidyEligibility,
  isSubmitting,
  errorMessage,
  onChangeField,
  onChangeSystemType,
  onChangeSubsidy,
  onSubmit,
  onStartOver,
}) => {
  const numVal = (v: number | null) => (v === null || v === undefined ? '' : String(v));
  const parseNum = (raw: string): number | null => {
    if (raw.trim() === '') return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : null;
  };
  const parseIntVal = (raw: string): number | null => {
    if (raw.trim() === '') return null;
    const parsed = parseInt(raw, 10);
    return Number.isFinite(parsed) && parsed >= 1 ? parsed : null;
  };

  const inputBorder = (key: string, required = false) => {
    const status = fieldConfidence[key]?.status ?? 'missing';
    if (required && (billData[key as keyof StructuredBillData] === null || billData[key as keyof StructuredBillData] === '')) {
      return 'border-red-300 bg-red-50/30 focus:border-red-500 focus:ring-red-500';
    }
    if (status === 'low' || status === 'medium') {
      return 'border-amber-300 bg-amber-50/20 focus:border-solar-600 focus:ring-solar-600';
    }
    return 'border-slate-300 bg-white focus:border-solar-600 focus:ring-solar-600';
  };

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Electricity Bill Details</h1>
          <p className="mt-1 text-sm text-slate-600">
            Confirm or correct extracted values before generating your solar proposal.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700">
            OCR Confidence: {Math.round(overallConfidence * 100)}%
          </span>
          <button
            type="button"
            onClick={onStartOver}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            New Bill
          </button>
        </div>
      </div>

      {warnings.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
            <div className="space-y-1">
              <p className="font-semibold">Please verify highlighted fields</p>
              <ul className="list-disc pl-4 space-y-0.5 text-xs text-amber-800">
                {warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}

      {errorMessage && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {errorMessage}
        </div>
      )}

      {/* Critical Consumption & Billing Section */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <h2 className="mb-4 text-sm font-bold uppercase tracking-wider text-solar-800">
          Required Consumption &amp; Billing Metrics
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <label htmlFor="units_consumed" className="text-xs font-semibold text-slate-700">
                Units Consumed (kWh) *
              </label>
              <ConfidenceBadge field={fieldConfidence.units_consumed} />
            </div>
            <input
              id="units_consumed"
              type="number"
              step="0.1"
              min="0"
              required
              value={numVal(billData.units_consumed)}
              onChange={(e) => onChangeField('units_consumed', parseNum(e.target.value))}
              placeholder="e.g. 420"
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm font-medium outline-none focus:ring-1 ${inputBorder('units_consumed', true)}`}
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <label htmlFor="total_bill_amount" className="text-xs font-semibold text-slate-700">
                Total Bill Amount (INR) *
              </label>
              <ConfidenceBadge field={fieldConfidence.total_bill_amount} />
            </div>
            <input
              id="total_bill_amount"
              type="number"
              step="0.01"
              min="0"
              required
              value={numVal(billData.total_bill_amount)}
              onChange={(e) => onChangeField('total_bill_amount', parseNum(e.target.value))}
              placeholder="e.g. 2850"
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm font-medium outline-none focus:ring-1 ${inputBorder('total_bill_amount', true)}`}
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <label htmlFor="billing_days" className="text-xs font-semibold text-slate-700">
                Billing Days *
              </label>
              <ConfidenceBadge field={fieldConfidence.billing_days} />
            </div>
            <input
              id="billing_days"
              type="number"
              min="1"
              max="366"
              required
              value={numVal(billData.billing_days)}
              onChange={(e) => onChangeField('billing_days', parseIntVal(e.target.value))}
              placeholder="30 (monthly) or 60 (bi-monthly)"
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm font-medium outline-none focus:ring-1 ${inputBorder('billing_days', true)}`}
            />
            <p className="mt-1 text-[11px] text-slate-500">
              Use 60 for TANGEDCO bi-monthly bills, 30 for monthly bills.
            </p>
          </div>
        </div>
      </section>

      {/* Account & Tariff Information */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <h2 className="mb-4 text-sm font-bold uppercase tracking-wider text-solar-800">
          Consumer &amp; Provider Details
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="electricity_provider" className="text-xs font-semibold text-slate-700">
                Electricity Provider
              </label>
              <ConfidenceBadge field={fieldConfidence.electricity_provider} />
            </div>
            <input
              id="electricity_provider"
              type="text"
              value={billData.electricity_provider ?? ''}
              onChange={(e) => onChangeField('electricity_provider', e.target.value || null)}
              placeholder="TANGEDCO (TNPDCL) or Utility Name"
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm outline-none focus:ring-1 ${inputBorder('electricity_provider')}`}
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="tariff_category" className="text-xs font-semibold text-slate-700">
                Tariff Category
              </label>
              <ConfidenceBadge field={fieldConfidence.tariff_category} />
            </div>
            <select
              id="tariff_category"
              value={billData.tariff_category || 'Domestic'}
              onChange={(e) => onChangeField('tariff_category', e.target.value)}
              className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm outline-none focus:border-solar-600 focus:ring-1 focus:ring-solar-600"
            >
              <option value="Domestic">Domestic (Residential)</option>
              <option value="Commercial">Commercial</option>
              <option value="Industrial">Industrial</option>
            </select>
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="consumer_name" className="text-xs font-semibold text-slate-700">
                Consumer Name
              </label>
              <ConfidenceBadge field={fieldConfidence.consumer_name} />
            </div>
            <input
              id="consumer_name"
              type="text"
              value={billData.consumer_name ?? ''}
              onChange={(e) => onChangeField('consumer_name', e.target.value || null)}
              placeholder="Account holder name"
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm outline-none focus:ring-1 ${inputBorder('consumer_name')}`}
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="consumer_number" className="text-xs font-semibold text-slate-700">
                Consumer / Service Number
              </label>
              <ConfidenceBadge field={fieldConfidence.consumer_number} />
            </div>
            <input
              id="consumer_number"
              type="text"
              value={billData.consumer_number ?? ''}
              onChange={(e) => onChangeField('consumer_number', e.target.value || null)}
              placeholder="e.g. 09-123-012-1234"
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm outline-none focus:ring-1 ${inputBorder('consumer_number')}`}
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="billing_period" className="text-xs font-semibold text-slate-700">
                Billing Period
              </label>
              <ConfidenceBadge field={fieldConfidence.billing_period} />
            </div>
            <input
              id="billing_period"
              type="text"
              value={billData.billing_period ?? ''}
              onChange={(e) => onChangeField('billing_period', e.target.value || null)}
              placeholder="e.g. Oct–Nov 2026"
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm outline-none focus:ring-1 ${inputBorder('billing_period')}`}
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="sanctioned_load" className="text-xs font-semibold text-slate-700">
                Sanctioned Load (kW)
              </label>
              <ConfidenceBadge field={fieldConfidence.sanctioned_load} />
            </div>
            <input
              id="sanctioned_load"
              type="number"
              step="0.1"
              min="0"
              value={numVal(billData.sanctioned_load)}
              onChange={(e) => onChangeField('sanctioned_load', parseNum(e.target.value))}
              placeholder="e.g. 3.0"
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm outline-none focus:ring-1 ${inputBorder('sanctioned_load')}`}
            />
          </div>

          <div className="sm:col-span-2">
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="service_address" className="text-xs font-semibold text-slate-700">
                Service Address
              </label>
              <ConfidenceBadge field={fieldConfidence.service_address} />
            </div>
            <input
              id="service_address"
              type="text"
              value={billData.service_address ?? ''}
              onChange={(e) => onChangeField('service_address', e.target.value || null)}
              placeholder="Service location / city"
              className={`w-full rounded-xl border px-3.5 py-2.5 text-sm outline-none focus:ring-1 ${inputBorder('service_address')}`}
            />
          </div>
        </div>
      </section>

      {/* Meter Readings & Charge Breakdown */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <h2 className="mb-4 text-sm font-bold uppercase tracking-wider text-solar-800">
          Meter Readings &amp; Charge Breakdown (Optional)
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="previous_reading" className="mb-1.5 block text-xs font-semibold text-slate-700">
              Previous Reading
            </label>
            <input
              id="previous_reading"
              type="number"
              step="0.1"
              min="0"
              value={numVal(billData.previous_reading)}
              onChange={(e) => onChangeField('previous_reading', parseNum(e.target.value))}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-solar-600 focus:ring-1 focus:ring-solar-600"
            />
          </div>
          <div>
            <label htmlFor="current_reading" className="mb-1.5 block text-xs font-semibold text-slate-700">
              Current Reading
            </label>
            <input
              id="current_reading"
              type="number"
              step="0.1"
              min="0"
              value={numVal(billData.current_reading)}
              onChange={(e) => onChangeField('current_reading', parseNum(e.target.value))}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-solar-600 focus:ring-1 focus:ring-solar-600"
            />
          </div>
          <div>
            <label htmlFor="energy_charges" className="mb-1.5 block text-xs font-semibold text-slate-700">
              Energy Charges (INR)
            </label>
            <input
              id="energy_charges"
              type="number"
              step="0.01"
              min="0"
              value={numVal(billData.energy_charges)}
              onChange={(e) => onChangeField('energy_charges', parseNum(e.target.value))}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-solar-600 focus:ring-1 focus:ring-solar-600"
            />
          </div>
          <div>
            <label htmlFor="fixed_charges" className="mb-1.5 block text-xs font-semibold text-slate-700">
              Fixed Charges (INR)
            </label>
            <input
              id="fixed_charges"
              type="number"
              step="0.01"
              min="0"
              value={numVal(billData.fixed_charges)}
              onChange={(e) => onChangeField('fixed_charges', parseNum(e.target.value))}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-solar-600 focus:ring-1 focus:ring-solar-600"
            />
          </div>
          <div>
            <label htmlFor="demand_charges" className="mb-1.5 block text-xs font-semibold text-slate-700">
              Demand Charges (INR)
            </label>
            <input
              id="demand_charges"
              type="number"
              step="0.01"
              min="0"
              value={numVal(billData.demand_charges)}
              onChange={(e) => onChangeField('demand_charges', parseNum(e.target.value))}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-solar-600 focus:ring-1 focus:ring-solar-600"
            />
          </div>
          <div>
            <label htmlFor="other_charges" className="mb-1.5 block text-xs font-semibold text-slate-700">
              Other Charges / Taxes (INR)
            </label>
            <input
              id="other_charges"
              type="number"
              step="0.01"
              min="0"
              value={numVal(billData.other_charges)}
              onChange={(e) => onChangeField('other_charges', parseNum(e.target.value))}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-solar-600 focus:ring-1 focus:ring-solar-600"
            />
          </div>
        </div>
      </section>

      {/* Solar System Configuration & Subsidy Eligibility */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
          <div>
            <label className="mb-2 block text-xs font-bold uppercase tracking-wider text-solar-800">
              Solar System Type
            </label>
            <div className="grid grid-cols-3 gap-2">
              {(
                [
                  { id: 'on_grid', label: 'On-Grid' },
                  { id: 'hybrid', label: 'Hybrid' },
                  { id: 'off_grid', label: 'Off-Grid' },
                ] as const
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => onChangeSystemType(opt.id)}
                  className={`rounded-xl border px-3 py-2.5 text-xs font-semibold transition ${
                    systemType === opt.id
                      ? 'border-solar-700 bg-solar-800 text-white'
                      : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <p className="mt-1.5 text-[11px] text-slate-500">
              On-Grid rooftop solar (without battery) is recommended for lowest cost and fastest payback.
            </p>
          </div>

          <div>
            <label className="mb-2 block text-xs font-bold uppercase tracking-wider text-solar-800">
              Subsidy Eligibility Check (Optional)
            </label>
            <label className="flex items-start gap-2.5 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={subsidyEligibility.apply_subsidy}
                onChange={(e) =>
                  onChangeSubsidy({
                    ...subsidyEligibility,
                    apply_subsidy: e.target.checked,
                    is_residential_domestic: billData.tariff_category.toLowerCase().includes('domestic'),
                    is_grid_connected_on_grid: systemType === 'on_grid',
                  })
                }
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-solar-700 focus:ring-solar-600"
              />
              <span>
                Check PM Surya Ghar residential subsidy eligibility (only deducted when residential domestic, on-grid, DCR panels, and first-time conditions are confirmed).
              </span>
            </label>
            {subsidyEligibility.apply_subsidy && (
              <div className="mt-2.5 space-y-1.5 rounded-xl border border-solar-200 bg-solar-50/60 p-3 text-xs text-slate-700">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={subsidyEligibility.uses_dcr_modules}
                    onChange={(e) =>
                      onChangeSubsidy({ ...subsidyEligibility, uses_dcr_modules: e.target.checked })
                    }
                    className="h-3.5 w-3.5 rounded text-solar-700"
                  />
                  <span>Using ALMM / DCR compliant solar modules</span>
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={subsidyEligibility.not_previously_availed}
                    onChange={(e) =>
                      onChangeSubsidy({
                        ...subsidyEligibility,
                        not_previously_availed: e.target.checked,
                      })
                    }
                    className="h-3.5 w-3.5 rounded text-solar-700"
                  />
                  <span>No prior MNRE residential rooftop subsidy availed on this meter</span>
                </label>
              </div>
            )}
          </div>
        </div>
      </section>

      <div className="pt-1">
        <button
          type="submit"
          disabled={isSubmitting}
          className="w-full rounded-xl bg-solar-800 px-6 py-4 text-base font-semibold text-white shadow-sm transition hover:bg-solar-700 focus:outline-none focus:ring-2 focus:ring-solar-600 focus:ring-offset-2 disabled:opacity-60"
        >
          {isSubmitting ? 'Generating Solar Report...' : 'Generate My Solar Report'}
        </button>
      </div>
    </form>
  );
};
