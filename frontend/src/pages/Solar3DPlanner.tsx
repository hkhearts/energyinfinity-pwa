import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft,
  Award,
  Box,
  Download,
  Eye,
  EyeOff,
  Layers,
  Maximize2,
  Ruler,
  Sliders,
} from 'lucide-react';
import * as THREE from 'three';
import {
  Building3DScene,
  CameraPreset,
  isWebGLAvailable,
  SolarLayerMode,
  ViewStyleMode,
} from '../components/Building3DScene';
import { Rooftop2DFallback } from '../components/Rooftop2DFallback';
import { EngineeringDocuments } from '../components/EngineeringDocuments';
import {
  downloadCombinedReportPdf,
  fetchCadCatalog,
  runCadPlacement,
} from '../services/cadService';
import type {
  BuildingPlanModel,
  CadCatalogResponse,
  CadPlacementResponse,
  DisplayUnit,
  PanelTechnologyId,
  PlacedSolarPanel3D,
} from '../types/cad';
import type { SolarEstimateResponse, StructuredBillData, SystemType } from '../types/solariq';
import { formatCurrency, formatDimension } from '../utils/format';

interface Solar3DPlannerProps {
  plan: BuildingPlanModel;
  initialPlacement: CadPlacementResponse;
  billData?: StructuredBillData | null;
  billEstimate?: SolarEstimateResponse | null;
  systemType: SystemType;
  onEditDrawing: () => void;
  onReturnToBillReport?: () => void;
  onConnectBill?: () => void;
  onPlacementUpdated: (next: CadPlacementResponse) => void;
}

