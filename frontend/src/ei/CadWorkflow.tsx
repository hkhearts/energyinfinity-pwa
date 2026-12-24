import React, { Suspense, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Box,
  CheckCircle2,
  Edit3,
  FileText,
  Loader2,
  ReceiptText,
  Upload,
  Wind,
} from 'lucide-react';
import { DrawingReview } from '../pages/DrawingReview';
import {
  analyzeCadPlan,
  calibrateCadPlan,
  runCadPlacement,
  uploadCadFile,
} from '../services/cadService';
import { generateEngineeringPackage } from '../services/engineeringService';
import { generateSolarEstimate } from '../services/solarService';
import type { BuildingPlanModel, CadCalibratePayload, CadPlacementResponse } from '../types/cad';
import type { SolarEstimateResponse, StructuredBillData } from '../types/solariq';
import { eiApi, formatINR } from './eiApi';
import type { UnifiedProjectState, WindEstimateResponse } from './eiTypes';

const LazyBuilding3DScene = React.lazy(() =>
  import('../components/Building3DScene').then((m) => ({ default: m.Building3DScene })),
);

type CadStep = 'upload' | 'processing' | 'geometry_review' | 'design_review' | 'summary';

interface Props {
  initialProject?: UnifiedProjectState | null;
  onComplete: (project: UnifiedProjectState) => void;
  onViewReports: (project: UnifiedProjectState) => void;
  onUploadBill?: (project: UnifiedProjectState) => void;
  onBackHome: () => void;
}

