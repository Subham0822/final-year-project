import { NextResponse } from "next/server";
import { apiSuccess } from "@/lib/api-response";

interface ServiceCheckResult {
  id: string;
  name: string;
  port: number;
  description: string;
  status: "online" | "offline" | "starting" | "degraded";
  latencyMs: number | null;
  error?: string | null;
  details?: any;
}

const SERVICES_TO_CHECK = [
  {
    id: "api-gateway",
    name: "API Gateway",
    port: 8000,
    url: process.env.API_GATEWAY_URL || "http://127.0.0.1:8000",
    description: "Main reverse proxy & microservices coordinator",
  },
  {
    id: "data-service",
    name: "Data Service",
    port: 8001,
    url: process.env.DATA_SERVICE_URL || "http://127.0.0.1:8001",
    description: "Station catalog, geospatial queries & connector database",
  },
  {
    id: "forecasting-service",
    name: "Forecasting Service",
    port: 8002,
    url: process.env.FORECASTING_SERVICE_URL || "http://127.0.0.1:8002",
    description: "ML queue, wait time & charging demand forecasting",
  },
  {
    id: "routing-service",
    name: "Routing Service",
    port: 8003,
    url: process.env.ROUTING_SERVICE_URL || "http://127.0.0.1:8003",
    description: "Multi-criteria Dijkstra, OSRM & battery consumption engine",
  },
];

async function checkService(svc: (typeof SERVICES_TO_CHECK)[0]): Promise<ServiceCheckResult> {
  const start = Date.now();
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 2000);

  try {
    const res = await fetch(`${svc.url}/health`, {
      signal: controller.signal,
      cache: "no-store",
      headers: { Accept: "application/json" },
    });
    clearTimeout(timeoutId);
    const latency = Date.now() - start;

    if (res.ok) {
      const data = await res.json().catch(() => null);
      const isDegraded = data && (data.status === "degraded" || data?.data?.status === "degraded");
      return {
        id: svc.id,
        name: svc.name,
        port: svc.port,
        description: svc.description,
        status: isDegraded ? "degraded" : "online",
        latencyMs: latency,
        details: data?.data || data,
        error: null,
      };
    } else {
      return {
        id: svc.id,
        name: svc.name,
        port: svc.port,
        description: svc.description,
        status: "starting",
        latencyMs: latency,
        error: `HTTP ${res.status} ${res.statusText}`,
      };
    }
  } catch (err: any) {
    clearTimeout(timeoutId);
    const latency = Date.now() - start;
    const isTimeout = err.name === "AbortError" || latency >= 2000;
    return {
      id: svc.id,
      name: svc.name,
      port: svc.port,
      description: svc.description,
      status: isTimeout ? "starting" : "offline",
      latencyMs: null,
      error: isTimeout ? "Connection timed out (service starting up)" : (err?.message || "Connection refused"),
    };
  }
}

export async function GET() {
  const results = await Promise.all(SERVICES_TO_CHECK.map(checkService));
  const allOnline = results.every((r) => r.status === "online");
  const anyOnline = results.some((r) => r.status === "online");

  const overallStatus = allOnline ? "all-online" : anyOnline ? "partial" : "all-offline";

  return apiSuccess({
    overallStatus,
    timestamp: new Date().toISOString(),
    services: results,
  });
}
