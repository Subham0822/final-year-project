import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestFeedback } from "@/lib/python-service";

export const runtime = "nodejs";

export async function POST(request: Request) {
  try {
    const payload = (await request.json()) as {
      recommendationId?: string;
      routeId?: string;
      completed?: boolean;
      satisfactionScore?: number | null;
      actualTravelMinutes?: number | null;
      actualChargingCost?: number | null;
      actualWaitMinutes?: number | null;
      actualDistanceKm?: number | null;
      actualChargingStops?: number | null;
      notes?: string | null;
    };

    if (!payload.recommendationId || !payload.routeId || typeof payload.completed !== "boolean") {
      return apiError("Missing feedback payload fields", 400);
    }

    await requestFeedback({
      recommendationId: payload.recommendationId,
      routeId: payload.routeId,
      completed: payload.completed,
      satisfactionScore: payload.satisfactionScore,
      actualTravelMinutes: payload.actualTravelMinutes,
      actualChargingCost: payload.actualChargingCost,
      actualWaitMinutes: payload.actualWaitMinutes,
      actualDistanceKm: payload.actualDistanceKm,
      actualChargingStops: payload.actualChargingStops,
      notes: payload.notes
    });

    return apiSuccess({ ok: true });
  } catch (error) {
    if (error instanceof SyntaxError) {
      return apiError("Invalid JSON payload", 400);
    }
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to store route feedback", status);
  }
}
