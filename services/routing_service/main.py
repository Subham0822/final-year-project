from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from datetime import timedelta
from functools import partial
from pathlib import Path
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
from services.platform.models import ServiceHealth, SimulationInferenceInput, TripRequest
from services.platform.posted_tariffs import BILLING_EFFICIENCY, posted_tariff
from services.platform.repository import get_dataset_metadata, list_stations, load_stations
from services.platform.response_cache import build_route_cache_key
from services.platform.routing import recommend_route
from services.platform.timeline import evaluate_candidates
from services.ai.deep_routes.api import ResearchRouteInput, forecast_weather, run_research

DATA_SERVICE_URL = os.getenv("DATA_SERVICE_URL", "http://127.0.0.1:8001")
FORECASTING_SERVICE_URL = os.getenv("FORECASTING_SERVICE_URL", "http://127.0.0.1:8002")
ROUTE_TTL_SECONDS = int(os.getenv("ROUTE_CACHE_TTL_SECONDS", "180"))
SIMULATION_STARTUP_BUDGET_SECONDS = 5
# The public explicit-simulation schema retains its legacy vehicle ID.
AUTOMATIC_MODEL_INPUTS = SimulationInferenceInput.model_construct(
    vehicleId="custom-ccs2", rain=False, ambientC=30, payloadKg=100, hvacKw=0.97,
)
cache = JsonCache("route")
logger = logging.getLogger(__name__)


def _automatic_bundle_path() -> str | None:
    if os.getenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE") != "1":
        return None
    configured = os.getenv("VOLTPATH_SIMULATION_BUNDLE")
    return configured or None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    bundle_path = _automatic_bundle_path()
    if bundle_path:
        try:
            await run_in_threadpool(
                get_bundle, bundle_path, time.monotonic() + SIMULATION_STARTUP_BUDGET_SECONDS,
            )
        except InferenceFallback as exc:
            logger.warning("Simulation bundle startup check: %s", exc.reason)
        else:
            logger.info("Simulation bundle loaded")
    elif os.getenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE") == "1":
        logger.warning("Simulation bundle startup check: bundle_unavailable")
    yield


app = FastAPI(
    title="VoltPath Routing Service",
    description="Route recommendation orchestration service for VoltPath.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.post("/research/deep-routes")
def research_deep_routes(payload: ResearchRouteInput):
    """Explicitly scoped research inference; never substitutes for normal routing."""
    try:
        return run_research(payload)
    except (FileNotFoundError, ImportError, RuntimeError, ValueError) as exc:
        logger.warning("Deep route research unavailable: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Deep route research model is unavailable") from exc


@app.get("/research/deep-routes/weather")
def research_deep_route_weather(departureTime: str, corridorId: str | None = None):
    try:
        return forecast_weather(departureTime, corridor_id=corridorId)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=503, detail="Weather forecast is unavailable") from exc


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


def _recommend_legacy_simulation(payload, stations, forecast_resolver, *, frozen):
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


def _automatic_fallback(reason: str) -> dict:
    return dict(
        schemaVersion=1, simulationOnly=True, basis="deterministic_demo",
        fallbackBasis="deterministic_planner", reason=reason,
        requestedInputs=AUTOMATIC_MODEL_INPUTS.model_dump(mode="json"),
    )


def _label_automatic_fallback(result: dict, reason: str) -> dict:
    prediction = _automatic_fallback(reason)
    route_prediction = {key: value for key, value in prediction.items() if key != "requestedInputs"}
    for route in [result.get("bestRoute"), *result.get("alternatives", []), *result.get("paretoRoutes", [])]:
        if route is not None:
            route["prediction"] = route_prediction
    result["prediction"] = prediction
    return result


def _planned_stop(stop, station, request, timing_known):
    wait = stop["waitMinutes"]
    active = stop["chargingMinutes"]
    charged = stop["chargedEnergyKwh"]

    quote = None
    billed = charged / BILLING_EFFICIENCY
    if active == 0:
        cost, price, basis = 0, None, "no_charging"
    else:
        if timing_known and wait is not None:
            start = parse_datetime(stop["expectedArrivalAt"]) + timedelta(minutes=wait)
            quote = posted_tariff(station, request.vehicle.connectorType, start, active)
        if quote:
            price = quote.inrPerKwh
            cost, basis = round(billed * price + quote.sessionFeeInr + quote.parkingFeeInr, 2), "posted_quote"
        elif request.assumedPriceInrPerKwh is not None:
            price = request.assumedPriceInrPerKwh
            cost, basis = round(billed * price, 2), "user_assumption"
        else:
            cost, price, basis = None, None, "unknown"

    return dict(
        stop, chargingCost=cost, pricePerKwh=price,
        costBasis=basis, postedQuote=quote.model_dump(mode="json") if quote else None,
        estimatedBilledEnergyKwh=round(billed, 2), forecast=None, availabilityState="unknown",
    )


