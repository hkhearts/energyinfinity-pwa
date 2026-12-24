import { apiUrl, parseApiError } from './apiClient';
import type {
  BuildingPlanModel,
  CadCalibratePayload,
  CadCatalogResponse,
  CadPlacementPayload,
  CadPlacementResponse,
  CadUploadResponse,
} from '../types/cad';
import type { SolarEstimateResponse, StructuredBillData } from '../types/solariq';

export async function fetchCadCatalog(): Promise<CadCatalogResponse> {
  const res = await fetch(apiUrl('/api/cad/catalog'));
  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }
  return res.json();
}

export async function uploadCadFile(file: File): Promise<CadUploadResponse> {
  const formData = new FormData();
  formData.append('file', file);

  const res = await fetch(apiUrl('/api/cad/upload'), {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }
  return res.json();
}

export async function analyzeCadPlan(
  planId: string,
  pageIndex = 0,
): Promise<BuildingPlanModel> {
  const res = await fetch(apiUrl('/api/cad/analyze'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      plan_id: planId,
      page_index: pageIndex,
    }),
  });
  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }
  return res.json();
}

export async function calibrateCadPlan(
  payload: CadCalibratePayload,
): Promise<BuildingPlanModel> {
  const res = await fetch(apiUrl('/api/cad/calibrate'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }
  return res.json();
}

export async function runCadPlacement(
  payload: CadPlacementPayload,
): Promise<CadPlacementResponse> {
  const res = await fetch(apiUrl('/api/cad/placement'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }
  return res.json();
}

export async function downloadCombinedReportPdf(
  plan: BuildingPlanModel,
  placement: CadPlacementResponse,
  billData?: StructuredBillData | null,
  estimate?: SolarEstimateResponse | null,
  selectedCapacityKw = 3,
): Promise<void> {
  const res = await fetch(apiUrl('/api/report/combined'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      plan,
      placement,
      bill_data: billData ?? null,
      estimate: estimate ?? null,
      selected_capacity_kw: selectedCapacityKw,
    }),
  });
  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }

  const blob = await res.blob();
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `SolarIQ_3D_Rooftop_Proposal_${placement.displayed_dc_kwp.toFixed(1)}kWp.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}
