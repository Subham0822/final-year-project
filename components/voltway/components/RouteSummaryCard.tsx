import React from 'react';
import { Route } from '../types';
import { ROUTE_METRICS } from '../lib/routeMetricHints';
import { MetricTooltip } from './MetricTooltip';
import { FallbackRouteBanner } from './FallbackRouteBanner';

interface RouteSummaryCardProps {
  route: Route;
  confidenceScore: number;
  className?: string;
}

interface SummaryMetricProps {
  label: string;
  value: string;
  hint: string;
  tooltip: string;
}

const SummaryMetric: React.FC<SummaryMetricProps> = ({ label, value, hint, tooltip }) => (
  <div className="space-y-1">
    <div className="flex items-center gap-1.5">
      <span className="text-xs font-semibold text-slate-500">{label}</span>
      <MetricTooltip content={tooltip} />
    </div>
    <p className="text-xl font-display font-bold leading-tight text-slate-900">{value}</p>
    <p className="text-xs font-normal text-slate-500">{hint}</p>
  </div>
);

export const RouteSummaryCard: React.FC<RouteSummaryCardProps> = ({
  route,
  confidenceScore,
  className = '',
}) => {
  const stopsLabel =
    route.chargingStops.length === 0
      ? 'Direct (0 stops)'
      : `${route.chargingStops.length} stop${route.chargingStops.length > 1 ? 's' : ''}`;

  return (
    <section
      className={`rounded-2xl border border-slate-200 bg-white p-5 space-y-4 shadow-sm ${className}`}
      aria-label="Route summary"
    >
      {route.fallback && <FallbackRouteBanner />}

      <div className="pb-3 border-b border-slate-100 flex justify-between items-center">
        <div>
          <span className="text-xs text-slate-400 font-medium">Selected Route</span>
          <h3 className="text-base font-bold text-slate-900 mt-0.5">{route.name}</h3>
        </div>
        <span className="text-xs font-semibold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-lg border border-emerald-200">
          Heuristic score {confidenceScore}/100
        </span>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-0.5">
          <span className="text-xs text-slate-500 font-medium block">{ROUTE_METRICS.distance.label}</span>
          <p className="text-base font-bold text-slate-900">{route.distance}</p>
        </div>
        <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-0.5">
          <span className="text-xs text-slate-500 font-medium block">{route.totalTravelMinutes === null ? "Drive + Charge" : ROUTE_METRICS.travelTime.label}</span>
          <p className="text-base font-bold text-slate-900">{route.time}</p>
        </div>
        <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-0.5">
          <span className="text-xs text-slate-500 font-medium block">{ROUTE_METRICS.chargingStops.label}</span>
          <p className="text-base font-bold text-slate-900">{stopsLabel}</p>
        </div>
        <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-0.5">
          <span className="text-xs text-slate-500 font-medium block">{ROUTE_METRICS.estimatedCost.label}</span>
          <p className="text-base font-bold text-slate-900">{route.cost}</p>
        </div>
      </div>
    </section>
  );
};

