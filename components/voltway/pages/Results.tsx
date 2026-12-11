import React, { useState, useRef, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useTrip } from '../context/TripContext';
import type { Route } from '../types';
import { api } from '../lib/api';
import { SourceChip } from '../components/SourceChip';
import { RouteBatteryChart } from '../components/RouteBatteryChart';
import { OptionsMap } from '../components/OptionsMap';
import { DATA_SOURCES } from '../lib/dataSources';
import { comparisonMetrics, driveAndCharge, known, minutes, number, preference, totalWithWait } from '../lib/resultPresentation';
function Metric({ label, value, route, kind }: {
    label: string;
    value: React.ReactNode;
    route: Route;
    kind?: 'road' | 'energy' | 'price' | 'wait';
}) {
    return <div className="vo-metric"><dt>{label}</dt><dd>{value}</dd>{kind && <SourceChip route={route} kind={kind}/>}</div>;
}
export const Results = () => {
    const { routes, activeRoute, isLoading, error, hasSearched, setSelectedRouteId, recommendationId, routeExplanation } = useTrip();
    const navigate = useNavigate();
    const [view, setView] = useState<'list' | 'map'>('list');
    const [comparing, setComparing] = useState(false);
    const compareButton = useRef<HTMLButtonElement>(null);
    const compareHeading = useRef<HTMLHeadingElement>(null);
    useEffect(() => { if (comparing) { compareHeading.current?.focus({ preventScroll: true }); compareHeading.current?.scrollIntoView({ block: 'center' }); } }, [comparing]);
    const closeComparison = () => { setComparing(false); compareButton.current?.focus(); };
    const route = activeRoute;
    const feasible = routes.filter(r => r.feasible === true);
    const open = (r: Route) => { setSelectedRouteId(r.id); if (r.feasible === true)
        void api.submitSelectionFeedback(r.recommendationId || recommendationId || undefined, r.id).catch(() => { }); navigate(`/route/${r.id}`); };
    if (isLoading)
        return <div className="vp-options" aria-busy="true"><h1>Finding route options</h1><p role="status">The planner is finding routes. Please wait.</p><div className="vo-skeleton" aria-hidden="true"/><div className="vo-skeleton" aria-hidden="true"/></div>;
    if (error)
        return <div className="vp-options"><h1>Routes could not be loaded</h1><div className="vp-error" role="alert"><p>{error}</p></div><Link className="vp-primary" to="/">Return to Trip Planner</Link></div>;
    if (!route || !routes.length)
        return <div className="vp-options"><h1>{hasSearched ? 'No routes found' : 'Plan a trip to see route options'}</h1><p>{hasSearched ? 'Try different locations or raise the starting battery.' : 'Choose your cities in Trip Planner.'}</p><Link className="vp-primary" to="/">Open Trip Planner</Link></div>;
    const rank = routes.findIndex(r => r.id === route.id) + 1;
    const timeBand = route.roadProvenance?.etaBasis === 'time_band_assumption_v1' || route.roadLegs?.some(l => l.provenance?.etaBasis === 'time_band_assumption_v1');
    return <div className="vp-options">
 <div className="vo-title"><div><h1>Route Options</h1><p>{route.plan?.origin.label || 'Starting location'} → {route.plan?.destination.label || 'Destination'}</p></div><div className="vo-title-actions">{routes.length > 1 && <button ref={compareButton} className="vp-secondary" aria-expanded={comparing} aria-controls="route-comparison" onClick={() => comparing ? closeComparison() : setComparing(true)}>{comparing ? "Close comparison" : "Compare routes"}</button>}<Link to="/" className="vp-secondary">Edit trip</Link></div></div>
 {routeExplanation?.routeId && routes.some(r => r.id === routeExplanation.routeId) &&
 <section className="vo-panel" aria-label="Why the recommended route was selected"><h2>Why this route?</h2>
 <p>{routeExplanation.summary}</p>
 <div className="vo-comparison-scroll" role="region" aria-label="Route estimates used for this comparison" tabIndex={0}>
 <table><thead><tr><th scope="col">Route</th><th scope="col">Total time</th><th scope="col">Charging cost</th><th scope="col">Wait</th><th scope="col">Driving energy</th><th scope="col">Stops</th></tr></thead>
 <tbody>{routes.map((candidate, index) => candidate.feasible === true && <tr key={candidate.id}>
 <th scope="row">Route {index + 1} · {candidate.name}</th>
 <td>{known(totalWithWait(candidate)) ? minutes(totalWithWait(candidate)) : 'Unknown'}</td>
 <td>{known(candidate.chargingCost) ? `₹${number(candidate.chargingCost, 2)}` : 'Unknown'}</td>
 <td>{known(candidate.waitMinutes) ? `${number(candidate.waitMinutes)} min` : 'Unknown'}</td>
 <td>{known(candidate.energyEstimateKwh?.value) ? `${number(candidate.energyEstimateKwh?.value, 2)} kWh` : 'Unknown'}</td>
 <td>{candidate.chargingStops.length}</td></tr>)}</tbody></table></div>
 <small>{routeExplanation.source === 'gemini_route_comparison' ? 'Gemini compared the returned routes; the app checked the comparison facts.' : 'Route comparison generated from the returned routes.'}</small></section>}
 {!feasible.length && <section className="vp-error" role="alert"><h2>{routes.every(r => r.feasible === false) ? 'No feasible route' : 'Route feasibility is unknown'}</h2><p>{route.blockingGap?.detail || 'The planner did not return a feasible route for these inputs.'}</p><p>Raise the starting battery or change the trip, then plan again.</p><Link to="/">Change trip settings</Link></section>}
 <div className="vo-view-switch" role="group" aria-label="Results view"><button aria-pressed={view === 'list'} onClick={() => setView('list')}>List</button><button aria-pressed={view === 'map'} onClick={() => setView('map')}>Map</button></div>
 {comparing && routes.length > 1 && <section id="route-comparison" className="vo-panel vo-comparison" aria-labelledby="comparison-heading">
 <div className="vo-card-heading"><h2 id="comparison-heading" ref={compareHeading} tabIndex={-1}>Compare {routes.length} routes</h2><button className="vp-secondary" onClick={closeComparison}>Close</button></div>
 <p id="comparison-help">All returned options, in planner rank order. Scroll across to compare. Unknown values are unavailable for this plan.</p>
 <div className="vo-comparison-scroll" role="region" aria-label="Route comparison table" aria-describedby="comparison-help" tabIndex={0}>
 <table><caption className="sr-only">Returned route estimates and sources</caption><thead><tr><th scope="col">Metric</th>{routes.map((r, i) => <th scope="col" key={r.id}>Ranked {i + 1} of {routes.length}<span>{r.name}</span>{r.id === route.id && <span>Selected route</span>}{r.planningMode === 'demo' && <span className="vo-amber">Simulation</span>}</th>)}</tr></thead>
 <tbody>{comparisonMetrics(routes[0]).map((metric, row) => <tr key={metric.label}><th scope="row">{metric.label}</th>{routes.map(r => {const cell = comparisonMetrics(r)[row];return <td key={r.id}>{cell.value}{cell.kind && <SourceChip route={r} kind={cell.kind}/>}</td>;})}</tr>)}
 <tr><th scope="row">Stop-by-stop plan</th>{routes.map((r,i) => <td key={r.id}><button className="vp-secondary" onClick={() => open(r)} aria-label={`View details for ${r.name}, ranked ${i + 1}`}>View details</button></td>)}</tr></tbody></table></div></section>}
 <div className={`vo-layout vo-view-${view}`}>
 <div className="vo-list">
 <article className="vo-panel vo-hero">
 <div className="vo-card-heading"><h2>{route.routeCategory === 'recommended' ? 'Recommended route' : 'Selected route'}</h2><span>Ranked {rank} of {routes.length} · {preference(route)}</span></div>
 {feasible.length > 0 && route.feasible === false && <p className="vp-error">This option is infeasible. {route.blockingGap?.detail}</p>}
 <div className="vo-duration"><span>{minutes(totalWithWait(route) ?? driveAndCharge(route))}</span><p>{known(totalWithWait(route)) ? 'Estimated total · includes wait' : 'Drive + charging · excludes unknown wait'}</p><SourceChip route={route} kind="road"/></div>
 <dl className="vo-metrics">
 <Metric label="Distance" value={known(route.distanceKm) ? number(route.distanceKm, 2) + ' km' : 'Unknown'} route={route} kind="road"/>
 <Metric label="Charging stops" value={route.chargingStops.length} route={route}/>
 <Metric label="Lowest arrival charge" value={known(route.minimumArrivalSoc) ? number(route.minimumArrivalSoc) + '%' : 'Unknown'} route={route} kind="energy"/>
 <Metric label="Charging cost" value={known(route.chargingCost) ? '₹' + number(route.chargingCost, 2) : 'Unknown'} route={route} kind="price"/>
 <Metric label="Wait" value={known(route.waitMinutes) ? number(route.waitMinutes) + ' min' : 'Unknown'} route={route} kind="wait"/>
 </dl>
 <RouteBatteryChart route={route}/>
 <div className="vo-energy"><span>Energy: {known(route.energyEstimateKwh?.value) ? number(route.energyEstimateKwh?.value) + ' kWh' : 'Unknown'}{known(route.energyEstimateKwh?.low) && known(route.energyEstimateKwh?.high) ? ` (range ${number(route.energyEstimateKwh?.low)}–${number(route.energyEstimateKwh?.high)} kWh)` : ''}</span><SourceChip route={route} kind="energy"/></div>
 <details className="vo-estimated"><summary>How this was estimated</summary><dl><div><dt>Provider’s estimate</dt><dd>{known(route.providerDriveMinutes) ? number(route.providerDriveMinutes) + ' min' : 'Unknown'}</dd></div><div><dt>Planned driving time</dt><dd>{known(route.totalDriveMinutes) ? number(route.totalDriveMinutes) + ' min' : 'Unknown'}</dd></div></dl>
 {timeBand && <p>Departure-hour traffic adjustment is applied to the provider’s route time.</p>}
 <p>Energy bounds are shown with the energy estimate above. The reserve is shown under “Battery values and reserve” as your setting.</p></details>
 <button className="vp-primary vo-details" onClick={() => open(route)}>View stop-by-stop details</button>
 </article>
 {routes.length > 1 && <section aria-label="Other routes"><h2 className="vo-other-heading">Other routes</h2>{routes.filter(r => r.id !== route.id).map(r => <article className="vo-panel vo-route-row" key={r.id}>
 <div><h3>{r.name}</h3><p className="vo-caption">Ranked {routes.findIndex(x => x.id === r.id) + 1} of {routes.length} · {preference(r)}</p></div>
 <dl><div><dt>Estimated total</dt><dd>{minutes(totalWithWait(r) ?? driveAndCharge(r))}</dd></div><div><dt>Charging cost</dt><dd>{known(r.chargingCost) ? '₹' + number(r.chargingCost, 2) : 'Unknown'}</dd></div><div><dt>Wait</dt><dd>{known(r.waitMinutes) ? number(r.waitMinutes) + ' min' : 'Unknown'}</dd></div><div><dt>Lowest charge</dt><dd>{known(r.minimumArrivalSoc) ? number(r.minimumArrivalSoc) + '%' : 'Unknown'}</dd></div></dl>
 <SourceChip route={r} kind="road"/><SourceChip route={r} kind="energy"/>
 {r.feasible !== true && <p>{r.feasible === false ? 'Infeasible' : 'Feasibility Unknown'}</p>}<button className="vp-secondary" onClick={() => open(r)} aria-label={`Select ${r.name}, ranked ${routes.findIndex(x => x.id === r.id) + 1}`}>Select</button>
 </article>)}</section>}
 </div>
 <div className="vo-map-column"><OptionsMap key={`${route.id}:${view}`} route={route} routes={routes}/></div>
 </div><footer className="vo-sources">{DATA_SOURCES.text}<p className="vr-secondary-link"><Link to="/research">Research tools: trip feedback and pilot form →</Link></p></footer>
 </div>;
};
