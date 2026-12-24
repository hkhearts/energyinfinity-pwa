import React, { Suspense, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { OCRProcessing } from './components/OCRProcessing';
import { BillReview } from './pages/BillReview';
import { DrawingReview } from './pages/DrawingReview';
import { Home } from './pages/Home';
import { SolarResults } from './pages/SolarResults';
import { uploadElectricityBill, validateElectricityBill } from './services/billService';
import {
  analyzeCadPlan,
  calibrateCadPlan,
  runCadPlacement,
  uploadCadFile,
} from './services/cadService';
import { runBillOcr, runBrowserTesseractFallback } from './services/ocrService';
import { generateSolarEstimate } from './services/solarService';
import type {
  BuildingPlanModel,
  CadCalibratePayload,
  CadPlacementResponse,
} from './types/cad';
import type {
  ExtractedField,
  SolarEstimateResponse,
  StructuredBillData,
  SubsidyEligibilityInput,
  SystemType,
} from './types/solariq';

// Lazy-load Three.js / R3F 3D planner on demand so Home & Bill OCR remain lightweight on mobile
const LazySolar3DPlanner = React.lazy(() =>
  import('./pages/Solar3DPlanner').then((m) => ({ default: m.Solar3DPlanner })),
);

type WorkflowStage =
  | 'home'
  | 'processing'
  | 'review'
  | 'results'
  | 'cad_processing'
  | 'cad_review'
  | 'cad_3d';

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

export function App() {
  const [stage, setStage] = useState<WorkflowStage>('home');
  const [homeError, setHomeError] = useState<string | null>(null);
  const [processingFilename, setProcessingFilename] = useState('');
  const [processingStep, setProcessingStep] = useState(0);

  // Bill OCR & Estimation Context (preserved across CAD navigation)
  const [documentId, setDocumentId] = useState<string | undefined>(undefined);
  const [billData, setBillData] = useState<StructuredBillData>(EMPTY_BILL);
  const [fieldConfidence, setFieldConfidence] = useState<Record<string, ExtractedField>>({});
  const [overallConfidence, setOverallConfidence] = useState(0);
  const [ocrWarnings, setOcrWarnings] = useState<string[]>([]);
  const [systemType, setSystemType] = useState<SystemType>('on_grid');
  const [subsidyEligibility, setSubsidyEligibility] = useState<SubsidyEligibilityInput>({
    apply_subsidy: false,
    is_residential_domestic: true,
    is_grid_connected_on_grid: true,
    uses_dcr_modules: false,
    not_previously_availed: false,
  });
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [estimate, setEstimate] = useState<SolarEstimateResponse | null>(null);

  // CAD & 3D Rooftop Context (preserved across Bill navigation)
  const [cadPlan, setCadPlan] = useState<BuildingPlanModel | null>(null);
  const [cadPlacement, setCadPlacement] = useState<CadPlacementResponse | null>(null);
  const [cadReviewError, setCadReviewError] = useState<string | null>(null);
  const [isReconstructing, setIsReconstructing] = useState(false);

  const handleAnalyzeBill = async (file: File) => {
    setHomeError(null);
    setReviewError(null);
    setProcessingFilename(file.name);
    setProcessingStep(0);
    setStage('processing');

    try {
      const uploadRes = await uploadElectricityBill(file);
      setDocumentId(uploadRes.document_id);
      setProcessingStep(1);

      let ocrRes = await runBillOcr(uploadRes.document_id);
      setProcessingStep(2);

      if (!ocrRes.extracted_text.trim() && file.type.startsWith('image/')) {
        const clientText = await runBrowserTesseractFallback(file);
        if (clientText) {
          const retryUpload = await uploadElectricityBill(file);
          ocrRes = await runBillOcr(retryUpload.document_id, clientText);
        }
      }

      setProcessingStep(3);
      setBillData(ocrRes.structured_data);
      setFieldConfidence(ocrRes.field_confidence);
      setOverallConfidence(ocrRes.overall_confidence);
      setOcrWarnings(ocrRes.validation_warnings);
      setStage('review');
    } catch (err) {
      setHomeError(err instanceof Error ? err.message : 'Unable to process electricity bill.');
      setStage('home');
    }
  };

  const handleAnalyzeCad = async (file: File) => {
    setHomeError(null);
    setCadReviewError(null);
    setProcessingFilename(file.name);
    setStage('cad_processing');

    try {
      const uploadRes = await uploadCadFile(file);
      const analyzed = await analyzeCadPlan(uploadRes.plan_id, 0);
      setCadPlan(analyzed);
      setCadPlacement(null);
      setStage('cad_review');
    } catch (err) {
      setHomeError(
        err instanceof Error ? err.message : 'Unable to analyze uploaded architectural drawing.',
      );
      setStage('home');
    }
  };

  const handleSelectCadPage = async (pageIndex: number) => {
    if (!cadPlan) return;
    setCadReviewError(null);
    try {
      const analyzed = await analyzeCadPlan(cadPlan.plan_id, pageIndex);
      setCadPlan(analyzed);
    } catch (err) {
      setCadReviewError(
        err instanceof Error ? err.message : 'Unable to switch drawing sheet.',
      );
    }
  };

  const handleConfirmCadAndReconstruct = async (payload: CadCalibratePayload) => {
    setCadReviewError(null);
    setIsReconstructing(true);
    try {
      const confirmedPlan = await calibrateCadPlan(payload);
      const placement = await runCadPlacement({
        plan: confirmedPlan,
        panel_tech_id: 'rigid-topcon',
        orientation: 'auto',
        tilt_deg: confirmedPlan.roof_regions[0]?.slope_deg || 13,
        edge_setback_m: 0.45,
        target_capacity_kw: estimate?.recommended_capacity_kw ?? null,
        include_facade_solar: true,
        location_key: 'tamil-nadu',
        system_type: systemType,
        bill_data: estimate ? billData : null,
        bill_estimate: estimate,
      });
      setCadPlan(confirmedPlan);
      setCadPlacement(placement);
      setStage('cad_3d');
    } catch (err) {
      setCadReviewError(
        err instanceof Error ? err.message : 'Unable to reconstruct 3D building and solar layout.',
      );
    } finally {
      setIsReconstructing(false);
    }
  };

  const handleChangeField = <K extends keyof StructuredBillData>(
    key: K,
    value: StructuredBillData[K],
  ) => {
    setBillData((prev) => ({ ...prev, [key]: value }));
  };

  const handleGenerateReport = async (e: React.FormEvent) => {
    e.preventDefault();
    setReviewError(null);
    setIsGenerating(true);

    try {
      const validation = await validateElectricityBill(billData, documentId);
      const solarEstimate = await generateSolarEstimate({
        bill_data: validation.validated_data,
        consumption_metrics: validation.consumption_metrics,
        system_type: systemType,
        solar_assumptions: {
          location_key: 'tamil-nadu',
          panel_wattage_wp: 550,
        },
        subsidy_eligibility: {
          ...subsidyEligibility,
          is_residential_domestic: validation.validated_data.tariff_category
            .toLowerCase()
            .includes('domestic'),
          is_grid_connected_on_grid: systemType === 'on_grid',
        },
      });
      setBillData(validation.validated_data);
      setEstimate(solarEstimate);

      // If a CAD plan is already calibrated, refresh its placement with the newly generated bill estimate
      if (cadPlan && cadPlacement) {
        const refreshed = await runCadPlacement({
          plan: cadPlan,
          panel_tech_id: cadPlacement.module_spec.id,
          orientation: 'auto',
          tilt_deg: cadPlan.roof_regions[0]?.slope_deg || 13,
          edge_setback_m: 0.45,
          target_capacity_kw: solarEstimate.recommended_capacity_kw,
          include_facade_solar: true,
          location_key: 'tamil-nadu',
          system_type: systemType,
          bill_data: validation.validated_data,
          bill_estimate: solarEstimate,
        });
        setCadPlacement(refreshed);
      }
      setStage('results');
    } catch (err) {
      setReviewError(err instanceof Error ? err.message : 'Unable to generate solar estimate.');
    } finally {
      setIsGenerating(false);
    }
  };

  const handleStartOver = () => {
    setStage('home');
    setHomeError(null);
    setReviewError(null);
    setEstimate(null);
    setBillData(EMPTY_BILL);
    setDocumentId(undefined);
  };

  if (stage === 'processing') {
    return <OCRProcessing stageIndex={processingStep} filename={processingFilename} />;
  }

  if (stage === 'cad_processing') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-card space-y-3">
          <Loader2 className="mx-auto h-8 w-8 animate-spin text-solar-700" />
          <h2 className="text-lg font-bold text-slate-900">Analyzing Architectural Drawing</h2>
          <p className="text-xs text-slate-500">
            Extracting walls, boundaries, roof geometry, and dimensions from {processingFilename}...
          </p>
        </div>
      </div>
    );
  }

  if (stage === 'review') {
    return (
      <BillReview
        billData={billData}
        fieldConfidence={fieldConfidence}
        overallConfidence={overallConfidence}
        warnings={ocrWarnings}
        systemType={systemType}
        subsidyEligibility={subsidyEligibility}
        isSubmitting={isGenerating}
        errorMessage={reviewError}
        onChangeField={handleChangeField}
        onChangeSystemType={setSystemType}
        onChangeSubsidy={setSubsidyEligibility}
        onGenerateReport={handleGenerateReport}
        onStartOver={handleStartOver}
      />
    );
  }

  if (stage === 'results' && estimate) {
    return (
      <SolarResults
        billData={billData}
        estimate={estimate}
        cadPlan={cadPlan}
        cadPlacement={cadPlacement}
        onUploadCadPlan={(file) => void handleAnalyzeCad(file)}
        onOpen3DPlanner={() => {
          if (cadPlan && cadPlacement) setStage('cad_3d');
          else if (cadPlan) setStage('cad_review');
        }}
        onEditBill={() => setStage('review')}
        onStartOver={handleStartOver}
      />
    );
  }

  if (stage === 'cad_review' && cadPlan) {
    return (
      <DrawingReview
        plan={cadPlan}
        billData={estimate ? billData : null}
        isSubmitting={isReconstructing}
        errorMessage={cadReviewError}
        onSelectPage={(idx) => void handleSelectCadPage(idx)}
        onConfirmAndReconstruct={(payload) => void handleConfirmCadAndReconstruct(payload)}
        onUploadBillFromReview={() => setStage('home')}
        onBack={() => (estimate ? setStage('results') : setStage('home'))}
      />
    );
  }

  if (stage === 'cad_3d' && cadPlan && cadPlacement) {
    return (
      <Suspense
        fallback={
          <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-card">
              <Loader2 className="mx-auto mb-3 h-8 w-8 animate-spin text-solar-700" />
              <p className="text-sm font-semibold text-slate-800">Loading 3D Rooftop Engine...</p>
            </div>
          </div>
        }
      >
        <LazySolar3DPlanner
          plan={cadPlan}
          initialPlacement={cadPlacement}
          billData={estimate ? billData : null}
          billEstimate={estimate}
          systemType={systemType}
          onEditDrawing={() => setStage('cad_review')}
          onReturnToBillReport={estimate ? () => setStage('results') : undefined}
          onConnectBill={() => setStage('home')}
          onPlacementUpdated={setCadPlacement}
        />
      </Suspense>
    );
  }

  return (
    <Home
      onAnalyzeBill={(f) => void handleAnalyzeBill(f)}
      onAnalyzeCad={(f) => void handleAnalyzeCad(f)}
      hasExistingBillReport={Boolean(estimate)}
      hasExistingCadPlan={Boolean(cadPlan && cadPlacement)}
      onReturnToBillReport={() => setStage('results')}
      onReturnTo3DPlanner={() => setStage('cad_3d')}
      initialError={homeError}
    />
  );
}

export default App;
