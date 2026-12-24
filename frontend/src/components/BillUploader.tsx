import React, { useRef } from 'react';
import { Upload } from 'lucide-react';

interface BillUploaderProps {
  onFileSelected: (file: File) => void;
  disabled?: boolean;
}

export const BillUploader: React.FC<BillUploaderProps> = ({ onFileSelected, disabled }) => {
  const inputRef = useRef<HTMLInputElement | null>(null);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      onFileSelected(file);
    }
    e.target.value = '';
  };

  return (
    <>
      <input
        ref={inputRef}
        type="file"
        accept=".jpg,.jpeg,.png,.webp,.pdf,image/jpeg,image/png,image/webp,application/pdf"
        className="hidden"
        onChange={handleChange}
      />
      <button
        type="button"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
        className="flex w-full items-center justify-center gap-2.5 rounded-xl border border-solar-700/25 bg-solar-50 px-5 py-3.5 text-sm font-semibold text-solar-900 transition hover:bg-solar-100 focus:outline-none focus:ring-2 focus:ring-solar-600 focus:ring-offset-2 disabled:opacity-50"
      >
        <Upload className="h-5 w-5 text-solar-700" />
        <span>Upload Electricity Bill</span>
      </button>
    </>
  );
};
