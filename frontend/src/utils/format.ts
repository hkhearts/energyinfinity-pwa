export function formatCurrency(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return 'N/A';
  }
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(amount);
}

export function formatNumber(val: number | null | undefined, decimals = 0): string {
  if (val === null || val === undefined || Number.isNaN(val)) {
    return 'N/A';
  }
  return new Intl.NumberFormat('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(val);
}

export function validateClientBillFile(file: File): string | null {
  const allowedExts = ['.jpg', '.jpeg', '.png', '.webp', '.pdf'];
  const lowerName = file.name.toLowerCase();
  const hasValidExt = allowedExts.some((ext) => lowerName.endsWith(ext));
  if (!hasValidExt) {
    return 'Unsupported file format. Please select a JPG, JPEG, PNG, WEBP, or PDF file.';
  }
  const maxBytes = 10 * 1024 * 1024;
  if (file.size === 0) {
    return 'Selected file is empty.';
  }
  if (file.size > maxBytes) {
    return 'File exceeds the 10 MB upload limit.';
  }
  return null;
}

export function validateClientCadFile(file: File): string | null {
  const allowedExts = ['.dxf', '.dwg', '.pdf', '.svg', '.png', '.jpg', '.jpeg', '.webp'];
  const lowerName = file.name.toLowerCase();
  const hasValidExt = allowedExts.some((ext) => lowerName.endsWith(ext));
  if (!hasValidExt) {
    return 'Unsupported architectural file format. Please upload DXF, DWG, PDF, SVG, PNG, JPG, JPEG, or WEBP.';
  }
  const maxBytes = 25 * 1024 * 1024;
  if (file.size === 0) {
    return 'Selected file is empty.';
  }
  if (file.size > maxBytes) {
    return 'Architectural file exceeds the 25 MB upload limit.';
  }
  return null;
}

export function formatDimension(meters: number, unit: 'm' | 'cm' | 'ft'): string {
  if (unit === 'cm') {
    return `${Math.round(meters * 100)} cm`;
  }
  if (unit === 'ft') {
    const totalInches = Math.round(meters / 0.0254);
    const ft = Math.floor(totalInches / 12);
    const inches = totalInches % 12;
    return `${ft}' ${inches}"`;
  }
  return `${meters.toFixed(2)} m`;
}
