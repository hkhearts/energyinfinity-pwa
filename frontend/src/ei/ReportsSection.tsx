import React, { useEffect, useState } from 'react';
import {
  ArrowLeft,
  Download,
  Eye,
  FileText,
  Loader2,
  AlertCircle,
  X,
} from 'lucide-react';
import { eiApi, formatINR } from './eiApi';
import type { ReportPreviewData, UnifiedProjectState } from './eiTypes';
import { EnergyInfinityLogo } from './EnergyInfinityLogo';

interface Props {
  project: UnifiedProjectState;
  onBack: () => void;
  onOpenCad?: () => void;
}

const SHORT_LABELS: Record<string, string> = {
  'summary-report': 'Summary',
  'site-survey': 'Site Survey',
  'site-cad': 'Site CAD',
  'solar-layout-cad': 'Solar Layout',
  'capacity-generation': 'Capacity & Yield',
  'structural-report': 'Structural',
  'electrical-sld': 'Electrical SLD',
  'master-boq': 'Master BOQ',
  'electrical-boq': 'Electrical BOQ',
  'solar-roi': 'Solar/Wind ROI',
  'financial-feasibility': 'Financials',
  'statutory-approvals': 'Approvals',
  'project-proposal': 'Proposal',
};

const ORDERED_IDS = [
  'summary-report',
  'site-survey',
  'site-cad',
  'solar-layout-cad',
  'capacity-generation',
  'structural-report',
  'electrical-sld',
  'master-boq',
  'electrical-boq',
  'solar-roi',
  'financial-feasibility',
  'statutory-approvals',
  'project-proposal',
];

