import React, { useMemo, useRef, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Camera,
  CheckCircle2,
  Edit3,
  FileText,
  Loader2,
  Sun,
  Upload,
  Wind,
  AlertCircle,
} from 'lucide-react';
import { uploadElectricityBill, validateElectricityBill } from '../services/billService';
import { runBillOcr, runBrowserTesseractFallback } from '../services/ocrService';
import { generateSolarEstimate } from '../services/solarService';
import type {
  ExtractedField,
  SolarEstimateResponse,
  StructuredBillData,
  SystemType,
} from '../types/solariq';
import { eiApi, formatINR } from './eiApi';
import type { UnifiedProjectState, WindEstimateResponse } from './eiTypes';

type BillStep = 'upload' | 'processing' | 'review' | 'summary';

const EMPTY_BILL: StructuredBillData = {
  consumer_name: null,
  consumer_number: null,
  electricity_provider: null,
  service_address: null,
  tariff_category: 'Domestic',
  billing_period: null,
  previous_reading: null,
  current_reading: null,
  units_consumed: null,
  fixed_charges: null,
  energy_charges: null,
  demand_charges: null,
  other_charges: null,
  total_bill_amount: null,
  sanctioned_load: null,
  billing_days: null,
};

interface Props {
  initialProject?: UnifiedProjectState | null;
  onComplete: (project: UnifiedProjectState) => void;
  onViewReports: (project: UnifiedProjectState) => void;
  onOpenCad?: (project: UnifiedProjectState) => void;
  onBackHome: () => void;
}

