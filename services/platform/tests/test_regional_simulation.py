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
from services.platform.domain import traffic_multiplier
from services.platform.inference import (
    DEFAULT_BUNDLE_PATH, InferenceFallback, SimulationInference, get_bundle, reference_waypoints, verified_references,
)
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
    assert route["modelComparison"]["regionalRidgeEnergyKwh"] > 0
    assert route["modelComparison"]["hybridResidualEnergyKwh"] is None
    assert all(leg["energyKwh"] >= leg["physicsEnergyFloorKwh"] for leg in route["roadLegs"])
    assert stop["chargingMinutes"] >= 60 * stop["chargedEnergyKwh"] / stop["chargingPowerKw"]
    assert stop["forecast"] is None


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


@pytest.mark.parametrize("cached", (False, True))
def test_disabled_bundle_labels_every_normal_route_even_from_cache(monkeypatch, cached):
    monkeypatch.setenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE", "0")
    monkeypatch.setattr(routing, "route_segment", partial(road, "osrm"))
    monkeypatch.setattr(routing_service, "resolve_candidate_stations", lambda _: [get_station(STATION_ID).to_dict()])
    request = vehicle_request().model_copy(update={"simulationInference": None})
    monkeypatch.setattr(routing_service.cache, "get_json", lambda _: None)
    monkeypatch.setattr(routing_service.cache, "set_json", lambda *_: None)
    fresh = routing_service.route_recommend(request)
    if cached:
        # A cached deterministic response can predate route-level provenance.
        old_response = deepcopy(fresh)
        old_response.pop("prediction")
        for route in [old_response["bestRoute"], *old_response["alternatives"], *old_response["paretoRoutes"]]:
            route.pop("prediction", None)
        monkeypatch.setattr(routing_service.cache, "get_json", lambda _: deepcopy(old_response))
    response = routing_service.route_recommend(request)
    assert response["prediction"]["reason"] == "disabled"
    assert response["_diagnostics"]["from_cache"] is cached
    for route in [response["bestRoute"], *response["alternatives"], *response["paretoRoutes"]]:
        assert route["prediction"]["basis"] == "deterministic_demo"
        assert route["prediction"]["fallbackBasis"] == "deterministic_planner"
        assert route["prediction"]["reason"] == "disabled"


