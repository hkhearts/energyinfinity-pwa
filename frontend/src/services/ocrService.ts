import { apiUrl, parseApiError } from './apiClient';
import type { BillOcrResponse } from '../types/solariq';

/**
 * Optional browser-side Tesseract.js extraction helper for image files
 * when fallback text is requested or offline assistance is needed.
 */
export async function runBrowserTesseractFallback(file: File): Promise<string | undefined> {
  if (!file.type.startsWith('image/')) return undefined;
  try {
    const { createWorker } = await import('tesseract.js');
    const worker = await createWorker('eng');
    try {
      const { data } = await worker.recognize(file);
      return data?.text?.trim() || undefined;
    } finally {
      await worker.terminate();
    }
  } catch {
    return undefined;
  }
}

export async function runBillOcr(
  documentId: string,
  clientOcrText?: string,
): Promise<BillOcrResponse> {
  const res = await fetch(apiUrl('/api/bill/ocr'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      document_id: documentId,
      client_ocr_text: clientOcrText ?? null,
    }),
  });

  if (!res.ok) {
    throw new Error(await parseApiError(res));
  }
  return res.json();
}