def _clear_arrival_times_after_unknown_wait(routes):
    for route in routes:
        for index, stop in enumerate(route["stops"]):
            if stop["waitMinutes"] is not None:
                continue
            route.pop("expectedArrivalAt", None)
            stop.pop("expectedDepartureAt", None)
            for later in route["stops"][index + 1:]:
                later.pop("expectedArrivalAt", None)
                later.pop("expectedDepartureAt", None)
            for road in route["roadLegs"][index + 1:]:
                road.pop("expectedDepartureAt", None)
                road.pop("expectedArrivalAt", None)
            break


def _automatic_evaluation(bundle_path, stations):
    listings = {station["id"]: station for station in stations}

    def evaluate(request, candidates, *, route_option, **kwargs):
        if not 2 <= parse_datetime(request.departureTime).year <= 9998:
            prediction = _automatic_fallback("invalid_timeline")
            route_prediction = {key: value for key, value in prediction.items() if key != "requestedInputs"}
            _clear_arrival_times_after_unknown_wait(candidates)
            return [dict(route, prediction=route_prediction) for route in candidates], prediction

        def guarded_route_option(trip, label, geometry, stops, *args):
            timing_known = True
            planned = []
            for stop in stops:
                planned_stop = _planned_stop(stop, listings[stop["station"]["id"]], trip, timing_known)
                planned.append(planned_stop)
                timing_known = timing_known and planned_stop["waitMinutes"] is not None
            return route_option(trip, label, geometry, planned, *args)

        evaluated, prediction = evaluate_candidates(
            request, candidates, enabled=True, bundle_path=bundle_path,
            route_option=guarded_route_option, **kwargs,
        )
        model_bases = dict(
            driveBasis="synthetic_model", chargingDurationBasis="synthetic_model",
            availabilityBasis="unknown", tariffBasis="posted_quote_or_user_assumption",
        )
        routes = []
        for original, route in zip(candidates, evaluated, strict=True):
            route_prediction = route["prediction"]
            if route_prediction["basis"] == "simulation_bundle":
                routes.append(dict(route, prediction=dict(route_prediction, **model_bases)))
            else:
                # Restore the original unknown or user-assumed wait and tariff.
                route_prediction = dict(route_prediction, fallbackBasis="deterministic_planner")
                routes.append(dict(original, prediction=route_prediction))
        _clear_arrival_times_after_unknown_wait(routes)
        if prediction["basis"] == "simulation_bundle":
            prediction = dict(prediction, **model_bases)
        elif prediction["basis"] == "deterministic_demo":
            prediction = dict(prediction, fallbackBasis="deterministic_planner")
        return routes, prediction

    return evaluate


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

    # The website's explicit synthetic wait/price scenario uses the ordinary
    # battery planner; the retired simulation bundle must not replace it.
    automatic = payload.planningMode == "normal" and not payload.syntheticWaitPrice
    bundle_path = _automatic_bundle_path() if automatic else None
    unavailable = "disabled" if os.getenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE") != "1" else "bundle_unavailable"
    # Model results and transient model fallbacks must never be reused.
    cache_key = None
    if payload.simulationInference is None and not bundle_path:
        cache_key = _response_cache_key(payload, metadata["catalogSha256"])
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
        if automatic:
            _label_automatic_fallback(cached, unavailable)
        return cached

    stations = resolve_candidate_stations(payload.vehicle.connectorType)
    forecast_resolver = None
    if payload.planningMode == "demo":
        forecast_resolver = build_forecast_resolver(payload.departureTime, payload.simulationScenario)
    frozen = payload.simulationInference is not None and os.getenv("VOLTPATH_SIMULATION_FROZEN_ROADS") == "1"
    if payload.simulationInference is not None:
        result = _recommend_legacy_simulation(payload, stations, forecast_resolver, frozen=frozen)
    elif bundle_path:
        # The public request remains normal planning. Attach server-owned model
        # inputs for the internal evaluator without changing station eligibility.
        model_request = payload.model_copy(update={"simulationInference": AUTOMATIC_MODEL_INPUTS})
        result = recommend_route(
            model_request, stations, evaluate_simulation=_automatic_evaluation(bundle_path, stations),
        )
    else:
        result = recommend_route(payload, stations, forecast_resolver)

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
    if automatic and not bundle_path:
        _label_automatic_fallback(result, unavailable)
    return result
