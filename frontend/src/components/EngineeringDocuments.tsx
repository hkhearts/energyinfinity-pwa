import React, { useState } from 'react';
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  ClipboardCheck,
  Download,
  Eye,
  FileSpreadsheet,
  FolderArchive,
  Loader2,
  Ruler,
  SlidersHorizontal,
  X,
  Zap,
} from 'lucide-react';
import {
  downloadEngineeringArtifact,
  generateEngineeringPackage,
} from '../services/engineeringService';
import type { BuildingPlanModel, CadPlacementResponse } from '../types/cad';
import type {
  EngineeringDocKey,
  EngineeringPackageRequest,
  EngineeringPackageResponse,
  EngineeringSiteInputs,
} from '../types/engineering';
import type { SolarEstimateResponse, StructuredBillData, SystemType } from '../types/solariq';
import { formatCurrency } from '../utils/format';

interface EngineeringDocumentsProps {
  billData?: StructuredBillData | null;
  estimate?: SolarEstimateResponse | null;
  cadPlan?: BuildingPlanModel | null;
  cadPlacement?: CadPlacementResponse | null;
  selectedCapacityKw?: number | null;
  systemType: SystemType;
  locationKey?: string;
}

const DEFAULT_SITE_INPUTS: EngineeringSiteInputs = {
  roof_material: '',
  slab_thickness_mm: null,
  concrete_grade: '',
  steel_grade: '',
  structural_drawings_available: false,
  wind_zone_speed_ms: null,
  terrain_category: null,
  inverter_location_confirmed: false,
  inverter_location_label: '',
  physical_site_visit_completed: false,
  inspector_name: '',
  site_observations: [],
  uploaded_photo_count: 0,
};

const DOC_ICONS: Record<EngineeringDocKey, React.ReactNode> = {
  boq: <FileSpreadsheet className="h-5 w-5 text-solar-700" />,
  electrical: <Zap className="h-5 w-5 text-amber-600" />,
  structural: <Ruler className="h-5 w-5 text-sky-700" />,
  site_audit: <ClipboardCheck className="h-5 w-5 text-emerald-700" />,
};

