import React, { useState, useEffect } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { MapContainer, TileLayer, Marker, Polyline, useMap, Popup } from 'react-leaflet';
import { motion, AnimatePresence } from 'motion/react';
import { 
  Navigation,
  Clock, 
  Zap, 
  ArrowRight,
  ShieldCheck,
  DollarSign
} from 'lucide-react';
import L from 'leaflet';
import { RouteFeasibilityNotice, routeStatus } from '../components/RouteFeasibilityNotice';
import { useTrip } from '../context/TripContext';
import { Route } from '../types';
import { api } from '../lib/api';
import { analyzeRoutes } from '../lib/analysisEngine';
import { LoadingOverlay } from '../components/LoadingIndicator';
import { TripErrorState } from '../components/TripErrorState';
import { FallbackRouteBanner } from '../components/FallbackRouteBanner';
import { LOADING_MESSAGES } from '../lib/loadingMessages';
import { getObservation, legMeasurements } from '../lib/observation';
import { MeasuredTripForm } from '../components/MeasuredTripForm';
import { FrozenRoadNotice, IndiaTime, SimulationResult, SimulationRouteMetrics, usesFrozenRoads } from '../components/SimulationResult';

const tariffFormat = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
});

// --- Leaflet Icons ---
const startIcon = L.divIcon({
    className: 'start-marker',
    html: `<div style="background: #2563eb; width: 14px; height: 14px; border-radius: 50%; border: 3px solid white; box-shadow: 0 2px 8px rgba(37,99,235,0.5);"></div>`,
    iconSize: [14, 14],
    iconAnchor: [7, 7]
});

const endIcon = L.divIcon({
    className: 'end-marker',
    html: `<div style="background: #ef4444; width: 14px; height: 14px; border-radius: 50%; border: 3px solid white; box-shadow: 0 2px 8px rgba(239,68,68,0.5);"></div>`,
    iconSize: [14, 14],
    iconAnchor: [7, 7]
});

function MapController({ route }: { route: Route | null }) {
  const map = useMap();
  useEffect(() => {
    if (!route || !route.path || route.path.length === 0) return;
    const bounds = L.latLngBounds(route.path.map(p => [p.lat, p.lng]));
    map.fitBounds(bounds, { padding: [60, 60], animate: true, duration: 1 });
  }, [route, map]);
  return null;
}

const emptyFeedback = { actualTravelMinutes: '', actualChargingCost: '', actualWaitMinutes: '',
  actualDistanceKm: '', actualChargingStops: '', notes: '', satisfactionScore: '', completed: false };

function LegMeasurements({ route, disabled }: { route: Route; disabled: boolean }) {
  const [consent, setConsent] = useState(false);
  const endpoints = ['Origin', ...route.chargingStops.map(stop => stop.name), 'Destination'];
  return (
    <fieldset disabled={disabled} className="mb-4 space-y-2 text-sm">
      <label className="flex items-center gap-2">
        <input type="checkbox" name="legConsent" checked={consent}
          onChange={event => setConsent(event.target.checked)} />
        I agree to share per-leg measurements for route evaluation
      </label>
      <fieldset hidden={!consent} disabled={!consent} className="space-y-2">
        <label className="block">
          Observation type
          <select name="legSource" required defaultValue="" className="ml-2 rounded border p-1">
            <option value="" disabled>Choose observation type</option>
            <option value="measured">Self-reported measurements</option>
            <option value="synthetic">Test or simulated trip</option>
          </select>
        </label>
        <label className="block">
          Journey ID
          <input type="text" name="journeyId" maxLength={128} pattern="[A-Za-z0-9_\-]+"
            className="block w-full rounded border p-1" />
        </label>
        <p>Use the same study ID for every report of this drive and a new ID for each separate drive.
          Use letters, numbers, underscores or hyphens. Leave it blank if unknown.</p>
        <p>Use India time for trip timestamps. Leave unknown values blank.</p>
        {(route.roadLegs ?? []).map((_, index) => (
          <details key={index} className="rounded border p-2">
            <summary>{endpoints[index]} → {endpoints[index + 1]}</summary>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {([['departedAt', 'Departed (IST)'], ['arrivedAt', 'Arrived (IST)']] as const).map(([key, label]) => (
                <label key={key}>{label}
                  <input type="datetime-local" name={`leg-${index}-${key}`} className="block w-full rounded border p-1" />
                </label>
              ))}
              {legMeasurements.slice(0, index < route.chargingStops.length ? undefined : 3).map(([key, label, max]) => (
                <label key={key}>{label}
                  <input type="number" min="0" max={max} step="any" name={`leg-${index}-${key}`}
                    className="block w-full rounded border p-1" />
                </label>
              ))}
            </div>
          </details>
        ))}
      </fieldset>
    </fieldset>
  );
}

