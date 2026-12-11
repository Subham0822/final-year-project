import type { Route, RouteExplanation, Station, StationForecast, RouteRequest } from "../types";
import type { AnalyticsSummary, CatalogProvenance, MeasuredTripInput, MeasuredTripRecord, PlanningAssumptions, RouteFeedbackPayload, SimulationInferenceInput } from "@/lib/types";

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
  connectorTypes?: string[] | null;
  maxPowerKw?: number;
  speedKW?: number;
  sourcePowerKw?: number | null;
  dataSource?: string | null;
  verified_at?: string | null;
  sourceUrl?: string | null;
  fieldProvenance?: Record<string, string> | null;
};

type BackendChargingStop = Pick<Station,
  "waitMinutes" | "waitBasis" | "chargingMinutes" | "chargedEnergyKwh" | "estimatedBilledEnergyKwh" |
  "chargingPowerKw" | "arrivalSoc" | "departureSoc" | "chargingCost" | "costBasis" |
  "pricePerKwh" | "postedQuote" | "availabilityState" | "forecast" |
  "expectedArrivalAt" | "expectedDepartureAt"> & {
  station: BackendStation;
  listedConnectorPowerKw?: number;
};

type BackendRouteOption = {
  id: string;
  label: string;
  feasible?: boolean;
  routeSource?: string;
  providerDriveMinutes?: number | null;
  providerEtaVersion?: number;
  totalDriveMinutes?: number;
  totalChargingMinutes?: number;
  roadLegs?: Route["roadLegs"];
  modelComparison?: Route["modelComparison"];
  expectedArrivalAt?: string;
  simulationTimelinePasses?: number;
  finalSoc?: number | null;
  minimumArrivalSoc?: number | null;
  routeCategory?: Route["routeCategory"];
  weightedScore?: number;
  objectives?: Route["objectives"];
  geometry: Array<{ lat: number; lng: number }>;
  totalDistanceKm: number;
  totalTravelMinutes: number | null;
  plannedMinutes?: number;
  totalWaitMinutes?: number | null;
  totalChargingCost: number | null;
  timeBasis?: Route["timeBasis"];
  planningMode?: Route["planningMode"];
  roadProvenance?: Route["roadProvenance"];
  stops: BackendChargingStop[];
  fallback?: boolean;
  prediction?: Route["prediction"];
} & Pick<Route, "energyEstimateKwh" | "waitEstimateMinutes" | "chargingCostEstimateInr" | "costRankingNote">;

type BackendRecommendation = {
  routeExplanation?: RouteExplanation | null;
  prediction?: Route["prediction"] | {
    basis: "mixed";
    requestedInputs: SimulationInferenceInput;
    modeledRouteCount: number;
    fallbackRouteCount: number;
  };
  frozenRoadScenario?: Route["frozenRoadScenario"];
  recommendationId?: string;
  catalogProvenance?: CatalogProvenance;
  assumptions?: PlanningAssumptions;
  feasible?: boolean;
  blockingGap?: Route["blockingGap"];
  reason?: string;
  routes?: BackendRouteOption[];
  bestRoute: BackendRouteOption | null;
  alternatives: BackendRouteOption[];
  fallback?: boolean;
};

function mapStation(station: BackendStation, requestedConnector?: string): Station {
  const location = station.location || station.coordinates || { lat: 0, lng: 0 };

  return {
    id: station.id,
    name: station.name,
    location,
    connectorTypes: station.connectorTypes ?? (station.connectorType ? [station.connectorType] : []),
    connectorType: station.connectorTypes?.find(connector => connector.toLowerCase() === requestedConnector?.trim().toLowerCase())
      || station.connectorType || "Unknown",
    speedKW: station.sourcePowerKw ?? station.speedKW ?? station.maxPowerKw ?? 0,
    listedPowerKW: station.sourcePowerKw,
    isSynthetic: station.dataSource === "synthetic",
    listingVerifiedAt: station.verified_at,
    sourceUrl: station.sourceUrl,
    fieldProvenance: station.fieldProvenance,
    status: "unknown"
  };
}

function formatMinutes(minutes: number) {
  const rounded = Math.round(minutes);
  const hours = Math.floor(rounded / 60);
  const mins = rounded % 60;
  return hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;
}

