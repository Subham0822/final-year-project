import type { CatalogProvenance, CostBasis, Estimate, ForecastSnapshot, FrozenRoadScenario, PlanningAssumptions, PlanningMode, PostedQuote, RecommendationMode, RoadProvenance, RouteOption, SimulationInferenceInput, SimulationPrediction, SimulationScenario, TimeBasis, WaitBasis } from "@/lib/types";
export interface Location {
  lat: number;
  lng: number;
}

export interface GeocodedLocation extends Location {
  label: string;
}

export interface Station {
  id: string;
  name: string;
  location: Location;
  connectorType: string;
  connectorTypes?: string[];
  speedKW: number;
  listedPowerKW?: number | null;
  isSynthetic?: boolean;
  listingVerifiedAt?: string | null;
  status: 'available' | 'busy' | 'offline' | 'unknown';
  waitMinutes?: number | null;
  waitBasis?: WaitBasis;
  chargingMinutes?: number;
  chargedEnergyKwh?: number;
  estimatedBilledEnergyKwh?: number | null;
  chargingPowerKw?: number;
  arrivalSoc?: number;
  departureSoc?: number;
  expectedArrivalAt?: string;
  expectedDepartureAt?: string;
  chargingCost?: number | null;
  costBasis?: CostBasis;
  pricePerKwh?: number | null;
  postedQuote?: PostedQuote | null;
  sourceUrl?: string | null;
  fieldProvenance?: Record<string, string> | null;
  availabilityState?: "unknown" | "simulated";
  forecast?: Partial<Pick<ForecastSnapshot,
    "availablePorts" | "predictedPricePerKwh" | "predictedAvailabilityProbability" |
    "predictedOccupiedPorts" | "modelWaitMinutes" | "waitEstimateBasis"
  >> | null;
}

export interface Route {
  sourceDescriptions?: {road: {label:string;tooltip:string};energy: {label:string;tooltip:string}};
  id: string;
  recommendationId?: string;
  feasible?: boolean;
  plan?: RouteRequest;
  providerDriveMinutes?: number | null;
  providerEtaVersion?: number;
  totalDriveMinutes?: number;
  totalChargingMinutes?: number;
  expectedArrivalAt?: string;
  simulationTimelinePasses?: number;
  prediction?: SimulationPrediction;
  frozenRoadScenario?: FrozenRoadScenario;
  roadLegs?: RouteOption["roadLegs"];
  modelComparison?: RouteOption["modelComparison"];
  energyEstimateKwh?: Estimate;
  waitEstimateMinutes?: Estimate;
  chargingCostEstimateInr?: Estimate;
  costRankingNote?: string;
  finalSoc?: number | null;
  minimumArrivalSoc?: number | null;
  routeCategory?: RouteOption["routeCategory"] | null;
  weightedScore?: number;
  objectives?: RouteOption["objectives"];
  roadSource?: string;
  blockingGap?: { code: string; detail: string };
  approximateGeometry?: boolean;
  name: string;
  distance: string;
  time: string;
  waitMinutes: number | null;
  distanceKm: number;
  plannedMinutes: number;
  totalTravelMinutes: number | null;
  chargingCost: number | null;
  timeBasis?: TimeBasis;
  planningMode?: PlanningMode;
  roadProvenance?: RoadProvenance;
  catalogProvenance?: CatalogProvenance;
  assumptions?: PlanningAssumptions;
  cost: string;
  chargingStops: Station[];
  path: Location[];
  /** Set when the backend used approximate fallback routing. */
  fallback?: boolean;
}

export type RouteExplanation = {
  routeId: string | null;
  summary: string;
  source: 'gemini_route_comparison' | 'verified_local_comparison';
  comparisons?: { route_rank: number; metric: string; relation: 'lower' | 'higher' | 'equal' }[];
};

export interface Vehicle {
  batteryCapacityKwh: number;
  efficiencyKmPerKwh: number;
  maxChargingPowerKw: number;
  connectorType: string;
  k_energy?: number;
}

export interface RouteRequest {
  origin: GeocodedLocation;
  destination: GeocodedLocation;
  vehicle: Vehicle;
  departureTime: string;
  startingSoc: number;
  reserveSoc: number;
  safetyBufferSoc: number;
  energySpread?: number;
  mode: RecommendationMode;
  simulationScenario: SimulationScenario;
  simulationInference?: SimulationInferenceInput;
  planningMode?: PlanningMode;
  assumedWaitMinutesPerStop?: number | null;
  assumedPriceInrPerKwh?: number | null;
  syntheticWaitPrice?: boolean;
}

export interface StationForecast {
  forecast: { timestamp: string; availablePorts: number; predictedWaitMinutes: number } | null;
  availabilityState: "unknown" | "simulated";
  isSimulated: boolean;
}