@pytest.mark.parametrize(
    ("receipt", "index", "station_id", "battery", "efficiency", "power", "start", "reserve",
     "departure", "wait", "spread", "reason", "minimum_soc"),
    [
        ("osrm-eastbound", 2, "statiq-8337", 42, 1000 / 150, 60, 65, 15, "05:00", 10, 0, None, 27),
        ("osrm-eastbound", 3, "statiq-8800", 56, 4, 60, 80, 25, "18:00", None, 0, None, 29.58),
        ("osrm-eastbound", 5, "statiq-12187", 75, 5, 60, 95, 15, "05:00", None, 0, None, 27),
        ("osrm-eastbound", 11, "statiq-4164", 75, 4, 60, 100, 25, "05:00", None, 0, None, 26.80),
        ("osrm-balugaon", 0, "ocm-479129", 38, 5.5, 40, 80, 12, "10:00", None, 0, None, 21.14),
        ("osrm-balugaon-reverse", 0, "ocm-479129", 38, 5.5, 40, 80, 12, "10:00", None, 0, None, 20.29),
        ("osrm-eastbound", 0, "ocm-308879", 75, 3, 60, 70, 15, "09:00", None, 0,
         "unsupported_charge_window", 22.88),
        ("osrm-eastbound", 5, "statiq-12187", 56, 6.5, 60, 95, 10, "05:00", None, 0.10, None, 22),
        ("osrm-westbound", 1, "ocm-479253", 42, 6.5, 60, 95, 15, "18:00", None, 0.10, None, 18.43),
    ],
    ids=["tirupati-kavali", "chillakur-ongole", "ongole-kovvur", "odisha-no-charge",
         "balugaon-eastbound", "balugaon-reverse", "kolar-outside-charge-window",
         "vijayawada-default-energy-spread", "odisha-no-charge-default-energy-spread"],
)
def test_normal_routes_replay_reviewed_road_receipts(
    bundle, monkeypatch, receipt, index, station_id, battery, efficiency, power, start, reserve,
    departure, wait, spread, reason, minimum_soc,
):
    monkeypatch.delenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE", raising=False)
    monkeypatch.delenv("VOLTPATH_SIMULATION_BUNDLE", raising=False)
    reference = verified_references().routes[receipt]
    first, second = reference["legs"][index:index + 2]
    points = reference_waypoints(reference)
    station = get_station(first["to"]).to_dict()
    assert station["id"] == station_id
    origin = dict(zip(("lat", "lng"), points[first["from"]]))
    destination = dict(zip(("lat", "lng"), points[second["to"]]))
    charger = station["coordinates"]

    def replay(a, b, hour):
        a_point, b_point = ({key: point[key] for key in ("lat", "lng")} for point in (a, b))
        if (a_point, b_point) == (origin, charger):
            leg = first
        elif (a_point, b_point) == (charger, destination):
            leg = second
        else:
            return None
        raw_minutes = leg["rawDriveSeconds"] / 60
        return dict(source="osrm", distanceKm=leg["distanceMetres"] / 1000, geometry=[a, b],
                    providerDriveMinutes=raw_minutes, durationMinutes=round(raw_minutes * traffic_multiplier(hour), 2))

    predict = bundle.predict

    def predict_planning_target(name, rows):
        assert name in {"synthetic_drive_minutes", "synthetic_required_pack_kwh", "synthetic_active_charge_minutes"}
        return predict(name, rows)

    monkeypatch.setattr(bundle, "predict", predict_planning_target)
    monkeypatch.setattr(routing, "route_segment", replay)
    monkeypatch.setattr(routing_service, "resolve_candidate_stations", lambda _: [station])
    request = TripRequest.model_validate({
        "origin": origin, "destination": destination, "departureTime": f"2026-11-29T{departure}:00+05:30",
        "startingSoc": start, "reserveSoc": reserve, "energySpread": spread, "assumedWaitMinutesPerStop": wait,
        "vehicle": {"batteryCapacityKwh": battery, "efficiencyKmPerKwh": efficiency,
                    "maxChargingPowerKw": power, "connectorType": "CCS2"},
    })

    response = routing_service.route_recommend(request)
    route = response["bestRoute"]
    assert response["_diagnostics"]["network_calls"] == 0
    assert route["minimumArrivalSoc"] >= reserve
    assert all(leg["energyEstimateKwh"]["high"] >= 1.10 * leg["energyEstimateKwh"]["value"] - 1e-8
               for leg in route["roadLegs"])
    assert route["prediction"]["basis"] in {"deterministic_demo", "simulation_bundle"}
    assert response["prediction"]["basis"] == route["prediction"]["basis"]
    assert [leg["providerDriveMinutes"] for leg in route["roadLegs"]] == pytest.approx(
        [first["rawDriveSeconds"] / 60, second["rawDriveSeconds"] / 60],
    )
    stop, = route["stops"]
    assert stop["station"]["id"] == station_id
    assert stop["forecast"] is None
    assert stop["pricePerKwh"] is None
    if stop["chargedEnergyKwh"] == 0:
        assert stop["arrivalSoc"] == stop["departureSoc"]
        assert stop["chargedEnergyKwh"] == stop["chargingMinutes"] == stop["waitMinutes"] == 0
        assert route["expectedArrivalAt"]
    elif wait is None:
        assert stop["waitMinutes"] is None
        assert stop["waitBasis"] == "unknown"
        assert "expectedDepartureAt" not in route["roadLegs"][1]
        assert "expectedArrivalAt" not in route
    else:
        assert stop["waitMinutes"] == wait
        assert stop["waitBasis"] == "user_assumption"
        dwell = datetime.fromisoformat(stop["expectedDepartureAt"]) - datetime.fromisoformat(stop["expectedArrivalAt"])
        assert dwell.total_seconds() / 60 == pytest.approx(wait + stop["chargingMinutes"])
        assert route["roadLegs"][1]["expectedDepartureAt"] == stop["expectedDepartureAt"]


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
