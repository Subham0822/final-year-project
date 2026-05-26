import React from 'react';
import { Route } from 'lucide-react';

interface FallbackRouteBannerProps {
  className?: string;
}

export const FallbackRouteBanner: React.FC<FallbackRouteBannerProps> = ({ className = '' }) => (
  <div
    role="status"
    className={`flex gap-3 rounded-2xl border border-amber-100/80 bg-amber-50/50 px-4 py-3 ${className}`}
  >
    <div
      className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-white/80 text-amber-600 ring-1 ring-amber-100"
      aria-hidden
    >
      <Route size={15} strokeWidth={2.25} />
    </div>
    <div className="min-w-0 space-y-0.5">
      <p className="text-[10px] font-black uppercase tracking-[0.16em] text-amber-800/90">
        Fallback route generated
      </p>
      <p className="text-xs font-medium leading-snug text-slate-600">
        Charging coverage was limited, so an approximate route was created.
      </p>
    </div>
  </div>
);
