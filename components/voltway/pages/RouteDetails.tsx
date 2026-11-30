import React from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ArrowDown, MapPin, PlugZap, Flag } from 'lucide-react';
import { useTrip } from '../context/TripContext';
import { SourceChip } from '../components/SourceChip';
import { approximate, indiaTime, known, number, physicsNotice } from '../lib/resultPresentation';
import { DATA_SOURCES } from '../lib/dataSources';
import type { Route } from '../types';

const charge = (value: unknown) => known(value) ? `${number(value)}%` : 'Unknown';
const duration = (value: unknown) => known(value) ? `${number(value)} min` : 'Unknown';

function Value({ label, children }: { label: string; children: React.ReactNode }) {
  return <div><dt>{label}</dt><dd>{children}</dd></div>;
}

function DrivingLeg({ route, index }: { route: Route; index: number }) {
  const leg = route.roadLegs?.[index];
  const legRoute = { ...route, roadLegs: leg ? [leg] : [], roadSource: leg?.routeSource, roadProvenance: leg?.provenance };
  return <details className="vd-drive"><summary><ArrowDown size={14} aria-hidden="true"/> Driving leg {index + 1} <span>{leg ? `${number(leg.distanceKm)} km · ${duration(leg.durationMinutes)}` : 'Details Unknown'}</span></summary>
    <p>Driving time is a planner estimate, including any returned traffic assumption.</p><SourceChip route={legRoute} kind="road"/>
  </details>;
}

