import React, { useRef } from 'react';
import { Compass } from 'lucide-react';

interface CadUploaderProps {
  onFileSelected: (file: File) => void;
  disabled?: boolean;
  label?: string;
  variant?: 'secondary' | 'primary';
}

export const CadUploader: React.FC<CadUploaderProps> = ({
  onFileSelected,
  disabled,
  label = 'Upload CAD / Rooftop Plan',
  variant = 'secondary',
}) => {
  const inputRef = useRef<HTMLInputElement | null>(null);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      onFileSelected(file);
    }
    e.target.value = '';
  };

  const baseClass =
    variant === 'primary'
      ? 'flex w-full items-center justify-center gap-2.5 rounded-xl bg-solar-800 px-5 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-solar-700 focus:outline-none focus:ring-2 focus:ring-solar-600 focus:ring-offset-2 disabled:opacity-50'
      : 'flex w-full items-center justify-center gap-2.5 rounded-xl border border-slate-300 bg-white px-5 py-3.5 text-sm font-semibold text-slate-800 transition hover:border-solar-600 hover:bg-solar-50/40 focus:outline-none focus:ring-2 focus:ring-solar-600 focus:ring-offset-2 disabled:opacity-50';

  return (
    <>
      <input
        ref={inputRef}
        type="file"
        accept=".dxf,.dwg,.pdf,.svg,.png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp,image/svg+xml,application/pdf"
        className="hidden"
        onChange={handleChange}
      />
      <button
        type="button"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
        className={baseClass}
      >
        <Compass className={`h-5 w-5 ${variant === 'primary' ? 'text-solar-100' : 'text-solar-700'}`} />
        <span>{label}</span>
      </button>
    </>
  );
};