export const BillWorkflow: React.FC<Props> = ({
  initialProject,
  onComplete,
  onViewReports,
  onOpenCad,
  onBackHome,
}) => {
  const [step, setStep] = useState<BillStep>(
    initialProject?.solar_estimate ? 'summary' : 'upload',
  );
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [processingLabel, setProcessingLabel] = useState('Uploading electricity bill...');

  const [billData, setBillData] = useState<StructuredBillData>(
    initialProject?.bill_data || EMPTY_BILL,
  );
  const [confidenceMap, setConfidenceMap] = useState<Record<string, ExtractedField>>({});
  const [ocrWarnings, setOcrWarnings] = useState<string[]>([]);
  const [systemType] = useState<SystemType>(initialProject?.system_type || 'on_grid');
  const [editLocked, setEditLocked] = useState(false);
  const [calculating, setCalculating] = useState(false);

  const [solarEstimate, setSolarEstimate] = useState<SolarEstimateResponse | null>(
    initialProject?.solar_estimate || null,
  );
  const [windEstimate, setWindEstimate] = useState<WindEstimateResponse | null>(
    initialProject?.wind_estimate || null,
  );
  const [selectedKw, setSelectedKw] = useState<number>(
    initialProject?.selected_capacity_kw || 3,
  );

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const cameraInputRef = useRef<HTMLInputElement | null>(null);

  const handleFilePick = (file: File) => {
    setError(null);
    const validExt = /\.(pdf|jpe?g|png|webp)$/i.test(file.name);
    if (!validExt) {
      setError('Please upload a PDF, JPG, JPEG, or PNG electricity bill.');
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError('Maximum supported file size is 10 MB.');
      return;
    }
    setSelectedFile(file);
    if (file.type.startsWith('image/')) {
      setPreviewUrl(URL.createObjectURL(file));
    } else {
      setPreviewUrl(null);
    }
  };

  const handleAnalyze = async () => {
    if (!selectedFile) return;
    setError(null);
    setStep('processing');
    try {
      setProcessingLabel('Uploading & securing electricity bill...');
      const uploadRes = await uploadElectricityBill(selectedFile);

      setProcessingLabel('Extracting bill fields using OCR pipeline...');
      let ocrRes = await runBillOcr(uploadRes.document_id);

      if (!ocrRes.extracted_text.trim() && selectedFile.type.startsWith('image/')) {
        setProcessingLabel('Running browser fallback OCR...');
        const clientText = await runBrowserTesseractFallback(selectedFile);
        if (clientText) {
          const retryUp = await uploadElectricityBill(selectedFile);
          ocrRes = await runBillOcr(retryUp.document_id, clientText);
        }
      }

      setBillData(ocrRes.structured_data);
      setConfidenceMap(ocrRes.field_confidence || {});
      setOcrWarnings(ocrRes.validation_warnings || []);
      setEditLocked(false);
      setStep('review');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to analyze electricity bill.');
      setStep('upload');
    }
  };

  const updateField = <K extends keyof StructuredBillData>(key: K, val: StructuredBillData[K]) => {
    setBillData((prev) => ({ ...prev, [key]: val }));
  };

  const handleConfirmAndCalculate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setCalculating(true);
    try {
      await validateElectricityBill(billData);
      const solarRes = await generateSolarEstimate({
        bill_data: billData,
        system_type: systemType,
        solar_assumptions: { location_key: 'tamil-nadu' },
      });
      const recKw = solarRes.recommended_capacity_kw || 3;
      const fixedMonthly =
        billData.fixed_charges && billData.billing_days && billData.billing_days > 45
          ? billData.fixed_charges / 2
          : billData.fixed_charges || 0;
      const monthlyBill = solarRes.consumption.average_monthly_bill_inr || billData.total_bill_amount || 0;

      const windRes = await eiApi.estimateWind({
        monthly_consumption_kwh: Math.max(1, solarRes.consumption.monthly_units_kwh),
        current_monthly_bill_inr: Math.max(0, monthlyBill),
        fixed_charges_monthly_inr: Math.max(0, fixedMonthly),
        sanctioned_load_kw: billData.sanctioned_load,
      });

      setSolarEstimate(solarRes);
      setWindEstimate(windRes);
      setSelectedKw(recKw);

      const savedProj: UnifiedProjectState = {
        id: initialProject?.id || `EI-BILL-${Date.now().toString(36).toUpperCase()}`,
        project_name: billData.consumer_name
          ? `${billData.consumer_name} — Bill Analysis`
          : 'Electricity Bill Analysis',
        workflow: 'bill',
        selected_capacity_kw: recKw,
        location_key: 'tamil-nadu',
        system_type: systemType,
        bill_data: billData,
        solar_estimate: solarRes,
        wind_estimate: windRes,
        cad_plan: initialProject?.cad_plan || null,
        cad_placement: initialProject?.cad_placement || null,
        total_boq_amount_inr: null,
        updated_at: new Date().toISOString(),
      };
      onComplete(savedProj);
      setStep('summary');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Please review required consumption & billing fields.');
    } finally {
      setCalculating(false);
    }
  };

  const selectedSolarOpt = useMemo(() => {
    if (!solarEstimate) return null;
    return (
      solarEstimate.estimates.find((o) => o.capacity_kw === selectedKw) ||
      solarEstimate.estimates[solarEstimate.estimates.length - 1]
    );
  }, [solarEstimate, selectedKw]);

  const currentMonthlyBill = solarEstimate?.consumption.average_monthly_bill_inr || billData.total_bill_amount || 0;

  const currentProjectObj: UnifiedProjectState = {
    id: initialProject?.id || `EI-BILL-${Date.now().toString(36).toUpperCase()}`,
    project_name: billData.consumer_name
      ? `${billData.consumer_name} — Bill Analysis`
      : 'Electricity Bill Analysis',
    workflow: 'bill',
    selected_capacity_kw: selectedKw,
    location_key: 'tamil-nadu',
    system_type: systemType,
    bill_data: billData,
    solar_estimate: solarEstimate,
    wind_estimate: windEstimate,
    cad_plan: initialProject?.cad_plan || null,
    cad_placement: initialProject?.cad_placement || null,
    total_boq_amount_inr: null,
    updated_at: new Date().toISOString(),
  };

  /* STEP 1: UPLOAD */
  if (step === 'upload') {
    return (
      <div className="mx-auto max-w-2xl px-4 py-8 sm:py-12">
        <button
          type="button"
          onClick={onBackHome}
          className="mb-6 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-sky-700"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Home
        </button>

        <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900">
          Upload Your Electricity Bill
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          Supported formats: PDF, JPG, JPEG, PNG (max 10 MB). We extract your bill using OCR and let you confirm every detail before calculating savings.
        </p>

        <div
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            const f = e.dataTransfer.files?.[0];
            if (f) handleFilePick(f);
          }}
          className={`mt-6 rounded-2xl border-2 border-dashed p-8 text-center transition ${
            dragOver
              ? 'border-sky-500 bg-sky-50'
              : 'border-sky-200 bg-sky-50/40 hover:border-sky-400'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.jpg,.jpeg,.png,.webp"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleFilePick(f);
              e.target.value = '';
            }}
          />
          <input
            ref={cameraInputRef}
            type="file"
            accept="image/*"
            capture="environment"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleFilePick(f);
              e.target.value = '';
            }}
          />

          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-white shadow-sm ring-1 ring-sky-100">
            <Upload className="h-6 w-6 text-sky-600" />
          </div>
          <p className="mt-4 text-sm font-semibold text-slate-800">
            Drag & drop your electricity bill here
          </p>
          <p className="mt-1 text-xs text-slate-500">or choose from your device</p>

          <div className="mt-5 flex flex-wrap justify-center gap-3">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-sky-700 shadow-sm ring-1 ring-sky-200 hover:bg-sky-50"
            >
              Choose File
            </button>
            <button
              type="button"
              onClick={() => cameraInputRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-emerald-700 shadow-sm ring-1 ring-emerald-200 hover:bg-emerald-50"
            >
              <Camera className="h-4 w-4" /> Capture Photo
            </button>
          </div>
        </div>

        {selectedFile && (
          <div className="mt-5 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sky-50 text-sky-600">
                  <FileText className="h-5 w-5" />
                </div>
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-900">{selectedFile.name}</p>
                  <p className="text-xs text-emerald-700 font-medium">
                    Ready · {(selectedFile.size / 1024).toFixed(1)} KB
                  </p>
                </div>
              </div>
              <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-500" />
            </div>
            {previewUrl && (
              <img
                src={previewUrl}
                alt="Electricity bill preview"
                className="mt-4 max-h-56 w-full rounded-xl border border-slate-100 object-contain bg-slate-50"
              />
            )}
            <button
              type="button"
              onClick={handleAnalyze}
              className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-sky-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-sky-700"
            >
              Analyze Electricity Bill <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        )}

        {error && (
          <div className="mt-4 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}
      </div>
    );
  }

  /* STEP 2: PROCESSING */
  if (step === 'processing') {
    return (
      <div className="mx-auto flex min-h-[60vh] max-w-md flex-col items-center justify-center px-4 text-center">
        <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-sky-50 text-sky-600 ring-1 ring-sky-100">
          <Loader2 className="h-7 w-7 animate-spin" />
        </div>
        <h2 className="mt-5 text-xl font-bold text-slate-900">Reading Your Electricity Bill</h2>
        <p className="mt-2 text-sm text-slate-600">{processingLabel}</p>
      </div>
    );
  }

  /* STEP 3: REVIEW & VALIDATE (BEFORE CALCULATIONS) */
  if (step === 'review') {
    const fieldBadge = (key: string) => {
      const f = confidenceMap[key];
      if (!f || billData[key as keyof StructuredBillData] == null) {
        return <span className="text-[10px] font-semibold text-amber-600">Needs Entry</span>;
      }
      if (f.confidence >= 0.75) {
        return <span className="text-[10px] font-semibold text-emerald-600">Extracted</span>;
      }
      return <span className="text-[10px] font-semibold text-amber-600">Verify</span>;
    };

    return (
      <div className="mx-auto max-w-5xl px-4 py-8">
        <button
          type="button"
          onClick={() => setStep('upload')}
          className="mb-5 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-sky-700"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Upload
        </button>

        <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">Review Extracted Bill Details</h1>
        <p className="mt-1 text-sm text-slate-600">
          Please verify and correct any OCR values below. Calculations run only after you confirm.
        </p>

        {ocrWarnings.length > 0 && (
          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 space-y-1">
            {ocrWarnings.map((w, i) => <p key={i}>• {w}</p>)}
          </div>
        )}

        <div className={`mt-6 grid grid-cols-1 gap-6 ${previewUrl ? 'lg:grid-cols-5' : ''}`}>
          {previewUrl && (
            <div className="lg:col-span-2 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm">
              <p className="mb-2 text-xs font-semibold text-slate-500">Uploaded Bill Preview</p>
              <img src={previewUrl} alt="Uploaded bill" className="max-h-[480px] w-full rounded-xl object-contain bg-slate-50" />
            </div>
          )}

          <form onSubmit={handleConfirmAndCalculate} className={`${previewUrl ? 'lg:col-span-3' : ''} rounded-2xl border border-slate-200 bg-white p-5 sm:p-6 shadow-sm space-y-4`}>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {[
                { key: 'consumer_name', label: 'Consumer Name', type: 'text' },
                { key: 'electricity_provider', label: 'Electricity Provider / DISCOM', type: 'text' },
                { key: 'tariff_category', label: 'Tariff Category', type: 'text' },
                { key: 'billing_period', label: 'Billing Period', type: 'text' },
                { key: 'units_consumed', label: 'Units Consumed (kWh) *', type: 'number' },
                { key: 'total_bill_amount', label: 'Total Bill Amount (₹) *', type: 'number' },
                { key: 'sanctioned_load', label: 'Sanctioned Load (kW)', type: 'number' },
                { key: 'billing_days', label: 'Billing Cycle Days (e.g. 30 or 60)', type: 'number' },
                { key: 'fixed_charges', label: 'Fixed Charges (₹)', type: 'number' },
                { key: 'energy_charges', label: 'Variable / Energy Charges (₹)', type: 'number' },
              ].map(({ key, label, type }) => (
                <label key={key} className="block">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-semibold text-slate-700">{label}</span>
                    {fieldBadge(key)}
                  </div>
                  <input
                    type={type}
                    step="any"
                    disabled={editLocked}
                    value={(billData[key as keyof StructuredBillData] as string | number | null) ?? ''}
                    onChange={(e) => {
                      const raw = e.target.value;
                      updateField(
                        key as keyof StructuredBillData,
                        (type === 'number' ? (raw === '' ? null : Number(raw)) : raw || null) as any,
                      );
                    }}
                    className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-sky-500 disabled:bg-slate-50"
                  />
                </label>
              ))}
            </div>

            {error && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {error}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-end gap-3 border-t border-slate-100 pt-4">
              <button
                type="button"
                onClick={() => setEditLocked(false)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Edit3 className="h-4 w-4" /> Edit Information
              </button>
              <button
                type="submit"
                disabled={calculating}
                className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-sky-700 disabled:opacity-60"
              >
                {calculating ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
                Confirm & Continue
              </button>
            </div>
          </form>
        </div>
      </div>
    );
  }

  /* STEP 4: FINAL ELECTRICITY SAVINGS SUMMARY — ONLY TWO PRIMARY SECTIONS */
  const solarMonthlySave = selectedSolarOpt?.savings.monthly_savings_inr || 0;
  const solarRevisedBill = Math.min(currentMonthlyBill, selectedSolarOpt?.savings.monthly_bill_with_solar_inr ?? Math.max(0, currentMonthlyBill - solarMonthlySave));
  const solarReductionPct = currentMonthlyBill > 0 ? Math.min(100, Math.round((solarMonthlySave / currentMonthlyBill) * 100)) : 0;

  const windMonthlySave = windEstimate?.estimated_monthly_savings_inr || 0;
  const windRevisedBill = Math.min(currentMonthlyBill, windEstimate?.revised_monthly_bill_inr ?? Math.max(0, currentMonthlyBill - windMonthlySave));
  const windReductionPct = windEstimate?.bill_reduction_pct ?? 0;

  const fixedMonthlyFloor =
    billData.fixed_charges && billData.billing_days && billData.billing_days > 45
      ? billData.fixed_charges / 2
      : billData.fixed_charges || 0;
  const combinedMonthlySave = Math.min(Math.max(0, currentMonthlyBill - fixedMonthlyFloor), solarMonthlySave + windMonthlySave);
  const combinedRevisedBill = Math.max(fixedMonthlyFloor, currentMonthlyBill - combinedMonthlySave);
  const combinedReductionPct = currentMonthlyBill > 0 ? Math.min(100, Math.round((combinedMonthlySave / currentMonthlyBill) * 100)) : 0;

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:py-10">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-6">
        <button
          type="button"
          onClick={() => setStep('review')}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-sky-700"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Bill Review
        </button>
        <div className="rounded-full bg-slate-100 px-3.5 py-1 text-xs font-semibold text-slate-700">
          Current Monthly Bill: <strong className="text-slate-900">{formatINR(currentMonthlyBill)}</strong>
        </div>
      </div>

      <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900">
        Your Estimated Energy Savings
      </h1>
      <p className="mt-1.5 text-sm text-slate-600">
        Compare your potential electricity bill reduction under Solar, Wind, and Combined (Solar + Wind) scenarios anchored to your actual bill.
      </p>

      {/* Small Combined Savings Box RIGHT ABOVE Solar + Wind cards */}
      <div className="mt-6 rounded-2xl border border-emerald-300 bg-gradient-to-r from-emerald-50 via-white to-sky-50 px-5 py-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">
              Combined Savings (Solar + Wind)
            </p>
            <div className="mt-0.5 flex items-baseline gap-2">
              <span className="text-2xl sm:text-3xl font-extrabold text-slate-900">
                {formatINR(combinedMonthlySave)}
              </span>
              <span className="text-xs font-semibold text-emerald-700">
                / month (~{formatINR(combinedMonthlySave * 12)}/yr · {combinedReductionPct}% saved)
              </span>
            </div>
          </div>
          <div className="flex flex-wrap gap-3 text-xs">
            <div className="rounded-xl bg-white px-3 py-2 ring-1 ring-slate-200">
              <span className="text-slate-500">Current Bill</span>
              <p className="font-bold text-slate-900">{formatINR(currentMonthlyBill)}</p>
            </div>
            <div className="rounded-xl bg-white px-3 py-2 ring-1 ring-emerald-200">
              <span className="text-emerald-700">After Solar</span>
              <p className="font-bold text-emerald-800">{formatINR(solarRevisedBill)}</p>
            </div>
            <div className="rounded-xl bg-white px-3 py-2 ring-1 ring-sky-200">
              <span className="text-sky-700">After Solar + Wind</span>
              <p className="font-bold text-sky-900">{formatINR(combinedRevisedBill)}</p>
            </div>
          </div>
        </div>
      </div>

      {/* ONLY TWO PRIMARY RESULT CARDS */}
      <div className="mt-7 grid grid-cols-1 gap-6 md:grid-cols-2">
        {/* Card 1: Solar Energy Savings */}
        <section className="rounded-2xl border border-emerald-200 bg-gradient-to-b from-emerald-50/60 to-white p-6 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
              <Sun className="h-6 w-6" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-slate-900">Solar Energy Savings</h2>
              <p className="text-xs text-slate-500">Recommended rooftop solar estimate</p>
            </div>
          </div>

          <div className="mt-5 rounded-xl bg-white p-4 ring-1 ring-emerald-100">
            <p className="text-xs font-medium text-slate-500">Estimated Monthly Savings</p>
            <p className="mt-1 text-3xl font-extrabold text-emerald-700">{formatINR(solarMonthlySave)}</p>
            <p className="mt-0.5 text-xs font-semibold text-emerald-600">~{solarReductionPct}% estimated bill reduction</p>
          </div>

          <div className="mt-4 space-y-2.5 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-500">Solar Capacity</span>
              <strong className="text-slate-900">{selectedSolarOpt?.capacity_kw ?? '—'} kW</strong>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Est. Monthly Generation</span>
              <strong className="text-slate-900">{Math.round(selectedSolarOpt?.monthly_generation_kwh ?? 0).toLocaleString()} kWh</strong>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Current Bill</span>
              <span className="text-slate-600">{formatINR(currentMonthlyBill)}</span>
            </div>
            <div className="flex justify-between border-t border-slate-100 pt-2">
              <span className="font-medium text-slate-700">Estimated Revised Bill</span>
              <strong className="text-slate-900">{formatINR(solarRevisedBill)}</strong>
            </div>
          </div>

          {/* Simple Visual Comparison Bar */}
          <div className="mt-4 space-y-1.5">
            <div className="flex justify-between text-[11px] text-slate-500">
              <span>Bill Remaining</span>
              <span>{100 - solarReductionPct}%</span>
            </div>
            <div className="h-2.5 w-full rounded-full bg-emerald-100 overflow-hidden">
              <div className="h-full rounded-full bg-emerald-600" style={{ width: `${solarReductionPct}%` }} />
            </div>
          </div>
        </section>

        {/* Card 2: Wind Energy Savings */}
        <section className="rounded-2xl border border-sky-200 bg-gradient-to-b from-sky-50/70 to-white p-6 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-sky-100 text-sky-700">
              <Wind className="h-6 w-6" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-slate-900">Wind Energy Savings</h2>
              <p className="text-xs text-slate-500">Indicative wind generation screening</p>
            </div>
          </div>

          <div className="mt-5 rounded-xl bg-white p-4 ring-1 ring-sky-100">
            <p className="text-xs font-medium text-slate-500">Estimated Monthly Savings</p>
            <p className="mt-1 text-3xl font-extrabold text-sky-700">{formatINR(windMonthlySave)}</p>
            <p className="mt-0.5 text-xs font-semibold text-sky-600">~{windReductionPct}% estimated bill reduction</p>
          </div>

          <div className="mt-4 space-y-2.5 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-500">Wind Capacity</span>
              <strong className="text-slate-900">{windEstimate?.recommended_capacity_kw ?? '—'} kW</strong>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Est. Monthly Generation</span>
              <strong className="text-slate-900">{Math.round(windEstimate?.estimated_monthly_generation_kwh ?? 0).toLocaleString()} kWh</strong>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Current Bill</span>
              <span className="text-slate-600">{formatINR(currentMonthlyBill)}</span>
            </div>
            <div className="flex justify-between border-t border-slate-100 pt-2">
              <span className="font-medium text-slate-700">Estimated Revised Bill</span>
              <strong className="text-slate-900">{formatINR(windRevisedBill)}</strong>
            </div>
          </div>

          <div className="mt-4 space-y-1.5">
            <div className="flex justify-between text-[11px] text-slate-500">
              <span>Bill Remaining</span>
              <span>{Math.max(0, Math.round(100 - windReductionPct))}%</span>
            </div>
            <div className="h-2.5 w-full rounded-full bg-sky-100 overflow-hidden">
              <div className="h-full rounded-full bg-sky-600" style={{ width: `${Math.min(100, windReductionPct)}%` }} />
            </div>
          </div>
        </section>
      </div>

      <p className="mt-5 text-center text-xs text-slate-500">
        Estimates are indicative planning projections based on confirmed consumption — not guaranteed savings. Full 25-year projections and engineering assumptions are available inside Reports.
      </p>

      <div className="mt-7 flex flex-wrap justify-center gap-3">
        {onOpenCad && (
          <button
            type="button"
            onClick={() => onOpenCad(currentProjectObj)}
            className="inline-flex items-center gap-2 rounded-xl border border-emerald-300 bg-emerald-50 px-6 py-3.5 text-sm font-semibold text-emerald-800 shadow-sm transition hover:bg-emerald-100"
          >
            Add Rooftop CAD for 3D Plan
          </button>
        )}
        <button
          type="button"
          onClick={() => onViewReports(currentProjectObj)}
          className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-7 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-sky-700"
        >
          <FileText className="h-4 w-4" /> View All 12 Reports &amp; Summary
        </button>
      </div>
    </div>
  );
};
