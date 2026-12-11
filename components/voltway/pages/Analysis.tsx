import type { CSSProperties, ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useTrip } from '../context/TripContext';
import { number } from '../lib/resultPresentation';
import { batteryInsight, energyInsight } from '../lib/tripInsights';

function Value({ label, children }: { label: string; children: ReactNode }) {
  return <div><dt>{label}</dt><dd>{children}</dd></div>;
}
const percent = (value: number | null) => value === null ? 'Unknown' : `${number(value, 2)}%`;
const kwh = (value: number | null) => value === null ? 'Unknown' : `${number(value, 2)} kWh`;

export const Analysis = () => {
  const { routes, activeRoute, selectedRoute, isLoading, error } = useTrip();
  const route = activeRoute ?? selectedRoute;
  if (isLoading) return <section className="vp-options vi-page" aria-busy="true"><h1>Preparing trip insights</h1><p role="status">Checking battery and energy estimates…</p><div className="vo-skeleton" aria-hidden="true"/></section>;
  if (error) return <section className="vp-options vi-page"><h1>Trip insights unavailable</h1><p className="vp-error" role="alert">{error}</p><Link className="vp-primary" to="/">Return to Trip Planner</Link></section>;
  if (!route || !routes.length) return <section className="vp-options vi-page"><h1>No trip to show yet</h1><p>Choose a route to see its battery and energy estimates.</p><Link className="vp-primary" to="/results">Choose a route</Link><Link className="vi-text-link" to="/">Plan a trip</Link></section>;

  const battery = batteryInsight(route);
  const energy = energyInsight(route);
  return <section className="vp-options vi-page" aria-labelledby="vi-title">
    <header className="vi-heading"><div><p className="vo-caption">TRIP INSIGHTS</p><h1 id="vi-title">Your trip at a glance</h1><p>{route.plan?.origin.label || 'Starting location Unknown'} → {route.plan?.destination.label || 'Destination Unknown'}</p><p className="vi-route-name">{route.name}</p></div><Link className="vp-secondary" to={`/route/${encodeURIComponent(route.id)}`}>See charging stops</Link></header>
    <div className={`vi-status ${route.feasible === false ? 'vi-infeasible' : ''}`} role="status"><strong>{route.feasible === true ? 'This route meets the planned battery reserve' : route.feasible === false ? 'This route does not meet the planned battery reserve' : 'Battery check unavailable'}</strong>{route.feasible === false && <p>{route.blockingGap?.detail || 'The route does not keep enough battery in reserve.'}</p>}</div>

    <div className="vi-grid">
      <section className="vo-panel vi-battery" aria-labelledby="vi-battery-title"><div className="vi-card-heading"><h2 id="vi-battery-title">How much battery is left?</h2></div>
        <dl className="vi-values"><Value label="Lowest charge on the trip">{percent(battery.lowest)}</Value><Value label="Battery kept in reserve">{percent(battery.reserve)}</Value><Value label="Battery above reserve">{percent(battery.margin)}</Value></dl>
        <p className="vi-explanation">The lowest charge could be at a charging stop or at your destination. Extra charge is the amount above the reserve you set.</p>
        {battery.margin !== null && battery.margin < 0 && <p className="vi-caution">The lowest estimated charge falls below your reserve.</p>}
        {(battery.lowest === null || battery.reserve === null) && <p className="vi-missing">The extra charge cannot be shown because {battery.lowest === null && battery.reserve === null ? 'the lowest charge and reserve are missing' : battery.lowest === null ? 'the lowest charge is missing' : 'the reserve is missing'}.</p>}
      </section>

      <aside className="vo-panel vi-guard" aria-labelledby="vi-guard-title"><h2 id="vi-guard-title">What does this mean?</h2><p>The planner checks every drive between stops and keeps your chosen reserve after each one.</p><p>The extra charge shown here comes from the lowest estimated battery level. It does not replace the planner’s route check.</p><details className="vi-disclosure"><summary>How is the battery checked?</summary><p>The planner uses the higher energy estimate for each road leg, accounts for charging stops, then checks the arrival battery against your reserve.</p><p>{energy.allLegUpperBounds ? 'The saved route includes that higher estimate for every leg.' : 'The saved route is missing some leg estimates, so this page cannot show the full calculation.'}</p></details></aside>
    </div>

    <section className="vo-panel vi-energy" aria-labelledby="vi-energy-title"><div className="vi-card-heading"><div><h2 id="vi-energy-title">Estimated energy use</h2><p>Battery energy used while driving the full route</p></div></div>
      <dl className="vi-values"><Value label="Lower estimate">{kwh(energy.low)}</Value><Value label="Model estimate">{kwh(energy.point)}</Value><Value label="Higher estimate">{kwh(energy.high)}</Value></dl>
      {energy.consistent && energy.marker !== null && <div className="vi-range" aria-hidden="true" style={{'--vi-point':`${energy.marker}%`} as CSSProperties}><span className="vi-range-point"/></div>}
      {energy.consistent && energy.marker === null && <p className="vi-missing">The lower and higher estimates are the same in this result.</p>}
      {energy.missing.length > 0 && <p className="vi-missing">Some energy estimates are missing: {energy.missing.join(', ')}.</p>}
      {!energy.consistent && energy.missing.length === 0 && <p className="vi-caution">The energy estimates do not form a valid range, so the graphic is hidden.</p>}
      <p className="vi-explanation">These are predictions for the whole route, not measured energy from a completed trip.</p>
    </section>

    <section className="vi-bottom" aria-label="More trip details"><div className="vo-panel"><h2>Model test results</h2><Link className="vi-text-link" to="/outcomes">See how the models did →</Link></div><div className="vo-panel"><h2>Other routes</h2><Link className="vi-text-link" to="/results">Compare routes →</Link></div></section>
  </section>;
};
