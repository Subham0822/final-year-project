from __future__ import annotations

import os
import urllib.error
from urllib.parse import urlencode

from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from services.platform.http import fetch_json, try_fetch_json
from services.platform.models import ForecastBatchRequest, ServiceHealth, TripRequest
from services.platform.telemetry import (
    analytics_summary,
    log_feedback,
    log_recommendation,
    log_selection,
    training_dataset,
)

ROUTING_SERVICE_URL = os.getenv("ROUTING_SERVICE_URL", "http://127.0.0.1:8003")
DATA_SERVICE_URL = os.getenv("DATA_SERVICE_URL", "http://127.0.0.1:8001")
FORECASTING_SERVICE_URL = os.getenv("FORECASTING_SERVICE_URL", "http://127.0.0.1:8002")

app = FastAPI(
    title="VoltPath API Gateway",
    description="API gateway for VoltPath microservices.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def api_success(data: Any, status_code: int = 200) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"success": True, "data": data, "error": None})


def api_error(error: str, status_code: int = 500) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"success": False, "data": None, "error": error})


@app.exception_handler(HTTPException)
def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    return api_error(str(exc.detail), exc.status_code)


@app.exception_handler(RequestValidationError)
def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return api_error(str(exc), 400)


@app.exception_handler(Exception)
def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    return api_error(str(exc), 500)


def call_service(
    service_name: str,
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 4.0,
) -> dict[str, Any]:
    try:
        return fetch_json(url, method=method, payload=payload, timeout=timeout)
    except urllib.error.HTTPError as error:
        status = error.code if error.code in {400, 404} else 502
        raise HTTPException(status_code=status, detail=f"{service_name} returned {error.code}") from error
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise HTTPException(status_code=503, detail=f"{service_name} is unavailable") from error


@app.get("/health")
def health():
    dependencies = {
        "routing-service": "ok" if try_fetch_json(f"{ROUTING_SERVICE_URL}/health", timeout=1.5) else "down",
        "data-service": "ok" if try_fetch_json(f"{DATA_SERVICE_URL}/health", timeout=1.5) else "down",
        "forecasting-service": "ok" if try_fetch_json(f"{FORECASTING_SERVICE_URL}/health", timeout=1.5) else "down",
    }
    status = "ok" if all(value == "ok" for value in dependencies.values()) else "degraded"
    return api_success(ServiceHealth(service="api-gateway", status=status, dependencies=dependencies).model_dump())


@app.post("/route/recommend")
def route_recommend(payload: TripRequest):
    result = call_service(
        "routing-service",
        f"{ROUTING_SERVICE_URL}/route/recommend",
        method="POST",
        payload=payload.model_dump(mode="json"),
        timeout=45,
    )
    recommendation_id = log_recommendation(payload.model_dump(mode="json"), result)
    # Extract diagnostics if present
    if isinstance(result, dict) and "_diagnostics" in result:
        # Pass diagnostics through in the response
        result_with_id = {**result, "recommendationId": recommendation_id}
        return api_success(result_with_id)
    else:
        return api_success({**result, "recommendationId": recommendation_id})


@app.get("/stations")
def stations(connector_type: str | None = Query(default=None, alias="connectorType")):
    query = urlencode({"connectorType": connector_type}) if connector_type else ""
    path = f"/stations?{query}" if query else "/stations"
    result = call_service("data-service", f"{DATA_SERVICE_URL}{path}", timeout=3)
    return api_success(result)


@app.get("/stations/nearby")
def stations_nearby(
    lat: float = Query(...),
    lng: float = Query(...),
    radius_km: float = Query(300, alias="radiusKm"),
):
    result = call_service(
        "data-service",
        f"{DATA_SERVICE_URL}/stations/nearby?{urlencode({'lat': lat, 'lng': lng, 'radiusKm': radius_km})}",
        timeout=3,
    )
    return api_success(result)


@app.get("/stations/network")
def stations_network(
    lat: float = Query(...),
    lng: float = Query(...),
    radius_km: float = Query(250, alias="radiusKm"),
    connector_type: str = Query("CCS2", alias="connectorType"),
):
    result = call_service(
        "data-service",
        f"{DATA_SERVICE_URL}/stations/network?{urlencode({'lat': lat, 'lng': lng, 'radiusKm': radius_km, 'connectorType': connector_type})}",
        timeout=3,
    )
    return api_success(result)


@app.get("/stations/{station_id}")
def station_by_id(station_id: str):
    result = call_service("data-service", f"{DATA_SERVICE_URL}/stations/{station_id}", timeout=3)
    if not result.get("station"):
        raise HTTPException(status_code=404, detail="Station not found")
    return api_success(result)


@app.get("/forecast/station/{station_id}")
def forecast_for_station(
    station_id: str,
    departure_time: str = Query(..., alias="departureTime"),
    offset_minutes: float = Query(0, alias="offsetMinutes"),
):
    result = call_service(
        "forecasting-service",
        f"{FORECASTING_SERVICE_URL}/forecast/station/{station_id}?{urlencode({'departureTime': departure_time, 'offsetMinutes': offset_minutes})}",
        timeout=3,
    )
    if not result.get("forecast"):
        raise HTTPException(status_code=404, detail="Station not found")
    return api_success(result)


@app.post("/forecast/batch")
def forecast_batch(payload: ForecastBatchRequest):
    result = call_service(
        "forecasting-service",
        f"{FORECASTING_SERVICE_URL}/forecast/batch",
        method="POST",
        payload=payload.model_dump(mode="json"),
        timeout=5,
    )
    return api_success(result)


@app.post("/feedback/selection")
def feedback_selection(payload: dict[str, Any]):
    recommendation_id = payload.get("recommendationId")
    route_id = payload.get("routeId")
    selection_source = payload.get("selectionSource")
    if not recommendation_id or not route_id or not selection_source:
        raise HTTPException(status_code=400, detail="Missing selection payload fields")
    try:
        log_selection(str(recommendation_id), str(route_id), str(selection_source))
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return api_success({"ok": True})


@app.post("/feedback/outcome")
def feedback_outcome(payload: dict[str, Any]):
    if not payload.get("recommendationId") or not payload.get("routeId") or not isinstance(payload.get("completed"), bool):
        raise HTTPException(status_code=400, detail="Missing feedback payload fields")
    try:
        log_feedback(payload)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return api_success({"ok": True})


@app.get("/analytics")
def analytics():
    return api_success(analytics_summary())


@app.get("/analytics/training-data")
def analytics_training_data():
    return api_success({
        "generatedAt": datetime.now(UTC).isoformat(),
        "scope": "publicSource",
        "status": "noApprovedPublicTripData",
        "samples": training_dataset(),
    })
