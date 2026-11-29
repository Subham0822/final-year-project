import asyncio
from copy import deepcopy
from datetime import datetime
from functools import partial
from pathlib import Path
import shutil
from time import monotonic

import pytest

from services.ai.simulation.inference import load_bundle
from services.ai.simulation.regional import SCHEMA
from services.platform import routing, timeline
from services.platform.inference import DEFAULT_BUNDLE_PATH, InferenceFallback, SimulationInference, get_bundle
from services.platform.models import SimulationInferenceInput, TripRequest
from services.platform.repository import get_station, station_listing
from services.platform.routing import recommend_route
from services.platform.timeline import evaluate_candidates
from services.routing_service import main as routing_service

WHEN = datetime.fromisoformat("2026-11-29T05:00:00+05:30")
STATION_ID = "ocm-481496"
ORIGIN = {"lat": 18.557346, "lng": 73.02054}
DESTINATION = {"lat": 18.557346, "lng": 74.52054}


@pytest.fixture(scope="module")
def bundle():
    return get_bundle(DEFAULT_BUNDLE_PATH, monotonic() + 5)[0]


def vehicle_request():
    trip = TripRequest.model_validate({
        "origin": ORIGIN, "destination": DESTINATION, "departureTime": WHEN.isoformat(),
        "startingSoc": 65, "reserveSoc": 13,
        "vehicle": {"batteryCapacityKwh": 52, "efficiencyKmPerKwh": 4.8,
                    "maxChargingPowerKw": 95, "connectorType": "CCS2"},
    })
    inputs = SimulationInferenceInput.model_construct(
        vehicleId="custom-ccs2", rain=False, ambientC=30, payloadKg=150, hvacKw=1.05,
    )
    return trip.model_copy(update={"simulationInference": inputs})


def road(source, start, end, _):
    km = 176 if start["lng"] == ORIGIN["lng"] and end["lng"] == DESTINATION["lng"] else 88
    minutes = km * 0.84
    return dict(source=source, distanceKm=km, durationMinutes=minutes,
                providerDriveMinutes=minutes, geometry=[start, end])


@pytest.mark.parametrize("source", ("osrm", "mapbox"))
def test_new_corridor_and_vehicle_use_a_packaged_bundle(bundle, source):
    station = get_station(STATION_ID).to_dict()

    result = recommend_route(
        vehicle_request(), [station], road_resolver=partial(road, source),
        evaluate_simulation=partial(evaluate_candidates, bundle_path=DEFAULT_BUNDLE_PATH, enabled=True),
    )
    assert result["prediction"]["basis"] == "simulation_bundle", result["prediction"]
    assert result["prediction"]["modelSchema"] == SCHEMA
    assert bundle.metadata["support"]["station_count"] == 1442
    route = result["bestRoute"]
    stop, = route["stops"]
    assert stop["station"]["id"] == STATION_ID
    assert route["minimumArrivalSoc"] >= 13
    assert route["roadLegs"][0]["providerDriveMinutes"] == 88 * 0.84
    assert route["totalDriveMinutes"] != route["providerDriveMinutes"]
    assert all(leg["energyKwh"] >= leg["physicsEnergyFloorKwh"] for leg in route["roadLegs"])
    assert stop["chargingMinutes"] >= 60 * stop["chargedEnergyKwh"] / stop["chargingPowerKw"]
    assert stop["forecast"]["isRealtime"] is False
    assert 0 <= stop["forecast"]["predictedAvailabilityProbability"] <= 1


@pytest.mark.parametrize(("end", "road"), (
    (DESTINATION, {"routeSource": "heuristic", "distanceKm": 177, "providerDriveMinutes": 130}),
    (DESTINATION, {"routeSource": "osrm", "distanceKm": 5, "providerDriveMinutes": 8}),
    (DESTINATION, {"routeSource": "osrm", "distanceKm": 177, "providerDriveMinutes": float("nan")}),
    ({"lat": 42, "lng": 80}, {"routeSource": "osrm", "distanceKm": 177, "providerDriveMinutes": 130}),
    (DESTINATION, {"routeSource": "frozen_osrm", "distanceKm": 177, "providerDriveMinutes": 130}),
))
def test_unsupported_road_fallback(bundle, end, road):
    inference = SimulationInference(bundle, vehicle_request(), monotonic() + 5)
    with pytest.raises(InferenceFallback, match="unsupported_road_leg"):
        inference.edge(ORIGIN, end, None, None, road)


def test_station_equipment_and_vehicle_guard(bundle):
    request = vehicle_request()
    inference = SimulationInference(bundle, request, monotonic() + 5)
    stop = {
        "station": station_listing(get_station(STATION_ID).to_dict()),
        "chargingPowerKw": 75,
    }
    row = inference.station_row(stop, STATION_ID, WHEN)
    assert row["effective_charge_kw"] == row["modeled_nameplate_kw_assumption"] == 75
    invalid = deepcopy(stop)
    invalid["station"]["equipment"][0]["sourcePowerKw"] = 500
    with pytest.raises(InferenceFallback, match="unsupported_station"):
        inference.station_row(invalid, STATION_ID, WHEN)
    with pytest.raises(ValueError, match="station identity or equipment"):
        bundle.predict("synthetic_available_probability", [row | {"listed_ccs2_plugs": 32}])
    with pytest.raises(InferenceFallback, match="unsupported_vehicle_or_assumptions"):
        SimulationInference(bundle, request.model_copy(update={
            "vehicle": request.vehicle.model_copy(update={"connectorType": "CHAdeMO"}),
        }), monotonic() + 5)
    with pytest.raises(InferenceFallback, match="unsupported_scenario_features"):
        SimulationInference(bundle, request.model_copy(update={
            "simulationInference": request.simulationInference.model_copy(update={"hvacKw": 3}),
        }), monotonic() + 5)


