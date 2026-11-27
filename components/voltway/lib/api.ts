import type { Route, Station, StationForecast, RouteRequest } from "../types";

const API_BASE = "/api";

interface ApiResponse<T> {
  success: boolean;
  data: T;
  error: string | null;
}

async function handleResponse<T>(res: Response): Promise<T> {
  const body: ApiResponse<T> = await res.json();
  if (!body.success) {
    throw new Error(body.error || "An unknown error occurred");
  }
  return body.data;
}

type BackendStation = {
  id: string;
  name: string;
  coordinates?: { lat: number; lng: number };
  location?: { lat: number; lng: number };
  connectorType?: string;
  chargerType?: string;
  maxPowerKw?: number;
  speedKW?: number;
  liveStatus?: string | null;
  isOperational?: boolean;
};

type BackendChargingStop = {
  station: BackendStation;
  arrivalSoc: number;
  departureSoc: number;
  chargingMinutes: number;
  waitMinutes?: number;
  forecast?: Station["forecast"];
};

type BackendRouteOption = {
  id: string;
  label: string;
  feasible?: boolean;
  routeSource?: string;
  roadLegs?: Route["roadLegs"];
  finalSoc?: number | null;
  geometry: Array<{ lat: number; lng: number }>;
  totalDistanceKm: number;
  totalTravelMinutes: number;
  totalWaitMinutes?: number;
  totalChargingCost: number;
  stops: BackendChargingStop[];
  fallback?: boolean;
};

type BackendRecommendation = {
  recommendationId?: string;
  feasible?: boolean;
  blockingGap?: Route["blockingGap"];
  bestRoute: BackendRouteOption | null;
  alternatives: BackendRouteOption[];
  fallback?: boolean;
};

function mapStation(station: BackendStation): Station {
  const location = station.location || station.coordinates || { lat: 0, lng: 0 };

  return {
    id: station.id,
    name: station.name,
    location,
    connectorType: station.connectorType || station.chargerType || "CCS2",
    speedKW: station.speedKW || station.maxPowerKw || 0,
    status: station.isOperational === false || station.liveStatus === "offline" ? "offline" : "unknown"
  };
}

function formatMinutes(minutes: number) {
  const hours = Math.floor(minutes / 60);
  const mins = Math.round(minutes % 60);
  return hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;
}

function mapRoute(
  option: BackendRouteOption,
  feasible: boolean | undefined,
  recommendationId?: string,
  recommendationFallback = false
): Route {
  return {
    id: option.id,
    finalSoc: option.finalSoc,
    roadLegs: option.roadLegs,
    roadSource: option.routeSource,
    feasible,
    approximateGeometry: option.routeSource === "heuristic",
    recommendationId,
    name: option.label,
    distance: `${Math.round(option.totalDistanceKm)} km`,
    time: formatMinutes(option.totalTravelMinutes),
    waitMinutes: option.totalWaitMinutes,
    cost: `₹${Math.round(option.totalChargingCost)}`,
    chargingStops: option.stops.map(({ station, chargingMinutes, waitMinutes, arrivalSoc, departureSoc, forecast }) => ({
      ...mapStation(station),
      waitMinutes,
      stopDuration: `${Math.round(chargingMinutes)}m`,
      SoCAtArrival: `${arrivalSoc}`,
      SoCAtDeparture: `${departureSoc}`,
      forecast: forecast && {
        availablePorts: forecast.availablePorts,
        predictedPricePerKwh: forecast.predictedPricePerKwh,
      },
    })),
    path: option.geometry,
    fallback: recommendationFallback || option.fallback === true,
  };
}

function mapRecommendation(payload: BackendRecommendation, plan: RouteRequest): { routes: Route[]; recommendationId?: string } {
  const seen = new Set<string>();
  const options = [payload.bestRoute, ...payload.alternatives].filter((route): route is BackendRouteOption => {
    if (!route || seen.has(route.id)) {
      return false;
    }
    seen.add(route.id);
    return true;
  });

  const recommendationFallback = payload.fallback === true;

  return {
    recommendationId: payload.recommendationId,
    routes: options.map((route) => {
      // The envelope describes only the best route. Either explicit veto wins.
      let feasible = route.feasible;
      if (route.id === payload.bestRoute?.id) {
        feasible = payload.feasible === false ? false : feasible ?? payload.feasible;
      }
      return { ...mapRoute(route, feasible, payload.recommendationId, recommendationFallback), plan, blockingGap: feasible === false ? payload.blockingGap : undefined };
    }),
  };
}

export const api = {
  getStations: async (): Promise<Station[]> => {
    const res = await fetch(`${API_BASE}/stations`);
    const data = await handleResponse<{ stations: BackendStation[] } | BackendStation[]>(res);
    const stations = Array.isArray(data) ? data : data.stations;
    return (stations || []).map(mapStation);
  },

  getNearbyStations: async (lat: number, lng: number): Promise<Station[]> => {
    const res = await fetch(`${API_BASE}/stations/nearby?lat=${lat}&lng=${lng}`);
    const data = await handleResponse<{ stations: BackendStation[] } | BackendStation[]>(res);
    const stations = Array.isArray(data) ? data : data.stations;
    return (stations || []).map(mapStation);
  },

  recommendRoute: async (request: RouteRequest): Promise<{ routes: Route[]; recommendationId?: string }> => {
    const res = await fetch(`${API_BASE}/route/recommend`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
    return mapRecommendation(await handleResponse<BackendRecommendation>(res), request);
  },

  getStationForecast: async (id: string): Promise<StationForecast> => {
    const res = await fetch(`${API_BASE}/forecast/station/${id}`);
    const data = await handleResponse<{ forecast: any }>(res);
    return {
      stationId: id,
      forecast: data.forecast
        ? [
            {
              hour: new Date(data.forecast.timestamp).getHours(),
              occupancy: Math.round((1 - data.forecast.availabilityRatio) * 100),
              waitMinutes: Math.round(data.forecast.predictedWaitMinutes)
            }
          ]
        : []
    };
  },

  submitSelectionFeedback: async (recommendationId: string | undefined, routeId: string): Promise<void> => {
    if (!recommendationId) {
      return;
    }

    const res = await fetch(`${API_BASE}/feedback/selection`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ recommendationId, routeId, selectionSource: "user-manual" }),
    });
    return handleResponse<void>(res);
  },

  getAnalytics: async () => {
    const res = await fetch(`${API_BASE}/analytics`);
    return handleResponse<any>(res);
  },
  submitOutcomeFeedback: async (payload: {
    recommendationId: string;
    routeId: string;
    completed: boolean;
    satisfactionScore?: number;
    actualTravelMinutes?: number;
    actualChargingCost?: number;
    actualWaitMinutes?: number;
    actualDistanceKm?: number;
    actualChargingStops?: number;
    notes?: string;
  }): Promise<void> => {
    const res = await fetch(`${API_BASE}/feedback/outcome`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return handleResponse<void>(res);
  },
};


