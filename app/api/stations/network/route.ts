import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestStationNetwork } from "@/lib/python-service";

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const lat = Number(searchParams.get("lat"));
  const lng = Number(searchParams.get("lng"));
  const radiusKm = Number(searchParams.get("radiusKm") || "250");
  const connectorType = searchParams.get("connectorType") || "CCS2";

  if (Number.isNaN(lat) || Number.isNaN(lng)) {
    return apiError("lat and lng query params are required", 400);
  }

  try {
    const summary = await requestStationNetwork(lat, lng, radiusKm, connectorType);
    return apiSuccess(summary);
  } catch (error) {
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to load station network", status);
  }
}
