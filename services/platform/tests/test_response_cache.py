from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from services.platform import response_cache
from services.platform.models import Coordinates, TripRequest, VehicleInput
from services.routing_service import main as routing_service

class _MemoryCache:
    """Small offline stand-in for the Redis-backed JsonCache."""

    def __init__(self) -> None:
        self.store: dict[str, dict[str, Any]] = {}
        self.ttls: list[int] = []

    def get_json(self, key: str) -> dict[str, Any] | None:
        value = self.store.get(key)
        return json.loads(json.dumps(value)) if value is not None else None

    def set_json(self, key: str, value: dict[str, Any], ttl_seconds: int) -> None:
        self.ttls.append(ttl_seconds)
        self.store[key] = json.loads(json.dumps(value))

    def status(self) -> str:
        return "memory"


def _payload() -> TripRequest:
    return TripRequest(
        origin=Coordinates(lat=28.6139, lng=77.2090),
        destination=Coordinates(lat=26.9124, lng=75.7873),
        departureTime=datetime(2026, 3, 29, 9, 0, tzinfo=UTC).isoformat(),
        startingSoc=90,
        reserveSoc=15,
        vehicle=VehicleInput(
            batteryCapacityKwh=60,
            efficiencyKmPerKwh=6.5,
            maxChargingPowerKw=120,
            connectorType="CCS2",
        ),
    )


def test_key_identity():
    request = {"planningMode": "normal"}
    options = {"resolved_source": "osrm", "catalog_sha256": "revision-1",
               "routing_identity": ("osrm", "driving", "graph-v1")}
    first = response_cache.build_route_cache_key(request, **options)
    assert first == response_cache.build_route_cache_key(request, **options)
    assert first != response_cache.build_route_cache_key({"planningMode": "demo"}, **options)
    for field, value in (("catalog_sha256", "revision-2"), ("resolved_source", "mapbox"),
                         ("routing_identity", ("osrm", "driving", "graph-v2"))):
        assert first != response_cache.build_route_cache_key(request, **{**options, field: value})


@pytest.mark.parametrize("fallback_source", ["mapbox", "heuristic", "mixed"])
def test_demo_fallback_expires_immediately_and_primary_cache_preserves_scope(monkeypatch, fallback_source):
    monkeypatch.setenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE", "0")
    memory = _MemoryCache()
    sources = iter([fallback_source, "osrm", "osrm"])
    monkeypatch.setattr(routing_service, "cache", memory)
    monkeypatch.setattr(routing_service, "resolve_candidate_stations", lambda connector: [])
    monkeypatch.setattr(routing_service, "recommend_route", lambda *args: {"routeSource": next(sources)})
    monkeypatch.setattr(routing_service, "build_forecast_resolver", lambda *args: None)
    monkeypatch.setattr(routing_service, "get_osrm_diagnostics",
                        lambda: {"mapbox_attempts": 0, "errors": 0, "timeouts": 0})
    request = _payload().model_copy(update={"planningMode": "demo"})

    assert routing_service.route_recommend(request)["routeSource"] == fallback_source
    assert not memory.store
    assert routing_service.route_recommend(request)["_diagnostics"]["from_cache"] is False
    assert routing_service.route_recommend(request)["_diagnostics"]["from_cache"] is True
    assert routing_service.route_recommend(request.model_copy(update={"simulationScenario": "price_surge"}))["_diagnostics"]["from_cache"] is False
    assert memory.ttls == [routing_service.ROUTE_TTL_SECONDS] * 2
