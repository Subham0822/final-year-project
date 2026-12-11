import type {
  AnalyticsSummary,
  ForecastSnapshot,
  MeasuredTripInput,
  MeasuredTripRecord,
  RecommendationResponse,
  RouteFeedbackPayload,
  StationNetworkSummary,
  TripRequest
} from "./types";

const serviceUrl = process.env.API_GATEWAY_URL || process.env.PYTHON_SERVICE_URL || "http://127.0.0.1:8000";

type ApiEnvelope<T> =
  | {
      success: true;
      data: T;
      error: null;
    }
  | {
      success: false;
      data: null;
      error: string;
    };

export class PythonServiceError extends Error {
  constructor(
    message: string,
    public readonly status: number
  ) {
    super(message);
    this.name = "PythonServiceError";
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${serviceUrl}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers
    }
  });

  const payload = await response.json().catch(() => null);

  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "error" in payload && payload.error
        ? String(payload.error)
        : payload && typeof payload === "object" && "detail" in payload
        ? String(payload.detail)
        : `Python service error: ${response.status}`;
    throw new PythonServiceError(detail, response.status);
  }

  if (payload && typeof payload === "object" && "success" in payload) {
    const envelope = payload as ApiEnvelope<T>;
    if (!envelope.success) {
      throw new PythonServiceError(envelope.error, response.status);
    }
    return envelope.data;
  }

  return payload as T;
}

export async function requestRecommendation(payload: TripRequest): Promise<RecommendationResponse> {
  return requestJson<RecommendationResponse>("/route/recommend", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export async function requestDeepRouteResearch(payload: {
  corridorId?: string; hour: number; weekend?: boolean; rain: boolean; ambientC: number; windKmh: number;
  startingSoc: number; timeWeight: number; waitWeight: number; costWeight: number;
}) {
  return requestJson('/research/deep-routes', { method: 'POST', body: JSON.stringify(payload) });
}

export async function requestDeepRouteWeather(departureTime: string, corridorId?: string) {
  return requestJson(`/research/deep-routes/weather?${new URLSearchParams({ departureTime,
    ...(corridorId ? { corridorId } : {}) })}`);
}

export async function requestNearbyStations(lat: number, lng: number, radiusKm: number) {
  const query = new URLSearchParams({
    lat: String(lat),
    lng: String(lng),
    radiusKm: String(radiusKm)
  });

  return requestJson(`/stations/nearby?${query.toString()}`);
}

export async function requestStations(connectorType?: string) {
  const query = new URLSearchParams();
  if (connectorType) {
    query.set("connectorType", connectorType);
  }
  return requestJson(`/stations${query.size > 0 ? `?${query.toString()}` : ""}`);
}

export async function requestStation(stationId: string) {
  return requestJson(`/stations/${encodeURIComponent(stationId)}`);
}

export async function requestStationNetwork(
  lat: number,
  lng: number,
  radiusKm: number,
  connectorType: string
): Promise<StationNetworkSummary> {
  const query = new URLSearchParams({
    lat: String(lat),
    lng: String(lng),
    radiusKm: String(radiusKm),
    connectorType
  });

  return requestJson<StationNetworkSummary>(`/stations/network?${query.toString()}`);
}

export async function requestStationForecast(
  stationId: string,
  departureTime: string,
  offsetMinutes = 0,
  demo = false
) {
  const query = new URLSearchParams({
    departureTime,
    offsetMinutes: String(offsetMinutes),
    demo: String(demo)
  });

  return requestJson<{
    forecast: ForecastSnapshot | null;
    isSimulated: boolean;
    availabilityState: "unknown" | "simulated";
    waitMinutes?: null;
    priceInrPerKwh?: null;
  }>(`/forecast/station/${encodeURIComponent(stationId)}?${query.toString()}`);
}

export async function requestForecastBatch(payload: unknown) {
  return requestJson("/forecast/batch", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export async function requestSelection(payload: {
  recommendationId: string;
  routeId: string;
  selectionSource: "recommended-default" | "user-manual";
}) {
  return requestJson<{ ok: true }>("/feedback/selection", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export async function requestFeedback(payload: RouteFeedbackPayload) {
  return requestJson<{ ok: true }>("/feedback/outcome", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export async function requestMeasuredTrip(payload: MeasuredTripInput) {
  return requestJson<MeasuredTripRecord>("/measured-trips", {
    method: "POST", body: JSON.stringify(payload)
  });
}

export async function requestMeasuredTripById(id: string) {
  return requestJson<MeasuredTripRecord>(`/measured-trips/${encodeURIComponent(id)}`);
}

export async function requestAnalyticsSummary() {
  return requestJson<AnalyticsSummary>("/analytics");
}

export async function requestTrainingDataset() {
  return requestJson("/analytics/training-data");
}
