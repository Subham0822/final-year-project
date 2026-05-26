import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestAnalyticsSummary } from "@/lib/python-service";

export const runtime = "nodejs";

export async function GET() {
  try {
    return apiSuccess(await requestAnalyticsSummary());
  } catch (error) {
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to load analytics", status);
  }
}
