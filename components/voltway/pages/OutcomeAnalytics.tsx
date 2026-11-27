import { useEffect, useState } from 'react';
import type { AnalyticsSummary } from '../../../lib/types';
import { api } from '../lib/api';

const metrics = [
  ['Travel time', 'actualTravelMinutes', 'predictedTravelMinutes', 'min'],
  ['Charging cost', 'actualChargingCost', 'predictedChargingCost', '₹'],
  ['Queue time', 'actualWaitMinutes', 'predictedWaitMinutes', 'min'],
] as const;

export function OutcomeAnalytics() {
  const [summary, setSummary] = useState<AnalyticsSummary>();
  const [error, setError] = useState(false);
  useEffect(() => {
    let mounted = true;
    api.getAnalytics().then(data => { if (mounted) setSummary(data); })
      .catch(() => { if (mounted) setError(true); });
    return () => { mounted = false; };
  }, []);
  return <section className="p-8 space-y-5">
    <h1 className="text-2xl font-bold">Trip outcomes</h1>
    {error ? <p role="alert">Trip outcome data is unavailable.</p> : !summary ? <p>Loading outcomes…</p> : <>
      <p>Mean absolute difference between the plan and reported results for recent completed trips.</p>
      <table className="w-full max-w-2xl text-left">
        <thead><tr><th>Metric</th><th>Paired observations</th><th>Mean absolute difference</th></tr></thead>
        <tbody>{metrics.map(([label, actual, predicted, unit]) => {
          const errors = summary.recentOutcomes.flatMap(row => {
            const value = row[actual];
            return row.completed && row.routeLabel !== 'Unknown route' && typeof value === 'number' && Number.isFinite(row[predicted])
              ? [Math.abs(value - row[predicted])] : [];
          });
          const mean = errors.length >= 2 ? errors.reduce((a, b) => a + b, 0) / errors.length : null;
          return <tr key={actual} className="border-t"><th className="py-3">{label}</th><td>{errors.length}</td>
            <td>{mean === null ? 'Insufficient data · needs 2 trips' : unit === '₹' ? `₹${mean.toFixed(2)}` : `${mean.toFixed(1)} min`}</td></tr>;
        })}</tbody>
      </table>
    </>}
  </section>;
}
