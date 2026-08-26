import React from 'react';
import { Info } from 'lucide-react';

interface FallbackRouteBannerProps {
  className?: string;
}

export const FallbackRouteBanner: React.FC<FallbackRouteBannerProps> = ({ className = '' }) => (
  <div
    role="status"
    className={`flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/80 px-3.5 py-2.5 ${className}`}
  >
    <Info size={16} className="text-amber-600 shrink-0 mt-0.5" />
    <div className="min-w-0 space-y-0.5 text-xs">
      <p className="font-semibold text-amber-900">
        Alternative Route
      </p>
      <p className="font-normal text-amber-800 leading-snug">
        Limited charging data was available, so this route may be less accurate.
      </p>
    </div>
  </div>
);

