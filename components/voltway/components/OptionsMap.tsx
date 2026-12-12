import React, { useEffect, useState } from 'react';
import { MapContainer, TileLayer, Marker, Polyline, Popup, Tooltip, ZoomControl, useMap } from 'react-leaflet';
import L from 'leaflet';
import type { Route } from '../types';
import { indiaTime, number } from '../lib/resultPresentation';
import { endpointLabels, mapLines } from '../lib/mapPresentation';
import { useLocale } from '../context/LocaleContext';
import { translateUiText } from '../lib/translations';
const pointIcon = (label: string, endpoint = false) => L.divIcon({
    className: `vo-map-marker${endpoint ? ' vo-map-endpoint' : ''}`,
    html: `<span>${label}</span>`, iconSize: [32, 32], iconAnchor: [16, 16],
});
function Fit({ route }: { route: Route }) {
    const map = useMap();
    useEffect(() => {
        map.invalidateSize();
        if (route.path.length > 1) map.fitBounds(L.latLngBounds(route.path.map(p => [p.lat, p.lng])), { padding: [44, 44] });
    }, [route, map]);
    useEffect(() => {
        const observer = new ResizeObserver(() => map.invalidateSize());
        observer.observe(map.getContainer());
        return () => observer.disconnect();
    }, [map]);
    return null;
}
export function OptionsMap({ route, routes }: { route: Route; routes: Route[] }) {
    const { locale } = useLocale();
    const tr = (text: string) => translateUiText(locale, text);
    const [tileError, setTileError] = useState(false);
    const [attempt, setAttempt] = useState(0);
    const start = route.path[0], end = route.path.at(-1);
    const labels = endpointLabels(route);
    if (!start || !end) return <section className="vo-map-panel" aria-label="Route map unavailable"><p>Map geometry was not returned. Use the route list and charging timeline.</p></section>;
    return <section className="vo-map-panel" aria-label="Selected route and charging stops">
      <header className="vo-map-key">
        <h2>Route map</h2>
        <dl><div><dt><span aria-hidden="true">S</span> Start</dt><dd>{labels.start}</dd></div>
          <div><dt><span aria-hidden="true">E</span> End</dt><dd>{labels.end}</dd></div></dl>
        <p className="vo-map-legend"><span><i className="vo-line-selected" aria-hidden="true"/>Selected route</span>{routes.some(r => r.id !== route.id) && <span><i className="vo-line-alternative" aria-hidden="true"/>Alternatives</span>}</p>
        <p className="vo-caption">Numbered markers are charging stops. Focus a marker and press Enter to open its details.</p>
      </header>
      {tileError && <div role="status" className="vo-map-fallback"><p>Base map tiles could not load. Road and place details may be missing; returned route lines and stop popups remain available.</p><button onClick={() => { setTileError(false); setAttempt(a => a + 1); }}>Retry map tiles</button></div>}
      <div className="vo-map">
        <MapContainer center={[start.lat, start.lng]} zoom={6} zoomControl={false} style={{ height: '100%', width: '100%' }} aria-label={tr('Interactive route map')}>
          <ZoomControl position="bottomright"/>
          <TileLayer key={attempt} className="vo-map-tiles" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' eventHandlers={{ tileerror: () => setTileError(true) }}/>
          {mapLines(route, routes).map(line => <Polyline key={line.id} positions={line.path.map(p => [p.lat, p.lng])} pathOptions={line.style}><Tooltip sticky>{tr(line.selected ? 'Selected route' : 'Alternative')}: {tr(line.name)}</Tooltip></Polyline>)}
          <Marker position={[start.lat, start.lng]} icon={pointIcon('S', true)} title={`${tr('Start')}: ${labels.start}`} alt={`${tr('Start')}: ${labels.start}`} zIndexOffset={500}><Popup>{tr('Start')}: {labels.start}</Popup></Marker>
          <Marker position={[end.lat, end.lng]} icon={pointIcon('E', true)} title={`${tr('End')}: ${labels.end}`} alt={`${tr('End')}: ${labels.end}`} zIndexOffset={500}><Popup>{tr('End')}: {labels.end}</Popup></Marker>
          {route.chargingStops.map((s, i) => <Marker key={s.id} position={[s.location.lat, s.location.lng]} icon={pointIcon(String(i + 1))} title={`${tr('Charging stop')} ${i + 1}: ${s.name}`} alt={`${tr('Charging stop')} ${i + 1}: ${s.name}`}><Popup maxWidth={280}><div className="vo-stop-popup" role="region" aria-label={tr(`Stop ${i + 1} details`)} tabIndex={0}>
            <p className="vo-caption">Charging stop {i + 1}</p><h3>{s.name}</h3>
            <dl><div><dt>Connectors</dt><dd>{s.connectorTypes?.join(', ') || s.connectorType || 'Unknown'}</dd></div>
              <div><dt>Listed peak power</dt><dd>{s.listedPowerKW == null ? 'Unknown' : number(s.listedPowerKW) + ' kW'}</dd></div>
              <div><dt>Listing verified</dt><dd>{indiaTime(s.listingVerifiedAt ?? undefined)}</dd></div>
              <div><dt>Planned arrival</dt><dd>{indiaTime(s.expectedArrivalAt)}</dd></div></dl>
            <p className={s.availabilityState === 'simulated' ? 'vo-popup-simulated' : ''}>{s.availabilityState === 'simulated' ? 'Availability simulated' : 'Availability unknown'}</p>
            <p className="vo-caption">A charger listing does not confirm live access or availability.</p>
            {s.sourceUrl && /^https?:\/\//i.test(s.sourceUrl) && <a href={s.sourceUrl} target="_blank" rel="noreferrer">Charger listing source and provider</a>}
          </div></Popup></Marker>)}
          <Fit route={route}/>
        </MapContainer>
      </div>
    </section>;
}
