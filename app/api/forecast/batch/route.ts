import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestForecastBatch } from "@/lib/python-service";

export async function POST(request: Request) {
  try {
    const payload = await request.json();
    if (!payload || typeof payload !== "object") {
      return apiError("Invalid forecast batch payload", 400);
    }
    return apiSuccess(await requestForecastBatch(payload));
  } catch (error) {
    if (error instanceof SyntaxError) {
      return apiError("Invalid JSON payload", 400);
    }
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to load forecast batch", status);
  }
}
