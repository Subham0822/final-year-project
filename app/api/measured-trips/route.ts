import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestMeasuredTrip } from "@/lib/python-service";
import type { MeasuredTripInput } from "@/lib/types";

export const runtime = "nodejs";

export async function POST(request: Request) {
  try {
    const payload = (await request.json()) as MeasuredTripInput;
    return apiSuccess(await requestMeasuredTrip(payload), 201);
  } catch (error) {
    const status = error instanceof PythonServiceError ? error.status : error instanceof SyntaxError ? 400 : 500;
    return apiError(error instanceof Error ? error.message : "Failed to save measured trip", status);
  }
}
