import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import type { AnalyticsSummary } from '../../../lib/types';
import simulated from '../../../reports/simulated-model-comparison.json';
import published from '../lib/publishedEvidence.json';
import { outcomeCells, outcomeMetrics } from '../lib/outcomeEvidence';
import { api } from '../lib/api';
import { useTrip } from '../context/TripContext';

function estimate(value: number | null | undefined, unit: string) {
  return typeof value === 'number' && Number.isFinite(value) ? `${value.toFixed(2)} ${unit}` : 'Unavailable';
}

function CurrentRouteComparison() {
  const { routes, activeRoute } = useTrip();
  const [routeId, setRouteId] = useState<string | null>(null);
  const route = routes.find(item => item.id === routeId) || activeRoute;
  const comparison = route?.modelComparison;
  const rows = route ? [
    { label: 'Current planner', energy: route.energyEstimateKwh?.value, drive: route.totalDriveMinutes, note: route.energyEstimateKwh?.source || 'Planner output' },
    { label: 'Planner physics floor', energy: comparison?.physicsEnergyKwh, drive: comparison?.providerDriveMinutes, note: 'Conservative leg energy floor; provider ETA' },
    { label: 'Regional ridge', energy: comparison?.regionalRidgeEnergyKwh, drive: comparison?.ridgeDriveMinutes, note: 'Synthetic-trained regression' },
    { label: 'Boosted hybrid', energy: comparison?.hybridResidualEnergyKwh, drive: comparison?.ridgeDriveMinutes, note: 'Synthetic-trained gradient boosted residual; ridge ETA' },
  ] : [];
  return <section id="current-route-evidence" className="vp-panel" aria-labelledby="current-route-title">
    <div className="vp-evidence-heading"><div><h2 id="current-route-title">Predictions for your route options</h2><p>Same selected road legs · energy and driving time</p></div><EvidenceChip label="predictions, not outcomes" simulated>These values are estimates calculated before a trip. A difference between predictions does not tell us which one was accurate; that needs an observed result from the same trip.</EvidenceChip></div>
    {!route ? <div className="vp-evidence-empty"><h3>No calculated routes in this session</h3><p>Plan a trip first to compare the available model outputs for each returned route.</p><Link to="/">Open Trip Planner →</Link></div> : <>
      <div className="vp-route-picker" role="group" aria-label="Choose a route to compare">{routes.map((item, index) => <button key={item.id} type="button" aria-pressed={item.id === route.id} onClick={() => setRouteId(item.id)}>Route {index + 1}: {item.name}</button>)}</div>
      <p className="vp-evidence-note">{route.plan?.origin.label || 'Origin'} → {route.plan?.destination.label || 'destination'} · {route.distanceKm.toFixed(1)} km · {route.chargingStops.length} charging stops. The table compares driving estimates; charging and waiting time are separate.</p>
      <div className="vp-evidence-scroll" role="region" aria-label="Current route model predictions" tabIndex={0}><table><caption>Unavailable means this route was outside a pinned model’s supported inputs, its artifact was not active, or the model could not finish. The planner’s estimate remains the operational value.</caption><thead><tr><th scope="col">Model</th><th scope="col">Driving energy</th><th scope="col">Driving time</th><th scope="col">Basis</th></tr></thead><tbody>{rows.map(row => <tr key={row.label}><th scope="row">{row.label}</th><td>{estimate(row.energy, 'kWh')}</td><td>{estimate(row.drive, 'min')}</td><td>{row.note}</td></tr>)}</tbody></table></div>
      {!comparison && <p className="vp-evidence-note">Side-by-side estimates are unavailable for this route. Normal planning may run without the optional synthetic model bundle; unsupported road or vehicle inputs also stay unavailable.</p>}
      {comparison?.hybridResidualEnergyKwh == null && comparison && <p className="vp-evidence-note">The boosted hybrid is unavailable for this route. It is an experimental simulation model; its prediction never replaces the normal planner output.</p>}
      <p className="vp-evidence-note">These models do not independently recalculate charger choices or the route ranking. Battery reserve checks still use the planner’s conservative energy bound.</p>
    </>}
  </section>;
}

