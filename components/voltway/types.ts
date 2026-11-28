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
  speedKW: number;
  listedPowerKW?: number | null;
  isSynthetic?: boolean;
  listingVerifiedAt?: string | null;
  status: 'available' | 'busy' | 'offline' | 'unknown';
  waitMinutes?: number;
  stopDuration?: string;
  SoCAtArrival?: string;
  SoCAtDeparture?: string;
  forecast?: {
    availablePorts?: number;
    predictedPricePerKwh?: number;
  };
}

export interface Route {
  id: string;
  recommendationId?: string;
  feasible?: boolean;
  plan?: RouteRequest;
  providerDriveMinutes?: number | null;
  providerEtaVersion?: number;
  totalDriveMinutes?: number;
  roadLegs?: { distanceKm: number; durationMinutes: number; energyKwh: number; providerDriveMinutes?: number | null; routeSource?: string }[];
  finalSoc?: number | null;
  roadSource?: string;
  blockingGap?: { code: string; detail: string };
  approximateGeometry?: boolean;
  name: string;
  distance: string;
  time: string;
  waitMinutes?: number;
  cost: string;
  chargingStops: Station[];
  path: Location[];
  /** Set when the backend used approximate fallback routing. */
  fallback?: boolean;
}

export interface Vehicle {
  batteryCapacityKwh: number;
  efficiencyKmPerKwh: number;
  maxChargingPowerKw: number;
  connectorType: string;
}

export interface RouteRequest {
  origin: GeocodedLocation;
  destination: GeocodedLocation;
  vehicle: Vehicle;
  departureTime: string;
  startingSoc: number;
  reserveSoc: number;
  safetyBufferSoc: number;
  mode: "balanced";
  simulationScenario: "baseline";
}

export interface ForecastEntry {
  hour: number;
  occupancy: number;
  waitMinutes: number;
}

export interface StationForecast {
  stationId: string;
  forecast: ForecastEntry[];
}
