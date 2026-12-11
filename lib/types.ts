export type Coordinates = {
  lat: number;
  lng: number;
};

export type LocationOption = Coordinates & {
  id: string;
  label: string;
  state: string;
};

export type Station = {
  id: string;
  name: string;
  operator: string;
  city: string;
  state: string;
  coordinates: Coordinates;
  chargerType: string;
  connectorType: string;
  connectorTypes?: string[] | null;
  sourcePowerKw?: number | null;
  sourcePortCount?: number | null;
  sourceUrl?: string | null;
  sourceIds?: string[] | null;
  sourceVerifiedAt?: string | null;
  verified_at?: string | null;
  fieldProvenance?: Record<string, string> | null;
  historicalStatus?: string | null;
  historicalStatusTypeId?: number | null;
  historicalStatusUpdatedAt?: string | null;
  historicalOperational?: boolean | null;
  dataSource?: string | null;
  availabilityState: "unknown";
  availablePorts: null;
};

export type Estimate = {
  value: number | null;
  low: number | null;
  high: number | null;
  source: string;
  as_of: string | null;
};

type MeasuredTripVehicleModel = keyof typeof import("../data/measured-trip-vehicles.json");

export type MeasuredTripInput = {
  consent: true;
  vehicleModel: MeasuredTripVehicleModel;
  recommendationId: string;
  routeId: string;
  departedAt: string;
  arrivedAt: string;
  startSoc?: number | null;
  endSoc?: number | null;
  startOdometerKm?: number | null;
  endOdometerKm?: number | null;
  distanceKm?: number | null;
  actualDrivingEnergyKwh?: number | null;
  drivingEnergyInstrument?: "trip_computer" | "bms" | "cumulative_meter" | "unknown" | null;
  drivingEnergyUnit?: "kWh" | null;
  charged?: boolean | null;
  energyAddedKwh?: number | null;
  chargingStartedAt?: string | null;
  chargingEndedAt?: string | null;
  waitMinutes?: number | null;
  amountPaidInr?: number | null;
  stationId?: string | null;
  ambientC: number;
  acOn: boolean;
  passengerCount: number;
  cargoLoadKg?: number | null;
};

export type MeasuredTripRecord = Omit<MeasuredTripInput, "vehicleModel" | "recommendationId"> & {
  vehicleModel: string;
  recommendationId?: string;
  plannedAt?: string;
  usable?: boolean;
  exclusionReasons?: string[];
  id: string;
  recordedAt: string;
  source: "measured";
};

export type VehicleInput = {
  batteryCapacityKwh: number;
  efficiencyKmPerKwh: number;
  maxChargingPowerKw: number;
  connectorType: string;
  k_energy?: number;
};

export type RecommendationMode = "balanced" | "fastest" | "cheapest";

export type SimulationScenario = "baseline" | "peak_traffic" | "high_station_demand" | "price_surge";

export type OptimizationPreferenceKey = "time" | "cost" | "batteryUsage" | "waitTime";

export type OptimizationPreferences = Record<OptimizationPreferenceKey, number>;

export type LiveContext = {
  refreshToken?: string;
};

export type PlanningMode = "normal" | "demo";
export type CostBasis = "unknown" | "no_charging" | "posted_quote" | "planner_assumption" | "user_assumption" | "simulated";
export type WaitBasis = Exclude<CostBasis, "posted_quote">;
export type TimeBasis = "drive_and_charge_excludes_unknown_wait" | "planned_with_wait" | "preview_drive_only";

export type RoadProvenance = {
  source: string;
  profile?: string;
  dataVersion: string | null;
  versionStatus: "pinned" | "unpinned" | "operator_declared";
  etaBasis?: "provider_estimate" | "time_band_assumption_v1" | "gnn_synthetic";
  geometryBasis?: "approximate_waypoint_lines" | null;
} | {
  source: "frozen_osrm";
  provider: "osrm";
  dataVersion?: null;
  profile: "driving";
  isRealtime: false;
  etaBasis: "historical_provider_estimate";
  geometryBasis: "approximate_waypoint_lines";
  sourceReceipt?: string;
  legIndex?: number;
  from?: string;
  to?: string;
  distanceMetres?: number;
  rawDriveSeconds?: number;
  versionStatus?: never;
};

export type FrozenRoadScenario = {
  status: "available";
  id: "tirupati-kavali";
  source: "frozen_osrm";
  provider: "osrm";
  isRealtime: false;
  sourceReceipt: string;
  sourceUrl: string;
  acquiredAt: string;
  providerGraphDataVersion: string | null;
  geometryBasis: "approximate_waypoint_lines";
  candidatePool: "preset_corridor_only";
  referenceDistanceBasis: "sum_of_frozen_legs";
} | {
  status: "unavailable";
  reason: "unsupported_frozen_trip" | "frozen_station_unavailable" | "reference_unavailable";
};

