import { apiUrl, parseApiError } from './apiClient';
import type { SolarEstimateResponse, StructuredBillData } from '../types/solariq';

export async function downloadSolarReportPdf(
  billData: StructuredBillData,
  estimate: SolarEstimateResponse,
  selectedCapacityKw: number,
): Promise<void> {
  const res = await fetch(apiUrl('/api/report/generate'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      bill_data: billData,
      estimate,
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
  link.download = `SolarIQ_Proposal_${selectedCapacityKw}kW.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}
