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
    <div className="flex items-center gap-1">
      <span className="text-[9px] font-black uppercase tracking-widest text-slate-400">{label}</span>
      <MetricTooltip content={tooltip} />
    </div>
    <p className="text-lg font-display font-black leading-none text-slate-900">{value}</p>
    <p className="text-[10px] font-medium leading-snug text-slate-400">{hint}</p>
  </div>
);

export const RouteSummaryCard: React.FC<RouteSummaryCardProps> = ({
  route,
  confidenceScore,
  className = '',
}) => {
  const stopsLabel =
    route.chargingStops.length === 0
      ? 'None (direct)'
      : `${route.chargingStops.length}`;

  return (
    <section
      className={`rounded-[2rem] border border-slate-100 bg-slate-50/60 p-6 space-y-5 ${className}`}
      aria-label="Route summary"
    >
      {route.fallback && <FallbackRouteBanner />}

      <div className="space-y-1">
        <h3 className="text-[10px] font-black uppercase tracking-[0.2em] text-slate-400">
          Route Summary
        </h3>
        <p className="text-sm font-black text-slate-900 leading-tight">{route.name}</p>
      </div>

      <div className="grid grid-cols-2 gap-x-4 gap-y-5">
        <SummaryMetric
          label={ROUTE_METRICS.distance.label}
          value={route.distance}
          hint={ROUTE_METRICS.distance.hint}
          tooltip={ROUTE_METRICS.distance.tooltip}
        />
        <SummaryMetric
          label={ROUTE_METRICS.travelTime.label}
          value={route.time}
          hint={ROUTE_METRICS.travelTime.hint}
          tooltip={ROUTE_METRICS.travelTime.tooltip}
        />
        <SummaryMetric
          label={ROUTE_METRICS.chargingStops.label}
          value={stopsLabel}
          hint={ROUTE_METRICS.chargingStops.hint}
          tooltip={ROUTE_METRICS.chargingStops.tooltip}
        />
        <SummaryMetric
          label={ROUTE_METRICS.estimatedCost.label}
          value={route.cost}
          hint={ROUTE_METRICS.estimatedCost.hint}
          tooltip={ROUTE_METRICS.estimatedCost.tooltip}
        />
        <div className="col-span-2">
          <SummaryMetric
            label={ROUTE_METRICS.confidence.label}
            value={`${confidenceScore}%`}
            hint={ROUTE_METRICS.confidence.hint}
            tooltip={ROUTE_METRICS.confidence.tooltip}
          />
        </div>
      </div>
    </section>
  );
};
