import React, { useEffect, useState } from 'react';
import { MapContainer, TileLayer, Marker, Polyline, Popup, Tooltip, useMap } from 'react-leaflet';
import L from 'leaflet';
import type { Route } from '../types';
import { indiaTime, number } from '../lib/resultPresentation';
const pointIcon = (label: string) => L.divIcon({ className: 'vo-map-marker', html: `<span>${label}</span>`, iconSize: [28, 28], iconAnchor: [14, 14] });
function Fit({ route }: {
    route: Route;
}) { const map = useMap(); useEffect(() => { map.invalidateSize(); if (route.path.length > 1)
    map.fitBounds(L.latLngBounds(route.path.map(p => [p.lat, p.lng])), { padding: [52, 52] }); }, [route, map]); return null; }
export function OptionsMap({ route, routes }: {
    route: Route;
    routes: Route[];
}) {
    const [tileError, setTileError] = useState(false);
    const [attempt, setAttempt] = useState(0);
    const start = route.path[0], end = route.path.at(-1);
    if (!start || !end)
        return <p>Map geometry was not returned. Use the route list.</p>;
    return <section className="vo-map" aria-label="Selected route and charging stops">
 {tileError && <div role="status" className="vo-map-fallback">Map tiles could not load. Route lines and stop details remain available. <button onClick={() => { setTileError(false); setAttempt(a => a + 1); }}>Retry map tiles</button></div>}
 <MapContainer center={[start.lat, start.lng]} zoom={6} style={{ height: '100%', width: '100%' }}>
 <TileLayer key={attempt} className="vo-map-tiles" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' eventHandlers={{ tileerror: () => setTileError(true) }}/>
 {routes.filter(r => r.id !== route.id).map(r => <Polyline key={r.id} positions={r.path.map(p => [p.lat, p.lng])} pathOptions={{ color: '#4B5A58', weight: 2, opacity: .45 }}/>)}
 <Polyline positions={route.path.map(p => [p.lat, p.lng])} pathOptions={{ color: '#0F766E', weight: 4 }}/>
 <Marker position={[start.lat, start.lng]} icon={pointIcon('S')} title="Starting location"><Tooltip permanent direction="top" offset={[0, -18]}>Start: {route.plan?.origin.label || 'Starting location'}</Tooltip></Marker>
 <Marker position={[end.lat, end.lng]} icon={pointIcon('E')} title="Destination"><Tooltip permanent direction="bottom" offset={[0, 18]}>End: {route.plan?.destination.label || 'Destination'}</Tooltip></Marker>
 {route.chargingStops.map((s, i) => <Marker key={s.id} position={[s.location.lat, s.location.lng]} icon={pointIcon(String(i + 1))} title={`Stop ${i + 1}: ${s.name}`}><Popup><div className="vo-stop-popup"><h3>{s.name}</h3><p>Connectors: {s.connectorTypes?.join(', ') || s.connectorType || 'Unknown'}</p><p>Listed power: {s.listedPowerKW == null ? 'Unknown' : number(s.listedPowerKW) + ' kW'}</p><p>Listing verified: {indiaTime(s.listingVerifiedAt ?? undefined)}</p><p>Arrival: {indiaTime(s.expectedArrivalAt)}</p><p>{s.availabilityState === 'simulated' ? 'Availability simulated' : 'Availability unknown'}</p>{s.sourceUrl && /^https?:\/\//i.test(s.sourceUrl) && <a href={s.sourceUrl} target="_blank" rel="noreferrer">Charger listing source and provider</a>}</div></Popup></Marker>)}
 <Fit route={route}/></MapContainer></section>;
}
