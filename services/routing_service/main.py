from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from functools import partial
import time
import uuid

from fastapi import FastAPI, HTTPException
from starlette.concurrency import run_in_threadpool

from services.platform.cache import JsonCache
from services.platform.domain import (
    get_osrm_diagnostics,
    parse_datetime,
    routing_cache_identity,
)
from services.platform.forecasting import forecast_station
from services.platform.frozen_roads import prepare_scenario
from services.platform.http import try_fetch_json
from services.platform.inference import InferenceFallback, get_bundle
from services.platform.models import ServiceHealth, TripRequest
from services.platform.repository import get_dataset_metadata, list_stations, load_stations
from services.platform.response_cache import build_route_cache_key
from services.platform.routing import recommend_route
from services.platform.timeline import evaluate_candidates

DATA_SERVICE_URL = os.getenv("DATA_SERVICE_URL", "http://127.0.0.1:8001")
FORECASTING_SERVICE_URL = os.getenv("FORECASTING_SERVICE_URL", "http://127.0.0.1:8002")
ROUTE_TTL_SECONDS = int(os.getenv("ROUTE_CACHE_TTL_SECONDS", "180"))
SIMULATION_STARTUP_BUDGET_SECONDS = 5
cache = JsonCache("route")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.getenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE") == "1":
        bundle_path = os.getenv("VOLTPATH_SIMULATION_BUNDLE")
        if bundle_path:
            try:
                await run_in_threadpool(
                    get_bundle, bundle_path, time.monotonic() + SIMULATION_STARTUP_BUDGET_SECONDS,
                )
            except InferenceFallback as exc:
                logger.warning("Simulation bundle startup check: %s", exc.reason)
            else:
                logger.info("Simulation bundle loaded")
        else:
            logger.warning("Simulation bundle startup check: bundle_unavailable")
    yield


app = FastAPI(
    title="VoltPath Routing Service",
    description="Route recommendation orchestration service for VoltPath.",
    version="1.0.0",
    lifespan=lifespan,
)


def resolve_candidate_stations(connector_type: str) -> list[dict[str, object]]:
    # Read the same reviewed release used for cache identity and provenance.
    return list_stations(connector_type)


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


def _response_cache_key(payload: TripRequest, catalog_sha256: str) -> str:
    return build_route_cache_key(
        payload.model_dump(mode="json"),
        resolved_source="osrm",
        catalog_sha256=catalog_sha256,
        routing_identity=routing_cache_identity(),
    )


def _recommend_simulation(payload, stations, forecast_resolver, *, frozen):
    evaluation = partial(
        evaluate_candidates,
        enabled=os.getenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE") == "1",
        bundle_path=os.getenv("VOLTPATH_SIMULATION_BUNDLE"),
    )
    if not frozen:
        return recommend_route(payload, stations, forecast_resolver, evaluate_simulation=evaluation)
    try:
        scenario = prepare_scenario(payload, stations, parse_datetime(payload.departureTime).hour)
    except InferenceFallback as exc:
        result = recommend_route(
            payload, [], evaluate_simulation=partial(evaluation, scope_failure=exc.reason),
            road_resolver=lambda *_: None,
        )
        detail = {
            "unsupported_frozen_trip": "Frozen roads are available for the eastbound Tirupati–Kavali preset.",
            "frozen_station_unavailable": "The preset charging stop is unavailable in this catalog.",
            "reference_unavailable": "The frozen road references could not be verified.",
        }[exc.reason]
        result["frozenRoadScenario"] = {"status": "unavailable", "reason": exc.reason}
        result["blockingGap"].update(code=exc.reason, detail=detail)
        result["bestRoute"]["explanation"]["summary"] = result["reason"] = detail
        return result
    result = recommend_route(
        payload, scenario.stations, forecast_resolver, evaluate_simulation=evaluation,
        road_resolver=scenario.resolve, reference_preview=scenario.preview,
    )
    result["frozenRoadScenario"] = {"status": "available", **scenario.provenance}
    return result


@app.post("/route/recommend")
def route_recommend(payload: TripRequest):
    # Generate correlation ID for this request
    correlation_id = str(uuid.uuid4())
    start_time = time.time()

    try:
        metadata = get_dataset_metadata()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=503, detail="Station catalog is unavailable or unapproved") from exc
    if metadata["isSynthetic"] and payload.planningMode != "demo":
        raise HTTPException(status_code=400, detail="Synthetic catalog requires planningMode=demo")

    # Neither simulation results nor transient fallbacks enter the shared
    # response cache. Ordinary routes keep their existing cache identity.
    cache_key = None if payload.simulationInference is not None else _response_cache_key(
        payload, metadata["catalogSha256"],
    )
    cached = cache.get_json(cache_key) if cache_key is not None else None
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
    forecast_resolver = None
    if payload.planningMode == "demo":
        forecast_resolver = build_forecast_resolver(payload.departureTime, payload.simulationScenario)
    frozen = payload.simulationInference is not None and os.getenv("VOLTPATH_SIMULATION_FROZEN_ROADS") == "1"
    if payload.simulationInference is None:
        result = recommend_route(payload, stations, forecast_resolver)
    else:
        result = _recommend_simulation(payload, stations, forecast_resolver, frozen=frozen)

    # Get OSRM diagnostics
    osrm_diagnostics = {"network_calls": 0} if frozen else get_osrm_diagnostics()
    total_time = time.time() - start_time

    # Add diagnostics to result
    if isinstance(result, dict):
        result["catalogProvenance"] = {
            key: metadata.get(key) for key in ("datasetVersion", "sourceRevision", "catalogSha256", "origin", "isSynthetic")
        }
        result["_diagnostics"] = {
            "correlation_id": correlation_id,
            "total_time": total_time,
            "from_cache": False,
            **osrm_diagnostics
        }

    # A temporary fallback must leave the primary provider eligible on the next request.
    if cache_key is not None and result.get("routeSource") == "osrm" and not any(
        osrm_diagnostics[name] for name in ("mapbox_attempts", "errors", "timeouts")
    ):
        cache.set_json(cache_key, result, ROUTE_TTL_SECONDS)
    return result
