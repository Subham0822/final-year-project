import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import '../research.css';
import { DEEP_CORRIDORS, deepCorridorFor } from '../lib/deepCorridors';
import { useTrip } from '../context/TripContext';
import { getGeocodedLocation } from '../lib/cities';

type Candidate = {
  id: string; label: string; waypoints: string[]; distanceKm: number; predictedDriveMinutes: number;
  predictedEnergyKwh: number; chargeTargetSoc: number;
  chargingStops: { id: string; name?: string; modeledChargeKwh: number }[];
  selectorScore: number; modeledWaitMinutes: number; modeledChargingCostInr: number;
  modeledTotalMinutes: number; waitCostBasis: string;
};
type ResearchResult = {
  bestRoute: Candidate | null; routes: Candidate[];
  explanation?: { summary: string; source: string };
  model?: string; scope: string; reason?: string;
};

const defaults = {
  hour: 18, weekend: false, rain: false, ambientC: 30, windKmh: 10, startingSoc: 80,
  timeWeight: 50, waitWeight: 20, costWeight: 30,
};

export const DeepRouteLab = () => {
  const { origin, destination } = useTrip();
  const start = getGeocodedLocation(origin);
  const end = getGeocodedLocation(destination);
  const corridorId = new URLSearchParams(window.location.search).get('corridorId')
    || (start && end ? deepCorridorFor(start, end)?.id : undefined);
  const corridor = DEEP_CORRIDORS.find(item => item.id === corridorId);
  const [input, setInput] = useState(defaults);
  const [result, setResult] = useState<ResearchResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [weatherBasis, setWeatherBasis] = useState('Entered weather conditions');

  const change = (key: keyof typeof defaults, value: number | boolean) => {
    setInput(previous => ({ ...previous, [key]: value }));
    if (['hour', 'weekend', 'rain', 'ambientC', 'windKmh'].includes(key)) setWeatherBasis('Entered weather conditions');
  };

  const runWith = async (scenario: typeof defaults) => {
    setBusy(true); setError(null); setResult(null);
    try {
      const response = await fetch('/api/research/deep-routes', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...scenario, ...(corridorId ? {corridorId} : {}), timeWeight: scenario.timeWeight / 100,
          waitWeight: scenario.waitWeight / 100, costWeight: scenario.costWeight / 100 }),
      });
      const body = await response.json();
      if (!response.ok || !body.success) throw new Error(body.error || 'Model unavailable');
      setResult(body.data);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Model unavailable');
    } finally { setBusy(false); }
  };

  useEffect(() => {
    if (!corridor) return;
    const query = new URLSearchParams(window.location.search);
    const departureTime = query.get('departureTime');
    if (!departureTime) return;
    const startingSoc = Number(query.get('startingSoc'));
    if (!Number.isFinite(startingSoc) || startingSoc < 65 || startingSoc > 100) return;
    let cancelled = false;
    setBusy(true);
    fetch(`/api/research/deep-routes/weather?${new URLSearchParams({departureTime,
      ...(corridorId ? {corridorId} : {})})}`)
      .then(async response => { const body = await response.json(); if (!response.ok || !body.success) throw new Error(body.error || 'Weather forecast unavailable'); return body.data; })
      .then(weather => {
        if (cancelled) return;
        const scenario = { ...defaults, startingSoc, hour: weather.hour, weekend: weather.weekend, rain: weather.rain,
          ambientC: weather.ambientC, windKmh: weather.windKmh };
        setInput(scenario);
        setWeatherBasis(`${weather.source} · ${weather.forecastHour} India time`);
        void runWith(scenario);
      })
      .catch(failure => { if (!cancelled) { setBusy(false); setError(`${failure instanceof Error ? failure.message : 'Weather forecast unavailable'}. Enter weather conditions to compare routes.`); } });
    return () => { cancelled = true; };
  }, []);

  if (!corridor) return <div className="vp-research vp-deep-lab">
    <header className="vr-heading"><h1>Deep route lab</h1></header>
    <section className="vr-card">
      <h2>{origin && destination ? `${origin} → ${destination}` : 'Choose a trip first'}</h2>
      <p>{origin && destination
        ? 'The deep route model has no trained corridor for this trip. Choose a supported trip on Trip Planner to see its deep route comparison.'
        : 'Enter your origin and destination on Trip Planner to see the available route results.'}</p>
      <Link to="/">Open Trip Planner</Link>
    </section>
  </div>;

  const run = (event: React.FormEvent) => {
    event.preventDefault();
    setWeatherBasis('Entered weather conditions');
    void runWith(input);
  };

  return <div className="vp-research vp-deep-lab">
    <header className="vr-heading"><p className="vr-eyebrow">TWO STAGE AI RESEARCH</p>
      <h1>Deep route lab</h1>
      <p>{corridor.label}. The GNN predicts road leg time and energy; {corridorId === 'bengaluru-bhubaneswar' ? 'a GRU' : 'an LSTM'} selects from battery feasible route and charging plans.</p>
      <p>{weatherBasis}</p>
    </header>
    <form className="vr-card" onSubmit={run}>
      <h2>Trip conditions</h2>
      <div className="vr-input-grid">
        <label>Departure hour (India time)<input type="number" min="0" max="23" value={input.hour} onChange={e => change('hour', Number(e.target.value))} required /></label>
        <label>Starting battery (%)<input type="number" min="65" max="100" value={input.startingSoc} onChange={e => change('startingSoc', Number(e.target.value))} required /></label>
        <label>Temperature (°C)<input type="number" min="-10" max="55" value={input.ambientC} onChange={e => change('ambientC', Number(e.target.value))} required /></label>
        <label>Wind (km/h)<input type="number" min="0" max="120" value={input.windKmh} onChange={e => change('windKmh', Number(e.target.value))} required /></label>
      </div>
      <label className="vr-check"><input type="checkbox" checked={input.rain} onChange={e => change('rain', e.target.checked)} /> Rain</label>
      <label className="vr-check"><input type="checkbox" checked={input.weekend} onChange={e => change('weekend', e.target.checked)} /> Weekend departure</label>
      <h2>What matters most</h2>
      <div className="vr-input-grid">
        {([['timeWeight', 'Travel time'], ['waitWeight', 'Charging wait'], ['costWeight', 'Charging cost']] as const).map(([key, label]) =>
          <label key={key}>{label}: {input[key]}<input type="range" min="0" max="100" value={input[key]} onChange={e => change(key, Number(e.target.value))} /></label>)}
      </div>
      <button type="submit" disabled={busy || input.timeWeight + input.waitWeight + input.costWeight === 0}>{busy ? 'Predicting routes…' : 'Compare routes'}</button>
    </form>
    {error && <p role="alert" className="vr-error vr-result">{error}</p>}
    {result && <section className="vr-result" aria-live="polite">
      <h2>{result.bestRoute ? `Selected: ${result.bestRoute.label}` : 'No feasible route'}</h2>
      {result.explanation && <div className="vr-explanation" aria-label="Why this route was selected">
        <h3>Why this route?</h3>
        <p>{result.explanation.summary}</p>
        <small>{result.explanation.source === 'gemini_route_comparison' ? 'Gemini reviewed all feasible plans; the app checked each comparison against the route data.' : 'Route comparison generated locally from the feasible plans.'}</small>
      </div>}
      {result.reason && <p>{result.reason}</p>}
      <p className="vr-evidence">{result.model || 'GNN + GRU'} · synthetic training outcomes · {result.explanation?.source === 'gemini_route_comparison' ? 'Gemini route comparison' : 'local route comparison'}</p>
      <h2>All feasible route plans ({result.routes.length})</h2>
      <div className="vr-route-grid">{result.routes.map((route, index) => <article className="vr-route" key={route.id}>
        <h3>Route {index + 1}{route.id === result.bestRoute?.id ? ' · Best route' : ''} · {route.label}</h3>
        <p>{route.distanceKm} km · {Math.round(route.modeledTotalMinutes)} min total · {route.predictedEnergyKwh} kWh</p>
        <p>{Math.round(route.predictedDriveMinutes)} min driving · {Math.round(route.modeledWaitMinutes)} min synthetic wait · ₹{Math.round(route.modeledChargingCostInr)} synthetic charging cost</p>
        <p>Charge to {route.chargeTargetSoc}% · {route.chargingStops.length} {route.chargingStops.length === 1 ? 'stop' : 'stops'}</p>
        <details><summary>Road path and stops</summary>
          <p>{route.waypoints.join(' → ')}</p>
          <ul>{route.chargingStops.map((stop, index) => <li key={`${stop.id}-${index}`}>{stop.name || stop.id}: {stop.modeledChargeKwh} kWh</li>)}</ul>
        </details>
      </article>)}</div>
    </section>}
  </div>;
};
