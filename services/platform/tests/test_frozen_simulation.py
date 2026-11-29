import asyncio
from datetime import datetime
import os

import pytest

from services.platform.models import TripRequest
from services.routing_service import main as service


def preset_payload():
    return {
        "origin": {"lat": 13.656372, "lng": 79.435998},
        "destination": {"lat": 14.912063, "lng": 79.980796},
        "departureTime": "2026-11-29T05:00:00+05:30",
        "planningMode": "demo",
        "mode": "balanced",
        "startingSoc": 65,
        "reserveSoc": 15,
        "vehicle": {
            "batteryCapacityKwh": 42, "efficiencyKmPerKwh": 1000 / 150,
            "maxChargingPowerKw": 60, "connectorType": "CCS2",
        },
        "simulationInference": {
            "vehicleId": "tata-nexon-ev-45-india", "rain": False, "ambientC": 30,
            "payloadKg": 100, "hvacKw": 0.97,
        },
    }


@pytest.fixture
def frozen(monkeypatch):
    monkeypatch.setenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE", "1")
    monkeypatch.setenv("VOLTPATH_SIMULATION_FROZEN_ROADS", "1")
    monkeypatch.delenv("STATION_DATASET_PATH", raising=False)
    return preset_payload()


def evaluate(payload):
    result = service.route_recommend(TripRequest.model_validate(payload))
    assert result["_diagnostics"]["network_calls"] == 0
    return result


def test_frozen_preset_uses_saved_bundle_with_reviewed_catalog(frozen, monkeypatch):
    path = os.getenv("VOLTPATH_VERIFIED_BUNDLE")
    if not path:
        pytest.skip("VOLTPATH_VERIFIED_BUNDLE is required for the saved-bundle regression")
    monkeypatch.setenv("VOLTPATH_SIMULATION_BUNDLE", path)

    async def check():
        async with service.app.router.lifespan_context(service.app):
            return [
                evaluate(frozen | {"departureTime": f"2026-11-29T{hour:02d}:00:00+05:30"})
                for hour in (5, 18)
            ]

    morning, evening = asyncio.run(check())
    for response, drive in ((morning, 150), (evening, 170)):
        assert response["feasible"] and response["prediction"]["basis"] == "simulation_bundle"
        assert response["catalogProvenance"]["isSynthetic"] is False
        scenario = response["frozenRoadScenario"]
        assert scenario["candidatePool"] == "preset_corridor_only"
        assert scenario["geometryBasis"] == "approximate_waypoint_lines"
        assert scenario["sourceReceipt"] == "osrm-eastbound" and scenario["isRealtime"] is False
        assert not response["alternatives"]
        route = response["bestRoute"]
        assert route["routeSource"] == "frozen_osrm"
        assert route["providerDriveMinutes"] == pytest.approx((4079.9 + 4716.6) / 60)
        assert route["totalDriveMinutes"] == drive
        assert route["minimumArrivalSoc"] >= frozen["reserveSoc"]
        first, last = route["roadLegs"]
        stop, = route["stops"]
        assert stop["station"]["id"] == "statiq-8337"
        assert [leg["provenance"]["legIndex"] for leg in (first, last)] == [2, 3]
        assert [leg["provenance"]["distanceMetres"] for leg in (first, last)] == [90180.9, 105215.2]
        assert all(leg["energyKwh"] == max(leg["modelEnergyKwh"], leg["physicsEnergyFloorKwh"])
                   for leg in (first, last))
        assert first["expectedArrivalAt"] == stop["expectedArrivalAt"]
        assert last["expectedDepartureAt"] == stop["expectedDepartureAt"]
        assert last["expectedArrivalAt"] == route["expectedArrivalAt"]
        elapsed = datetime.fromisoformat(stop["expectedDepartureAt"]) - datetime.fromisoformat(stop["expectedArrivalAt"])
        assert elapsed.total_seconds() / 60 == pytest.approx(stop["waitMinutes"] + stop["chargingMinutes"])
        assert stop["departureSoc"] <= 80
        assert stop["chargingMinutes"] + 0.02 >= stop["chargedEnergyKwh"] / stop["chargingPowerKw"] * 60


def test_unknown_frozen_trip_returns_labeled_preview(frozen):
    response = evaluate(frozen | {"destination": {"lat": 20.3, "lng": 85.8}})
    assert not response["feasible"]
    assert response["frozenRoadScenario"] == {"status": "unavailable", "reason": "unsupported_frozen_trip"}
    assert response["prediction"]["reason"] == response["blockingGap"]["code"] == "unsupported_frozen_trip"
    assert response["bestRoute"]["providerDriveMinutes"] is None


def test_frozen_preset_cannot_bypass_reserve(frozen, monkeypatch):
    monkeypatch.setenv("VOLTPATH_SIMULATION_BUNDLE", "/unused/release")
    response = evaluate(frozen | {"startingSoc": 16})
    assert not response["feasible"]
    assert response["prediction"]["reason"] == "no_feasible_candidates"
    assert response["blockingGap"]["code"] == "reserve_gap"


def test_frozen_missing_bundle_keeps_complete_deterministic_route(frozen, monkeypatch):
    monkeypatch.delenv("VOLTPATH_SIMULATION_BUNDLE", raising=False)
    response = evaluate(frozen)
    assert response["prediction"]["reason"] == "bundle_unavailable"
    route = response["bestRoute"]
    assert route["feasible"] and not response["alternatives"]
    assert route["minimumArrivalSoc"] >= frozen["reserveSoc"]
    assert route["routeSource"] == "frozen_osrm"
    assert "simulationTimelinePasses" not in route
    assert all("modelEnergyKwh" not in leg for leg in route["roadLegs"])
