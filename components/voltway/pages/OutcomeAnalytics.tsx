import { useEffect, useState } from 'react';
import type { AnalyticsSummary } from '../../../lib/types';
import { api } from '../lib/api';

const metrics = [
  ['Travel time', 'travelMinutes', 'travelMinutesMae', 'min'],
  ['Charging cost', 'chargingCost', 'chargingCostMae', '₹'],
  ['Queue time', 'waitMinutes', 'waitMinutesMae', 'min'],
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
      <p>Mean absolute difference between the plan and self-reported results for opted-in, completed trips in India.</p>
      <table className="w-full max-w-2xl text-left">
        <thead><tr><th>Metric</th><th>Paired observations</th><th>Mean absolute difference</th></tr></thead>
        <tbody>{metrics.map(([label, metric, accuracy, unit]) => {
          const count = summary.matchedOutcomeCounts?.[metric] ?? 0;
          const mean = count ? summary.predictionAccuracy[accuracy] : null;
          return <tr key={metric} className="border-t"><th className="py-3">{label}</th><td>{count}</td>
            <td>{mean === null ? 'No matched measurements' : unit === '₹' ? `₹${mean.toFixed(2)}` : `${mean.toFixed(1)} min`}</td></tr>;
        })}</tbody>
      </table>
    </>}
  </section>;
}