export const Results = () => {
  const {
    routes,
    selectedRouteId,
    setSelectedRouteId,
    selectedRoute,
    recommendationId,
    plannedDeparture,
    isLoading,
    loadingMessage,
    tripReady,
    hasSearched,
    error,
  } = useTrip();
  const navigate = useNavigate();
  const [isRendered, setIsRendered] = useState(false);
  const [isMapReady, setIsMapReady] = useState(false);
  const [feedback, setFeedback] = useState(emptyFeedback);
  const [feedbackSubmitting, setFeedbackSubmitting] = useState(false);
  const [feedbackSuccess, setFeedbackSuccess] = useState(false);
  const [feedbackError, setFeedbackError] = useState<string | null>(null);


  useEffect(() => {
    const timer = setTimeout(() => setIsRendered(true), 100);
    return () => clearTimeout(timer);
  }, []);

  useEffect(() => {
    setFeedback(emptyFeedback);
    setFeedbackSuccess(false);
    setFeedbackError(null);
  }, [recommendationId, selectedRouteId]);

  const viableCount = routes.filter(route => route.feasible === true).length;

  if (isLoading) {
    return (
      <div className="relative min-h-[calc(100vh-4rem)]">
        <LoadingOverlay message={loadingMessage || LOADING_MESSAGES.ROUTE} />
      </div>
    );
  }

  if (!tripReady) {
    if (hasSearched && error) {
      return (
        <TripErrorState
          message={error}
          onAction={() => navigate('/')}
        />
      );
    }
    return <Navigate to="/" replace />;
  }

  const handleSelectRoute = (id: string) => {
    setSelectedRouteId(id);
    if (routes.find(route => route.id === id)?.feasible !== true) return;
    api.submitSelectionFeedback(recommendationId || routes.find((route) => route.id === id)?.recommendationId, id);
  };

  const handleFeedbackSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!selectedRouteId) return;
    setFeedbackSubmitting(true);
    setFeedbackError(null);
    setFeedbackSuccess(false);
    try {
      await api.submitOutcomeFeedback({
        recommendationId: recommendationId || routes.find((r) => r.id === selectedRouteId)?.recommendationId || '',
        routeId: selectedRouteId,
        completed: feedback.completed,
        satisfactionScore: feedback.satisfactionScore ? Number(feedback.satisfactionScore) : undefined,
        actualTravelMinutes: feedback.actualTravelMinutes ? Number(feedback.actualTravelMinutes) : undefined,
        actualWaitMinutes: feedback.actualWaitMinutes === '' ? undefined : Number(feedback.actualWaitMinutes),
        actualDistanceKm: feedback.actualDistanceKm === '' ? undefined : Number(feedback.actualDistanceKm),
        actualChargingStops: feedback.actualChargingStops === '' ? undefined : Number(feedback.actualChargingStops),
        notes: feedback.notes.trim() || undefined,
        actualChargingCost: feedback.actualChargingCost ? Number(feedback.actualChargingCost) : undefined,
        observation: getObservation(new FormData(e.currentTarget), selectedRoute?.roadLegs?.length ?? 0),
      });
      setFeedbackSuccess(true);
    } catch (err: any) {
      setFeedbackError(err?.message || 'Failed to submit feedback. Please try again.');
    } finally {
      setFeedbackSubmitting(false);
    }
  };

  const showMapLoading = !isMapReady || isLoading;
  const frozenRoads = selectedRoute && usesFrozenRoads(selectedRoute);

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.2 }}
      className="flex h-[calc(100vh-4rem)] overflow-hidden"
    >
      {/* Left Sidebar: Route List */}
      <aside className="w-[420px] md:w-[460px] h-full bg-white border-r border-slate-200 flex flex-col z-20 shadow-sm overflow-y-auto">
        <div className="p-5 space-y-4">
          <div className="pb-3 border-b border-slate-100 flex items-center justify-between">
            <div>
              <h2 className="text-xl font-display font-bold text-slate-900">Trip results</h2>
              <p className="text-xs text-slate-500 font-normal mt-0.5">
                {viableCount} feasible route{viableCount === 1 ? '' : 's'}
              </p>
              {plannedDeparture && (
                <p className="text-xs text-slate-600 mt-1">
                  Departure <IndiaTime value={plannedDeparture} />
                </p>
              )}
            </div>
            {viableCount > 0 && <span className="text-xs font-semibold px-2.5 py-1 bg-blue-50 text-blue-700 rounded-lg border border-blue-100">
              EV Optimized
            </span>}
          </div>

          {selectedRoute && selectedRoute.feasible !== true && <RouteFeasibilityNotice route={selectedRoute} />}
          {selectedRoute?.feasible && selectedRoute.approximateGeometry && !frozenRoads && <p>Offline estimate uses straight-line geometry and modeled distances. Road access and detours are unverified.</p>}
          {selectedRoute?.feasible && selectedRoute.fallback && (
            <FallbackRouteBanner />
          )}
          {selectedRoute && <FrozenRoadNotice route={selectedRoute} />}
          {selectedRoute && <SimulationResult route={selectedRoute} />}
          {!(selectedRoute?.prediction || selectedRoute?.plan?.simulationInference) &&
            (selectedRoute?.planningMode === "demo" || routes.some(route => route.feasible === true && route.chargingStops.length > 0)) && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
              {selectedRoute?.planningMode === "demo"
                ? "Demo route with simulated availability, waits and rates."
                : "Availability at arrival is unknown. Confirm access and operating hours with the operator."}
            </p>
          )}

          {/* Route Cards */}
          <div className="space-y-3 pb-8">
            {routes.map((r, idx) => {
              if (r.feasible !== true) {
                return (
                  <div key={r.id} className="rounded-xl border border-red-200 p-4 text-sm space-y-2">
                    <p className="font-semibold">{routeStatus(r)} · {r.distance}</p>
                    <p>{r.blockingGap?.detail}</p>
                    <button className="underline" onClick={() => handleSelectRoute(r.id)}>Preview on map</button>
                  </div>
                );
              }
              const simulationRequested = Boolean(r.prediction || r.plan?.simulationInference);
              const analysis = simulationRequested ? null : analyzeRoutes(r, routes);
              const isSelected = selectedRouteId === r.id;
              const stopsCount = r.chargingStops.length;

              return (
                <div
                  key={r.id}
                  onClick={() => handleSelectRoute(r.id)}
                  className={`w-full text-left p-4 rounded-xl border-2 transition-all cursor-pointer ${
                    isSelected 
                      ? "bg-blue-50/50 border-blue-600 shadow-sm ring-1 ring-blue-600/20" 
                      : "bg-white border-slate-200 hover:border-slate-300 hover:bg-slate-50/50"
                  }`}
                >
                  {/* Card Header: Route Name & Badge */}
                  <div className="flex justify-between items-start mb-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold text-slate-400">#{idx + 1}</span>
                        <h3 className={`text-base font-bold transition-colors ${isSelected ? "text-blue-700" : "text-slate-900"}`}>
                          {r.name}
                        </h3>
                      </div>
                      {r.roadSource && <p className="text-xs text-slate-500">
                        Road source · {usesFrozenRoads(r) ? "Historical OSRM" : r.roadProvenance?.dataVersion === "approximate-fixture-v1" ? "Saved approximate geometry" : r.roadSource.toUpperCase()}
                        {r.roadProvenance?.versionStatus === "unpinned" && " · Unpinned"}
                      </p>}
                      {r.fallback && (
                        <span className="inline-block mt-1 text-[10px] font-semibold bg-amber-50 text-amber-700 px-2 py-0.5 rounded border border-amber-200">
                          Alternative Route
                        </span>
                      )}
                    </div>

                    {analysis && <div className="flex items-center gap-1 text-xs font-bold text-emerald-700 bg-emerald-50 px-2 py-1 rounded-lg border border-emerald-200">
                      <ShieldCheck size={13} className="text-emerald-600" />
                      <span>Heuristic {analysis.confidenceScore}/100</span>
                    </div>}
                  </div>

                  {/* Primary Metrics Grid */}
                  <div className="grid grid-cols-2 gap-2 mb-3.5">
                    <div className="bg-white/80 p-2.5 rounded-lg border border-slate-100 flex items-center gap-2">
                      <Clock size={15} className="text-slate-400 shrink-0" />
                      <div>
                        <span className="text-[10px] text-slate-400 block font-medium">{r.totalTravelMinutes === null ? "Drive + Charge" : "Planned Time"}</span>
                        <span className="text-xs font-bold text-slate-900">{r.time}</span>
                      </div>
                    </div>

                    <div className="bg-white/80 p-2.5 rounded-lg border border-slate-100 flex items-center gap-2">
                      <Navigation size={15} className="text-slate-400 shrink-0" />
                      <div>
                        <span className="text-[10px] text-slate-400 block font-medium">Distance</span>
                        <span className="text-xs font-bold text-slate-900">{r.distance}</span>
                      </div>
                    </div>

                    <div className="bg-white/80 p-2.5 rounded-lg border border-slate-100 flex items-center gap-2">
                      <Zap size={15} className="text-amber-500 shrink-0" />
                      <div>
                        <span className="text-[10px] text-slate-400 block font-medium">Charging Stops</span>
                        <span className="text-xs font-bold text-slate-900">
                          {stopsCount === 0 ? 'Direct (0 stops)' : `${stopsCount} stop${stopsCount > 1 ? 's' : ''}`}
                        </span>
                      </div>
                    </div>

                    <div className="bg-white/80 p-2.5 rounded-lg border border-slate-100 flex items-center gap-2">
                      <DollarSign size={15} className="text-emerald-600 shrink-0" />
                      <div>
                        <span className="text-[10px] text-slate-400 block font-medium">Charging Cost</span>
                        <span className="text-xs font-bold text-slate-900">{r.cost}</span>
                      </div>
                    </div>
                  </div>

                  <SimulationRouteMetrics route={r} />

                  {stopsCount > 0 && (
                    <div className="mb-3 space-y-2 text-xs text-slate-600">
                      <p>{r.waitMinutes == null
                        ? "Charging wait unknown"
                        : `${r.prediction?.basis === "simulation_bundle" ? "Modeled wait" : r.planningMode === "demo" ? "Simulated wait" : "Assumed wait buffer"} · ${Math.round(r.waitMinutes)} min`}</p>
                      <ul className="space-y-1.5">
                        {r.chargingStops.map(stop => (
                          <li key={stop.id}>
                            <span className="font-semibold text-slate-700">{stop.name}</span>
                            {stop.sourceUrl && <a className="block underline" href={stop.sourceUrl}
                              target="_blank" rel="noreferrer" onClick={(event) => event.stopPropagation()}>
                              Charger listing source and provider
                            </a>}
                            {stop.isSynthetic && <span className="block">Synthetic station</span>}
                            {stop.listingVerifiedAt && <span className="block">Listing verified · {stop.listingVerifiedAt.slice(0, 10)}</span>}
                            {stop.postedQuote && <a className="block underline" href={stop.postedQuote.sourceUrl}
                              target="_blank" rel="noreferrer" onClick={(event) => event.stopPropagation()}>
                              Posted quote · {tariffFormat.format(stop.postedQuote.inrPerKwh)}/kWh plus listed fees
                            </a>}
                            {stop.costBasis === "user_assumption" && stop.pricePerKwh != null && (
                              <span className="block">Assumed rate · {tariffFormat.format(stop.pricePerKwh)}/kWh</span>
                            )}
                            {stop.expectedArrivalAt && <span className="block">Arrival · <IndiaTime value={stop.expectedArrivalAt} /></span>}
                            {stop.expectedDepartureAt && <span className="block">Departure · <IndiaTime value={stop.expectedDepartureAt} /></span>}
                            {stop.forecast?.predictedAvailabilityProbability != null && (
                              <span className="block">Simulated chance of a free port · {Math.round(stop.forecast.predictedAvailabilityProbability * 100)}%</span>
                            )}
                            {stop.forecast?.availablePorts != null && (
                              <span className="block">Simulated free ports · {stop.forecast.availablePorts}</span>
                            )}
                            {stop.forecast?.predictedOccupiedPorts != null && (
                              <span className="block">Simulated occupied ports · {stop.forecast.predictedOccupiedPorts.toFixed(1)}</span>
                            )}
                            {stop.forecast?.waitEstimateBasis === "deterministic_demo_baseline_stop" && (
                              <span className="block">Wait uses {stop.waitBasis === "user_assumption" ? "your assumed buffer" : "an unknown value"}{stop.waitMinutes != null && ` (${Math.round(stop.waitMinutes)} min)`}{stop.forecast.modelWaitMinutes === 0 && ". The synthetic training median was 0 min."}</span>
                            )}
                            {r.prediction?.basis === "simulation_bundle" && stop.chargingMinutes != null && stop.chargedEnergyKwh != null && (
                              <span className="block">Modeled charging · {Math.round(stop.chargingMinutes)} min · {stop.chargedEnergyKwh.toFixed(2)} kWh added</span>
                            )}
                            {stop.forecast?.predictedPricePerKwh != null && (
                              <span className="block">Simulated rate · {tariffFormat.format(stop.forecast.predictedPricePerKwh)}/kWh</span>
                            )}
                          </li>
                        ))}
                      </ul>
                      {r.roadSource === "osrm" && r.roadProvenance?.dataVersion !== "approximate-fixture-v1" &&
                        <p>Road data © <a className="underline" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" onClick={(event) => event.stopPropagation()}>OpenStreetMap contributors (ODbL)</a>.</p>}
                    </div>
                  )}

                  {/* Card Action */}
                  <div className="flex items-center justify-between pt-2.5 border-t border-slate-100">
                    <span className="text-xs font-medium text-slate-500">
                      {isSelected ? "Selected Route" : "Click to select"}
                    </span>
                    
                    {isSelected ? (
                      <button 
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/route/${r.id}`);
                        }}
                        className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors shadow-xs"
                      >
                        <span>View Details</span>
                        <ArrowRight size={13} />
                      </button>
                    ) : (
                      <button 
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleSelectRoute(r.id);
                        }}
                        className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-xs font-semibold transition-colors"
                      >
                        Select
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
          {selectedRoute?.feasible === true && selectedRoute.planningMode !== "demo" && <div className="mt-6 p-4 bg-white border border-slate-200 rounded-lg shadow-sm">
            <h3 className="mb-3 text-lg font-bold text-slate-900">Trip Feedback</h3>
            <form onSubmit={handleFeedbackSubmit}>
              <div className="mb-4">
                <label className="block text-sm font-medium text-slate-700 mb-2">Actual Travel Time (minutes)</label>
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={feedback.actualTravelMinutes}
                  onChange={(e) => setFeedback(prev => ({ ...prev, actualTravelMinutes: e.target.value }))}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                  disabled={feedbackSubmitting}
                />
              </div>
              <div className="mb-4">
                <label className="block text-sm font-medium text-slate-700 mb-2">Actual Charging Cost (₹)</label>
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={feedback.actualChargingCost}
                  onChange={(e) => setFeedback(prev => ({ ...prev, actualChargingCost: e.target.value }))}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                  disabled={feedbackSubmitting}
                />
              </div>
              {([['actualWaitMinutes', 'Queue time (minutes)'], ['actualDistanceKm', 'Distance driven (km)'],
                ['actualChargingStops', 'Charging stops used']] as const).map(([key, label]) => (
                <label key={key} className="block mb-4 text-sm font-medium">{label}
                  <input type="number" min="0" step={key === 'actualChargingStops' ? 1 : 'any'}
                    className="block w-full p-2 border rounded-md" disabled={feedbackSubmitting} value={feedback[key]}
                    onChange={e => setFeedback(prev => ({ ...prev, [key]: e.target.value }))} />
                </label>
              ))}
              <label className="block mb-4 text-sm font-medium">Trip notes (optional)
                <textarea className="block w-full p-2 border rounded-md" disabled={feedbackSubmitting} value={feedback.notes}
                  onChange={e => setFeedback(prev => ({ ...prev, notes: e.target.value }))} />
              </label>
              <div className="mb-4">
                <label className="block text-sm font-medium text-slate-700 mb-2">Satisfaction (1-5)</label>
                <input
                  type="number"
                  min="1"
                  max="5"
                  value={feedback.satisfactionScore}
                  onChange={(e) => setFeedback(prev => ({ ...prev, satisfactionScore: e.target.value }))}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                  disabled={feedbackSubmitting}
                />
              </div>
              <div className="mb-4">
                <label htmlFor="trip-completed" className="block text-sm font-medium text-slate-700 mb-2">Completed the selected trip?</label>
                <div className="flex items-center">
                  <input
                    id="trip-completed"
                    type="checkbox"
                    checked={feedback.completed}
                    onChange={(e) => setFeedback(prev => ({ ...prev, completed: e.target.checked }))}
                    className="h-4 w-4 text-blue-600 focus:ring-blue-500"
                    disabled={feedbackSubmitting}
                  />
                  <span className="ml-2 text-slate-700">Yes</span>
                </div>
              </div>
              {!!selectedRoute.roadLegs?.length &&
                <LegMeasurements key={`${recommendationId}:${selectedRoute.id}`} route={selectedRoute} disabled={feedbackSubmitting} />}
              {feedbackSubmitting && (
                <div className="flex items-center justify-center">
                  <LoadingOverlay message="Submitting..." />
                </div>
              )}
              {!feedbackSubmitting && feedbackSuccess && (
                <div className="mt-3 p-3 bg-green-50 border border-green-200 rounded-md text-sm text-green-800">
                  Feedback submitted successfully! Thank you for helping us improve.
                </div>
              )}
              {!feedbackSubmitting && feedbackError && (
                <div className="mt-3 p-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-800">
                  {feedbackError}
                </div>
              )}
              <div className="mt-4">
                <button
                  type="submit"
                  disabled={feedbackSubmitting}
                  className="w-full px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-md transition-colors disabled:opacity-50"
                >
                  {feedbackSubmitting ? "Submitting..." : "Submit Feedback"}
                </button>
              </div>
            </form>
          </div>}
          {selectedRoute?.feasible === true && selectedRoute.planningMode !== "demo" && (
            <>
              <p className="mt-4 text-sm text-slate-600">
                The 20-trip pilot was canceled before any participant trips. The form is available for future validation.
              </p>
              <MeasuredTripForm key={`${selectedRoute.recommendationId || recommendationId}:${selectedRoute.id}`} route={selectedRoute}
                recommendationId={selectedRoute.recommendationId || recommendationId || undefined} />
            </>
          )}
        </div>
      </aside>

      {/* Primary Map Area */}
      <main className="flex-1 relative h-full">
        <AnimatePresence>
          {showMapLoading && (
            <LoadingOverlay
              message={isLoading ? LOADING_MESSAGES.ROUTE : LOADING_MESSAGES.MAP}
            />
          )}
        </AnimatePresence>

        {selectedRoute && selectedRoute.feasible !== true && (
          <div className="absolute top-4 left-4 z-[1000] rounded bg-white px-3 py-2 text-sm font-semibold text-red-800 shadow">
            {routeStatus(selectedRoute)} · Map preview only
          </div>
        )}
        {selectedRoute?.approximateGeometry && selectedRoute.feasible === true && (
          <div className="absolute top-4 left-4 z-[1000] rounded bg-white px-3 py-2 text-sm font-semibold text-slate-800 shadow">
            Approximate geometry · not a verified road trace
          </div>
        )}
        <MapContainer 
          center={[28.6139, 77.2090]} 
          zoom={6} 
          className="w-full h-full"
          zoomControl={false}
          whenReady={() => setIsMapReady(true)}
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          
          <AnimatePresence>
            {isRendered && routes.map(r => (
               <React.Fragment key={r.id}>
                  {r.id !== selectedRouteId && r.feasible === true && (
                     <Polyline 
                        positions={r.path.map(p => [p.lat, p.lng])} 
                        color="#94a3b8"
                        dashArray={r.approximateGeometry ? "8 10" : undefined}
                        weight={4}
                        opacity={0.5}
                        lineJoin="round"
                        lineCap="round"
                        eventHandlers={{
                            click: () => handleSelectRoute(r.id)
                        }}
                     />
                  )}
               </React.Fragment>
            ))}

            {selectedRoute && selectedRoute.path && (
              <>
                <Marker position={[selectedRoute.path[0].lat, selectedRoute.path[0].lng]} icon={startIcon} />
                <Marker position={[selectedRoute.path[selectedRoute.path.length - 1].lat, selectedRoute.path[selectedRoute.path.length - 1].lng]} icon={endIcon} />
                
                <Polyline 
                  key={`glow-${selectedRoute.id}`}
                  positions={selectedRoute.path.map(p => [p.lat, p.lng])} 
                  color={selectedRoute.feasible === true ? "#2563eb" : "#b91c1c"}
                  dashArray={selectedRoute.approximateGeometry || selectedRoute.feasible !== true ? "8 10" : undefined}
                  weight={10}
                  opacity={0.2}
                  lineJoin="round"
                  lineCap="round"
                />
                <Polyline 
                  key={`route-${selectedRoute.id}`}
                  positions={selectedRoute.path.map(p => [p.lat, p.lng])} 
                  color={selectedRoute.feasible === true ? "#2563eb" : "#b91c1c"}
                  dashArray={selectedRoute.approximateGeometry || selectedRoute.feasible !== true ? "8 10" : undefined}
                  weight={5}
                  opacity={0.95}
                  lineJoin="round"
                  lineCap="round"
                />
                
                {selectedRoute.feasible === true && selectedRoute.chargingStops.map((s, idx) => (
                   <Marker 
                     key={s.id} 
                     position={[s.location.lat, s.location.lng]}
                     icon={L.divIcon({
                        className: 'stop-marker',
                        html: `<div style="background: white; border: 2.5px solid #2563eb; width: 26px; height: 26px; border-radius: 50%; box-shadow: 0 3px 8px rgba(0,0,0,0.18); display: flex; align-items: center; justify-content: center; position: relative;">
                          <div style="position: absolute; -top: 6px; -right: 6px; background: #2563eb; color: white; width: 14px; height: 14px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 8px; font-weight: 700; border: 1.5px solid white;">${idx + 1}</div>
                          <svg viewBox="0 0 24 24" width="12" height="12" fill="#2563eb"><path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/></svg>
                        </div>`,
                        iconSize: [26, 26],
                        iconAnchor: [13, 13]
                     })}
                   >
                     <Popup className="station-popup">
                        <div className="p-3.5 space-y-2.5 min-w-[210px]">
                           <div className="flex items-center gap-2 pb-2 border-b border-slate-100">
                              <div className="p-1 bg-blue-50 text-blue-600 rounded-lg">
                                 <Zap size={14} fill="currentColor" />
                              </div>
                              <div className="flex flex-col">
                                 <h5 className="text-xs font-bold text-slate-900 leading-tight">{s.name}</h5>
                                 <span className="text-[10px] text-slate-500">Stop #{idx + 1}{s.isSynthetic && " · Synthetic station"}</span>
                              </div>
                           </div>
                           <div className="grid grid-cols-2 gap-2 text-xs">
                              <div>
                                 <span className="text-[10px] text-slate-400 block font-medium">Listed peak power</span>
                                 <span className="font-bold text-slate-900">{s.listedPowerKW ? `${s.listedPowerKW} kW` : "Unknown"}</span>
                              </div>
                              <div>
                                 <span className="text-[10px] text-slate-400 block font-medium">Connector</span>
                                 <span className="font-bold text-slate-900">{s.connectorType}</span>
                              </div>
                           </div>
                           <button 
                             type="button"
                             onClick={() => navigate(`/route/${selectedRouteId}`)}
                             className="w-full py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold flex items-center justify-center gap-1 transition-colors"
                           >
                              <span>View Route Details</span>
                              <ArrowRight size={12} />
                           </button>
                        </div>
                     </Popup>
                   </Marker>
                ))}

                <MapController route={selectedRoute} />
              </>
            )}
          </AnimatePresence>
        </MapContainer>
      </main>
    </motion.div>
  );
};


