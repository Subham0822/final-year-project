import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestStation } from "@/lib/python-service";

export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;

  try {
    return apiSuccess(await requestStation(id));
  } catch (error) {
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to load station", status);
  }
}
