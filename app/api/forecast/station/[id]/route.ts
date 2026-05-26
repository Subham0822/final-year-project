import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestStationForecast } from "@/lib/python-service";

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { searchParams } = new URL(request.url);
  const { id } = await params;
  const departureTime = searchParams.get("departureTime") || new Date().toISOString();
  const offsetMinutes = Number(searchParams.get("offsetMinutes") || "0");

  if (Number.isNaN(offsetMinutes)) {
    return apiError("offsetMinutes must be a number", 400);
  }

  try {
    const response = await requestStationForecast(id, departureTime, offsetMinutes);
    if (!response.forecast) {
      return apiError("Station not found", 404);
    }
    return apiSuccess(response);
  } catch (error) {
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to load station forecast", status);
  }
}
