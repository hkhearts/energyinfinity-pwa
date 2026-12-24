import React, { useEffect, useState } from 'react';
import { ArrowRight, Camera, Compass, Download, FileText, Lock, RotateCcw } from 'lucide-react';
import { BillScanner } from '../components/BillScanner';
import { BillUploader } from '../components/BillUploader';
import { CadUploader } from '../components/CadUploader';
import { usePwaInstall } from '../hooks/usePwaInstall';
import { validateClientBillFile, validateClientCadFile } from '../utils/format';

interface HomeProps {
  onAnalyzeBill: (file: File) => void;
  onAnalyzeCad: (file: File) => void;
  hasExistingBillReport?: boolean;
  hasExistingCadPlan?: boolean;
  onReturnToBillReport?: () => void;
  onReturnTo3DPlanner?: () => void;
  initialError?: string | null;
}

export const Home: React.FC<HomeProps> = ({
  onAnalyzeBill,
  onAnalyzeCad,
  hasExistingBillReport,
  hasExistingCadPlan,
  onReturnToBillReport,
  onReturnTo3DPlanner,
  initialError,
}) => {
  const [scannerOpen, setScannerOpen] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [selectedMode, setSelectedMode] = useState<'bill' | 'cad'>('bill');
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(initialError ?? null);
  const { canInstallPrompt, isIosSafari, triggerInstall } = usePwaInstall();

  useEffect(() => {
    if (initialError) setErrorMsg(initialError);
  }, [initialError]);

  useEffect(() => {
    if (!selectedFile || !selectedFile.type.startsWith('image/')) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(selectedFile);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [selectedFile]);

  const handleBillFileChosen = (file: File) => {
    setScannerOpen(false);
    const validationError = validateClientBillFile(file);
    if (validationError) {
      setErrorMsg(validationError);
      setSelectedFile(null);
      return;
    }
    setErrorMsg(null);
    setSelectedMode('bill');
    setSelectedFile(file);
  };

  const handleCadFileChosen = (file: File) => {
    const validationError = validateClientCadFile(file);
    if (validationError) {
      setErrorMsg(validationError);
      setSelectedFile(null);
      return;
    }
    setErrorMsg(null);
    setSelectedMode('cad');
    setSelectedFile(file);
  };

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4 py-8">
      <div className="w-full max-w-md">
        <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-card sm:p-8">
          {/* Brand Header */}
          <div className="mb-6 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-solar-800 text-white shadow-sm">
                <svg viewBox="0 0 36 36" className="h-6 w-6" fill="none">
                  <circle cx="18" cy="18" r="10" stroke="#D1FAE5" strokeWidth="2.2" />
                  <path d="M19 8L12 19h5.5l-1 9 7.5-11h-5.5L19 8z" fill="#6EE7B7" />
                </svg>
              </div>
              <span className="text-xl font-extrabold tracking-tight text-slate-900">SolarIQ</span>
            </div>

            {canInstallPrompt && (
              <button
                type="button"
                onClick={() => void triggerInstall()}
                className="inline-flex items-center gap-1.5 rounded-full border border-solar-200 bg-solar-50 px-3 py-1.5 text-xs font-semibold text-solar-800 hover:bg-solar-100"
              >
                <Download className="h-3.5 w-3.5" />
                Install App
              </button>
            )}
          </div>

          {/* Core Headline */}
          <div className="mb-6">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              Discover your Solar Savings
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              Upload your electricity bill and find out how much you can save by switching to solar.
            </p>
          </div>

          {errorMsg && (
            <div
              role="alert"
              className="mb-4 rounded-xl border border-red-200 bg-red-50 px-3.5 py-3 text-xs font-medium text-red-800"
            >
              {errorMsg}
            </div>
          )}

          {/* Selected File Preview or Primary Actions */}
          {selectedFile ? (
            <div className="space-y-4">
              <div className="overflow-hidden rounded-2xl border border-slate-200 bg-slate-50">
                {previewUrl ? (
                  <img
                    src={previewUrl}
                    alt={
                      selectedMode === 'bill'
                        ? 'Selected electricity bill preview'
                        : 'Selected architectural rooftop plan preview'
                    }
                    className="max-h-72 w-full object-contain bg-slate-100"
                  />
                ) : (
                  <div className="flex items-center gap-3 p-5">
                    <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-solar-100 text-solar-800">
                      {selectedMode === 'cad' ? (
                        <Compass className="h-6 w-6" />
                      ) : (
                        <FileText className="h-6 w-6" />
                      )}
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-900">{selectedFile.name}</p>
                      <p className="text-xs text-slate-500">
                        {selectedMode === 'cad' ? 'Architectural / CAD Plan' : 'PDF Document'} (
                        {(selectedFile.size / 1024).toFixed(0)} KB)
                      </p>
                    </div>
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() =>
                  selectedMode === 'bill'
                    ? onAnalyzeBill(selectedFile)
                    : onAnalyzeCad(selectedFile)
                }
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-solar-800 px-5 py-3.5 text-sm font-semibold text-white transition hover:bg-solar-700 focus:outline-none focus:ring-2 focus:ring-solar-600 focus:ring-offset-2"
              >
                <span>
                  {selectedMode === 'bill'
                    ? 'Analyze Electricity Bill'
                    : 'Analyze Architectural Plan'}
                </span>
                <ArrowRight className="h-4 w-4" />
              </button>

              <button
                type="button"
                onClick={() => setSelectedFile(null)}
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>Choose or Scan Another File</span>
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              <button
                type="button"
                onClick={() => setScannerOpen(true)}
                className="flex w-full items-center justify-center gap-2.5 rounded-xl bg-solar-800 px-5 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-solar-700 focus:outline-none focus:ring-2 focus:ring-solar-600 focus:ring-offset-2"
              >
                <Camera className="h-5 w-5" />
                <span>Scan Electricity Bill</span>
              </button>

              <BillUploader onFileSelected={handleBillFileChosen} />

              <div className="pt-2 border-t border-slate-100 space-y-2">
                <CadUploader onFileSelected={handleCadFileChosen} label="Upload CAD / Rooftop Plan" />
                <p className="text-center text-xs text-slate-500">
                  Upload your building plan to discover your rooftop solar potential.
                </p>
                <p className="text-center text-[11px] text-slate-400">
                  Bill: JPG, PNG, WEBP, PDF (10 MB) | CAD: DXF, DWG, PDF, SVG, Images (25 MB)
                </p>
              </div>

              {(hasExistingBillReport || hasExistingCadPlan) && (
                <div className="pt-2 flex flex-col gap-2">
                  {hasExistingBillReport && onReturnToBillReport && (
                    <button
                      type="button"
                      onClick={onReturnToBillReport}
                      className="w-full rounded-xl border border-solar-200 bg-solar-50/70 px-4 py-2 text-xs font-semibold text-solar-800 hover:bg-solar-100"
                    >
                      Return to Existing Electricity Report
                    </button>
                  )}
                  {hasExistingCadPlan && onReturnTo3DPlanner && (
                    <button
                      type="button"
                      onClick={onReturnTo3DPlanner}
                      className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                    >
                      Return to 3D Rooftop Planner
                    </button>
                  )}
                </div>
              )}
            </div>
          )}

          {isIosSafari && (
            <p className="mt-4 rounded-xl bg-slate-50 px-3 py-2 text-center text-[11px] text-slate-600">
              On iPhone or iPad, tap Share and choose Add to Home Screen to install SolarIQ.
            </p>
          )}

          {/* Privacy Message */}
          <div className="mt-6 flex items-center justify-center gap-2 border-t border-slate-100 pt-4 text-xs text-slate-500">
            <Lock className="h-3.5 w-3.5 shrink-0 text-solar-700" />
            <span>Your electricity bill is used only for solar estimation.</span>
          </div>
        </div>
      </div>

      {scannerOpen && (
        <BillScanner onCapture={handleBillFileChosen} onClose={() => setScannerOpen(false)} />
      )}
    </main>
  );
};
