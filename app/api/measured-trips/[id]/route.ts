import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestMeasuredTripById } from "@/lib/python-service";

export const runtime = "nodejs";

export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  try {
    const { id } = await params;
    return apiSuccess(await requestMeasuredTripById(id));
  } catch (error) {
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to read measured trip", status);
  }
}
