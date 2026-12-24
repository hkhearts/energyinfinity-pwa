import { apiUrl } from '../services/apiClient';
import type {
  ReportCardMeta,
  ReportPreviewData,
  UnifiedProjectState,
  WindEstimateResponse,
} from './eiTypes';

async function postJson<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(apiUrl(url), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) msg = String(data.detail);
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json();
}

export const eiApi = {
  estimateWind: (payload: {
    monthly_consumption_kwh: number;
    current_monthly_bill_inr: number;
    fixed_charges_monthly_inr?: number;
    effective_tariff_inr_per_kwh?: number | null;
    sanctioned_load_kw?: number | null;
  }) => postJson<WindEstimateResponse>('/api/wind/estimate', payload),

  listReports: (project: UnifiedProjectState) =>
    postJson<{ reports: ReportCardMeta[] }>('/api/ei/reports/list', toReportPayload(project)),

  previewReport: (reportId: string, project: UnifiedProjectState) =>
    postJson<ReportPreviewData>(`/api/ei/reports/${encodeURIComponent(reportId)}/preview`, toReportPayload(project)),

  downloadAllInOnePdf: async (project: UnifiedProjectState) => {
    const res = await fetch(apiUrl('/api/ei/reports/all-in-one/pdf'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(toReportPayload(project)),
    });
    if (!res.ok) throw new Error(`Complete PDF download failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'ENERGY_INFINITY_Complete_Report.pdf';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  fetchReportPdfUrl: async (reportId: string, project: UnifiedProjectState): Promise<string> => {
    const endpoint =
      reportId === 'all-in-one'
        ? '/api/ei/reports/all-in-one/pdf'
        : `/api/ei/reports/${encodeURIComponent(reportId)}/pdf`;
    const res = await fetch(apiUrl(endpoint), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(toReportPayload(project)),
    });
    if (!res.ok) throw new Error(`PDF preview failed (${res.status})`);
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },

  downloadReportPdf: async (reportId: string, project: UnifiedProjectState) => {
    const res = await fetch(apiUrl(`/api/ei/reports/${encodeURIComponent(reportId)}/pdf`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(toReportPayload(project)),
    });
    if (!res.ok) throw new Error(`PDF download failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `ENERGY_INFINITY_${reportId}.pdf`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};

function toReportPayload(p: UnifiedProjectState) {
  return {
    project_name: p.project_name,
    workflow: p.workflow,
    selected_capacity_kw: p.selected_capacity_kw,
    location_key: p.location_key,
    system_type: p.system_type,
    bill_data: p.bill_data,
    solar_estimate: p.solar_estimate,
    wind_estimate: p.wind_estimate,
    cad_plan: p.cad_plan,
    cad_placement: p.cad_placement,
  };
}

export function formatINR(val: number | null | undefined): string {
  if (val == null || Number.isNaN(Number(val))) return '—';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(Math.round(Number(val)));
}

const STORAGE_KEY = 'energy_infinity_pwa_projects_v1';

export function loadSavedProjects(): UnifiedProjectState[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveProjectLocally(project: UnifiedProjectState): void {
  try {
    // Strip large preview image data URLs only if storage quota threatens
    const list = loadSavedProjects().filter((p) => p.id !== project.id);
    const updated = [{ ...project, updated_at: new Date().toISOString() }, ...list].slice(0, 6);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
  } catch {
    // ignore quota errors gracefully
  }
}
