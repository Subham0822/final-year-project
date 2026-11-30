import type { CSSProperties, ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useTrip } from '../context/TripContext';
import { SourceChip } from '../components/SourceChip';
import { approximate, indiaTime, number, physicsNotice } from '../lib/resultPresentation';
import { batteryInsight, energyInsight } from '../lib/tripInsights';

function Value({ label, children }: { label: string; children: ReactNode }) {
  return <div><dt>{label}</dt><dd>{children}</dd></div>;
}
const percent = (value: number | null) => value === null ? 'Unknown' : `${number(value, 2)}%`;
const kwh = (value: number | null) => value === null ? 'Unknown' : `${number(value, 2)} kWh`;

export const Analysis = () => {
  const { routes, activeRoute, selectedRoute, isLoading, error } = useTrip();
  const route = activeRoute ?? selectedRoute;
  if (isLoading) return <section className="vp-options vi-page" aria-busy="true"><h1>Preparing trip insights</h1><p role="status">Waiting for the planner’s battery and energy estimates…</p><div className="vo-skeleton" aria-hidden="true"/></section>;
  if (error) return <section className="vp-options vi-page"><h1>Trip insights unavailable</h1><p className="vp-error" role="alert">{error}</p><Link className="vp-primary" to="/">Return to Trip Planner</Link></section>;
  if (!route || !routes.length) return <section className="vp-options vi-page"><h1>No trip to explain yet</h1><p>Choose a planned route to see its battery margin and energy range.</p><Link className="vp-primary" to="/results">Choose a route</Link><Link className="vi-text-link" to="/">Plan a trip</Link></section>;

  const battery = batteryInsight(route);
  const energy = energyInsight(route);
  const physics = physicsNotice(route);
  return <section className="vp-options vi-page" aria-labelledby="vi-title">
    <header className="vi-heading"><div><p className="vo-caption">TRIP INSIGHTS</p><h1 id="vi-title">Understand your battery margin</h1><p>{route.plan?.origin.label || 'Starting location Unknown'} → {route.plan?.destination.label || 'Destination Unknown'}</p><p className="vi-route-name">{route.name}</p></div><Link className="vp-secondary" to={`/route/${encodeURIComponent(route.id)}`}>View charging timeline</Link></header>
    {(route.planningMode === 'demo' || approximate(route)) && <div className={`vi-mode ${route.planningMode === 'demo' ? 'vo-amber' : ''}`} role="note">{route.planningMode === 'demo' && <p>Simulation · this is a planning scenario, not an observed trip.</p>}{approximate(route) && <p>Approximate road geometry · road access and detours are unverified.</p>}</div>}
    <div className={`vi-status ${route.feasible === false ? 'vi-infeasible' : ''}`} role="status"><strong>{battery.status}</strong><p>{route.feasible === false ? route.blockingGap?.detail || 'The planner did not find this route feasible. A displayed battery margin does not override that result.' : route.feasible === true ? 'This is the returned planning result, not a guarantee that the journey can be completed.' : 'The planner did not return a feasibility decision. These estimates do not establish that the route can be completed.'}</p></div>

    <div className="vi-grid">
      <section className="vo-panel vi-battery" aria-labelledby="vi-battery-title"><div className="vi-card-heading"><h2 id="vi-battery-title">Battery above your reserve</h2><SourceChip route={route} kind="energy"/></div>
        <dl className="vi-values"><Value label="Lowest modeled arrival charge">{percent(battery.lowest)}</Value><Value label="Reserve (your setting)">{percent(battery.reserve)}</Value><Value label="Margin above reserve">{battery.margin === null ? 'Unknown' : `${number(battery.margin, 2)} percentage points`}</Value></dl>
        <p className="vi-explanation">Margin is the lowest returned arrival charge minus your reserve. It describes the spare charge at the tightest arrival, including charging stops and the destination.</p>
        {battery.margin !== null && battery.margin < 0 && <p className="vi-caution">The displayed lowest arrival charge is below your reserve. Review the route before travelling.</p>}
        {(battery.lowest === null || battery.reserve === null) && <p className="vi-missing">To calculate the margin, this saved plan needs {battery.lowest === null && battery.reserve === null ? 'the returned lowest arrival charge and your saved reserve setting' : battery.lowest === null ? 'the returned lowest arrival charge' : 'your saved reserve setting'}. No value is substituted.</p>}
        <div className="vi-model-note"><strong>Modeled charge, not measured charge</strong><p>Arrival charge comes from the energy model and your planning inputs. It is not a reading from your vehicle’s battery.</p></div>
      </section>

      <aside className="vo-panel vi-guard" aria-labelledby="vi-guard-title"><h2 id="vi-guard-title">How the battery check works</h2><ol><li>For each driving leg, the planner uses the upper energy bound to calculate battery use.</li><li>It accounts for charging between legs, then checks arrival charge against your reserve.</li><li>The planner’s feasibility decision still applies. A positive margin cannot override an infeasible result.</li></ol><p className="vi-missing">{energy.allLegUpperBounds ? 'Upper energy bounds are present for all returned driving legs.' : 'Per-leg upper-bound details: Unknown or incomplete in this saved response. They cannot be reconstructed from the route total.'}</p><p>The reserve is a charge threshold; the energy range below is a consumption interval. They are different quantities.</p></aside>
    </div>

    <section className="vo-panel vi-energy" aria-labelledby="vi-energy-title"><div className="vi-card-heading"><div><h2 id="vi-energy-title">Energy use is a range</h2><p>Returned driving-energy estimate for the whole route</p></div><SourceChip route={route} kind="energy"/></div>
      <dl className="vi-values"><Value label="Lower bound">{kwh(energy.low)}</Value><Value label="Central estimate">{kwh(energy.point)}</Value><Value label="Upper bound">{kwh(energy.high)}</Value></dl>
      {energy.consistent && energy.marker !== null && <div className="vi-range" aria-hidden="true" style={{'--vi-point':`${energy.marker}%`} as CSSProperties}><span className="vi-range-point"/></div>}
      {energy.consistent && energy.marker === null && <p className="vi-missing">The returned bounds are equal. This does not mean the energy use is certain.</p>}
      {energy.missing.length > 0 && <p className="vi-missing">Energy range incomplete: {energy.missing.join(', ')} Unknown. The page does not invent a range.</p>}
      {!energy.consistent && energy.missing.length === 0 && <p className="vi-caution">The returned bounds do not bracket the central estimate. The range graphic is unavailable; review this response before using it.</p>}
      <p className="vi-explanation">The central estimate is the modeled driving consumption. The bounds show the planner’s allowance for variation. They do not give the probability of completing the trip, and actual consumption can fall outside them.</p>
      <p>These are driving-energy figures, not metered electricity bought at a charger. Charging losses and billing can make those amounts differ.</p>
      <details className="vi-disclosure"><summary>Energy source and range limits</summary><SourceChip route={route} kind="energy"/>{physics && <p>{physics}</p>}<p>Each leg’s source contributes to the route label. A mixed label means different legs use different sources. Physics estimates and synthetic-trained models do not establish measured road performance.</p><p>The backend adds the leg bounds for the route interval. A whole-route range is not a jointly calibrated probability interval. Missing source information stays Unknown; published road-test energy is kept on the Model evidence page.</p><p>Estimate timestamp (India time): {indiaTime(route.energyEstimateKwh?.as_of ?? undefined)}</p></details>
    </section>

    <section className="vi-bottom" aria-label="Planning inputs and limits"><div className="vo-panel"><h2>Road inputs also matter</h2><SourceChip route={route} kind="road"/><p>Road distance and driving time feed the energy calculation. Approximate geometry, changes in driving conditions and vehicle assumptions limit what the plan can tell you.</p><Link className="vi-text-link" to="/outcomes">See model evidence and its limits →</Link></div><div className="vo-panel"><h2>Before setting out</h2><p>Check the usable battery and reserve inputs in your plan, then confirm charger access, compatibility and live availability. A battery estimate does not establish that a charger will be available.</p><Link className="vi-text-link" to="/results">Compare returned route options →</Link></div></section>
  </section>;
};
