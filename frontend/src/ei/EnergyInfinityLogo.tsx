import React from 'react';

interface LogoProps {
  size?: number;
  showWordmark?: boolean;
  subtitle?: string;
}

export const EnergyInfinityLogo: React.FC<LogoProps> = ({
  size = 40,
  showWordmark = true,
  subtitle = 'Solar + Wind Intelligence',
}) => (
  <div className="inline-flex items-center gap-2.5 select-none">
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-label="ENERGY INFINITY PWA Logo"
      className="shrink-0"
    >
      <defs>
        <linearGradient id="ei-brand-grad" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0EA5E9" />
          <stop offset="100%" stopColor="#10B981" />
        </linearGradient>
        <linearGradient id="ei-pv-grad" x1="8" y1="36" x2="36" y2="54" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0284C7" />
          <stop offset="100%" stopColor="#0369A1" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="60" height="60" rx="16" fill="#F0F9FF" stroke="url(#ei-brand-grad)" strokeWidth="2.6" />
      <circle cx="22" cy="20" r="5.5" fill="#F59E0B" />
      <line x1="43" y1="24" x2="43" y2="52" stroke="#0F172A" strokeWidth="2.4" strokeLinecap="round" />
      <circle cx="43" cy="24" r="2.4" fill="#10B981" />
      <path d="M43 24 C42.5 16, 40.5 11.5, 43 9 C45 11.5, 45 17, 43 24Z" fill="#0EA5E9" />
      <path d="M43 24 C49.5 27.5, 54 29.5, 55.5 32.5 C52 32.8, 47.5 30, 43 24Z" fill="#10B981" />
      <path d="M43 24 C36.5 27.5, 32 29.5, 30.5 32.5 C34 32.8, 38.5 30, 43 24Z" fill="#0284C7" />
      <polygon points="10,48 16,37 35,37 31,48" fill="url(#ei-pv-grad)" />
      <line x1="22.5" y1="37" x2="20" y2="48" stroke="#BAE6FD" strokeWidth="1" />
      <line x1="29" y1="37" x2="25.5" y2="48" stroke="#BAE6FD" strokeWidth="1" />
      <line x1="13" y1="42.5" x2="33" y2="42.5" stroke="#BAE6FD" strokeWidth="1" />
      <path d="M8 52 H56" stroke="#10B981" strokeWidth="2" strokeLinecap="round" opacity="0.65" />
    </svg>
    {showWordmark && (
      <div className="leading-tight">
        <div className="text-[15px] font-extrabold tracking-tight text-slate-900">
          ENERGY INFINITY <span className="text-sky-600">PWA</span>
        </div>
        {subtitle && <div className="text-[10.5px] font-medium text-slate-500">{subtitle}</div>}
      </div>
    )}
  </div>
);