export type CatalogProvenance = {
  datasetVersion: string;
  sourceRevision: string | null;
  catalogSha256: string;
  isSynthetic: boolean;
};

export type PlanningAssumptions = {
  version: string;
  vehicleBasis: "user_assumption";
  vehicle: VehicleInput;
  waitMinutesPerStop: number | null;
  priceInrPerKwh: number | null;
  chargingTimeFactor: number;
  billingEfficiency: number;
  energySpread?: number;
};

export type PostedQuote = {
  connectorType: string;
  sourceUrl: string;
  paymentPlan: string;
  effectiveFrom: string;
  validUntil: string;
  currency: "INR";
  taxTreatment: "included";
  feeCoverage: "complete";
  inrPerKwh: number;
  sessionFeeInr: number;
  parkingFeeInr: number;
  idleFeeInrPerMinute: 0;
};

export type SimulationInferenceInput = {
  vehicleId: "tata-nexon-ev-45-india";
  rain: boolean;
  ambientC: number;
  payloadKg: number;
  hvacKw: number;
};

export type NeuralPrediction = {
  basis: "gnn_lstm";
  outcomeModel: "GNN";
  selectorModel: "LSTM";
  syntheticLabels: true;
  assumptions?: {
    ambientC: number;
    windKmh: number;
    rain: boolean;
    payloadKg: number;
    missingWaitMinutesPerStop: number;
    missingPriceInrPerKwh: number;
  };
  requestedInputs?: undefined;
};

export type SimulationPrediction = NeuralPrediction | {
  schemaVersion: 1;
  simulationOnly: true;
  requestedInputs: SimulationInferenceInput;
} & ({
  basis: "deterministic_demo";
  reason: string;
} | {
  basis: "simulation_bundle";
  bundleSha256: string;
  energyBasis: "max_simulation_and_physics_floor";
  modelVersion: string | number;
  modelSchema: string | number;
  source: string;
  bundleCreatedAt: string;
  energyModel?: "hybrid_simulated" | "ridge_simulated" | "mixed";
  energyModelCard?: {
    estimator: string;
    source: "synthetic_simulation";
    simulationOnly: true;
    calibrationRelativeError90: number;
    intervalFloorRelative: number;
    modelSha256: string;
    limitations: string;
  } | null;
});

export type TripRequest = {
  origin: Coordinates & { label?: string };
  destination: Coordinates & { label?: string };
  departureTime: string;
  startingSoc: number;
  reserveSoc: number;
  safetyBufferSoc?: number;
  simulateAcUsage?: boolean;
  energySpread?: number;
  vehicle: VehicleInput;
  mode: RecommendationMode;
  preferences?: OptimizationPreferences;
  planningMode?: PlanningMode;
  assumedWaitMinutesPerStop?: number | null;
  assumedPriceInrPerKwh?: number | null;
  syntheticWaitPrice?: boolean;
  simulationScenario?: SimulationScenario;
  simulationInference?: SimulationInferenceInput;
  liveContext?: LiveContext;
};

export type ForecastSnapshot = {
  stationId: string;
  availablePorts: number;
  availabilityRatio: number;
  predictedWaitMinutes: number;
  /** Legacy alias for the planning price. */
  currentPricePerKwh: number;
  planningPricePerKwh?: number;
  planningPriceBasis?: "historical_source" | "estimate" | "synthetic";
  observedPricePerKwh?: number | null;
  predictedPricePerKwh: number | null;
  predictedAvailabilityProbability?: number;
  predictedOccupiedPorts?: number;
  modelWaitMinutes?: number | null;
  waitEstimateBasis?: "simulation_bundle" | "deterministic_demo_baseline_stop" | null;
  trafficMultiplier: number;
  timestamp: string;
  confidence: number;
  demandIndex: number;
  forecastConfidence?: number;
  availabilityConfidence?: number;
  priceConfidence?: number;
  waitTimeConfidence?: number;
  probabilityAvailable?: number;
  peakHour?: boolean;
  congestionFactor?: number;
  surgeMultiplier?: number;
  demandLevel?: "low" | "moderate" | "high";
  comparison?: {
    baselineWaitMinutes?: number;
    baselinePricePerKwh?: number;
  };
  validation?: {
    source?: string;
  };
  labelOrigin: "synthetic";
  isSimulated: true;
  isRealtime: false;
  forecastSource: "heuristic_simulation";
};