export const EngineeringDocuments: React.FC<EngineeringDocumentsProps> = ({
  billData,
  estimate,
  cadPlan,
  cadPlacement,
  selectedCapacityKw,
  systemType,
  locationKey = 'tamil-nadu',
}) => {
  const [siteInputs, setSiteInputs] = useState<EngineeringSiteInputs>(DEFAULT_SITE_INPUTS);
  const [revision, setRevision] = useState<number>(1);
  const [showInputs, setShowInputs] = useState(false);
  const [pkg, setPkg] = useState<EngineeringPackageResponse | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [previewDoc, setPreviewDoc] = useState<EngineeringDocKey | null>(null);
  const [activeElecSheet, setActiveElecSheet] = useState<'sld' | 'strings' | 'ac' | 'earthing'>('sld');
  const [activeStructSheet, setActiveStructSheet] = useState<'roof' | 'mounting' | 'section'>('roof');

  const buildPayload = (revOverride?: number): EngineeringPackageRequest => ({
    project_id: pkg?.project.project_id ?? null,
    revision: revOverride ?? revision,
    selected_capacity_kw: selectedCapacityKw ?? estimate?.recommended_capacity_kw ?? null,
    system_type: systemType,
    location_key: locationKey,
    panel_tech_id: cadPlacement?.module_spec.id ?? 'rigid-topcon',
    bill_data: billData ?? null,
    estimate: estimate ?? null,
    cad_plan: cadPlan ?? null,
    cad_placement: cadPlacement ?? null,
    site_inputs: {
      ...siteInputs,
      roof_material: siteInputs.roof_material?.trim() || null,
      concrete_grade: siteInputs.concrete_grade?.trim() || null,
      steel_grade: siteInputs.steel_grade?.trim() || null,
      inverter_location_label: siteInputs.inverter_location_label?.trim() || null,
      inspector_name: siteInputs.inspector_name?.trim() || null,
    },
  });

  const handleGenerate = async (bumpRev = false) => {
    const nextRev = bumpRev && pkg ? revision + 1 : revision;
    setIsGenerating(true);
    setErrorMsg(null);
    try {
      const next = await generateEngineeringPackage(buildPayload(nextRev));
      setPkg(next);
      setRevision(nextRev);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to generate engineering documents.');
    } finally {
      setIsGenerating(false);
    }
  };

  const handleExport = async (
    endpoint:
      | 'boq-pdf'
      | 'boq-xlsx'
      | 'electrical-pdf'
      | 'electrical-dxf'
      | 'electrical-svg'
      | 'structural-pdf'
      | 'structural-dxf'
      | 'structural-svg'
      | 'site-audit-pdf'
      | 'complete-zip',
    fallbackName: string,
  ) => {
    setDownloadingKey(endpoint);
    setErrorMsg(null);
    try {
      await downloadEngineeringArtifact(endpoint, buildPayload(), fallbackName);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Download failed.');
    } finally {
      setDownloadingKey(null);
    }
  };

  const badgeStyle = (status: string) => {
    if (status === 'generated') return 'bg-emerald-100 text-emerald-800 border-emerald-200';
    if (status === 'pending_verification') return 'bg-amber-100 text-amber-800 border-amber-200';
    if (status === 'failed') return 'bg-red-100 text-red-800 border-red-200';
    return 'bg-slate-100 text-slate-700 border-slate-200';
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6 space-y-5">
      {/* Header */}
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-solar-100 px-3 py-1 text-xs font-semibold text-solar-900">
            <Archive className="h-3.5 w-3.5" />
            <span>Solar Engineering Documents</span>
          </div>
          <h2 className="mt-1.5 text-lg font-bold text-slate-900">
            Generate Solar Engineering Documents
          </h2>
          <p className="text-xs text-slate-500 max-w-2xl">
            Produce a synchronized project package (Detailed BOQ, Electrical Drawings, Preliminary Structural Drawings, and Site Audit Report) from your existing SolarIQ analysis.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => setShowInputs((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            <span>{showInputs ? 'Hide Site Inputs' : 'Optional Site Inputs'}</span>
          </button>
          <button
            type="button"
            onClick={() => void handleGenerate(Boolean(pkg))}
            disabled={isGenerating}
            className="inline-flex items-center gap-2 rounded-xl bg-solar-800 px-4 py-2 text-xs font-semibold text-white hover:bg-solar-700 disabled:opacity-60"
          >
            {isGenerating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
            <span>{pkg ? `Regenerate (Rev ${String(revision + 1).padStart(2, '0')})` : 'Generate Complete Engineering Package'}</span>
          </button>
          {pkg && (
            <button
              type="button"
              onClick={() => void handleExport('complete-zip', `SolarIQ_${pkg.project.project_id}_Complete_Package.zip`)}
              disabled={downloadingKey === 'complete-zip'}
              className="inline-flex items-center gap-1.5 rounded-xl border border-solar-700 bg-solar-50 px-3.5 py-2 text-xs font-semibold text-solar-900 hover:bg-solar-100 disabled:opacity-60"
            >
              <FolderArchive className="h-3.5 w-3.5" />
              <span>{downloadingKey === 'complete-zip' ? 'Packing ZIP...' : 'Download ZIP'}</span>
            </button>
          )}
        </div>
      </div>

      {/* Optional Verification Inputs Drawer */}
      {showInputs && (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs space-y-3">
          <div className="font-semibold text-slate-800">
            Optional Engineering Verification Inputs (Missing fields remain labeled &ldquo;Pending Verification&rdquo; instead of blocking generation)
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Roof Construction Material</span>
              <input
                value={siteInputs.roof_material ?? ''}
                onChange={(e) => setSiteInputs((s) => ({ ...s, roof_material: e.target.value }))}
                placeholder="e.g. RCC Slab"
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 outline-none focus:border-solar-600"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Slab Thickness (mm)</span>
              <input
                type="number"
                value={siteInputs.slab_thickness_mm ?? ''}
                onChange={(e) => setSiteInputs((s) => ({ ...s, slab_thickness_mm: e.target.value ? Number(e.target.value) : null }))}
                placeholder="e.g. 150"
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 outline-none focus:border-solar-600"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Concrete Grade</span>
              <input
                value={siteInputs.concrete_grade ?? ''}
                onChange={(e) => setSiteInputs((s) => ({ ...s, concrete_grade: e.target.value }))}
                placeholder="e.g. M20 / M25"
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 outline-none focus:border-solar-600"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Basic Wind Speed (m/s, IS 875)</span>
              <input
                type="number"
                value={siteInputs.wind_zone_speed_ms ?? ''}
                onChange={(e) => setSiteInputs((s) => ({ ...s, wind_zone_speed_ms: e.target.value ? Number(e.target.value) : null }))}
                placeholder="e.g. 39 or 50"
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 outline-none focus:border-solar-600"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600">Inverter Location</span>
              <input
                value={siteInputs.inverter_location_label ?? ''}
                onChange={(e) => setSiteInputs((s) => ({ ...s, inverter_location_label: e.target.value }))}
                placeholder="e.g. Ground Floor Utility Wall"
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 outline-none focus:border-solar-600"
              />
            </label>
            <label className="flex items-center gap-2 pt-5 text-slate-700">
              <input
                type="checkbox"
                checked={siteInputs.inverter_location_confirmed}
                onChange={(e) => setSiteInputs((s) => ({ ...s, inverter_location_confirmed: e.target.checked }))}
                className="accent-solar-700"
              />
              Inverter Location Confirmed
            </label>
            <label className="flex items-center gap-2 pt-5 text-slate-700">
              <input
                type="checkbox"
                checked={siteInputs.structural_drawings_available}
                onChange={(e) => setSiteInputs((s) => ({ ...s, structural_drawings_available: e.target.checked }))}
                className="accent-solar-700"
              />
              Structural Drawings Available
            </label>
            <label className="flex items-center gap-2 pt-5 text-slate-700">
              <input
                type="checkbox"
                checked={siteInputs.physical_site_visit_completed}
                onChange={(e) => setSiteInputs((s) => ({ ...s, physical_site_visit_completed: e.target.checked }))}
                className="accent-solar-700"
              />
              Physical Site Visit Completed
            </label>
          </div>
        </div>
      )}

      {errorMsg && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
          {errorMsg}
        </div>
      )}

      {/* Common Project Reference & Consistency Checks */}
      {pkg && (
        <div className="rounded-xl border border-solar-200 bg-solar-50/60 p-3.5 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="font-bold text-solar-900">
              Common Project ID: {pkg.project.project_id} ({pkg.project.revision_label}) — {pkg.project.dc_capacity_kwp.toFixed(2)} kWp DC ({pkg.project.module_count} × {pkg.project.module_spec.wattage_wp} Wp) | Inverter {pkg.electrical.inverter.ac_rating_kw.toFixed(1)} kW AC
            </div>
            <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${pkg.all_consistent ? 'bg-emerald-100 text-emerald-800 border-emerald-200' : 'bg-amber-100 text-amber-800 border-amber-200'}`}>
              {pkg.all_consistent ? 'All Cross-Document Checks Passed' : 'Consistency Warning'}
            </span>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {pkg.consistency_checks.map((c) => (
              <span
                key={c.check_id}
                className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                  c.passed ? 'bg-white border-emerald-200 text-emerald-800' : 'bg-amber-50 border-amber-300 text-amber-900'
                }`}
                title={`${c.expected_value} vs ${c.actual_value}`}
              >
                {c.passed ? <CheckCircle2 className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
                {c.title}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* 4 Document Generation Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {(
          pkg?.document_cards ?? [
            {
              doc_key: 'boq' as const,
              title: 'Detailed Solar BOQ',
              status: 'ready' as const,
              drawing_refs: ['PDF', 'XLSX'],
              formats: ['PDF', 'XLSX'],
              summary: 'Itemized solar modules, inverter, rails, clamps, routing-based cables, DCDB/ACDB, earthing, civil work, and GST with live Excel formulas.',
              missing_inputs: [],
            },
            {
              doc_key: 'electrical' as const,
              title: 'Electrical Engineering Drawings',
              status: 'ready' as const,
              drawing_refs: ['E-01 SLD', 'E-02 DC Strings', 'E-03 AC Layout', 'E-04 Earthing'],
              formats: ['PDF', 'DXF', 'SVG'],
              summary: 'Genuine A3 vector SLD, DC string layout from 3D panel coordinates, AC layout, and earthing/lightning protection sheets.',
              missing_inputs: [],
            },
            {
              doc_key: 'structural' as const,
              title: 'Structural Engineering Drawings',
              status: 'ready' as const,
              drawing_refs: ['S-01 Roof', 'S-02 Mounting', 'S-03 Section'],
              formats: ['PDF', 'DXF', 'SVG'],
              summary: 'Preliminary rooftop structural arrangement, mounting rail plan, side elevation/section, and dead/wind load assessment (IS 875).',
              missing_inputs: [],
            },
            {
              doc_key: 'site_audit' as const,
              title: 'Comprehensive Site Audit Report',
              status: 'ready' as const,
              drawing_refs: ['Multi-page A4 PDF'],
              formats: ['PDF'],
              summary: 'Project-specific feasibility report, rooftop & facade assessment, risk/observation register, and PE sign-off fields.',
              missing_inputs: [],
            },
          ]
        ).map((card) => (
          <div
            key={card.doc_key}
            className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 flex flex-col justify-between gap-3"
          >
            <div className="space-y-2">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  {DOC_ICONS[card.doc_key]}
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">{card.title}</h3>
                    <p className="text-[10px] text-slate-500">{card.drawing_refs.join(' · ')}</p>
                  </div>
                </div>
                <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold capitalize ${badgeStyle(card.status)}`}>
                  {card.status.replace('_', ' ')}
                </span>
              </div>

              <p className="text-xs leading-relaxed text-slate-600">{card.summary}</p>

              {card.missing_inputs.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[10.5px] text-amber-900">
                  <strong>Pending Verification:</strong> {card.missing_inputs.join('; ')}
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-slate-200">
              {!pkg ? (
                <button
                  type="button"
                  onClick={() => void handleGenerate(false)}
                  disabled={isGenerating}
                  className="rounded-lg bg-solar-800 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-solar-700 disabled:opacity-60"
                >
                  Generate
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={() => setPreviewDoc(card.doc_key)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Preview
                  </button>
                  {card.doc_key === 'boq' && (
                    <>
                      <button
                        type="button"
                        onClick={() => void handleExport('boq-pdf', 'Detailed_BOQ.pdf')}
                        className="inline-flex items-center gap-1 rounded-lg bg-solar-800 px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-solar-700"
                      >
                        <Download className="h-3 w-3" /> PDF
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleExport('boq-xlsx', 'Detailed_BOQ.xlsx')}
                        className="inline-flex items-center gap-1 rounded-lg border border-solar-700 bg-solar-50 px-2.5 py-1.5 text-[11px] font-semibold text-solar-900 hover:bg-solar-100"
                      >
                        <Download className="h-3 w-3" /> XLSX
                      </button>
                    </>
                  )}
                  {card.doc_key === 'electrical' && (
                    <>
                      <button
                        type="button"
                        onClick={() => void handleExport('electrical-pdf', 'Electrical_Drawings_A3.pdf')}
                        className="inline-flex items-center gap-1 rounded-lg bg-solar-800 px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-solar-700"
                      >
                        <Download className="h-3 w-3" /> PDF (A3)
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleExport('electrical-dxf', 'Electrical_Layout.dxf')}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                      >
                        <Download className="h-3 w-3" /> DXF
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleExport('electrical-svg', 'SLD_E01.svg')}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                      >
                        <Download className="h-3 w-3" /> SVG
                      </button>
                    </>
                  )}
                  {card.doc_key === 'structural' && (
                    <>
                      <button
                        type="button"
                        onClick={() => void handleExport('structural-pdf', 'Structural_Drawings_A3.pdf')}
                        className="inline-flex items-center gap-1 rounded-lg bg-solar-800 px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-solar-700"
                      >
                        <Download className="h-3 w-3" /> PDF (A3)
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleExport('structural-dxf', 'Structural_Layout.dxf')}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                      >
                        <Download className="h-3 w-3" /> DXF
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleExport('structural-svg', 'Structural_S01.svg')}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                      >
                        <Download className="h-3 w-3" /> SVG
                      </button>
                    </>
                  )}
                  {card.doc_key === 'site_audit' && (
                    <button
                      type="button"
                      onClick={() => void handleExport('site-audit-pdf', 'Site_Audit_Report.pdf')}
                      className="inline-flex items-center gap-1 rounded-lg bg-solar-800 px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-solar-700"
                    >
                      <Download className="h-3 w-3" /> PDF
                    </button>
                  )}
                </>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Preview Modal */}
      {previewDoc && pkg && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <div className="flex max-h-[90vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  {previewDoc === 'boq'
                    ? 'Detailed Solar Engineering BOQ Preview'
                    : previewDoc === 'electrical'
                      ? 'Electrical Engineering Drawings Preview (A3 Vector)'
                      : previewDoc === 'structural'
                        ? 'Structural Engineering Drawings Preview (Preliminary)'
                        : 'Comprehensive Site Audit Report Preview'}
                </h3>
                <p className="text-[11px] text-slate-500">
                  {pkg.project.project_id} ({pkg.project.revision_label}) — Synchronized SolarIQ Engineering Model
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPreviewDoc(null)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4">
              {previewDoc === 'boq' && (
                <div className="space-y-3">
                  <div className="overflow-x-auto">
                    <table className="w-full border-collapse text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 bg-slate-50 text-[11px] uppercase text-slate-500">
                          <th className="px-2 py-2 text-left">No</th>
                          <th className="px-2 py-2 text-left">Description &amp; Spec</th>
                          <th className="px-2 py-2 text-right">Qty</th>
                          <th className="px-2 py-2 text-left">Unit</th>
                          <th className="px-2 py-2 text-right">Rate</th>
                          <th className="px-2 py-2 text-right">Total</th>
                          <th className="px-2 py-2 text-left">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {pkg.boq.lines.map((l) => (
                          <tr key={l.item_no}>
                            <td className="px-2 py-1.5 font-semibold text-slate-700">{l.item_no}</td>
                            <td className="px-2 py-1.5">
                              <div className="font-semibold text-slate-900">{l.description}</div>
                              <div className="text-[10.5px] text-slate-500">{l.technical_specification}</div>
                            </td>
                            <td className="px-2 py-1.5 text-right tabular-nums">{l.quantity}</td>
                            <td className="px-2 py-1.5">{l.unit}</td>
                            <td className="px-2 py-1.5 text-right tabular-nums">{formatCurrency(l.unit_price_inr)}</td>
                            <td className="px-2 py-1.5 text-right font-semibold tabular-nums">{formatCurrency(l.total_price_inr)}</td>
                            <td className="px-2 py-1.5 text-[10px] capitalize">{l.status.replace('_', ' ')}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="flex justify-end text-sm font-bold text-solar-900">
                    Grand Total (incl. GST): {formatCurrency(pkg.boq.grand_total_inr)}
                  </div>
                </div>
              )}

              {previewDoc === 'electrical' && (
                <div className="space-y-3">
                  <div className="flex flex-wrap gap-1.5">
                    {(
                      [
                        { id: 'sld', label: 'E-01 SLD' },
                        { id: 'strings', label: 'E-02 DC Strings' },
                        { id: 'ac', label: 'E-03 AC Layout' },
                        { id: 'earthing', label: 'E-04 Earthing & LP' },
                      ] as const
                    ).map((s) => (
                      <button
                        key={s.id}
                        type="button"
                        onClick={() => setActiveElecSheet(s.id)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold border ${
                          activeElecSheet === s.id
                            ? 'bg-solar-800 border-solar-800 text-white'
                            : 'bg-white border-slate-200 text-slate-700'
                        }`}
                      >
                        {s.label}
                      </button>
                    ))}
                  </div>
                  <div
                    className="rounded-xl border border-slate-200 bg-white p-2 overflow-auto"
                    dangerouslySetInnerHTML={{
                      __html:
                        activeElecSheet === 'sld'
                          ? pkg.electrical.svg_sld
                          : activeElecSheet === 'strings'
                            ? pkg.electrical.svg_string_layout
                            : activeElecSheet === 'ac'
                              ? pkg.electrical.svg_ac_layout
                              : pkg.electrical.svg_earthing_layout,
                    }}
                  />
                </div>
              )}

              {previewDoc === 'structural' && (
                <div className="space-y-3">
                  <div className="flex flex-wrap gap-1.5">
                    {(
                      [
                        { id: 'roof', label: 'S-01 Roof Arrangement' },
                        { id: 'mounting', label: 'S-02 Mounting Plan' },
                        { id: 'section', label: 'S-03 Elevation & Section' },
                      ] as const
                    ).map((s) => (
                      <button
                        key={s.id}
                        type="button"
                        onClick={() => setActiveStructSheet(s.id)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold border ${
                          activeStructSheet === s.id
                            ? 'bg-solar-800 border-solar-800 text-white'
                            : 'bg-white border-slate-200 text-slate-700'
                        }`}
                      >
                        {s.label}
                      </button>
                    ))}
                  </div>
                  <div
                    className="rounded-xl border border-slate-200 bg-white p-2 overflow-auto"
                    dangerouslySetInnerHTML={{
                      __html:
                        activeStructSheet === 'roof'
                          ? pkg.structural.svg_roof_arrangement
                          : activeStructSheet === 'mounting'
                            ? pkg.structural.svg_mounting_plan
                            : pkg.structural.svg_elevation_section,
                    }}
                  />
                </div>
              )}

              {previewDoc === 'site_audit' && (
                <div className="space-y-4 text-xs">
                  <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 font-medium text-amber-900">
                    {pkg.site_audit.physical_visit_notice}
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {Object.entries(pkg.site_audit.project_summary).map(([k, v]) => (
                      <div key={k} className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                        <div className="text-[10px] uppercase text-slate-500">{k}</div>
                        <div className="font-semibold text-slate-900">{v}</div>
                      </div>
                    ))}
                  </div>
                  <div className="space-y-2">
                    <div className="font-bold text-slate-900">Risk &amp; Observation Register</div>
                    {pkg.site_audit.observations.map((o) => (
                      <div key={o.obs_id} className="rounded-lg border border-slate-200 p-2.5">
                        <div className="font-semibold text-slate-900">
                          {o.obs_id} [{o.severity.toUpperCase()}] {o.category} — {o.evidence_source.replace('_', ' ')}
                        </div>
                        <div className="text-slate-600 mt-0.5">{o.description}</div>
                        <div className="text-solar-800 mt-0.5 font-medium">Action: {o.recommended_action}</div>
                      </div>
                    ))}
                  </div>
                  <div className="rounded-xl border border-solar-200 bg-solar-50 p-3 text-slate-800">
                    <div className="font-bold text-solar-900 mb-1">Conclusion</div>
                    <p>{pkg.site_audit.conclusion_summary}</p>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
};
