import { apiUrl } from './apiClient';
import type { EngineeringPackageRequest, EngineeringPackageResponse } from '../types/engineering';

export async function generateEngineeringPackage(
  payload: EngineeringPackageRequest,
): Promise<EngineeringPackageResponse> {
  const res = await fetch(apiUrl('/api/engineering/package'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to generate engineering package (HTTP ${res.status}).`);
  }
  return (await res.json()) as EngineeringPackageResponse;
}

export async function downloadEngineeringArtifact(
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
  payload: EngineeringPackageRequest,
  fallbackFilename: string,
): Promise<void> {
  const res = await fetch(apiUrl(`/api/engineering/export/${endpoint}`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Export failed (HTTP ${res.status}).`);
  }
  const cd = res.headers.get('Content-Disposition') || '';
  const match = cd.match(/filename="?([^"]+)"?/i);
  const filename = match?.[1] || fallbackFilename;
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