export type ChargingStop = {
  expectedArrivalAt?: string;
  expectedDepartureAt?: string;
  station: Station;
  arrivalSoc: number;
  departureSoc: number;
  chargedEnergyKwh: number;
  chargingMinutes: number;
  chargingCost: number | null;
  costBasis: CostBasis;
  postedQuote: PostedQuote | null;
  pricePerKwh: number | null;
  waitMinutes: number | null;
  waitBasis: WaitBasis;
  availabilityState: "unknown" | "simulated";
  chargingPowerKw: number;
  listedConnectorPowerKw: number;
  estimatedBilledEnergyKwh: number | null;
  forecast: ForecastSnapshot | null;
  lowBufferRisk?: boolean;
  tightReachability?: boolean;
};

export type RouteStep = {
  instruction: string;
  distanceKm: number;
  durationMinutes: number;
  maneuver: string;
  roadName?: string;
};

export type RouteSegmentPrediction = {
  label: string;
  from: string;
  to: string;
  distanceKm: number;
  durationMinutes: number;
  averageSpeedKph: number;
  socStart: number;
  socEnd: number;
  driveEnergyKwh: number;
  auxiliaryEnergyKwh: number;
  totalEnergyKwh: number;
  trafficMultiplier: number;
  stopGoEvents: number;
  elevationGainM: number;
  elevationLossM: number;
  netElevationDeltaM: number;
  routeSteps?: RouteStep[];
};

export type RouteObjectives = {
  timeMinutes: number;
  cost: number | null;
  batteryUsageKwh: number;
  batteryUsagePercent: number;
  waitTimeMinutes: number | null;
};

export type RouteTradeoffPoint = {
  routeId: string;
  label: string;
  x: number;
  y: number;
  bubbleSize: number;
  bubbleLabel: string;
};

export type ScoreContribution = {
  label: string;
  value: number;
  displayValue: string;
  weight: number;
  impact: "penalty" | "boost";
  normalizedMagnitude: number;
};

export type RejectedRouteComparison = {
  routeId: string;
  routeLabel: string;
  scoreGap: number;
  costDelta: number;
  timeDelta: number;
  availabilityDelta: number;
  verdict: string;
};

export type LiveNetworkSnapshot = {
  isRealtime: false;
  isSimulated: boolean;
  availabilityState: "unknown" | "simulated";
  refreshedAt: string;
  trafficLevel: "light" | "moderate" | "heavy" | null;
  trafficMultiplier: number | null;
  averageAvailabilityRatio: number | null;
  averagePredictedPricePerKwh: number | null;
  monitoredStations: number;
};

export type StationNetworkSummary = {
  count: number;
  live: boolean;
  isSynthetic?: boolean;
  provider: string;
  connectorType: string;
  fetchedAt: string;
};

export type RouteOption = {
  modelComparison?: {
    evidence: "synthetic_model_scenario";
    scope: "selected_road_legs";
    physicsEnergyKwh: number;
    regionalRidgeEnergyKwh: number;
    hybridResidualEnergyKwh: number | null;
    ridgeDriveMinutes: number;
    providerDriveMinutes: number | null;
  } | null;
  expectedArrivalAt?: string;
  simulationTimelinePasses?: number;
  roadLegs?: {
    distanceKm: number;
    durationMinutes: number;
    energyKwh: number;
    energyEstimateKwh?: Estimate;
    modelEnergyKwh?: number;
    physicsEnergyFloorKwh?: number;
    arrivalSoc: number;
    providerDriveMinutes?: number | null;
    routeSource?: string;
    provenance?: RoadProvenance;
    expectedArrivalAt?: string;
    expectedDepartureAt?: string;
  }[];
  feasible?: boolean;
  id: string;
  label: string;
  routeCategory?: "recommended" | "fastest" | "cheapest";
  routeVariant?: "direct" | "one-stop" | "multi-stop";
  geometry: Coordinates[];
  routePolyline?: string;
  segments?: RouteSegmentPrediction[];
  totalDistanceKm: number;
  totalDriveMinutes: number;
  providerDriveMinutes?: number | null;
  providerEtaVersion?: number;
  totalChargingMinutes: number;
  totalWaitMinutes: number | null;
  totalTravelMinutes: number | null;
  plannedMinutes: number;
  timeBasis: TimeBasis;
  totalChargingCost: number | null;
  energyEstimateKwh?: Estimate;
  waitEstimateMinutes?: Estimate;
  chargingCostEstimateInr?: Estimate;
  costRankingNote?: string;
  planningMode: PlanningMode;
  roadProvenance: RoadProvenance;
  detourKm: number;
  finalSoc?: number | null;
  minimumArrivalSoc?: number | null;
  safetyBufferSoc?: number;
  totalEnergyKwh?: number;
  availabilityProbability?: number | null;
  warnings?: string[];
  score: number;
  weightedScore?: number;
  paretoRank?: number;
  isParetoOptimal?: boolean;
  dominanceCount?: number;
  objectives?: RouteObjectives;
  explanation: {
    distanceScore: number;
    timeScore: number;
    priceScore: number | null;
    availabilityScore: number | null;
    detourScore: number;
    trafficScore?: number;
    congestionScore?: number;
    scoreBreakdown?: {
      costContribution: ScoreContribution;
      timeContribution: ScoreContribution;
      availabilityContribution: ScoreContribution;
      detourContribution?: ScoreContribution;
      energyContribution?: ScoreContribution;
    };
    whyChosen?: string;
    chosenBecause?: string[];
    rejectedRouteComparisons?: RejectedRouteComparison[];
    summary: string;
    tradeoffSummary?: string;
  };
  routeSource: "heuristic" | "osrm" | "mapbox" | "google" | "mixed" | "frozen_osrm";
  stops: ChargingStop[];
};