function mapRoute(
  option: BackendRouteOption,
  feasible: boolean | undefined,
  recommendationId: string | undefined,
  recommendationFallback: boolean,
  plan: RouteRequest
): Route {
  const plannedMinutes = option.plannedMinutes ?? option.totalTravelMinutes ?? option.totalDriveMinutes ?? 0;
  const chargingCost = option.totalChargingCost ?? null;
  return {
    id: option.id,
    plan,
    finalSoc: option.finalSoc,
    minimumArrivalSoc: option.minimumArrivalSoc,
    routeCategory: option.routeCategory,
    weightedScore: option.weightedScore,
    objectives: option.objectives,
    roadLegs: option.roadLegs,
    modelComparison: option.modelComparison,
    sourceDescriptions: {
      road: sourceLabel("road", option.roadLegs, option.routeSource ?? option.roadProvenance?.source),
      energy: sourceLabel("energy", option.roadLegs),
    },
    energyEstimateKwh: option.energyEstimateKwh,
    waitEstimateMinutes: option.waitEstimateMinutes,
    chargingCostEstimateInr: option.chargingCostEstimateInr,
    costRankingNote: option.costRankingNote,
    expectedArrivalAt: option.expectedArrivalAt,
    simulationTimelinePasses: option.simulationTimelinePasses,
    roadSource: option.routeSource,
    providerDriveMinutes: option.providerDriveMinutes,
    providerEtaVersion: option.providerEtaVersion,
    totalDriveMinutes: option.totalDriveMinutes,
    totalChargingMinutes: option.totalChargingMinutes,
    feasible,
    approximateGeometry: option.routeSource === "heuristic" || option.routeSource === "frozen_osrm" ||
      option.roadProvenance?.geometryBasis === "approximate_waypoint_lines",
    recommendationId,
    name: option.label,
    distance: `${Math.round(option.totalDistanceKm)} km`,
    distanceKm: option.totalDistanceKm,
    time: formatMinutes(plannedMinutes),
    plannedMinutes,
    totalTravelMinutes: option.totalTravelMinutes,
    waitMinutes: option.totalWaitMinutes ?? null,
    chargingCost,
    timeBasis: option.timeBasis,
    planningMode: option.planningMode,
    roadProvenance: option.roadProvenance,
    cost: chargingCost === null ? "Unknown" : `₹${Math.round(chargingCost)}`,
    chargingStops: option.stops.map(({ station, listedConnectorPowerKw, forecast, ...stop }) => ({
      ...mapStation(station, plan.vehicle?.connectorType),
      ...stop,
      listedPowerKW: listedConnectorPowerKw ?? station.sourcePowerKw,
      speedKW: listedConnectorPowerKw ?? station.sourcePowerKw ?? station.speedKW ?? station.maxPowerKw ?? 0,
      forecast: option.planningMode === "demo" ? forecast : null,
    })),
    path: option.geometry,
    fallback: recommendationFallback || option.fallback === true,
  };
}

function mapRecommendation(payload: BackendRecommendation, plan: RouteRequest): { routes: Route[]; recommendationId?: string; routeExplanation?: RouteExplanation | null } {
  if (plan.planningMode === "normal" && payload.prediction?.basis !== "gnn_lstm") {
    throw new Error("GNN/LSTM model results are unavailable. No route recommendation was accepted.");
  }
  if (!payload.bestRoute && payload.feasible === false) {
    throw new Error(payload.reason || "No GNN-predicted route meets the battery reserve and connector requirements.");
  }
  const seen = new Set<string>();
  const options = [payload.bestRoute, ...(payload.routes ?? payload.alternatives)].filter((route): route is BackendRouteOption => {
    if (!route || seen.has(route.id)) {
      return false;
    }
    seen.add(route.id);
    return true;
  });

  const recommendationFallback = payload.fallback === true;

  return {
    recommendationId: payload.recommendationId,
    routeExplanation: payload.routeExplanation,
    routes: options.map((route) => {
      // The envelope describes only the best route. Either explicit veto wins.
      let feasible = route.feasible;
      if (route.id === payload.bestRoute?.id) {
        feasible = payload.feasible === false ? false : feasible ?? payload.feasible;
      }
      return {
        ...mapRoute(route, feasible, payload.recommendationId, recommendationFallback, plan),
        prediction: route.prediction
          ? { ...route.prediction, requestedInputs: payload.prediction?.requestedInputs ?? plan.simulationInference } as Route["prediction"]
          : payload.prediction?.basis === "mixed" ? undefined : payload.prediction,
        frozenRoadScenario: payload.frozenRoadScenario,
        catalogProvenance: payload.catalogProvenance,
        assumptions: payload.assumptions,
        blockingGap: feasible === false ? payload.blockingGap : undefined,
      };
    }),
  };
}

