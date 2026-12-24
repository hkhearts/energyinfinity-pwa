import { apiUrl, parseApiError } from './apiClient';
import type {
  BillUploadResponse,
  BillValidateResponse,
  StructuredBillData,
} from '../types/solariq';

export async function uploadElectricityBill(file: File): Promise<BillUploadResponse> {
  const formData = new FormData();
  formData.append('file', file);

  const res = await fetch(apiUrl('/api/bill/upload'), {
    method: 'POST',
    body: formData,
  });

  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }
  return res.json();
}

export async function validateElectricityBill(
  billData: StructuredBillData,
  documentId?: string,
): Promise<BillValidateResponse> {
  const res = await fetch(apiUrl('/api/bill/validate'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      document_id: documentId ?? null,
      bill_data: billData,
      user_confirmed: true,
    }),
  });

  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }
  return res.json();
}
