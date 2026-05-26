import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestStations } from "@/lib/python-service";

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);

  try {
    return apiSuccess(await requestStations(searchParams.get("connectorType") || undefined));
  } catch (error) {
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to load stations", status);
  }
}