export const api = {
  getStations: async (): Promise<Station[]> => {
    const res = await fetch(`${API_BASE}/stations`);
    const data = await handleResponse<{ stations: BackendStation[] } | BackendStation[]>(res);
    const stations = Array.isArray(data) ? data : data.stations;
    return (stations || []).map(station => mapStation(station));
  },

  getNearbyStations: async (lat: number, lng: number): Promise<Station[]> => {
    const res = await fetch(`${API_BASE}/stations/nearby?lat=${lat}&lng=${lng}`);
    type NearbyEntry = { station: BackendStation } | BackendStation;
    const data = await handleResponse<{ stations: NearbyEntry[] } | NearbyEntry[]>(res);
    const entries = Array.isArray(data) ? data : data.stations;
    return (entries || []).map(entry => mapStation("station" in entry ? entry.station : entry));
  },

  recommendRoute: async (request: RouteRequest): Promise<{ routes: Route[]; recommendationId?: string; routeExplanation?: RouteExplanation | null }> => {
    const res = await fetch(`${API_BASE}/route/recommend`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
    return mapRecommendation(await handleResponse<BackendRecommendation>(res), request);
  },

  getStationForecast: async (id: string, demo = false): Promise<StationForecast> => {
    const res = await fetch(`${API_BASE}/forecast/station/${encodeURIComponent(id)}?demo=${demo}`);
    return handleResponse<StationForecast>(res);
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
    return handleResponse<AnalyticsSummary>(res);
  },
  submitOutcomeFeedback: async (payload: RouteFeedbackPayload): Promise<void> => {
    const res = await fetch(`${API_BASE}/feedback/outcome`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return handleResponse<void>(res);
  },
  submitMeasuredTrip: async (payload: MeasuredTripInput): Promise<MeasuredTripRecord> => {
    const res = await fetch(`${API_BASE}/measured-trips`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    return handleResponse<MeasuredTripRecord>(res);
  },
  getMeasuredTrip: async (id: string): Promise<MeasuredTripRecord> => {
    const res = await fetch(`${API_BASE}/measured-trips/${encodeURIComponent(id)}`);
    return handleResponse<MeasuredTripRecord>(res);
  },
};



type Leg = {routeSource?:string;provenance?:{source?:string};energyEstimateKwh?:{source:string}};
const road:Record<string,string>={osrm:'OSRM',mapbox:'Mapbox',heuristic:'approximate',frozen_osrm:'approximate (saved OSRM geometry)',mixed:'mixed'};
const energy:Record<string,string>={gnn_synthetic:'GNN (synthetic training)',physics:'physics',physics_fallback:'physics (fallback)',ridge_simulated:'simulated',hybrid_simulated:'simulated (experimental hybrid)'};
export function sourceLabel(kind:'road'|'energy',legs:Leg[]|undefined,routeSource?:string) {
  const labels=kind==='road'?road:energy;
  const sources=legs?.map(l=>kind==='road'?l.routeSource??l.provenance?.source:l.energyEstimateKwh?.source)??[];
  if(!sources.length && kind==='road') sources.push(routeSource);
  const translated=sources.map(s=>s&&labels[s]?labels[s]:'unknown');
  const unique=new Set(translated);
  return {label:unique.size>1?'mixed':translated[0]??'unknown',tooltip:translated.map((label,i)=>`Leg ${i+1}: ${label}${sources[i]==='physics_fallback'?'; the trained model was not used here':''}`).join('. ')||'Source was not returned by the API.'};
}
