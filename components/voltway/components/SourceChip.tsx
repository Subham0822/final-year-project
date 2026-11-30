import React from 'react';
import type { Route } from '../types';
import { provenance } from '../lib/resultPresentation';
export function SourceChip({ route, kind }: {
    route: Route;
    kind: 'road' | 'energy' | 'price' | 'wait';
}) {
    const source = provenance(route, kind);
    return <details className={`vo-chip ${source.label.includes('simulated') ? 'vo-chip-amber' : ''}`}>
  <summary aria-label={`${kind}: ${source.label}. Show source details`}>{kind}: {source.label}</summary>
  <div className="vo-tooltip"><p>{source.tooltip}</p>
   {kind === 'energy' && route.prediction && <p>Prediction basis: {route.prediction.basis}{route.prediction.basis === 'simulation_bundle' && <>; energy basis: {route.prediction.energyBasis}{route.prediction.energyModel && <>; energy model: {route.prediction.energyModel}</>}</>}</p>}
   {kind === 'price' && route.chargingStops.map((s, i) => s.costBasis === 'posted_quote' && s.postedQuote ? <p key={i}>Stop {i + 1}: {/^https?:\/\//i.test(s.postedQuote.sourceUrl) ? <a href={s.postedQuote.sourceUrl} target="_blank" rel="noreferrer">{s.postedQuote.sourceUrl}</a> : 'Source URL Unknown'}<br />Effective: {s.postedQuote.effectiveFrom || 'Unknown'}<br />Valid until: {s.postedQuote.validUntil || 'Unknown'}</p> : null)}
  </div>
 </details>;
}
