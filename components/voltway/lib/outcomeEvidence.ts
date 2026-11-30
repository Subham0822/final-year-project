import type { AnalyticsSummary } from '../../../lib/types';

export const outcomeMetrics = [
  { label: 'Travel time', key: 'travelMinutes', mean: 'travelMinutesMae', unit: 'min' },
  { label: 'Charging cost', key: 'chargingCost', mean: 'chargingCostMae', unit: '₹' },
  { label: 'Wait time', key: 'waitMinutes', mean: 'waitMinutesMae', unit: 'min' },
] as const;

// A missing count is unknown, never evidence of zero observations.
export function outcomeCells(summary: AnalyticsSummary, metric: typeof outcomeMetrics[number]) {
  const rawCount = summary.matchedOutcomeCounts?.[metric.key];
  const count = typeof rawCount === 'number' && Number.isInteger(rawCount) && rawCount >= 0 ? rawCount : null;
  const mean = summary.predictionAccuracy?.[metric.mean];
  const value = count === 0 ? 'No matched measurements'
    : count !== null && typeof mean === 'number' && Number.isFinite(mean) && mean >= 0
      ? metric.unit === '₹' ? `₹${mean.toFixed(2)}` : `${mean.toFixed(1)} min`
      : 'Unknown';
  return { count: count === null ? 'Unknown' : String(count), value };
}
