from __future__ import annotations

import logging
import os
import time
import uuid

from fastapi import FastAPI, HTTPException

from services.platform.cache import JsonCache
from services.platform.domain import (
    encode_query,
    get_osrm_diagnostics,
    parse_datetime,
    validate_google_routing_config,
)
from services.platform.forecasting import forecast_station
from services.platform.http import try_fetch_json
from services.platform.models import ServiceHealth, TripRequest
from services.platform.repository import load_stations
from services.platform.response_cache import (
    build_route_cache_key,
    candidate_sources,
    resolve_route_source,
)
from services.platform.routing import recommend_route

DATA_SERVICE_URL = os.getenv("DATA_SERVICE_URL", "http://127.0.0.1:8001")
FORECASTING_SERVICE_URL = os.getenv("FORECASTING_SERVICE_URL", "http://127.0.0.1:8002")
ROUTE_TTL_SECONDS = int(os.getenv("ROUTE_CACHE_TTL_SECONDS", "180"))
ROUTING_PROVIDER = os.getenv("ROUTING_PROVIDER", "google").strip().lower()
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
GOOGLE_ROUTES_URL = os.getenv(
    "GOOGLE_ROUTES_URL", "https://routes.googleapis.com/directions/v2:computeRoutes"
).strip()
# Google is only "active" when a key exists and the provider can actually use it.
GOOGLE_ROUTING_ENABLED = bool(GOOGLE_MAPS_API_KEY) and ROUTING_PROVIDER in {
    "google",
    "auto",
}

logger = logging.getLogger(__name__)

try:
    for warning in validate_google_routing_config():
        logger.warning("Google Routes configuration: %s", warning)
except ValueError as exc:
    raise RuntimeError(str(exc)) from exc

cache = JsonCache("route")

app = FastAPI(
    title="VoltPath Routing Service",
    description="Route recommendation orchestration service for VoltPath.",
    version="1.0.0",
)


def resolve_candidate_stations(connector_type: str) -> list[dict[str, object]]:
    query = encode_query({"connectorType": connector_type})
    payload = try_fetch_json(f"{DATA_SERVICE_URL}/stations?{query}", timeout=2.5)
    if payload is None:
        raise HTTPException(status_code=503, detail="data-service is unavailable")
    if payload.get("stations"):
        return payload["stations"]
    return []


def build_forecast_resolver(departure_time: str, scenario: str | None = None):
    """In-process forecasts avoid hundreds of HTTP round-trips during route search."""
    parsed_departure = parse_datetime(departure_time)
    stations_by_id = {station.id: station for station in load_stations()}
    memo: dict[tuple[str, float], dict[str, object] | None] = {}

    def resolve(station_id: str, offset_minutes: float) -> dict[str, object] | None:
        key = (station_id, round(offset_minutes, 2))
        if key in memo:
            return memo[key]
        station = stations_by_id.get(station_id)
        if station is None:
            memo[key] = None
            return None
        memo[key] = forecast_station(station, parsed_departure, offset_minutes, scenario)
        return memo[key]

    return resolve


@app.get("/health")
def health() -> ServiceHealth:
    dependencies = {
        "data-service": "ok" if try_fetch_json(f"{DATA_SERVICE_URL}/health", timeout=1.5) else "down",
        "forecasting-service": "ok" if try_fetch_json(f"{FORECASTING_SERVICE_URL}/health", timeout=1.5) else "down",
    }
    status = "ok" if all(value == "ok" for value in dependencies.values()) else "degraded"
    return ServiceHealth(service="routing-service", status=status, cache=cache.status(), dependencies=dependencies)


def _response_cache_key(payload: TripRequest, resolved_source: str) -> str:
    return build_route_cache_key(
        payload.model_dump(mode="json"),
        provider=ROUTING_PROVIDER,
        google_enabled=GOOGLE_ROUTING_ENABLED,
        google_routes_url=GOOGLE_ROUTES_URL,
        resolved_source=resolved_source,
    )


def _read_cached_response(payload: TripRequest) -> dict | None:
    """Return a cached response only from a source valid for this config."""
    for source in candidate_sources(GOOGLE_ROUTING_ENABLED):
        cached = cache.get_json(_response_cache_key(payload, source))
        if cached:
            return cached
    return None


@app.post("/route/recommend")
def route_recommend(payload: TripRequest):
    # Generate correlation ID for this request
    correlation_id = str(uuid.uuid4())
    start_time = time.time()

    cached = _read_cached_response(payload)
    if cached:
        # For cached responses, we still want to report diagnostics
        osrm_diagnostics = get_osrm_diagnostics()
        total_time = time.time() - start_time
        # Add correlation ID to cached response for tracking
        if isinstance(cached, dict):
            cached["_diagnostics"] = {
                "correlation_id": correlation_id,
                "total_time": total_time,
                "from_cache": True,
                **osrm_diagnostics
            }
        return cached

    stations = resolve_candidate_stations(payload.vehicle.connectorType)
    forecast_resolver = build_forecast_resolver(payload.departureTime, payload.simulationScenario)
    result = recommend_route(payload, stations, forecast_resolver)

    # Get OSRM diagnostics
    osrm_diagnostics = get_osrm_diagnostics()
    total_time = time.time() - start_time

    # Add diagnostics to result
    if isinstance(result, dict):
        result["_diagnostics"] = {
            "correlation_id": correlation_id,
            "total_time": total_time,
            "from_cache": False,
            **osrm_diagnostics
        }

    # Namespace by the source that actually produced this response so a Google
    # fallback can never be served later as a Google result.
    cache.set_json(
        _response_cache_key(payload, resolve_route_source(result)),
        result,
        ROUTE_TTL_SECONDS,
    )
    return result
