import React from 'react';
import { CircleHelp } from 'lucide-react';

interface MetricTooltipProps {
  content: string;
  className?: string;
}

export const MetricTooltip: React.FC<MetricTooltipProps> = ({ content, className = '' }) => (
  <span className={`relative inline-flex group/tooltip ${className}`}>
    <button
      type="button"
      className="rounded-full p-0.5 text-slate-300 hover:text-slate-500 focus:text-slate-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-200"
      aria-label={content}
    >
      <CircleHelp size={12} strokeWidth={2.25} aria-hidden />
    </button>
    <span
      role="tooltip"
      className="pointer-events-none absolute bottom-full left-1/2 z-50 mb-2 w-44 -translate-x-1/2 rounded-lg border border-slate-100 bg-slate-900 px-2.5 py-2 text-[10px] font-medium normal-case leading-snug tracking-normal text-white opacity-0 shadow-lg transition-opacity duration-150 group-hover/tooltip:opacity-100 group-focus-within/tooltip:opacity-100"
    >
      {content}
    </span>
  </span>
);
