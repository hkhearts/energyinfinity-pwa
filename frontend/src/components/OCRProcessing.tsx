import React from 'react';
import { CheckCircle2, FileSearch, Loader2 } from 'lucide-react';

interface OCRProcessingProps {
  stageIndex: number;
  filename: string;
}

const STEPS = [
  'Validating uploaded electricity bill',
  'Extracting document text with OCR',
  'Identifying billing fields and consumption',
  'Preparing structured bill summary for review',
];

export const OCRProcessing: React.FC<OCRProcessingProps> = ({ stageIndex, filename }) => {
  return (
    <div className="mx-auto max-w-lg px-4 py-12">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:p-8">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-solar-50 text-solar-700">
            <FileSearch className="h-6 w-6" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900">Analyzing Electricity Bill</h2>
            <p className="text-xs text-slate-500 truncate max-w-[260px]">{filename}</p>
          </div>
        </div>

        <ol className="space-y-3.5">
          {STEPS.map((label, idx) => {
            const done = idx < stageIndex;
            const active = idx === stageIndex;
            return (
              <li
                key={label}
                className={`flex items-center gap-3 rounded-xl border px-3.5 py-3 text-sm ${
                  done
                    ? 'border-solar-200 bg-solar-50/70 text-solar-900'
                    : active
                      ? 'border-solar-300 bg-white text-slate-900 font-medium'
                      : 'border-slate-100 bg-slate-50 text-slate-400'
                }`}
              >
                {done ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-solar-700" />
                ) : active ? (
                  <Loader2 className="h-4 w-4 shrink-0 animate-spin text-solar-700" />
                ) : (
                  <span className="h-4 w-4 shrink-0 rounded-full border border-slate-300" />
                )}
                <span>{label}</span>
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
};