def test_bundle_rejects_tampered_coefficients(tmp_path: Path):
    release = tmp_path / "release"
    shutil.copytree(DEFAULT_BUNDLE_PATH, release)
    (release / "coefficients.json").write_text("{}")
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_bundle(release)


def test_normal_request_loads_default_bundle_at_startup(monkeypatch):
    monkeypatch.delenv("VOLTPATH_SIMULATION_BUNDLE", raising=False)
    monkeypatch.delenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE", raising=False)
    monkeypatch.setattr(routing, "route_segment", partial(road, "osrm"))
    monkeypatch.setattr(routing_service, "resolve_candidate_stations", lambda _: [get_station(STATION_ID).to_dict()])
    request = vehicle_request().model_copy(update={"simulationInference": None})

    async def recommend_after_startup():
        async with routing_service.app.router.lifespan_context(routing_service.app):
            return routing_service.route_recommend(request)

    response = asyncio.run(recommend_after_startup())
    assert response["prediction"]["basis"] == "simulation_bundle", response["prediction"]
    assert response["prediction"]["modelSchema"] == SCHEMA
    stop, = response["bestRoute"]["stops"]
    assert stop["forecast"] is None
    assert stop["availabilityState"] == "unknown"
    assert stop["pricePerKwh"] is None
    assert response["bestRoute"]["minimumArrivalSoc"] >= request.reserveSoc


def test_normal_request_keeps_supported_route_when_other_station_is_unsupported(bundle, monkeypatch):
    station = get_station(STATION_ID).to_dict()
    unmodeled_id = "a-unmodeled-listing"
    unmodeled = dict(station, id=unmodeled_id)
    monkeypatch.delenv("VOLTPATH_SIMULATION_BUNDLE", raising=False)
    monkeypatch.delenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE", raising=False)
    monkeypatch.setattr(routing, "route_segment", partial(road, "osrm"))
    monkeypatch.setattr(routing_service, "resolve_candidate_stations", lambda _: [station, unmodeled])

    request = vehicle_request().model_copy(update={"simulationInference": None})
    response = routing_service.route_recommend(request)
    summary = response["prediction"]
    assert summary["basis"] == "mixed"
    assert summary["modeledRouteCount"] == summary["fallbackRouteCount"] == 1
    assert not {"source", "bundleSha256", "driveBasis"} & summary.keys()
    routes = {route["stops"][0]["station"]["id"]: route
              for route in [response["bestRoute"], *response["alternatives"]]}

    modeled = routes[STATION_ID]
    assert modeled["prediction"]["basis"] == "simulation_bundle"
    assert modeled["prediction"]["modelSchema"] == SCHEMA
    assert modeled["prediction"]["driveBasis"] == "synthetic_model"
    assert all("modelEnergyKwh" in leg for leg in modeled["roadLegs"])
    assert modeled["stops"][0]["forecast"] is None
    assert modeled["minimumArrivalSoc"] >= request.reserveSoc

    fallback = routes[unmodeled_id]
    assert fallback["prediction"]["basis"] == "deterministic_demo"
    assert fallback["prediction"]["fallbackBasis"] == "deterministic_planner"
    assert fallback["prediction"]["reason"] == "unsupported_station"
    assert all("modelEnergyKwh" not in leg for leg in fallback["roadLegs"])
    assert fallback["stops"][0]["forecast"] is None
    assert fallback["stops"][0]["waitMinutes"] is None
    assert fallback["stops"][0]["pricePerKwh"] is None
    assert "expectedArrivalAt" not in fallback
    assert all(route["prediction"] == routes[route["stops"][0]["station"]["id"]]["prediction"]
               for route in response["paretoRoutes"])


def test_normal_infeasible_preview_retains_provenance_without_inference(monkeypatch):
    monkeypatch.delenv("VOLTPATH_SIMULATION_BUNDLE", raising=False)
    monkeypatch.delenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE", raising=False)
    monkeypatch.setattr(routing, "route_segment", partial(road, "osrm"))
    monkeypatch.setattr(routing_service, "resolve_candidate_stations", lambda _: [])
    monkeypatch.setattr(timeline, "get_bundle", lambda *_: pytest.fail("Infeasible preview loaded a model"))

    request = vehicle_request().model_copy(update={"simulationInference": None})
    response = routing_service.route_recommend(request)

    assert response["feasible"] is False
    assert response["prediction"]["reason"] == "no_feasible_candidates"
    preview = response["bestRoute"]
    assert preview["prediction"]["basis"] == "deterministic_demo"
    assert preview["prediction"]["reason"] == "no_feasible_candidates"
    assert "simulationTimelinePasses" not in preview