export type RecommendationResponse = {
  routeExplanation?: {
    routeId: string | null;
    summary: string;
    source: "gemini_route_comparison" | "verified_local_comparison";
  } | null;
  prediction?: SimulationPrediction;
  frozenRoadScenario?: FrozenRoadScenario;
  recommendationId?: string;
  bestRoute: RouteOption | null;
  alternatives: RouteOption[];
  paretoRoutes: RouteOption[];
  directDistanceKm: number;
  feasible: boolean;
  fallback?: boolean;
  reason?: string;
  generatedAt: string;
  routeSource: "heuristic" | "osrm" | "mapbox" | "google" | "mixed" | "frozen_osrm";
  simulationScenario?: SimulationScenario;
  planningMode: PlanningMode;
  catalogProvenance: CatalogProvenance;
  assumptions: PlanningAssumptions;
  optimization: {
    strategy: "pareto-dynamic-weighted" | "gnn-lstm";
    preferences: OptimizationPreferences;
    frontierSize: number;
    tradeoffChart: RouteTradeoffPoint[];
  };
  liveSnapshot?: LiveNetworkSnapshot;
};

export type SelectionSource = "recommended-default" | "user-manual";

export type LegObservation = {
  legIndex: number;
  departedAt?: string;
  arrivedAt?: string;
  departureSoc?: number;
  arrivalSoc?: number;
  batteryUsedKwh?: number;
  waitMinutes?: number;
  billedKwh?: number;
  billedInr?: number;
};

export type RouteFeedbackPayload = {
  recommendationId: string;
  routeId: string;
  completed: boolean;
  satisfactionScore?: number | null;
  actualTravelMinutes?: number | null;
  actualChargingCost?: number | null;
  actualWaitMinutes?: number | null;
  actualDistanceKm?: number | null;
  actualChargingStops?: number | null;
  notes?: string | null;
  observation?: {
    consent: true;
    journeyId?: string;
    source: "measured" | "synthetic";
    country: string;
    actualLegs: LegObservation[];
  };
};

export type AnalyticsSummary = {
  totals: {
    recommendations: number;
    selections: number;
    feedbackEntries: number;
    retrainingSamples: number;
    feedbackCoverage: number;
  };
  measuredTripPilot: {
    savedTrips: number;
    usableTrips: number;
  };
  routeChoiceBreakdown: Array<{
    routeLabel: string;
    selections: number;
  }>;
  modeBreakdown: Array<{
    mode: RecommendationMode;
    count: number;
  }>;
  predictionAccuracy: {
    travelMinutesMae: number | null;
    chargingCostMae: number | null;
    waitMinutesMae: number | null;
  };
  matchedOutcomeCounts?: {
    travelMinutes: number;
    chargingCost: number;
    waitMinutes: number;
  };
  recentOutcomes: Array<{
    recommendationId: string;
    routeId: string;
    routeLabel: string;
    submittedAt: string;
    completed: boolean;
    satisfactionScore: number | null;
    predictedTravelMinutes: number | null;
    actualTravelMinutes: number | null;
    predictedChargingCost: number | null;
    actualChargingCost: number | null;
    predictedWaitMinutes: number | null;
    actualWaitMinutes: number | null;
    mode: RecommendationMode;
    notes: string | null;
    outcomeSource: "measured" | "synthetic" | "unknown";
    fieldStudyEligible: boolean;
  }>;
  trainingExportUrl: string;
};