export const RouteDetails = () => {
  const { id } = useParams();
  const { routes, isLoading, error } = useTrip();
  const route = routes.find(r => r.id === id);
  const back = <Link to="/results" className="vd-back"><ArrowLeft size={16} aria-hidden="true"/>Route Options</Link>;
  if (isLoading) return <div className="vp-options vd-page" aria-busy="true">{back}<h1>Loading your route details</h1><p role="status">Preparing the stop-by-stop charging plan…</p><div className="vo-skeleton" aria-hidden="true"/></div>;
  if (error) return <div className="vp-options vd-page">{back}<h1>Route details unavailable</h1><p className="vp-error" role="alert">{error}</p><Link className="vp-primary" to="/">Return to Trip Planner</Link></div>;
  if (!route) return <div className="vp-options vd-page">{back}<h1>No route selected</h1><p>This route is no longer saved. Choose a route to see its charging plan.</p><Link className="vp-primary" to="/results">Choose a route</Link></div>;

  const physics = physicsNotice(route);
  return <div className="vp-options vd-page">
    {back}
    <div className="vd-heading"><div><h1>Your charging plan</h1><p>{route.plan?.origin.label || 'Starting location Unknown'} → {route.plan?.destination.label || 'Destination Unknown'}</p></div><span className="vd-count">{route.chargingStops.length} charging stop{route.chargingStops.length === 1 ? '' : 's'}</span></div>
    {(route.planningMode === 'demo' || approximate(route)) && <div className={`vo-mode ${route.planningMode === 'demo' ? 'vo-amber' : ''}`} role="note">
      {route.planningMode === 'demo' && <p>Simulation · charging prices, waits and availability may be simulated.</p>}
      {approximate(route) && <p>Approximate road geometry · road access and detours are unverified.</p>}
    </div>}
    {route.feasible !== true && <div className={route.feasible === false ? 'vp-error' : 'vd-note'} role="status"><strong>{route.feasible === false ? 'This route is infeasible.' : 'Feasibility Unknown.'}</strong> {route.blockingGap?.detail || 'Review the plan before travelling.'}</div>}
    <div className="vd-layout">
      <section aria-labelledby="vd-timeline-heading"><h2 id="vd-timeline-heading">Stop by stop</h2>
        <ol className="vd-timeline">
          <li className="vd-node"><span className="vd-marker"><MapPin size={16} aria-hidden="true"/></span><article className="vo-panel vd-endpoint"><p className="vo-caption">START</p><h3>{route.plan?.origin.label || 'Starting location Unknown'}</h3><dl className="vd-values"><Value label="Departure (IST)">{indiaTime(route.plan?.departureTime)}</Value><Value label="Starting charge (your input)">{charge(route.plan?.startingSoc)}</Value></dl></article></li>
          {route.chargingStops.map((stop, i) => {
            const stopRoute = { ...route, chargingStops: [stop], roadLegs: route.roadLegs?.[i] ? [route.roadLegs[i]] : [] };
            return <li key={`${stop.id}:${i}`} className="vd-node vd-stop"><DrivingLeg route={route} index={i}/><span className="vd-marker vd-number">{i + 1}</span>
              <article className="vo-panel"><div className="vd-stop-heading"><div><p className="vo-caption">CHARGING STOP {i + 1}</p><h3>{stop.name || 'Charger name Unknown'}</h3></div><PlugZap size={20} aria-hidden="true"/></div>
                <p className={`vd-availability ${stop.availabilityState === 'simulated' ? 'vo-amber' : ''}`}>{stop.availabilityState === 'simulated' ? 'Availability simulated' : 'Availability unknown'}{stop.isSynthetic ? ' · Synthetic station' : ''}</p>
                <div className="vd-charge"><dl className="vd-values"><Value label="Arrival charge">{charge(stop.arrivalSoc)}</Value><Value label="Departure charge">{charge(stop.departureSoc)}</Value></dl><SourceChip route={route} kind="energy"/></div>
                <dl className="vd-values vd-stop-values"><Value label="Estimated charging duration">{duration(stop.chargingMinutes)}<details className="vo-chip"><summary aria-label="Charging duration source: unknown. Show source details">duration source: unknown</summary><div className="vo-tooltip">Charging duration is an estimate. Its calculation source was not supplied with this plan.</div></details></Value><Value label="Arrival (IST)">{indiaTime(stop.expectedArrivalAt)}</Value><Value label="Departure (IST)">{indiaTime(stop.expectedDepartureAt)}</Value><Value label="Connectors">{stop.connectorTypes?.filter(Boolean).join(', ') || stop.connectorType || 'Unknown'}</Value><Value label="Listed peak power">{known(stop.listedPowerKW) ? `${number(stop.listedPowerKW)} kW` : 'Unknown'}</Value><Value label="Listing verified (IST)">{indiaTime(stop.listingVerifiedAt ?? undefined)}</Value><Value label="Charging cost">{known(stop.chargingCost) ? `₹${number(stop.chargingCost, 2)}` : 'Unknown'}<SourceChip route={stopRoute} kind="price"/></Value><Value label="Wait">{duration(stop.waitMinutes)}<SourceChip route={stopRoute} kind="wait"/></Value></dl>
                <details className="vd-listing"><summary>Listing source and estimate notes</summary><p>Listed power is a catalogue figure, not a promise of delivered charging power. Listing verification does not establish live availability.</p><p>Charging duration is a planner estimate. Its calculation source was not supplied with this plan.</p>{stop.sourceUrl && /^https?:\/\//i.test(stop.sourceUrl) ? <a href={stop.sourceUrl} target="_blank" rel="noreferrer">Open charger listing source ↗</a> : <p>Charger listing source: Unknown</p>}</details>
              </article></li>;
          })}
          <li className="vd-node"><DrivingLeg route={route} index={route.chargingStops.length}/><span className="vd-marker"><Flag size={16} aria-hidden="true"/></span><article className="vo-panel vd-endpoint"><p className="vo-caption">DESTINATION</p><h3>{route.plan?.destination.label || 'Destination Unknown'}</h3><dl className="vd-values"><Value label="Arrival (IST)">{indiaTime(route.expectedArrivalAt)}</Value><Value label="Final arrival charge">{charge(route.finalSoc)}</Value></dl><SourceChip route={route} kind="energy"/></article></li>
        </ol>
        {route.chargingStops.length === 0 && <p className="vd-note">{route.feasible === true ? 'No charging stops are required for this plan.' : 'No charging stops were returned. This does not establish that the journey can be completed.'}</p>}
      </section>
      <aside className="vd-aside"><section className="vo-panel"><h2>Before you travel</h2><dl className="vd-reserve"><Value label="Reserve (your setting)">{charge(route.plan?.reserveSoc)}</Value></dl><p>Check the charger’s live availability, access and connector compatibility before setting out.</p><p>Unknown arrival or departure times are unavailable in this plan. Confirm your timing before travelling.</p><details className="vd-listing"><summary>Route sources</summary><SourceChip route={route} kind="road"/><SourceChip route={route} kind="energy"/>{physics && <p>{physics}</p>}<p>Battery values are estimates, not measurements from your vehicle.</p></details></section><Link to="/results" className="vp-secondary">Choose another route</Link></aside>
    </div><footer className="vo-sources">{DATA_SOURCES.text}</footer>
  </div>;
};