export const ReportsSection: React.FC<Props> = ({ project, onBack, onOpenCad }) => {
  const [reports, setReports] = useState<ReportPreviewData[]>([]);
  const [loadingAll, setLoadingAll] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [pdfModalUrl, setPdfModalUrl] = useState<string | null>(null);
  const [pdfModalTitle, setPdfModalTitle] = useState<string>('');
  const [openingPdfId, setOpeningPdfId] = useState<string | null>(null);

  // Load Summary Report + ALL 12 Reports directly onto this single unified page!
  useEffect(() => {
    let active = true;
    setLoadingAll(true);
    setError(null);
    Promise.all(ORDERED_IDS.map((id) => eiApi.previewReport(id, project)))
      .then((results) => {
        if (active) setReports(results);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Unable to load unified reports.');
      })
      .finally(() => {
        if (active) setLoadingAll(false);
      });
    return () => {
      active = false;
    };
  }, [project]);

  const handleOpenPdfView = async (id: string, title: string) => {
    setOpeningPdfId(id);
    setError(null);
    try {
      const url = await eiApi.fetchReportPdfUrl(id, project);
      if (pdfModalUrl) URL.revokeObjectURL(pdfModalUrl);
      setPdfModalTitle(title);
      setPdfModalUrl(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to open PDF view.');
    } finally {
      setOpeningPdfId(null);
    }
  };

  const handleDownloadPdf = async (id: string) => {
    setDownloadingId(id);
    setError(null);
    try {
      if (id === 'all-in-one') {
        await eiApi.downloadAllInOnePdf(project);
      } else {
        await eiApi.downloadReportPdf(id, project);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'PDF download failed.');
    } finally {
      setDownloadingId(null);
    }
  };

  const closePdfModal = () => {
    if (pdfModalUrl) URL.revokeObjectURL(pdfModalUrl);
    setPdfModalUrl(null);
  };

  // Compute Combined Savings Banner metrics accurately anchored to current actual bill
  const currentBill =
    project.solar_estimate?.consumption.average_monthly_bill_inr ||
    project.bill_data?.total_bill_amount ||
    0;
  const opt = project.solar_estimate?.estimates.find((e) => e.capacity_kw === project.selected_capacity_kw) ||
    project.solar_estimate?.estimates[project.solar_estimate.estimates.length - 1];
  const solarSave = opt?.savings.monthly_savings_inr || 0;
  const windSave = project.wind_estimate?.estimated_monthly_savings_inr || 0;
  const combinedSave = Math.min(currentBill, solarSave + windSave);
  const revisedSolar = Math.max(0, currentBill - solarSave);
  const revisedCombined = Math.max(0, currentBill - combinedSave);
  const combinedPct = currentBill > 0 ? Math.min(100, Math.round((combinedSave / currentBill) * 100)) : 0;

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:py-10 space-y-6">
      {/* Top Action Bar with Logo */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-2">
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-sky-700"
          >
            <ArrowLeft className="h-4 w-4" /> Back to Summary
          </button>
          <div className="flex items-center gap-3">
            <EnergyInfinityLogo size={42} showWordmark={false} />
            <div>
              <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900">
                Complete Reports (Summary + All 12)
              </h1>
              <p className="text-xs sm:text-sm text-slate-600">
                {project.project_name} · All reports rendered on one structured page with EnergyInfinity logo, passages &amp; tables.
              </p>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void handleOpenPdfView('summary-report', 'Executive Summary Report')}
            disabled={openingPdfId === 'summary-report'}
            className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-300 bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
          >
            <Eye className="h-3.5 w-3.5" />
            {openingPdfId === 'summary-report' ? 'Opening...' : 'View Summary PDF'}
          </button>
          <button
            type="button"
            onClick={() => void handleOpenPdfView('all-in-one', 'Complete Project Report (Summary + All 12)')}
            disabled={openingPdfId === 'all-in-one'}
            className="inline-flex items-center gap-1.5 rounded-xl border border-sky-300 bg-sky-50 px-3.5 py-2 text-xs font-semibold text-sky-800 hover:bg-sky-100"
          >
            <FileText className="h-3.5 w-3.5" />
            {openingPdfId === 'all-in-one' ? 'Generating...' : 'View Complete PDF'}
          </button>
          <button
            type="button"
            onClick={() => void handleDownloadPdf('all-in-one')}
            disabled={downloadingId === 'all-in-one'}
            className="inline-flex items-center gap-1.5 rounded-xl bg-sky-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-sky-700 disabled:opacity-60"
          >
            {downloadingId === 'all-in-one' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
            Download Complete PDF
          </button>
        </div>
      </div>

      {/* Small Combined Savings Box right above */}
      {currentBill > 0 && (
        <div className="rounded-2xl border border-emerald-300 bg-gradient-to-r from-emerald-50 via-white to-sky-50 px-5 py-4 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">
                Combined Savings (Solar + Wind)
              </p>
              <div className="mt-0.5 flex items-baseline gap-2">
                <span className="text-2xl font-extrabold text-slate-900">{formatINR(combinedSave)}</span>
                <span className="text-xs font-semibold text-emerald-700">
                  / month (~{formatINR(combinedSave * 12)}/yr · {combinedPct}% saved)
                </span>
              </div>
            </div>
            <div className="flex flex-wrap gap-2.5 text-xs">
              <div className="rounded-xl bg-white px-3 py-1.5 ring-1 ring-slate-200">
                <span className="text-slate-500">Current Bill</span>
                <p className="font-bold text-slate-900">{formatINR(currentBill)}</p>
              </div>
              <div className="rounded-xl bg-white px-3 py-1.5 ring-1 ring-emerald-200">
                <span className="text-emerald-700">After Solar</span>
                <p className="font-bold text-emerald-800">{formatINR(revisedSolar)}</p>
              </div>
              <div className="rounded-xl bg-white px-3 py-1.5 ring-1 ring-sky-200">
                <span className="text-sky-700">After Solar + Wind</span>
                <p className="font-bold text-sky-900">{formatINR(revisedCombined)}</p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Prompt to add CAD drawing if user started with Bill only */}
      {!project.cad_plan && onOpenCad && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50/70 px-5 py-3.5 text-xs text-emerald-900">
          <span>
            <strong>Want all 12 engineering reports complete?</strong> Upload your rooftop CAD drawing to unlock 3D Solar + Wind layout, Site CAD, Structural Report, Electrical SLD, and full mounting BOQ.
          </span>
          <button
            type="button"
            onClick={onOpenCad}
            className="shrink-0 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
          >
            Upload Rooftop CAD Drawing
          </button>
        </div>
      )}

      {/* Quick Jump Strip */}
      {reports.length > 0 && (
        <div className="sticky top-[62px] z-20 -mx-1 flex gap-1.5 overflow-x-auto rounded-xl border border-slate-200 bg-white/95 p-2 backdrop-blur shadow-xs">
          {reports.map((r) => (
            <a
              key={r.id}
              href={`#report-${r.id}`}
              className={`shrink-0 rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                r.id === 'summary-report'
                  ? 'bg-emerald-600 text-white hover:bg-emerald-700'
                  : 'bg-slate-100 text-slate-700 hover:bg-sky-100 hover:text-sky-800'
              }`}
            >
              {r.num} {SHORT_LABELS[r.id] || r.title.split(' ').slice(0, 2).join(' ')}
            </a>
          ))}
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
          <AlertCircle className="h-4 w-4 shrink-0" /> {error}
        </div>
      )}

      {loadingAll ? (
        <div className="flex h-64 items-center justify-center gap-2 text-sm text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin text-sky-600" />
          Building Executive Summary + all 12 reports...
        </div>
      ) : (
        <div className="space-y-6">
          {reports.map((report) => (
            <article
              key={report.id}
              id={`report-${report.id}`}
              className="scroll-mt-32 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm"
            >
              {/* Structured PDF-like Report Header with EnergyInfinity Logo */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-sky-100 bg-gradient-to-r from-sky-700 via-sky-600 to-emerald-600 px-5 py-4 text-white">
                <div className="flex items-center gap-3 min-w-0">
                  <div className="rounded-xl bg-white p-1 shadow-sm shrink-0">
                    <EnergyInfinityLogo size={32} showWordmark={false} />
                  </div>
                  <div className="min-w-0">
                    <p className="text-[10.5px] font-semibold uppercase tracking-wider text-sky-100">
                      ENERGY INFINITY · Report #{report.num} · {report.status}
                    </p>
                    <h2 className="truncate text-lg font-extrabold">{report.title}</h2>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => void handleOpenPdfView(report.id, `${report.num} — ${report.title}`)}
                    disabled={openingPdfId === report.id}
                    className="inline-flex items-center gap-1 rounded-lg bg-white/15 px-3 py-1.5 text-xs font-semibold text-white hover:bg-white/25"
                  >
                    <Eye className="h-3.5 w-3.5" /> PDF View
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDownloadPdf(report.id)}
                    disabled={downloadingId === report.id}
                    className="inline-flex items-center gap-1 rounded-lg bg-white px-3 py-1.5 text-xs font-semibold text-sky-800 hover:bg-sky-50"
                  >
                    {downloadingId === report.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
                    Download
                  </button>
                </div>
              </div>

              {/* Passages + Tables Body */}
              <div className="p-5 sm:p-6 space-y-5">
                {report.sections.map((sec, sIdx) => (
                  <section key={sIdx} className="space-y-2.5">
                    <h3 className="border-l-4 border-emerald-500 pl-3 text-sm sm:text-base font-bold text-slate-900">
                      {sec.heading}
                    </h3>
                    {sec.paragraphs.map((p, pIdx) => (
                      <p key={pIdx} className="text-sm leading-relaxed text-slate-700">
                        {p}
                      </p>
                    ))}
                    {sec.table && sec.table.length > 0 && (
                      <div className="overflow-x-auto rounded-xl border border-slate-200">
                        <table className="w-full text-left text-xs">
                          <thead className="bg-sky-50 text-sky-900">
                            <tr>
                              {sec.table[0].map((h, hi) => (
                                <th key={hi} className="px-3.5 py-2.5 font-bold">{h}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100 bg-white">
                            {sec.table.slice(1).map((row, ri) => (
                              <tr key={ri} className="hover:bg-slate-50/70">
                                {row.map((cell, ci) => (
                                  <td key={ci} className="px-3.5 py-2 text-slate-700">{cell}</td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </section>
                ))}

                {report.svg_preview && (
                  <div
                    className="overflow-auto rounded-xl border border-slate-200 bg-white p-2"
                    dangerouslySetInnerHTML={{ __html: report.svg_preview }}
                  />
                )}

                {report.missing_notes.length > 0 && (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900 space-y-1">
                    <p className="font-bold">Pending Verification / Additional Inputs</p>
                    {report.missing_notes.map((n, i) => (
                      <p key={i}>• {n}</p>
                    ))}
                  </div>
                )}

                <p className="border-t border-slate-100 pt-2.5 text-[11px] text-slate-500">
                  <strong>Note:</strong> {report.disclaimer}
                </p>
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Embedded Real PDF Viewer Modal */}
      {pdfModalUrl && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4">
          <div className="flex h-[90vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
              <div className="flex items-center gap-2.5">
                <EnergyInfinityLogo size={28} showWordmark={false} />
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{pdfModalTitle}</h3>
                  <p className="text-[11px] text-slate-500">Structured PDF preview with EnergyInfinity branding</p>
                </div>
              </div>
              <button
                type="button"
                onClick={closePdfModal}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <iframe
              src={pdfModalUrl}
              title={pdfModalTitle}
              className="flex-1 w-full bg-slate-100"
            />
          </div>
        </div>
      )}
    </div>
  );
};
