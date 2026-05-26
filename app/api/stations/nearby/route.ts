import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestNearbyStations } from "@/lib/python-service";

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const lat = Number(searchParams.get("lat"));
  const lng = Number(searchParams.get("lng"));
  const radiusKm = Number(searchParams.get("radiusKm") || "300");

  if (Number.isNaN(lat) || Number.isNaN(lng)) {
    return apiError("lat and lng query params are required", 400);
  }

  try {
    const response = await requestNearbyStations(lat, lng, radiusKm);
    return apiSuccess(response);
  } catch (error) {
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to load nearby stations", status);
  }
}
