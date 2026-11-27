import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestRecommendation } from "@/lib/python-service";
import type { TripRequest } from "@/lib/types";

export const runtime = "nodejs";

function isTripRequest(payload: Partial<TripRequest>): payload is TripRequest {
  return Boolean(
    payload && payload.origin &&
      payload.destination &&
      payload.departureTime &&
      payload.vehicle &&
      typeof payload.startingSoc === "number" &&
      typeof payload.reserveSoc === "number" &&
      typeof payload.mode === "string"
  );
}

export async function POST(request: Request) {
  try {
    const payload = (await request.json()) as Partial<TripRequest>;
    if (!isTripRequest(payload)) {
      return apiError("Invalid trip request payload", 400);
    }
    const recommendation = await requestRecommendation(payload);
    return apiSuccess(recommendation);
  } catch (error) {
    if (error instanceof SyntaxError) {
      return apiError("Invalid JSON payload", 400);
    }
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to recommend route", status);
  }
}