function EvidenceChip({ label, children, simulated: isSimulated = false }: { label: string; children: React.ReactNode; simulated?: boolean }) {
  return <details className={`vp-evidence-chip ${isSimulated ? 'is-simulated' : ''}`}><summary>{label}<span aria-hidden="true"> ⓘ</span></summary><p>{children}</p></details>;
}

export function OutcomeAnalytics() {
  const [summary, setSummary] = useState<AnalyticsSummary>();
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let mounted = true;
    setError(false); setSummary(undefined);
    api.getAnalytics().then(data => { if (mounted) setSummary(data); })
      .catch(() => { if (mounted) setError(true); });
    return () => { mounted = false; };
  }, [attempt]);
  const harrier = published.referenceTrips[0];
  const sierra = published.referenceTrips[1];
  const noMatches = summary && outcomeMetrics.every(metric => outcomeCells(summary, metric).count === '0');

  return <section className="vp-planner vp-evidence" aria-labelledby="evidence-title">
    <div className="vp-page-heading"><span className="vp-evidence-eyebrow">TRIP OUTCOMES</span><h1 id="evidence-title">Why these models?</h1><p>Compare predictions for each route, then judge the model choices against held-out evidence.</p></div>
    <nav className="vp-evidence-nav" aria-label="Evidence sections"><a href="#current-route-evidence">Your routes</a><a href="#simulated-evidence">Model benchmark</a><a href="#published-evidence">Published road tests</a><a href="#trip-evidence">Trip observations</a></nav>
    <CurrentRouteComparison/>

    <section id="simulated-evidence" className="vp-panel" aria-labelledby="simulated-title">
      <div className="vp-evidence-heading"><div><h2 id="simulated-title">Which energy model did better?</h2><p>Archived evaluation · independent synthetic holdout</p></div><EvidenceChip label="simulated" simulated>All figures in this table come from the stored simulated model comparison. They are not measured trip results or evidence that this model served your current route.</EvidenceChip></div>
      <p className="vp-evidence-verdict">On this synthetic holdout, regional ridge had lower energy error ({simulated.models.regional_ridge.energyMaeKwh.toFixed(2)} vs {simulated.models.hybrid_residual.energyMaeKwh.toFixed(2)} kWh MAE). The boosted hybrid covered more generated energy targets with wider intervals ({(simulated.models.hybrid_residual.energyIntervalCoverage * 100).toFixed(1)}% vs {(simulated.models.regional_ridge.energyIntervalCoverage * 100).toFixed(1)}%). Neither has measured Indian-trip accuracy.</p>
      <div className="vp-evidence-facts"><span><strong>{simulated.holdoutRows.toLocaleString('en-IN')}</strong> simulated rows</span><span><strong>{simulated.reserveSocPercent}%</strong> reserve setting</span><span>Holdout seed <code>{simulated.holdoutSeed}</code></span></div>
      <div className="vp-evidence-scroll" tabIndex={0} role="region" aria-label="Simulated comparison table, scroll horizontally"><table><caption>All values are simulated. MAE is mean absolute difference from the generated target; lower is better. Coverage is the share of synthetic targets inside the returned energy interval.</caption><thead><tr><th scope="col">Model</th><th scope="col">Energy MAE<br/>(kWh)</th><th scope="col">Drive MAE<br/>(min)</th><th scope="col">Energy interval<br/>coverage</th><th scope="col">Mean interval<br/>width (kWh)</th><th scope="col">Reserve misses /<br/>predicted feasible</th><th scope="col">Fallbacks</th></tr></thead><tbody>{(['physics', 'regional_ridge', 'hybrid_residual'] as const).map(key => {
        const model = simulated.models[key];
        return <tr key={key}><th scope="row">{{physics:'Physics',regional_ridge:'Regional ridge',hybrid_residual:'Hybrid residual'}[key]}</th><td>{model.energyMaeKwh.toFixed(3)}</td><td>{model.driveMaeMinutes.toFixed(3)}</td><td>{(model.energyIntervalCoverage * 100).toFixed(1)}%</td><td>{model.energyIntervalMeanWidthKwh.toFixed(3)}</td><td>{model.reserveMisses} / {model.predictedFeasible}</td><td>{model.fallbackCount}</td></tr>;
      })}</tbody></table></div>
      <p className="vp-evidence-note">Hybrid uses regional ridge drive time. A wider interval can cover more targets; coverage alone does not establish better point estimates or safe real-world arrival charge.</p>
      <details className="vp-evidence-disclosure"><summary>What happened when we tried boosting and a neural network?</summary><p>A separate frozen corridor simulation compared a provider ETA and nominal energy baseline with histogram gradient boosting and a two-layer MLP. On its validation split, boosting improved drive MAE from 10.39 to 6.76 min and energy MAE from 2.61 to 0.90 kWh; the MLP reached 9.45 min and 1.06 kWh. For simulated charger availability, boosting improved Brier score from 0.212 to 0.186. These numbers come from a different synthetic cohort and cannot be compared directly with the holdout table above. They show that advanced models sometimes help; complexity alone is not a reason to reject them. <a href="/evidence/ml-phase-model-cards.md" download>Read the model cards</a>.</p></details>
      <details className="vp-evidence-disclosure"><summary>Evaluation method and earlier corrections</summary><p>{simulated.split}. {simulated.priorAudit} The hybrid point estimate keeps a planning physics floor; upper bounds keep at least a 10% margin. The floor is not a statistical lower bound. Reserve misses count synthetic cases predicted feasible using the upper energy bound but falling below the reserve under the generated energy target.</p></details>
      <div className="vp-evidence-links"><a href="/evidence/simulated-model-comparison.json" download>Download evaluation data (JSON)</a><a href="/evidence/simulated-model-comparison.md" download>Read stored report (Markdown)</a></div>
    </section>

    <section id="published-evidence" className="vp-panel" aria-labelledby="published-title">
      <div className="vp-evidence-heading"><div><h2 id="published-title">Comparison against published road tests</h2><p>Published figures (not our measurements)</p></div><EvidenceChip label="published figures">Road-test values are attributed to their publishers. Model estimates are stored scenario calculations from the project report, not measurements of those drives.</EvidenceChip></div>
      <div className="vp-road-evidence"><EvidenceChip label="simulated model scenarios" simulated>Physics is a scenario calculation. Ridge and hybrid were trained on synthetic data. These stored estimates are not measurements or predictions using the full recorded conditions of this drive.</EvidenceChip><h3>Tata Harrier EV · Mumbai–Pune–Mumbai</h3><a href={harrier.source_url} target="_blank" rel="noreferrer">Autocar India · 4 October 2025 ↗</a><p>409 km · 93% battery used · 167 Wh/km · 5.89 km/kWh</p><p className="vp-evidence-note">Published energy basis: 167 Wh/km × 409 km = 68.303 kWh (shown as 68.30). The reported 5.89 km/kWh implies a different consumption; the report uses 167 Wh/km and leaves that discrepancy unresolved.</p>
        <div className="vp-evidence-scroll" tabIndex={0} role="region" aria-label="Harrier comparison table, scroll horizontally"><table><caption>Stored model scenarios compared with published energy. Differences are copied from the report’s unrounded calculations.</caption><thead><tr><th scope="col">Model scenario</th><th scope="col">Estimate<br/>(kWh)</th><th scope="col">Published basis<br/>(kWh)</th><th scope="col">Absolute difference<br/>(kWh)</th><th scope="col">Difference<br/>(%)</th></tr></thead><tbody>{published.models.map(row => <tr key={row.model}><th scope="row">{row.model}</th><td>{row.estimateKwh.toFixed(2)}</td><td>{row.publishedKwh.toFixed(2)}</td><td>{row.differenceKwh.toFixed(2)}</td><td>{row.differencePercent.toFixed(1)}%</td></tr>)}</tbody></table></div>
        <details className="vp-evidence-disclosure"><summary>Scenario assumptions and missing test conditions</summary><p>Fixed scenario: 80 km/h average, 150 kg payload (75 kg for each of two occupants), 30°C ambient, 0.8 kW HVAC, 10:00 India time on a weekday, dry road. These are model inputs, not measured test conditions.</p><p>Published conditions: two occupants, light luggage, Normal mode, AC 24°C Econ, 100 km/h expressway cruise, varying traffic and regeneration, no charging. Actual payload, full speed profile, ambient temperature and HVAC power are unknown. Usable battery capacity is unpublished. Ridge and hybrid are trained on synthetic scenarios; ridge uses the generic custom-CCS2 path with a sourced consumption proxy, not training on this Tata variant.</p></details>
      </div>
      <div className="vp-road-evidence vp-evidence-empty"><div className="vp-evidence-heading"><h3>Tata Sierra.ev · comparison unavailable</h3><EvidenceChip label="energy unknown">Battery percentage cannot be converted to energy without usable battery capacity. No energy comparison is calculated.</EvidenceChip></div><a href={sierra.source_url} target="_blank" rel="noreferrer">Team-BHP · 12 July 2026 ↗</a><p>Approximately 175 km · 43% battery used. First-drive impressions, with hard acceleration, braking and extended idling.</p><p>Needed to compare: published total energy (kWh), direct Wh/km or km/kWh, or manufacturer usable battery capacity paired with battery use. Route and detailed operating conditions are also missing.</p></div>
      <div className="vp-evidence-links"><a href="/evidence/published-road-tests.md" download>Read comparison report (Markdown)</a><a href="/evidence/reference-trips.csv" download>Download source records (CSV)</a></div>
    </section>

    <section id="trip-evidence" className="vp-panel" aria-labelledby="trip-title" aria-busy={!summary && !error}>
      <div className="vp-evidence-heading"><div><h2 id="trip-title">Trip observations</h2><p>Live aggregate from opted-in, completed trips in India</p></div><EvidenceChip label="self-reported observations">The analytics API counts matched fields from eligible, consented measured-source journeys paired with saved plans. These are self-reported values, not independently instrumented measurements.</EvidenceChip></div>
      {error ? <div role="alert" className="vp-evidence-empty"><h3>Trip observations could not be loaded</h3><p>The analytics request failed. The archived evidence above is still available.</p><button className="vp-secondary" onClick={() => setAttempt(value => value + 1)}>Retry observations</button></div> : !summary ? <p role="status">Loading trip observations…</p> : <>
        {noMatches && <div className="vp-evidence-empty"><h3>No matched trip measurements yet</h3><p>Needed: consented, completed measured-source journeys, matched to saved pre-departure plans, with travel time, billed charging cost or wait observations. The 20-trip pilot was cancelled before participant trips; its protocol was not executed.</p></div>}
        <div className="vp-evidence-scroll" tabIndex={0} role="region" aria-label="Trip observations table, scroll horizontally"><table><caption>Each metric uses its own paired observation count. Missing data stays Unknown.</caption><thead><tr><th scope="col">Metric</th><th scope="col">Paired observations</th><th scope="col">Mean absolute difference</th></tr></thead><tbody>{outcomeMetrics.map(metric => { const cells = outcomeCells(summary, metric); return <tr key={metric.key}><th scope="row">{metric.label}</th><td>{cells.count}</td><td>{cells.value}</td></tr>; })}</tbody></table></div>
        <button className="vp-secondary" onClick={() => setAttempt(value => value + 1)}>Refresh observations</button>
      </>}
    </section>
    <aside className="vp-evidence-limits" aria-labelledby="limits-title"><h2 id="limits-title">Limits of this evidence</h2><p>Synthetic results do not establish road performance, live wait or charging price. Two source drives with partial conditions cannot support general model claims; one energy comparison is skipped. No pooled road-test average is calculated, and the models were not retrained or tuned to these published tests.</p><p>Archived comparisons do not identify the model used for your current trip. Check the source chips on that route.</p></aside>
  </section>;
}