export const CadWorkflow: React.FC<Props> = ({
  initialProject,
  onComplete,
  onViewReports,
  onUploadBill,
  onBackHome,
}) => {
  const [step, setStep] = useState<CadStep>(
    initialProject?.cad_placement && initialProject?.total_boq_amount_inr != null
      ? 'summary'
      : 'upload',
  );
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState('Extracting CAD geometry...');
  const [busy, setBusy] = useState(false);

  const [cadPlan, setCadPlan] = useState<BuildingPlanModel | null>(initialProject?.cad_plan || null);
  const [placement, setPlacement] = useState<CadPlacementResponse | null>(initialProject?.cad_placement || null);
  const [tiltDeg, setTiltDeg] = useState<number>(initialProject?.cad_plan?.roof_regions[0]?.slope_deg || 13);
  const [panelTech, setPanelTech] = useState<'rigid-topcon' | 'mono-perc' | 'bifacial-hjt' | 'flexible-cigs'>('rigid-topcon');
  const [orientation, setOrientation] = useState<'auto' | 'portrait' | 'landscape'>('auto');
  const [showWindTurbine, setShowWindTurbine] = useState<boolean>(true);
  const [totalBoqAmount, setTotalBoqAmount] = useState<number | null>(initialProject?.total_boq_amount_inr ?? null);
  const [cameraPreset, setCameraPreset] = useState<'isometric' | 'top' | 'front' | 'side'>('isometric');
  const [cameraTrigger, setCameraTrigger] = useState(0);

  // Bill context (from uploaded bill OR manual entry when only CAD was uploaded!)
  const [billData, setBillData] = useState<StructuredBillData | null>(initialProject?.bill_data || null);
  const [solarEstimate, setSolarEstimate] = useState<SolarEstimateResponse | null>(initialProject?.solar_estimate || null);
  const [windEstimate, setWindEstimate] = useState<WindEstimateResponse | null>(initialProject?.wind_estimate || null);

  const [manualBillAmount, setManualBillAmount] = useState<string>(
    initialProject?.solar_estimate?.consumption.average_monthly_bill_inr
      ? String(Math.round(initialProject.solar_estimate.consumption.average_monthly_bill_inr))
      : initialProject?.bill_data?.total_bill_amount
        ? String(Math.round(initialProject.bill_data.total_bill_amount))
        : '',
  );
  const [manualMonthlyUnits, setManualMonthlyUnits] = useState<string>(
    initialProject?.solar_estimate?.consumption.monthly_units_kwh
      ? String(Math.round(initialProject.solar_estimate.consumption.monthly_units_kwh))
      : '',
  );

  const handleFilePick = (f: File) => {
    setError(null);
    if (!/\.(dxf|dwg|pdf|svg|png|jpe?g|webp)$/i.test(f.name)) {
      setError('Supported formats: DWG, DXF, PDF, SVG, PNG, JPG, JPEG, WEBP.');
      return;
    }
    setFile(f);
  };

  const handleAnalyzeCad = async () => {
    if (!file) return;
    setError(null);
    setStep('processing');
    setStatusMsg('Uploading & parsing rooftop CAD geometry...');
    try {
      const up = await uploadCadFile(file);
      setStatusMsg('Extracting boundaries, scale & obstructions...');
      const analyzed = await analyzeCadPlan(up.plan_id, 0);
      setCadPlan(analyzed);
      setTiltDeg(analyzed.roof_regions[0]?.slope_deg || 13);
      setStep('geometry_review');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to analyze CAD drawing.');
      setStep('upload');
    }
  };

  const handleConfirmGeometry = async (payload: CadCalibratePayload) => {
    setError(null);
    setBusy(true);
    try {
      const confirmed = await calibrateCadPlan(payload);
      const placed = await runCadPlacement({
        plan: confirmed,
        panel_tech_id: panelTech,
        orientation,
        tilt_deg: tiltDeg,
        edge_setback_m: 0.45,
        include_facade_solar: false,
        location_key: initialProject?.location_key || 'tamil-nadu',
        system_type: 'on_grid',
        bill_data: billData,
        bill_estimate: solarEstimate,
      });
      setCadPlan(confirmed);
      setPlacement(placed);
      setStep('design_review');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reconstruct 3D rooftop model.');
    } finally {
      setBusy(false);
    }
  };

  const handleRecomputePlacement = async () => {
    if (!cadPlan) return;
    setBusy(true);
    setError(null);
    try {
      const placed = await runCadPlacement({
        plan: cadPlan,
        panel_tech_id: panelTech,
        orientation,
        tilt_deg: tiltDeg,
        edge_setback_m: 0.45,
        include_facade_solar: false,
        location_key: initialProject?.location_key || 'tamil-nadu',
        system_type: 'on_grid',
        bill_data: billData,
        bill_estimate: solarEstimate,
      });
      setPlacement(placed);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to recalculate panel layout.');
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmAndGenerateEstimate = async () => {
    if (!cadPlan || !placement) return;
    setError(null);

    // REQUIRE current bill amount if no electricity bill was uploaded!
    let effectiveBill = billData;
    let effectiveSolar = solarEstimate;
    let effectiveWind = windEstimate;

    if (!effectiveBill || !effectiveBill.total_bill_amount) {
      const enteredBill = Number(manualBillAmount);
      if (!Number.isFinite(enteredBill) || enteredBill <= 0) {
        setError('Please enter your current monthly electricity bill amount (₹) or upload your electricity bill to generate combined Solar + Wind estimates and reports.');
        return;
      }
      const enteredUnits = Number(manualMonthlyUnits);
      const estUnits = Number.isFinite(enteredUnits) && enteredUnits > 0 ? enteredUnits : Math.round(enteredBill / 7.5);
      effectiveBill = {
        consumer_name: 'Manual Entry (CAD + Bill)',
        consumer_number: null,
        electricity_provider: 'User Entered',
        service_address: null,
        tariff_category: 'Domestic',
        billing_period: 'Monthly (Entered)',
        previous_reading: null,
        current_reading: null,
        units_consumed: estUnits,
        fixed_charges: null,
        energy_charges: null,
        demand_charges: null,
        other_charges: null,
        total_bill_amount: enteredBill,
        sanctioned_load: Math.max(3, Math.ceil(placement.displayed_dc_kwp)),
        billing_days: 30,
      };
    }

    setBusy(true);
    try {
      // Calculate/refresh Solar estimate anchored to actual bill
      effectiveSolar = await generateSolarEstimate({
        bill_data: effectiveBill,
        system_type: 'on_grid',
        solar_assumptions: { location_key: initialProject?.location_key || 'tamil-nadu' },
      });

      const monthlyBill = effectiveSolar.consumption.average_monthly_bill_inr || effectiveBill.total_bill_amount || 0;
      const monthlyUnits = effectiveSolar.consumption.monthly_units_kwh || effectiveBill.units_consumed || 1;
      const fixedMonthly =
        effectiveBill.fixed_charges && effectiveBill.billing_days && effectiveBill.billing_days > 45
          ? effectiveBill.fixed_charges / 2
          : effectiveBill.fixed_charges || 0;

      effectiveWind = await eiApi.estimateWind({
        monthly_consumption_kwh: Math.max(1, monthlyUnits),
        current_monthly_bill_inr: Math.max(0, monthlyBill),
        fixed_charges_monthly_inr: Math.max(0, fixedMonthly),
        sanctioned_load_kw: effectiveBill.sanctioned_load,
      });

      // Re-run CAD placement linked with bill estimate so rooftop + bill align
      const linkedPlacement = await runCadPlacement({
        plan: cadPlan,
        panel_tech_id: panelTech,
        orientation,
        tilt_deg: tiltDeg,
        edge_setback_m: 0.45,
        include_facade_solar: false,
        location_key: initialProject?.location_key || 'tamil-nadu',
        system_type: 'on_grid',
        bill_data: effectiveBill,
        bill_estimate: effectiveSolar,
      });

      const pkg = await generateEngineeringPackage({
        project_id: `EI-CAD-${Date.now().toString(36).toUpperCase().slice(-6)}`,
        revision: 1,
        system_type: 'on_grid',
        location_key: initialProject?.location_key || 'tamil-nadu',
        bill_data: effectiveBill,
        estimate: effectiveSolar,
        cad_plan: cadPlan,
        cad_placement: linkedPlacement,
        site_inputs: {
          structural_drawings_available: false,
          inverter_location_confirmed: false,
          physical_site_visit_completed: false,
          site_observations: [],
          uploaded_photo_count: 0,
        },
      });

      const grandTotal = pkg.boq.grand_total_inr;
      setBillData(effectiveBill);
      setSolarEstimate(effectiveSolar);
      setWindEstimate(effectiveWind);
      setPlacement(linkedPlacement);
      setTotalBoqAmount(grandTotal);

      const savedProj: UnifiedProjectState = {
        id: initialProject?.id || `EI-CAD-${Date.now().toString(36).toUpperCase()}`,
        project_name: cadPlan.filename ? `${cadPlan.filename} — Hybrid 3D Analysis` : 'CAD + Bill Hybrid Analysis',
        workflow: 'cad',
        selected_capacity_kw: Math.max(1, Math.min(5, Math.round(linkedPlacement.displayed_dc_kwp))),
        location_key: initialProject?.location_key || 'tamil-nadu',
        system_type: 'on_grid',
        bill_data: effectiveBill,
        solar_estimate: effectiveSolar,
        wind_estimate: effectiveWind,
        cad_plan: cadPlan,
        cad_placement: linkedPlacement,
        total_boq_amount_inr: grandTotal,
        updated_at: new Date().toISOString(),
      };
      onComplete(savedProj);
      setStep('summary');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate combined Solar + Wind estimate and BOQ.');
    } finally {
      setBusy(false);
    }
  };

  const currentMonthlyBill =
    solarEstimate?.consumption.average_monthly_bill_inr ||
    billData?.total_bill_amount ||
    (Number(manualBillAmount) > 0 ? Number(manualBillAmount) : 0);

  const selectedSolarOpt = solarEstimate
    ? solarEstimate.estimates.find((o) => o.capacity_kw === Math.max(1, Math.min(5, Math.round(placement?.displayed_dc_kwp || solarEstimate.recommended_capacity_kw)))) ||
      solarEstimate.estimates[solarEstimate.estimates.length - 1]
    : null;

  const solarMonthlySave = selectedSolarOpt?.savings.monthly_savings_inr || 0;
  const windMonthlySave = windEstimate?.estimated_monthly_savings_inr || 0;
  const combinedMonthlySave = Math.min(currentMonthlyBill, solarMonthlySave + windMonthlySave);
  const revisedSolarBill = Math.max(0, currentMonthlyBill - solarMonthlySave);
  const revisedCombinedBill = Math.max(0, currentMonthlyBill - combinedMonthlySave);
  const combinedPct = currentMonthlyBill > 0 ? Math.min(100, Math.round((combinedMonthlySave / currentMonthlyBill) * 100)) : 0;

  const currentProjectObj: UnifiedProjectState = {
    id: initialProject?.id || `EI-CAD-${Date.now().toString(36).toUpperCase()}`,
    project_name: cadPlan?.filename ? `${cadPlan.filename} — Hybrid 3D Analysis` : 'CAD + Bill Hybrid Analysis',
    workflow: 'cad',
    selected_capacity_kw: Math.max(1, Math.min(5, Math.round(placement?.displayed_dc_kwp || 3))),
    location_key: initialProject?.location_key || 'tamil-nadu',
    system_type: 'on_grid',
    bill_data: billData,
    solar_estimate: solarEstimate,
    wind_estimate: windEstimate,
    cad_plan: cadPlan,
    cad_placement: placement,
    total_boq_amount_inr: totalBoqAmount,
    updated_at: new Date().toISOString(),
  };

  const renderCombinedSavingsBanner = () =>
    currentMonthlyBill > 0 && (
      <div className="rounded-2xl border border-emerald-300 bg-gradient-to-r from-emerald-50 via-white to-sky-50 px-5 py-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">
              Combined Savings (Solar + Wind)
            </p>
            <div className="mt-0.5 flex items-baseline gap-2">
              <span className="text-2xl font-extrabold text-slate-900">
                {formatINR(combinedMonthlySave)}
              </span>
              <span className="text-xs font-semibold text-emerald-700">
                / month (~{formatINR(combinedMonthlySave * 12)}/yr · {combinedPct}% saved)
              </span>
            </div>
          </div>
          <div className="flex flex-wrap gap-2.5 text-xs">
            <div className="rounded-xl bg-white px-3 py-1.5 ring-1 ring-slate-200">
              <span className="text-slate-500">Current Bill</span>
              <p className="font-bold text-slate-900">{formatINR(currentMonthlyBill)}</p>
            </div>
            <div className="rounded-xl bg-white px-3 py-1.5 ring-1 ring-emerald-200">
              <span className="text-emerald-700">After Solar</span>
              <p className="font-bold text-emerald-800">{formatINR(revisedSolarBill)}</p>
            </div>
            <div className="rounded-xl bg-white px-3 py-1.5 ring-1 ring-sky-200">
              <span className="text-sky-700">After Solar + Wind</span>
              <p className="font-bold text-sky-900">{formatINR(revisedCombinedBill)}</p>
            </div>
          </div>
        </div>
      </div>
    );

  const render3D = () => {
    if (!cadPlan || !placement) return null;
    return (
      <div className="relative h-[380px] sm:h-[440px] w-full overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="absolute top-3 left-3 z-10 flex gap-1.5">
          <button
            type="button"
            onClick={() => setShowWindTurbine((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-[11px] font-semibold shadow-sm transition ${
              showWindTurbine
                ? 'border-emerald-300 bg-emerald-600 text-white'
                : 'border-slate-200 bg-white/95 text-slate-700 hover:bg-slate-100'
            }`}
          >
            <Wind className="h-3.5 w-3.5" />
            {showWindTurbine ? '3D Wind Turbine: ON' : 'Show Wind Turbine'}
          </button>
        </div>

        <div className="absolute top-3 right-3 z-10 flex gap-1.5 rounded-xl border border-slate-200 bg-white/95 p-1 shadow-sm">
          {(['isometric', 'top', 'front', 'side'] as const).map((preset) => (
            <button
              key={preset}
              type="button"
              onClick={() => { setCameraPreset(preset); setCameraTrigger((t) => t + 1); }}
              className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold capitalize ${
                cameraPreset === preset ? 'bg-sky-600 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              {preset}
            </button>
          ))}
        </div>
        <Suspense
          fallback={
            <div className="flex h-full items-center justify-center text-sm text-slate-500 gap-2">
              <Loader2 className="h-5 w-5 animate-spin text-sky-600" /> Loading 3D rooftop + wind model...
            </div>
          }
        >
          <LazyBuilding3DScene
            plan={cadPlan}
            placement={placement}
            cameraPreset={cameraPreset}
            cameraTrigger={cameraTrigger}
            viewMode="complete"
            solarLayer="rooftop"
            roofHidden={false}
            measureActive={false}
            measurePoints={[]}
            selectedPanelId={null}
            selectedRegionId={null}
            onMeasureClick={() => {}}
            onSelectPanel={() => {}}
            onSelectRegion={() => {}}
            showWindTurbine={showWindTurbine}
            windCapacityKw={windEstimate?.recommended_capacity_kw ?? 3}
          />
        </Suspense>
      </div>
    );
  };

  /* STEP 1: CAD UPLOAD */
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
          Upload Your Rooftop CAD Drawing
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          {billData?.total_bill_amount
            ? `Linked with your electricity bill (Current Monthly Bill: ${formatINR(currentMonthlyBill)}). Upload your CAD plan to build the 3D Solar + Wind layout and all 12 reports.`
            : 'Upload DXF, DWG, PDF, SVG, or architectural plan images. Next, you can enter your current bill amount (or upload your bill) so savings and BOQ are calculated together.'}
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
            dragOver ? 'border-emerald-500 bg-emerald-50' : 'border-emerald-200 bg-emerald-50/40 hover:border-emerald-400'
          }`}
        >
          <label className="cursor-pointer block">
            <input
              type="file"
              accept=".dxf,.dwg,.pdf,.svg,.png,.jpg,.jpeg,.webp"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleFilePick(f);
                e.target.value = '';
              }}
            />
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-white shadow-sm ring-1 ring-emerald-100">
              <Upload className="h-6 w-6 text-emerald-600" />
            </div>
            <p className="mt-4 text-sm font-semibold text-slate-800">
              Drag & drop your CAD / rooftop drawing here
            </p>
            <p className="mt-1 text-xs text-slate-500">DXF, DWG, PDF, SVG, PNG, JPG</p>
            <span className="mt-4 inline-block rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-emerald-700 shadow-sm ring-1 ring-emerald-200 hover:bg-emerald-50">
              Select CAD File
            </span>
          </label>
        </div>

        {(!billData || !billData.total_bill_amount) ? (
          <div className="mt-6 rounded-2xl border border-amber-300 bg-amber-50 p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-amber-900">
                <ReceiptText className="h-5 w-5 text-amber-700" />
                <h2 className="text-sm font-bold">
                  Electricity Bill Required (Both CAD + Bill for All Reports)
                </h2>
              </div>
              {onUploadBill && (
                <button
                  type="button"
                  onClick={() => onUploadBill(currentProjectObj)}
                  className="text-xs font-semibold text-sky-700 underline hover:text-sky-900"
                >
                  Upload Full Electricity Bill Instead
                </button>
              )}
            </div>
            <p className="text-xs text-amber-900/85">
              Reports work with your Electricity Bill or both Bill + CAD — not CAD alone. Enter your current monthly electricity bill below (or upload your bill above) so Solar + Wind savings and BOQ are calculated accurately.
            </p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="text-xs font-semibold text-slate-800">
                Current Monthly Bill Amount (₹) *
                <input
                  type="number"
                  min={1}
                  required
                  value={manualBillAmount}
                  onChange={(e) => setManualBillAmount(e.target.value)}
                  placeholder="e.g. 11500"
                  className="mt-1 w-full rounded-xl border border-amber-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-sky-500"
                />
              </label>
              <label className="text-xs font-semibold text-slate-800">
                Monthly Consumption (kWh) — Optional
                <input
                  type="number"
                  min={1}
                  value={manualMonthlyUnits}
                  onChange={(e) => setManualMonthlyUnits(e.target.value)}
                  placeholder="Auto-estimated if left blank"
                  className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-sky-500"
                />
              </label>
            </div>
          </div>
        ) : (
          <div className="mt-6 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
            <span className="inline-flex items-center gap-2 font-semibold">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              Electricity Bill Linked: {billData.consumer_name || billData.electricity_provider || 'Uploaded Bill'} · {formatINR(currentMonthlyBill)}/mo
            </span>
            {onUploadBill && (
              <button
                type="button"
                onClick={() => onUploadBill(currentProjectObj)}
                className="font-semibold text-emerald-700 underline hover:text-emerald-900"
              >
                Change Bill
              </button>
            )}
          </div>
        )}

        {file && (
          <div className="mt-5 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3 min-w-0">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700">
                  <Box className="h-5 w-5" />
                </div>
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-900">{file.name}</p>
                  <p className="text-xs text-emerald-700 font-medium">Ready · {(file.size / 1024).toFixed(1)} KB</p>
                </div>
              </div>
              <CheckCircle2 className="h-5 w-5 text-emerald-500" />
            </div>
            <button
              type="button"
              onClick={handleAnalyzeCad}
              className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-5 py-3 text-sm font-semibold text-white shadow-sm hover:bg-emerald-700"
            >
              Analyze CAD Drawing <ArrowRight className="h-4 w-4" />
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
        <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600 ring-1 ring-emerald-100">
          <Loader2 className="h-7 w-7 animate-spin" />
        </div>
        <h2 className="mt-5 text-xl font-bold text-slate-900">Processing CAD Drawing</h2>
        <p className="mt-2 text-sm text-slate-600">{statusMsg}</p>
      </div>
    );
  }

  /* STEP 3: GEOMETRY REVIEW */
  if (step === 'geometry_review' && cadPlan) {
    return (
      <DrawingReview
        plan={cadPlan}
        billData={billData}
        isSubmitting={busy}
        errorMessage={error}
        onConfirmAndReconstruct={handleConfirmGeometry}
        onBack={() => setStep('upload')}
      />
    );
  }

  /* STEP 4: 3D DESIGN REVIEW + REQUIRED CURRENT BILL INPUT WHEN CAD-ONLY */
  if (step === 'design_review' && cadPlan && placement) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-8 space-y-5">
        <button
          type="button"
          onClick={() => setStep('geometry_review')}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-sky-700"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Drawing Review
        </button>

        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">
            3D Rooftop Solar + Wind Review
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Inspect your reconstructed building, solar panels, and spinning wind turbine. Confirm your current electricity bill amount to calculate accurate savings and BOQ.
          </p>
        </div>

        {/* Small Combined Savings banner if bill is already linked */}
        {renderCombinedSavingsBanner()}

        {/* Required Current Bill Prompt when ONLY CAD was uploaded */}
        {(!billData || !billData.total_bill_amount) && (
          <div className="rounded-2xl border border-amber-300 bg-amber-50 p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-amber-900">
                <ReceiptText className="h-5 w-5 text-amber-700" />
                <h2 className="text-sm font-bold">
                  Current Electricity Bill Required to Generate Reports
                </h2>
              </div>
              {onUploadBill && (
                <button
                  type="button"
                  onClick={() => onUploadBill(currentProjectObj)}
                  className="text-xs font-semibold text-sky-700 underline hover:text-sky-900"
                >
                  Upload Full Bill Instead
                </button>
              )}
            </div>
            <p className="text-xs text-amber-900/80">
              Reports work with your Electricity Bill (or both Bill + CAD). Please enter your current monthly electricity bill amount below so we can estimate accurate Solar + Wind savings and ensure your projected bill is never overstated.
            </p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="text-xs font-semibold text-slate-800">
                Current Monthly Bill Amount (₹) *
                <input
                  type="number"
                  min={1}
                  required
                  value={manualBillAmount}
                  onChange={(e) => setManualBillAmount(e.target.value)}
                  placeholder="e.g. 5500"
                  className="mt-1 w-full rounded-xl border border-amber-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-sky-500"
                />
              </label>
              <label className="text-xs font-semibold text-slate-800">
                Monthly Consumption (kWh) — Optional
                <input
                  type="number"
                  min={1}
                  value={manualMonthlyUnits}
                  onChange={(e) => setManualMonthlyUnits(e.target.value)}
                  placeholder="Auto-estimated if left blank"
                  className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-sky-500"
                />
              </label>
            </div>
          </div>
        )}

        {render3D()}

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            { label: 'Usable Roof Area', val: `${placement.usable_roof_area_sqm.toFixed(1)} m²` },
            { label: 'Solar Panels Fitted', val: `${placement.displayed_panel_count} Nos` },
            { label: 'Installed Solar DC', val: `${placement.displayed_dc_kwp.toFixed(2)} kWp` },
            { label: 'Est. Annual Yield', val: `${Math.round(placement.combined_total_annual_generation_kwh).toLocaleString()} kWh` },
          ].map((k) => (
            <div key={k.label} className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
              <p className="text-[11px] font-medium text-slate-500">{k.label}</p>
              <p className="mt-0.5 text-lg font-extrabold text-slate-900">{k.val}</p>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap items-end justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex flex-wrap gap-3">
            <label className="text-xs font-semibold text-slate-600">
              Module Type
              <select
                value={panelTech}
                onChange={(e) => setPanelTech(e.target.value as any)}
                className="mt-1 block rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm font-normal"
              >
                <option value="rigid-topcon">TOPCon 550 Wp</option>
                <option value="mono-perc">Mono PERC 540 Wp</option>
                <option value="bifacial-hjt">Bifacial HJT 580 Wp</option>
                <option value="flexible-cigs">Flexible CIGS 380 Wp</option>
              </select>
            </label>
            <label className="text-xs font-semibold text-slate-600">
              Orientation
              <select
                value={orientation}
                onChange={(e) => setOrientation(e.target.value as any)}
                className="mt-1 block rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm font-normal"
              >
                <option value="auto">Auto Best Fit</option>
                <option value="landscape">Landscape</option>
                <option value="portrait">Portrait</option>
              </select>
            </label>
            <label className="text-xs font-semibold text-slate-600">
              Tilt (°)
              <input
                type="number"
                min={0}
                max={45}
                value={tiltDeg}
                onChange={(e) => setTiltDeg(Number(e.target.value))}
                className="mt-1 block w-20 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm font-normal"
              />
            </label>
            <button
              type="button"
              onClick={handleRecomputePlacement}
              disabled={busy}
              className="self-end inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              <Edit3 className="h-3.5 w-3.5" /> Update 3D Layout
            </button>
          </div>

          <button
            type="button"
            onClick={handleConfirmAndGenerateEstimate}
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-sky-700 disabled:opacity-60"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
            Confirm &amp; Generate All Reports
          </button>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">{error}</div>
        )}
      </div>
    );
  }

  /* STEP 5: HYBRID 3D SUMMARY (SOLAR + WIND + BOQ + COMBINED SAVINGS BOX) */
  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:py-10 space-y-5">
      <button
        type="button"
        onClick={() => setStep('design_review')}
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-sky-700"
      >
        <ArrowLeft className="h-4 w-4" /> Back to 3D Design Review
      </button>

      <div>
        <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900">
          3D Hybrid Solar + Wind Summary
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Approved 3D rooftop solar &amp; wind turbine layout combined with your actual electricity bill savings and total estimated BOQ.
        </p>
      </div>

      {/* Small Combined Savings Box right above */}
      {renderCombinedSavingsBanner()}

      {render3D()}

      <div className="rounded-2xl border border-sky-200 bg-gradient-to-r from-sky-50 via-white to-emerald-50 p-6 shadow-sm">
        <div className="grid grid-cols-2 gap-5 sm:grid-cols-4">
          <div>
            <p className="text-xs font-medium text-slate-500">Solar Panels Fitted</p>
            <p className="mt-1 text-2xl font-extrabold text-slate-900">{placement?.displayed_panel_count ?? '—'}</p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">Solar + Wind Cap.</p>
            <p className="mt-1 text-2xl font-extrabold text-sky-700">
              {placement ? `${(placement.displayed_dc_kwp + (windEstimate?.recommended_capacity_kw || 0)).toFixed(1)} kW` : '—'}
            </p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">Est. Solar + Wind Savings</p>
            <p className="mt-1 text-2xl font-extrabold text-emerald-700">
              {formatINR(combinedMonthlySave)}/mo
            </p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">Total Estimated BOQ</p>
            <p className="mt-1 text-2xl font-extrabold text-slate-900">{formatINR(totalBoqAmount)}</p>
          </div>
        </div>
      </div>

      <p className="text-center text-xs text-slate-500">
        Preliminary estimate including indicative GST — confirm site measurements, structural PE approval, and vendor quotes before execution.
      </p>

      <div className="flex justify-center">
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
