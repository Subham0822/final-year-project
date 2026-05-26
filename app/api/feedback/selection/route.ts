import { apiError, apiSuccess } from "@/lib/api-response";
import { PythonServiceError, requestSelection } from "@/lib/python-service";

export const runtime = "nodejs";

export async function POST(request: Request) {
  try {
    const payload = (await request.json()) as {
      recommendationId?: string;
      routeId?: string;
      selectionSource?: "recommended-default" | "user-manual";
    };

    if (!payload.recommendationId || !payload.routeId || !payload.selectionSource) {
      return apiError("Missing selection payload fields", 400);
    }

    await requestSelection({
      recommendationId: payload.recommendationId,
      routeId: payload.routeId,
      selectionSource: payload.selectionSource
    });

    return apiSuccess({ ok: true });
  } catch (error) {
    if (error instanceof SyntaxError) {
      return apiError("Invalid JSON payload", 400);
    }
    const status = error instanceof PythonServiceError ? error.status : 500;
    return apiError(error instanceof Error ? error.message : "Failed to log route selection", status);
  }
}
