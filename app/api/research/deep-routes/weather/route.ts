import { apiError, apiSuccess } from '@/lib/api-response';
import { PythonServiceError, requestDeepRouteWeather } from '@/lib/python-service';

export const runtime = 'nodejs';

export async function GET(request: Request) {
  try {
    const departureTime = new URL(request.url).searchParams.get('departureTime');
    const corridorId = new URL(request.url).searchParams.get('corridorId') || undefined;
    if (!departureTime) return apiError('Departure time is required', 400);
    return apiSuccess(await requestDeepRouteWeather(departureTime, corridorId));
  } catch (error) {
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : 'Weather forecast unavailable', status);
  }
}
