const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') || '';

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export async function parseApiError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === 'string') return data.detail;
    if (typeof data?.detail?.message === 'string') {
      const warnings = Array.isArray(data.detail.warnings) ? data.detail.warnings.join(' ') : '';
      return warnings ? `${data.detail.message} ${warnings}` : data.detail.message;
    }
    if (typeof data?.message === 'string') return data.message;
  } catch {
    // ignore JSON parse failure
  }
  return `Request failed with status ${res.status}`;
}