export const Solar3DPlanner: React.FC<Solar3DPlannerProps> = ({
  plan,
  initialPlacement,
  billData,
  billEstimate,
  systemType,
  onEditDrawing,
  onReturnToBillReport,
  onConnectBill,
  onPlacementUpdated,
}) => {
  const [placement, setPlacement] = useState<CadPlacementResponse>(initialPlacement);
  const [catalog, setCatalog] = useState<CadCatalogResponse | null>(null);

  // Parametric configuration controls
  const [panelTechId, setPanelTechId] = useState<PanelTechnologyId>(
    initialPlacement.module_spec.id,
  );
  const [orientation, setOrientation] = useState<'auto' | 'portrait' | 'landscape'>('auto');
  const [tiltDeg, setTiltDeg] = useState<number>(13);
  const [edgeSetbackM, setEdgeSetbackM] = useState<number>(0.45);
  const [targetKw, setTargetKw] = useState<number | null>(
    initialPlacement.selected_target_kw ?? null,
  );
  const [locationKey, setLocationKey] = useState<string>('tamil-nadu');

  // 3D viewport state
  const [cameraPreset, setCameraPreset] = useState<CameraPreset>('isometric');
  const [cameraTrigger, setCameraTrigger] = useState<number>(0);
  const [viewMode, setViewMode] = useState<ViewStyleMode>('complete');
  const [solarLayer, setSolarLayer] = useState<SolarLayerMode>('combined');
  const [roofHidden, setRoofHidden] = useState<boolean>(false);
  const [displayUnit, setDisplayUnit] = useState<DisplayUnit>('m');
  const [webglSupported] = useState<boolean>(() => isWebGLAvailable());
  const [use2DFallback, setUse2DFallback] = useState<boolean>(false);

  // Inspection & Measurement
  const [selectedPanel, setSelectedPanel] = useState<PlacedSolarPanel3D | null>(null);
  const [selectedRegionId, setSelectedRegionId] = useState<string | null>(
    initialPlacement.region_analyses[0]?.region_id ?? null,
  );
  const [measureActive, setMeasureActive] = useState<boolean>(false);
  const [measurePoints, setMeasurePoints] = useState<THREE.Vector3[]>([]);
  const [mobileControlsOpen, setMobileControlsOpen] = useState<boolean>(false);

  const [isUpdating, setIsUpdating] = useState<boolean>(false);
  const [isDownloadingPdf, setIsDownloadingPdf] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    fetchCadCatalog()
      .then((c) => setCatalog(c))
      .catch(() => {});
  }, []);

  const recalculatePlacement = async (overrides?: {
    panelTechId?: PanelTechnologyId;
    orientation?: 'auto' | 'portrait' | 'landscape';
    tiltDeg?: number;
    edgeSetbackM?: number;
    targetKw?: number | null;
    locationKey?: string;
  }) => {
    setIsUpdating(true);
    setErrorMsg(null);
    try {
      const next = await runCadPlacement({
        plan,
        panel_tech_id: overrides?.panelTechId ?? panelTechId,
        orientation: overrides?.orientation ?? orientation,
        tilt_deg: overrides?.tiltDeg ?? tiltDeg,
        edge_setback_m: overrides?.edgeSetbackM ?? edgeSetbackM,
        target_capacity_kw:
          overrides && 'targetKw' in overrides ? overrides.targetKw : targetKw,
        include_facade_solar: true,
        location_key: overrides?.locationKey ?? locationKey,
        system_type: systemType,
        bill_data: billData ?? null,
        bill_estimate: billEstimate ?? null,
      });
      setPlacement(next);
      onPlacementUpdated(next);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to recalculate 3D panel placement.');
    } finally {
      setIsUpdating(false);
    }
  };

  const measuredDistanceM = useMemo(() => {
    if (measurePoints.length !== 2) return null;
    return measurePoints[0].distanceTo(measurePoints[1]);
  }, [measurePoints]);

  const handleMeasureClick = (pt: THREE.Vector3) => {
    setMeasurePoints((prev) => (prev.length >= 2 ? [pt] : [...prev, pt]));
  };

  const selectedRegion = useMemo(
    () => placement.region_analyses.find((r) => r.region_id === selectedRegionId),
    [placement.region_analyses, selectedRegionId],
  );

  const handleDownloadCombinedPdf = async () => {
    setIsDownloadingPdf(true);
    setErrorMsg(null);
    try {
      await downloadCombinedReportPdf(
        plan,
        placement,
        billData,
        billEstimate,
        targetKw ?? billEstimate?.recommended_capacity_kw ?? 3,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to generate combined PDF.');
    } finally {
      setIsDownloadingPdf(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-14">
      {/* Compact Header */}
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onEditDrawing}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Edit Plan</span>
            </button>
            <div>
              <span className="text-sm font-extrabold tracking-tight text-slate-900">
                SolarIQ 3D Rooftop &amp; Facade Planner
              </span>
              <p className="text-[11px] text-slate-500">
                {formatDimension(plan.building_width_m, displayUnit)} ×{' '}
                {formatDimension(plan.building_length_m, displayUnit)} | {placement.displayed_panel_count} Rooftop Panels (
                {placement.displayed_dc_kwp.toFixed(2)} kWp)
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {billEstimate && onReturnToBillReport && (
              <button
                type="button"
                onClick={onReturnToBillReport}
                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Bill Report
              </button>
            )}
            {!billEstimate && onConnectBill && (
              <button
                type="button"
                onClick={onConnectBill}
                className="rounded-lg border border-solar-300 bg-solar-50 px-3 py-1.5 text-xs font-semibold text-solar-900 hover:bg-solar-100"
              >
                Connect Bill for Savings
              </button>
            )}
            <button
              type="button"
              onClick={() => void handleDownloadCombinedPdf()}
              disabled={isDownloadingPdf}
              className="inline-flex items-center gap-1.5 rounded-lg bg-solar-800 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-solar-700 disabled:opacity-60"
            >
              <Download className="h-3.5 w-3.5" />
              <span>{isDownloadingPdf ? 'Generating...' : 'Download 3D Solar PDF'}</span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 pt-5 space-y-5">
        {errorMsg && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {errorMsg}
          </div>
        )}

        {/* Recommendation Reconciliation Banner */}
        <section className="rounded-2xl border border-solar-200 bg-solar-900 p-5 text-white shadow-card">
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div>
              <div className="inline-flex items-center gap-1.5 rounded-full bg-solar-800 px-3 py-1 text-xs font-semibold text-solar-100">
                <Award className="h-3.5 w-3.5" />
                <span>Combined Geometric &amp; Solar Feasibility</span>
              </div>
              <h1 className="mt-2 text-xl font-bold sm:text-2xl">
                {placement.recommended_summary_title}
              </h1>
              <ul className="mt-1.5 space-y-1 text-xs text-solar-50">
                {placement.recommendation_explanation.map((line, i) => (
                  <li key={i}>{line}</li>
                ))}
              </ul>
            </div>

            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 md:min-w-[360px]">
              <div className="rounded-xl bg-white/10 p-3">
                <span className="text-[11px] text-solar-100">Total Roof</span>
                <p className="text-sm font-bold">{placement.total_roof_area_sqm.toFixed(1)} m²</p>
              </div>
              <div className="rounded-xl bg-white/10 p-3">
                <span className="text-[11px] text-solar-100">Usable Roof</span>
                <p className="text-sm font-bold">{placement.usable_roof_area_sqm.toFixed(1)} m²</p>
              </div>
              <div className="rounded-xl bg-white/10 p-3">
                <span className="text-[11px] text-solar-100">Rooftop Max</span>
                <p className="text-sm font-bold">{placement.max_feasible_dc_kwp.toFixed(2)} kWp</p>
              </div>
              <div className="rounded-xl bg-white/10 p-3">
                <span className="text-[11px] text-solar-100">Wall Solar</span>
                <p className="text-sm font-bold">+{placement.facade_total_dc_kwp.toFixed(2)} kWp</p>
              </div>
            </div>
          </div>
        </section>

        {/* Main 3D Viewport + Controls Grid */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* 3D Canvas Viewport */}
          <section className="lg:col-span-8 rounded-2xl border border-slate-200 bg-white p-3 sm:p-4 shadow-card space-y-3">
            {/* Compact Top Toolbar */}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    { id: 'isometric', label: 'Isometric' },
                    { id: 'top', label: 'Top' },
                    { id: 'front', label: 'Front' },
                    { id: 'side', label: 'Side' },
                  ] as const
                ).map((cam) => (
                  <button
                    key={cam.id}
                    type="button"
                    onClick={() => {
                      setCameraPreset(cam.id);
                      setCameraTrigger((n) => n + 1);
                    }}
                    className={`rounded-lg px-2.5 py-1 text-xs font-semibold border ${
                      cameraPreset === cam.id
                        ? 'border-solar-700 bg-solar-800 text-white'
                        : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
                    }`}
                  >
                    {cam.label}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setCameraTrigger((n) => n + 1)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-xs text-slate-700 hover:bg-slate-50"
                  title="Reset camera"
                >
                  <Maximize2 className="h-3.5 w-3.5" />
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setRoofHidden((h) => !h)}
                  className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs font-semibold ${
                    roofHidden
                      ? 'border-amber-300 bg-amber-50 text-amber-900'
                      : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {roofHidden ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
                  <span>{roofHidden ? 'Restore Roof' : 'Hide Roof'}</span>
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setMeasureActive((m) => !m);
                    setMeasurePoints([]);
                  }}
                  className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs font-semibold ${
                    measureActive
                      ? 'border-solar-700 bg-solar-800 text-white'
                      : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  <Ruler className="h-3.5 w-3.5" />
                  <span>{measureActive ? 'Done Measuring' : 'Measure'}</span>
                </button>

                <div className="flex rounded-lg border border-slate-200 p-0.5 text-[11px] font-semibold">
                  {(['m', 'cm', 'ft'] as const).map((u) => (
                    <button
                      key={u}
                      type="button"
                      onClick={() => setDisplayUnit(u)}
                      className={`rounded-md px-2 py-0.5 ${
                        displayUnit === u ? 'bg-solar-800 text-white' : 'text-slate-600'
                      }`}
                    >
                      {u}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* View Mode & Solar Layer Switchers */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2">
              <div className="flex flex-wrap items-center gap-1 text-xs">
                <Layers className="h-3.5 w-3.5 text-slate-400 mr-1" />
                {(
                  [
                    { id: 'complete', label: 'Building' },
                    { id: 'rooftop_only', label: 'Rooftop Cutaway' },
                    { id: 'plan_overlay', label: 'Plan Overlay' },
                    { id: 'wireframe', label: 'Wireframe' },
                  ] as const
                ).map((vm) => (
                  <button
                    key={vm.id}
                    type="button"
                    onClick={() => setViewMode(vm.id)}
                    className={`rounded-md px-2 py-1 text-xs font-medium ${
                      viewMode === vm.id
                        ? 'bg-solar-100 text-solar-900 font-semibold'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    {vm.label}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-1 text-xs">
                {(
                  [
                    { id: 'rooftop', label: 'Rooftop Solar' },
                    { id: 'facade', label: 'Wall Solar' },
                    { id: 'combined', label: 'Combined' },
                  ] as const
                ).map((sl) => (
                  <button
                    key={sl.id}
                    type="button"
                    onClick={() => setSolarLayer(sl.id)}
                    className={`rounded-md px-2.5 py-1 text-xs font-semibold ${
                      solarLayer === sl.id
                        ? 'bg-solar-800 text-white'
                        : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                    }`}
                  >
                    {sl.label}
                  </button>
                ))}
              </div>
            </div>

            {measureActive && (
              <div className="rounded-xl border border-solar-200 bg-solar-50 px-3.5 py-2 text-xs text-solar-900 flex items-center justify-between">
                <span>
                  {measurePoints.length === 0
                    ? 'Click any two points on the roof, walls, or ground to measure real-world distance.'
                    : measurePoints.length === 1
                      ? 'Click second point to complete measurement.'
                      : `Measured Distance: ${formatDimension(measuredDistanceM ?? 0, displayUnit)}`}
                </span>
                {measurePoints.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setMeasurePoints([])}
                    className="font-semibold underline"
                  >
                    Clear
                  </button>
                )}
              </div>
            )}

            {/* 3D Canvas or 2D Fallback */}
            <div className="relative h-[420px] sm:h-[520px] w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
              {!webglSupported || use2DFallback ? (
                <Rooftop2DFallback
                  plan={plan}
                  placement={placement}
                  unit={displayUnit}
                  selectedPanelId={selectedPanel?.id ?? null}
                  onSelectPanel={setSelectedPanel}
                />
              ) : (
                <Building3DScene
                  plan={plan}
                  placement={placement}
                  cameraPreset={cameraPreset}
                  cameraTrigger={cameraTrigger}
                  viewMode={viewMode}
                  solarLayer={solarLayer}
                  roofHidden={roofHidden}
                  measureActive={measureActive}
                  measurePoints={measurePoints}
                  selectedPanelId={selectedPanel?.id ?? null}
                  selectedRegionId={selectedRegionId}
                  onMeasureClick={handleMeasureClick}
                  onSelectPanel={setSelectedPanel}
                  onSelectRegion={setSelectedRegionId}
                />
              )}
              {webglSupported && (
                <button
                  type="button"
                  onClick={() => setUse2DFallback((v) => !v)}
                  className="absolute bottom-3 right-3 rounded-lg border border-slate-200 bg-white/90 px-2.5 py-1 text-[11px] font-semibold text-slate-700 shadow-sm hover:bg-white"
                >
                  {use2DFallback ? 'Switch to 3D View' : '2D CAD View'}
                </button>
              )}
            </div>

            {/* Selected Panel or Roof Region Inspector */}
            {selectedPanel && (
              <div className="rounded-xl border border-solar-200 bg-solar-50/70 p-3 text-xs text-slate-800 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-bold text-solar-900">
                    Selected Module ({selectedPanel.id}):
                  </span>{' '}
                  {selectedPanel.wattage_wp} Wp | {formatDimension(selectedPanel.length_m, displayUnit)} ×{' '}
                  {formatDimension(selectedPanel.width_m, displayUnit)} | Tilt {selectedPanel.tilt_deg}° |
                  Azimuth {selectedPanel.azimuth_deg}° | {selectedPanel.orientation.replace('_', ' ')} |
                  Row {selectedPanel.row_index + 1}, Col {selectedPanel.col_index + 1}
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedPanel(null)}
                  className="font-semibold text-solar-800 underline"
                >
                  Dismiss
                </button>
              </div>
            )}

            {selectedRegion && !selectedPanel && (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                <span className="font-bold text-slate-900">{selectedRegion.region_name}:</span> Gross{' '}
                {selectedRegion.gross_area_sqm.toFixed(1)} m² | Usable{' '}
                {selectedRegion.usable_area_sqm.toFixed(1)} m² | Setback Excluded{' '}
                {selectedRegion.setback_restricted_area_sqm.toFixed(1)} m² | Obstructions{' '}
                {selectedRegion.obstruction_occupied_area_sqm.toFixed(1)} m² | Fits{' '}
                {selectedRegion.panel_count_fitted} panels ({selectedRegion.installed_dc_kwp.toFixed(2)} kWp)
              </div>
            )}
          </section>

          {/* Right: Collapsible Parametric Controls & Capacity Selector */}
          <aside className="lg:col-span-4 space-y-4">
            <button
              type="button"
              onClick={() => setMobileControlsOpen((o) => !o)}
              className="flex w-full items-center justify-between rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm font-bold text-slate-900 shadow-card lg:hidden"
            >
              <span className="inline-flex items-center gap-2">
                <Sliders className="h-4 w-4 text-solar-700" />
                Solar Module &amp; Layout Controls
              </span>
              <span className="text-xs text-solar-700">
                {mobileControlsOpen ? 'Hide' : 'Expand'}
              </span>
            </button>

            <div
              className={`${
                mobileControlsOpen ? 'block' : 'hidden'
              } lg:block rounded-2xl border border-slate-200 bg-white p-5 shadow-card space-y-4`}
            >
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-slate-900">Parametric Solar Layout</h2>
                {isUpdating && (
                  <span className="text-xs font-medium text-solar-700">Updating...</span>
                )}
              </div>

              {/* Capacity Selector (Max Fit vs 1..5 kW) */}
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                  Target Rooftop Capacity
                </label>
                <div className="grid grid-cols-3 gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      setTargetKw(null);
                      void recalculatePlacement({ targetKw: null });
                    }}
                    className={`rounded-lg px-2.5 py-2 text-xs font-semibold border ${
                      targetKw === null
                        ? 'border-solar-700 bg-solar-800 text-white'
                        : 'border-slate-200 bg-slate-50 text-slate-700'
                    }`}
                  >
                    Max Fit
                  </button>
                  {[1, 2, 3, 4, 5].map((kw) => (
                    <button
                      key={kw}
                      type="button"
                      onClick={() => {
                        setTargetKw(kw);
                        void recalculatePlacement({ targetKw: kw });
                      }}
                      className={`rounded-lg px-2.5 py-2 text-xs font-semibold border ${
                        targetKw === kw
                          ? 'border-solar-700 bg-solar-800 text-white'
                          : 'border-slate-200 bg-slate-50 text-slate-700'
                      }`}
                    >
                      {kw} kW
                    </button>
                  ))}
                </div>
                <p className="mt-1.5 text-[11px] text-slate-600">{placement.fit_status_message}</p>
              </div>

              {/* Module Catalog Selector */}
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Solar Module Specification (SolarIQ Catalog)
                </label>
                <select
                  value={panelTechId}
                  onChange={(e) => {
                    const nextId = e.target.value as PanelTechnologyId;
                    setPanelTechId(nextId);
                    void recalculatePlacement({ panelTechId: nextId });
                  }}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium outline-none focus:border-solar-600"
                >
                  {(catalog?.modules ?? [placement.module_spec]).map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({m.length_m}m × {m.width_m}m)
                    </option>
                  ))}
                </select>
                <p className="mt-1 text-[11px] text-slate-500">
                  {placement.module_spec.recommended_for} | Eff: {placement.module_spec.efficiency_pct}%
                </p>
              </div>

              {/* Location Profile */}
              {catalog && (
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Location &amp; Irradiation Profile
                  </label>
                  <select
                    value={locationKey}
                    onChange={(e) => {
                      const nextLoc = e.target.value;
                      setLocationKey(nextLoc);
                      void recalculatePlacement({ locationKey: nextLoc });
                    }}
                    className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium outline-none focus:border-solar-600"
                  >
                    {catalog.locations.map((loc) => (
                      <option key={loc.key} value={loc.key}>
                        {loc.label} ({loc.daily_generation_kwh_per_kw} kWh/kW/day)
                      </option>
                    ))}
                  </select>
                </div>
              )}

              {/* Orientation */}
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                  Panel Orientation (Active: {placement.chosen_orientation})
                </label>
                <div className="grid grid-cols-3 gap-1.5">
                  {(['auto', 'portrait', 'landscape'] as const).map((ori) => (
                    <button
                      key={ori}
                      type="button"
                      onClick={() => {
                        setOrientation(ori);
                        void recalculatePlacement({ orientation: ori });
                      }}
                      className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold capitalize border ${
                        orientation === ori
                          ? 'border-solar-700 bg-solar-800 text-white'
                          : 'border-slate-200 bg-slate-50 text-slate-700'
                      }`}
                    >
                      {ori}
                    </button>
                  ))}
                </div>
              </div>

              {/* Tilt & Setback Sliders */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Tilt Angle ({tiltDeg}°)
                  </label>
                  <input
                    type="range"
                    min="0"
                    max="35"
                    step="1"
                    value={tiltDeg}
                    onChange={(e) => setTiltDeg(Number(e.target.value))}
                    onMouseUp={() => void recalculatePlacement()}
                    onTouchEnd={() => void recalculatePlacement()}
                    className="w-full accent-solar-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Edge Setback ({edgeSetbackM.toFixed(2)} m)
                  </label>
                  <input
                    type="range"
                    min="0.2"
                    max="1.5"
                    step="0.05"
                    value={edgeSetbackM}
                    onChange={(e) => setEdgeSetbackM(Number(e.target.value))}
                    onMouseUp={() => void recalculatePlacement()}
                    onTouchEnd={() => void recalculatePlacement()}
                    className="w-full accent-solar-700"
                  />
                </div>
              </div>

              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs space-y-1 text-slate-600">
                <div className="flex justify-between">
                  <span>Row Pitch (Shading-Adjusted):</span>
                  <span className="font-semibold text-slate-900">
                    {formatDimension(placement.computed_row_pitch_m, displayUnit)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Occupied Panel Footprint:</span>
                  <span className="font-semibold text-slate-900">
                    {placement.displayed_occupied_area_sqm.toFixed(1)} m²
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Combined Rooftop + Wall:</span>
                  <span className="font-semibold text-solar-800">
                    {placement.combined_total_dc_kwp.toFixed(2)} kWp
                  </span>
                </div>
              </div>
            </div>
          </aside>
        </div>

        {/* 1 kW - 5 kW Rooftop Fit & Financial Comparison */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <h2 className="mb-3 text-lg font-bold text-slate-900">
            1 kW – 5 kW Physical Fit &amp; Financial Comparison
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase tracking-wider text-slate-500">
                  <th className="py-2.5 pr-3 text-left">Target</th>
                  <th className="px-3 py-2.5 text-left">Roof Fit</th>
                  <th className="px-3 py-2.5 text-right">Panels</th>
                  <th className="px-3 py-2.5 text-right">DC Cap.</th>
                  <th className="px-3 py-2.5 text-right">Occupied Area</th>
                  <th className="px-3 py-2.5 text-right">Annual Gen.</th>
                  <th className="px-3 py-2.5 text-right">Est. Cost</th>
                  <th className="px-3 py-2.5 text-right">Annual Savings</th>
                  <th className="pl-3 py-2.5 text-right">Payback</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {placement.capacity_options.map((opt) => (
                  <tr
                    key={opt.target_kw}
                    className={`cursor-pointer hover:bg-slate-50 ${
                      targetKw === opt.target_kw ? 'bg-solar-50/70' : ''
                    }`}
                    onClick={() => {
                      setTargetKw(opt.target_kw);
                      void recalculatePlacement({ targetKw: opt.target_kw });
                    }}
                  >
                    <td className="py-2.5 pr-3 font-bold text-slate-900">{opt.target_kw} kW</td>
                    <td className="px-3 py-2.5 text-xs">
                      {opt.fits_on_roof ? (
                        <span className="rounded-full bg-solar-100 px-2 py-0.5 font-semibold text-solar-800">
                          Fits on Roof
                        </span>
                      ) : (
                        <span className="rounded-full bg-amber-100 px-2 py-0.5 font-semibold text-amber-800">
                          Max {opt.placed_panels} Panels
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{opt.placed_panels}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{opt.actual_dc_kwp.toFixed(2)} kWp</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{opt.occupied_area_sqm.toFixed(1)} m²</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">
                      {Math.round(opt.estimated_annual_generation_kwh).toLocaleString('en-IN')} kWh
                    </td>
                    <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                      {formatCurrency(opt.estimated_installation_cost_inr)}
                    </td>
                    <td className="px-3 py-2.5 text-right font-semibold text-solar-800 tabular-nums">
                      {opt.estimated_annual_savings_inr !== null && opt.estimated_annual_savings_inr !== undefined
                        ? formatCurrency(opt.estimated_annual_savings_inr)
                        : 'Upload Bill'}
                    </td>
                    <td className="pl-3 py-2.5 text-right tabular-nums">
                      {opt.payback_years ? `${opt.payback_years.toFixed(1)} yrs` : 'N/A'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Exterior Wall / Facade Solar Feasibility */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                Exterior Wall / Facade Solar Potential (Supplemental)
              </h2>
              <p className="text-xs text-slate-500">
                Analyzed independently from rooftop capacity; excludes doors, windows, and balconies and requires facade structural engineering approval.
              </p>
            </div>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800">
              Total Facade Potential: {placement.facade_total_dc_kwp.toFixed(2)} kWp ({placement.facade_total_panels} panels)
            </span>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {placement.facade_results.map((fr) => (
              <div key={fr.facade_id} className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-900">{fr.direction_label}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                      fr.suitability_status === 'feasible'
                        ? 'bg-solar-100 text-solar-800'
                        : fr.suitability_status === 'limited'
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-slate-200 text-slate-700'
                    }`}
                  >
                    {fr.suitability_status}
                  </span>
                </div>
                <p className="text-slate-600">
                  Clear Wall: {fr.usable_wall_area_sqm.toFixed(1)} m² (Openings excluded:{' '}
                  {fr.excluded_openings_area_sqm.toFixed(1)} m²)
                </p>
                <p className="font-semibold text-slate-900">
                  {fr.panel_count_fitted} panels ({fr.dc_capacity_kwp.toFixed(2)} kWp) ·{' '}
                  {Math.round(fr.estimated_annual_generation_kwh).toLocaleString('en-IN')} kWh/yr
                </p>
                <p className="text-[11px] text-slate-500">{fr.suitability_reason}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Government Scheme & Engineering Qualifications */}
        <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card space-y-2">
            <div className="flex items-center gap-2">
              <Box className="h-4 w-4 text-solar-700" />
              <h2 className="text-base font-bold text-slate-900">
                Applicable Schemes ({placement.govt_scheme.discom})
              </h2>
            </div>
            <p className="text-xs font-semibold text-solar-800">{placement.govt_scheme.central_scheme}</p>
            <p className="text-xs text-slate-600">{placement.govt_scheme.state_scheme_name}</p>
            <p className="text-xs text-slate-600">{placement.govt_scheme.net_metering_policy}</p>
            <ul className="list-disc pl-4 text-xs text-slate-600 space-y-0.5 pt-1">
              {placement.govt_scheme.eligibility_requirements.map((req, i) => (
                <li key={i}>{req}</li>
              ))}
            </ul>
            <p className="text-[11px] text-slate-500 pt-1">{placement.govt_scheme.verification_note}</p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card space-y-2">
            <h2 className="text-base font-bold text-slate-900">Engineering Assumptions &amp; Survey Notes</h2>
            <ul className="list-disc pl-4 text-xs text-slate-600 space-y-1">
              {placement.engineering_qualifications.map((q, i) => (
                <li key={i}>{q}</li>
              ))}
            </ul>
          </div>
        </section>
        {/* Automated Solar Engineering Documentation Package (BOQ, Electrical, Structural, Site Audit) */}
        <EngineeringDocuments
          billData={billData ?? null}
          estimate={billEstimate ?? null}
          cadPlan={plan}
          cadPlacement={placement}
          selectedCapacityKw={targetKw ?? billEstimate?.recommended_capacity_kw ?? null}
          systemType={systemType}
          locationKey={locationKey}
        />
      </main>
    </div>
  );
};
