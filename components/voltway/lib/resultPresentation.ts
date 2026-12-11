import type { Route } from '../types';
export const known = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
export const number = (v: unknown, digits = 1) => known(v) ? new Intl.NumberFormat('en-IN', { maximumFractionDigits: digits }).format(v) : 'Unknown';
export const minutes = (v: unknown) => !known(v) ? 'Unknown' : `${Math.floor(Math.round(v) / 60)}h ${Math.round(v) % 60}m`;
export const indiaTime = (v?: string) => v && Number.isFinite(Date.parse(v)) ? new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' }).format(new Date(v)) + ' IST' : 'Unknown';
export function driveAndCharge(r: Route): number | undefined {
    return known(r.totalDriveMinutes) && known(r.totalChargingMinutes) ? r.totalDriveMinutes + r.totalChargingMinutes : undefined;
}
export function totalWithWait(r: Route): number | undefined {
    const base = driveAndCharge(r);
    return known(base) && known(r.waitMinutes) ? base + r.waitMinutes : undefined;
}
export function approximate(r: Route) {
    return r.approximateGeometry || r.roadSource === 'heuristic' || r.roadSource === 'frozen_osrm' || r.roadProvenance?.geometryBasis === 'approximate_waypoint_lines' || r.roadLegs?.some(l => l.routeSource === 'heuristic' || l.routeSource === 'frozen_osrm' || l.provenance?.geometryBasis === 'approximate_waypoint_lines');
}
export function preference(r: Route) {
    const mode = r.plan?.mode;
    if (r.prediction?.basis === 'gnn_lstm') return `LSTM selection · ${mode ?? 'balanced'} preference`;
    return mode === 'cheapest' ? (known(r.chargingCost) ? 'cheapest' : 'cheapest requested; costs unknown') : mode === 'fastest' ? 'fastest' : mode === 'balanced' ? 'balanced' : 'preference unknown';
}
export function provenance(r: Route, kind: 'road' | 'energy' | 'price' | 'wait') {
    if (kind === 'road' || kind === 'energy') {
        const labels: Record<string, string> = kind === 'road' ? { osrm: 'OSRM', mapbox: 'Mapbox', heuristic: 'approximate', frozen_osrm: 'approximate (saved OSRM geometry)', mixed: 'mixed' } : { gnn_synthetic: 'GNN (synthetic training)', physics: 'physics', physics_fallback: 'physics (fallback)', ridge_simulated: 'simulated', hybrid_simulated: 'simulated (experimental hybrid)' };
        const sources = r.roadLegs?.map(l => kind === 'road' ? l.routeSource ?? l.provenance?.source : l.energyEstimateKwh?.source) ?? [];
        if (!sources.length && kind === 'road')
            sources.push(r.roadSource ?? r.roadProvenance?.source);
        const names = sources.map(s => s && labels[s] || 'unknown');
        const s = { label: new Set(names).size > 1 ? 'mixed' : names[0] ?? 'unknown', tooltip: names.map((name, i) => `Leg ${i + 1}: ${name}${sources[i] === 'physics_fallback' ? '; the trained model was not used here' : ''}`).join('. ') || 'Source was not returned by the API.' };
        return { ...s, tooltip: s.tooltip + (kind === 'road' && approximate(r) ? '. Geometry joins approximate waypoints; distances and times are indicative.' : '') };
    }
    const labels: Record<string, string> = { planner_assumption: 'planning assumption', user_assumption: 'assumed', unknown: 'unknown', simulated: 'simulated', no_charging: 'none needed', ...(kind === 'price' ? { posted_quote: 'published' } : {}) };
    const sources = r.chargingStops.map(s => kind === 'price' ? s.costBasis : s.waitBasis);
    const estimate = kind === 'price' ? r.chargingCostEstimateInr : r.waitEstimateMinutes;
    if (!sources.length)
        sources.push(estimate?.source === 'no_charging' ? 'no_charging' : 'unknown');
    const names = sources.map(s => s && labels[s] || 'unknown');
    return { label: new Set(names).size > 1 ? 'mixed' : names[0], tooltip: names.map((label, i) => `${r.chargingStops.length ? 'Stop ' + (i + 1) : 'Route'}: ${label}`).join('. ') };
}
export function batteryPoints(r: Route) {
    const points: {
        label: string;
        value: number | undefined;
    }[] = [{ label: 'Starting charge (your input)', value: r.plan?.startingSoc }];
    r.chargingStops.forEach((s, i) => { points.push({ label: `Stop ${i + 1} arrival`, value: s.arrivalSoc }, { label: `Stop ${i + 1} departure`, value: s.departureSoc }); });
    points.push({ label: 'Final arrival', value: r.finalSoc ?? undefined });
    return points;
}
const reasons: Record<string, string> = {
    disabled: "the trained model is disabled for this run",
    unsupported_station: "a charging stop is outside the trained model's range",
    unsupported_road_leg: "a road leg is outside the trained model's supported inputs",
    unsupported_vehicle_or_assumptions: 'the vehicle or planning assumptions are outside the trained model’s range',
    unsupported_scenario_features: 'the trip scenario is outside the trained model’s range',
    unsupported_charge_window: 'a charging stop is outside the modeled battery window',
    invalid_timeline: 'the model could not produce a valid timeline',
    nonconvergence: 'the modeled timeline did not stabilize',
    deadline: 'the model exceeded its time budget',
    prediction_unavailable: 'the service could not generate a trained-model estimate',
};
export function physicsNotice(r: Route) {
    const s = provenance(r, 'energy').label;
    if (s !== 'physics' && s !== 'physics (fallback)')
        return null;
    const reason = r.prediction?.basis === 'deterministic_demo' ? r.prediction.reason : undefined;
    return 'Energy for this route uses the physics model' + (reason ? reasons[reason] ? `, because ${reasons[reason]}.` : `. The service reported: ${reason.replaceAll('_', ' ')}.` : '.');
}


type Kind = 'road' | 'energy' | 'price' | 'wait';
export function comparisonMetrics(route: Route): { label: string; value: string; kind?: Kind }[] {
  return [
    { label: known(totalWithWait(route)) ? 'Estimated total (includes wait)' : 'Drive + charging (excludes unknown wait)', value: minutes(totalWithWait(route) ?? driveAndCharge(route)), kind: 'road' },
    { label: 'Distance', value: known(route.distanceKm) ? `${number(route.distanceKm, 2)} km` : 'Unknown', kind: 'road' },
    { label: 'Charging stops', value: String(route.chargingStops.length) },
    { label: 'Lowest arrival charge', value: known(route.minimumArrivalSoc) ? `${number(route.minimumArrivalSoc)}%` : 'Unknown', kind: 'energy' },
    { label: 'Energy', value: known(route.energyEstimateKwh?.value) ? `${number(route.energyEstimateKwh.value)} kWh` : 'Unknown', kind: 'energy' },
    { label: 'Charging cost', value: known(route.chargingCost) ? `₹${number(route.chargingCost, 2)}` : 'Unknown', kind: 'price' },
    { label: 'Wait', value: known(route.waitMinutes) ? `${number(route.waitMinutes)} min` : 'Unknown', kind: 'wait' },
    { label: 'Feasibility', value: route.feasible === true ? 'Feasible' : route.feasible === false ? 'Infeasible' : 'Unknown' },
  ];
}
