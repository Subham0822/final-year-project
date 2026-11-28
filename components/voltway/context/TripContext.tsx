import React, { createContext, useContext, useState, useEffect, useCallback, useMemo } from 'react';
import { flushSync } from 'react-dom';
import { Route, Station, Vehicle, RouteRequest } from '../types';
import { api } from '../lib/api';
import { hasValidTrip, validateTripRoutes } from '../lib/tripValidation';
import {
  getGeocodedLocation,
} from '../lib/cities';
import { LOADING_MESSAGES } from '../lib/loadingMessages';

interface AppVehicle extends Vehicle {
  currentSoC: number;
}

type PlanningOptions = Pick<RouteRequest, "planningMode" | "assumedWaitMinutesPerStop" | "assumedPriceInrPerKwh">;

export interface PlanTripResult {
  routes: Route[];
  selectedRouteId: string;
  recommendationId: string | null;
}

interface TripContextType {
  origin: string;
  setOrigin: (s: string) => void;
  destination: string;
  setDestination: (s: string) => void;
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
}

const TripContext = createContext<TripContextType | undefined>(undefined);

export const TripProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [origin, setOriginState] = useState<string>(() =>
    sessionStorage.getItem('v_origin') || ''
  );
  const [destination, setDestinationState] = useState<string>(() =>
    sessionStorage.getItem('v_destination') || ''
  );
  const [departure, setDeparture] = useState(() => sessionStorage.getItem('v_departure') || '');
  const [plannedDeparture, setPlannedDeparture] = useState(() => sessionStorage.getItem('v_plannedDeparture'));

  const setOrigin = useCallback((next: string) => {
    setOriginState(next);
    setDestinationState((current) => (current === next ? '' : current));
  }, []);

  const setDestination = useCallback((next: string) => {
    setDestinationState((current) => (next === origin ? current : next));
  }, [origin]);
  const [vehicle, setVehicle] = useState<AppVehicle>(() => {
    const saved = sessionStorage.getItem('v_vehicle');
    return saved ? JSON.parse(saved) : {
      batteryCapacityKwh: 75,
      currentSoC: 90,
      efficiencyKmPerKwh: 6.5,
      maxChargingPowerKw: 200,
      connectorType: 'CCS2'
    };
  });
  const [routes, setRoutes] = useState<Route[]>(() => {
    const saved = sessionStorage.getItem('v_routes_india_v1');
    return saved ? JSON.parse(saved) : [];
  });
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(() => sessionStorage.getItem('v_selectedRouteId_india_v1'));
  const [recommendationId, setRecommendationId] = useState<string | null>(() => sessionStorage.getItem('v_recommendationId_india_v1'));
  const [stations, setStations] = useState<Station[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [loadingMessage, setLoadingMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(() => sessionStorage.getItem('v_hasSearched') === 'true');

  useEffect(() => {
    sessionStorage.setItem('v_origin', origin);
    sessionStorage.setItem('v_destination', destination);
    sessionStorage.setItem('v_departure', departure);
    sessionStorage.setItem('v_plannedDeparture', plannedDeparture || '');
    sessionStorage.setItem('v_vehicle', JSON.stringify(vehicle));
    sessionStorage.setItem('v_routes_india_v1', JSON.stringify(routes));
    sessionStorage.setItem('v_selectedRouteId_india_v1', selectedRouteId || '');
    sessionStorage.setItem('v_recommendationId_india_v1', recommendationId || '');
    sessionStorage.setItem('v_hasSearched', String(hasSearched));
  }, [origin, destination, departure, plannedDeparture, vehicle, routes, selectedRouteId, recommendationId, hasSearched]);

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

  const planTrip = async (options: PlanningOptions): Promise<PlanTripResult> => {
    setIsLoading(true);
    setLoadingMessage(LOADING_MESSAGES.ROUTE);
    setError(null);
    try {
      const originLoc = getGeocodedLocation(origin);
      const destLoc = getGeocodedLocation(destination);

      if (!originLoc || !destLoc || origin === destination) {
        throw new Error("Select a valid origin and a different destination city.");
      }

      const departureTime = departure ? `${departure}+05:30` : new Date().toISOString();
      if (Number.isNaN(Date.parse(departureTime))) {
        throw new Error("Enter a valid departure date and time in India time.");
      }

      const request: RouteRequest = {
        origin: originLoc,
        destination: destLoc,
        vehicle: {
          batteryCapacityKwh: Number(vehicle.batteryCapacityKwh),
          efficiencyKmPerKwh: Number(vehicle.efficiencyKmPerKwh),
          maxChargingPowerKw: Number(vehicle.maxChargingPowerKw),
          connectorType: vehicle.connectorType,
        },
        departureTime,
        startingSoc: Number(vehicle.currentSoC),
        reserveSoc: 10,
        safetyBufferSoc: 5,
        mode: "balanced",
        simulationScenario: "baseline",
        ...options
      };

      const data = await api.recommendRoute(request);
      const validated = validateTripRoutes(data.routes || []);

      const result: PlanTripResult = {
        routes: validated.routes,
        selectedRouteId: validated.selectedRouteId,
        recommendationId: data.recommendationId ?? null,
      };

      flushSync(() => {
        setRoutes(result.routes);
        setPlannedDeparture(departureTime);
        setRecommendationId(result.recommendationId);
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
  };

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
      recommendationId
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
