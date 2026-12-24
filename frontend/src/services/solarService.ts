import { apiUrl, parseApiError } from './apiClient';
import type {
  BoqSummary,
  SolarEstimateRequestPayload,
  SolarEstimateResponse,
  SystemType,
} from '../types/solariq';

export async function generateSolarEstimate(
  payload: SolarEstimateRequestPayload,
): Promise<SolarEstimateResponse> {
  const res = await fetch(apiUrl('/api/solar/estimate'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }
  return res.json();
}

export async function fetchBoqForCapacity(
  capacityKw: number,
  systemType: SystemType,
  panelWattageWp = 550,
): Promise<BoqSummary> {
  const res = await fetch(apiUrl('/api/solar/boq'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      capacity_kw: capacityKw,
      system_type: systemType,
      panel_wattage_wp: panelWattageWp,
      include_optional_items: true,
    }),
  });

  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }
  return res.json();
}
