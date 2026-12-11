import React, { createContext, useContext, useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { flushSync } from 'react-dom';
import { Route, RouteExplanation, Station, Vehicle } from '../types';
import { api } from '../lib/api';
import { hasValidTrip, validateTripRoutes } from '../lib/tripValidation';
import {
  getGeocodedLocation,
} from '../lib/cities';
import { createSingleFlight } from '../lib/singleFlight';
import { LOADING_MESSAGES } from '../lib/loadingMessages';
import { makePlanningRequest, type PlanningOptions } from '../lib/planningRequest';
import { GENERIC_VEHICLE } from '../lib/plannerForm';
import { currentIndiaDateTime } from '../lib/indiaDateTime';

interface AppVehicle extends Vehicle {
  currentSoC: number;
}

export interface PlanTripResult {
  routes: Route[];
  selectedRouteId: string;
  recommendationId: string | null;
  routeExplanation: RouteExplanation | null;
}

interface TripContextType {
  origin: string;
  setOrigin: (s: string) => void;
  destination: string;
  setDestination: (s: string) => void;
  swapLocations: () => void;
  departure: string;
  setDeparture: (value: string) => void;
  plannedDeparture: string | null;
  vehicle: AppVehicle;
  setVehicle: (v: AppVehicle) => void;
  routes: Route[];
  setRoutes: (r: Route[]) => void;
  selectedRouteId: string | null;
  setSelectedRouteId: (id: string | null) => void;
  stations: Station[];
  isLoading: boolean;
  loadingMessage: string | null;
  error: string | null;
  setError: (s: string | null) => void;
  hasSearched: boolean;
  planTrip: (options: PlanningOptions) => Promise<PlanTripResult>;
  tripReady: boolean;
  selectedRoute: Route | null;
  /** Resolved from selectedRouteId, routes, or first route — use when selectedRoute is null */
  activeRoute: Route | null;
  recommendationId: string | null;
  routeExplanation: RouteExplanation | null;
}

const TripContext = createContext<TripContextType | undefined>(undefined);

function sessionValue(key: string): string | null {
  try { return sessionStorage.getItem(key); }
  catch { return null; }
}

function saveSessionValue(key: string, value: string): void {
  try { sessionStorage.setItem(key, value); }
  catch { /* Storage may be full or disabled; trip state remains in memory. */ }
}

export const TripProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [origin, setOriginState] = useState<string>(() =>
    sessionValue('v_origin') || ''
  );
  const [destination, setDestinationState] = useState<string>(() =>
    sessionValue('v_destination') || ''
  );
  const [departure, setDeparture] = useState(() => sessionValue('v_departure') || currentIndiaDateTime());
  const [plannedDeparture, setPlannedDeparture] = useState<string | null>(null);

  const setOrigin = useCallback((next: string) => {
    setOriginState(next);
    setDestinationState((current) => (current === next ? '' : current));
  }, []);

  const setDestination = useCallback((next: string) => {
    setDestinationState((current) => (next === origin ? current : next));
  }, [origin]);
  const [vehicle, setVehicle] = useState<AppVehicle>(() => {
    const saved = sessionValue('v_vehicle');
    let currentSoC = 90;
    try {
      const stored = saved ? JSON.parse(saved) : null;
      if (Number.isFinite(stored?.currentSoC) && stored.currentSoC >= 5 && stored.currentSoC <= 100) currentSoC = stored.currentSoC;
    } catch { /* Ignore stale or invalid session data. */ }
    return { ...GENERIC_VEHICLE, currentSoC };
  });
  const [routes, setRoutes] = useState<Route[]>([]);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [recommendationId, setRecommendationId] = useState<string | null>(null);
  const [routeExplanation, setRouteExplanation] = useState<RouteExplanation | null>(null);
  const [stations, setStations] = useState<Station[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [loadingMessage, setLoadingMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);

  useEffect(() => {
    // Older builds stored full road geometries and explanations here. Discard
    // them once so they cannot keep the site's storage quota exhausted.
    for (const key of ['v_routes_gnn_lstm_v1', 'v_selectedRouteId_gnn_lstm_v1',
      'v_recommendationId_gnn_lstm_v1', 'v_routeExplanation_gnn_lstm_v1',
      'v_plannedDeparture', 'v_hasSearched']) {
      try { sessionStorage.removeItem(key); }
      catch { /* Browsers may disable storage entirely. */ }
    }
  }, []);

  useEffect(() => {
    saveSessionValue('v_origin', origin);
    saveSessionValue('v_destination', destination);
    saveSessionValue('v_departure', departure);
    saveSessionValue('v_vehicle', JSON.stringify(vehicle));
  }, [origin, destination, departure, vehicle]);

  useEffect(() => {
    api.getStations()
      .then(data => setStations(Array.isArray(data) ? data : []))
      .catch(() => setStations([]));
  }, []);

  useEffect(() => {
    if (routes.length === 0) return;
    if (!selectedRouteId || !routes.some((route) => route.id === selectedRouteId)) {
      setSelectedRouteId(routes[0].id);
    }
  }, [routes, selectedRouteId]);

  const planningFlight = useRef(createSingleFlight<PlanTripResult>());
  const planTrip = (options: PlanningOptions): Promise<PlanTripResult> => planningFlight.current(async () => {
    setIsLoading(true);
    setLoadingMessage(LOADING_MESSAGES.ROUTE);
    setError(null);
    setRouteExplanation(null);
    try {
      const request = makePlanningRequest(
        getGeocodedLocation(origin), getGeocodedLocation(destination), departure, vehicle, options,
      );

      const data = await api.recommendRoute(request);
      const validated = validateTripRoutes(data.routes || []);

      const result: PlanTripResult = {
        routes: validated.routes,
        selectedRouteId: validated.selectedRouteId,
        recommendationId: data.recommendationId ?? null,
        routeExplanation: data.routeExplanation ?? null,
      };

      flushSync(() => {
        setRoutes(result.routes);
        setPlannedDeparture(request.departureTime);
        setRecommendationId(result.recommendationId);
        setRouteExplanation(result.routeExplanation);
        setSelectedRouteId(result.selectedRouteId);
        setHasSearched(true);
      });

      return result;
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to calculate route.";
      setError(message);
      setHasSearched(true);
      throw err;
    } finally {
      setIsLoading(false);
      setLoadingMessage(null);
    }
  });

  const selectedRoute = routes.find((r) => r.id === selectedRouteId) || null;

  const activeRoute = useMemo(() => {
    if (!routes.length) return null;
    if (selectedRouteId) {
      const match = routes.find((r) => r.id === selectedRouteId);
      if (match) return match;
    }
    return routes[0] ?? null;
  }, [routes, selectedRouteId]);

  const tripReady = hasValidTrip(routes, activeRoute?.id ?? selectedRouteId);

  return (
    <TripContext.Provider value={{
      origin, setOrigin,
      destination, setDestination,
      swapLocations: () => { setOriginState(destination); setDestinationState(origin); },
      departure, setDeparture, plannedDeparture,
      vehicle, setVehicle,
      routes, setRoutes,
      selectedRouteId, setSelectedRouteId,
      stations,
      isLoading,
      loadingMessage,
      error, setError,
      hasSearched,
      planTrip,
      tripReady,
      selectedRoute,
      activeRoute,
      recommendationId,
      routeExplanation
    }}>
      {children}
    </TripContext.Provider>
  );
};

export const useTrip = () => {
  const context = useContext(TripContext);
  if (context === undefined) {
    throw new Error('useTrip must be used within a TripProvider');
  }
  return context;
};
