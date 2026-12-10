import { apiError, apiSuccess } from '@/lib/api-response';
import { PythonServiceError, requestDeepRouteResearch } from '@/lib/python-service';

export const runtime = 'nodejs';

export async function POST(request: Request) {
  try {
    const payload = await request.json();
    return apiSuccess(await requestDeepRouteResearch(payload));
  } catch (error) {
    const status = error instanceof PythonServiceError ? error.status : error instanceof SyntaxError ? 400 : 500;
    return apiError(error instanceof Error ? error.message : 'Deep route research unavailable', status);
  }
}
