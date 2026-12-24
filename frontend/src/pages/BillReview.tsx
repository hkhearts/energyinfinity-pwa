import React from 'react';
import { BillDetails } from '../components/BillDetails';
import type {
  ExtractedField,
  StructuredBillData,
  SubsidyEligibilityInput,
  SystemType,
} from '../types/solariq';

interface BillReviewProps {
  billData: StructuredBillData;
  fieldConfidence: Record<string, ExtractedField>;
  overallConfidence: number;
  warnings: string[];
  systemType: SystemType;
  subsidyEligibility: SubsidyEligibilityInput;
  isSubmitting: boolean;
  errorMessage: string | null;
  onChangeField: <K extends keyof StructuredBillData>(key: K, value: StructuredBillData[K]) => void;
  onChangeSystemType: (systemType: SystemType) => void;
  onChangeSubsidy: (next: SubsidyEligibilityInput) => void;
  onGenerateReport: (e: React.FormEvent) => void;
  onStartOver: () => void;
}

export const BillReview: React.FC<BillReviewProps> = ({
  billData,
  fieldConfidence,
  overallConfidence,
  warnings,
  systemType,
  subsidyEligibility,
  isSubmitting,
  errorMessage,
  onChangeField,
  onChangeSystemType,
  onChangeSubsidy,
  onGenerateReport,
  onStartOver,
}) => {
  return (
    <div className="min-h-screen bg-slate-50 py-6 sm:py-10">
      <div className="mx-auto max-w-4xl px-4">
        <div className="mb-6 flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-solar-800 text-white">
            <svg viewBox="0 0 36 36" className="h-5 w-5" fill="none">
              <circle cx="18" cy="18" r="10" stroke="#D1FAE5" strokeWidth="2.2" />
              <path d="M19 8L12 19h5.5l-1 9 7.5-11h-5.5L19 8z" fill="#6EE7B7" />
            </svg>
          </div>
          <span className="text-base font-extrabold tracking-tight text-slate-900">SolarIQ</span>
        </div>

        <BillDetails
          billData={billData}
          fieldConfidence={fieldConfidence}
          overallConfidence={overallConfidence}
          warnings={warnings}
          systemType={systemType}
          subsidyEligibility={subsidyEligibility}
          isSubmitting={isSubmitting}
          errorMessage={errorMessage}
          onChangeField={onChangeField}
          onChangeSystemType={onChangeSystemType}
          onChangeSubsidy={onChangeSubsidy}
          onSubmit={onGenerateReport}
          onStartOver={onStartOver}
        />
      </div>
    </div>
  );
};
