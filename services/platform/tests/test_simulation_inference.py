import asyncio
from concurrent.futures import Future
from copy import deepcopy
from datetime import datetime
import json
from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from services.api_gateway import main as gateway
from services.platform import inference, routing, timeline
from services.platform.models import TripRequest
from services.platform.repository import get_station
from services.platform.tests.test_ev_offline_regression import _forecast, _station
from services.routing_service import main as routing_service


def point(lat, lng):
    return {"lat": lat, "lng": lng}


ORIGIN = point(19.029866, 84.619084)
VIA = point(19.749316, 85.207598)
ALTERNATE = point(19.298988, 84.831762)
DESTINATION = point(20.223621, 85.726762)

MODEL_METADATA = {
    "version": "test-1", "schema": 1, "source": "synthetic_simulation", "simulation_only": True,
    "support": {}, "targets": {}, "created_at": "2026-11-29T00:00:00Z", "hashes": {},
}


def request_payload(departure="2026-11-29T05:00:00+05:30"):
    return {
        "origin": ORIGIN, "destination": DESTINATION, "departureTime": departure,
        "startingSoc": 65, "reserveSoc": 15, "planningMode": "demo", "mode": "cheapest",
        "vehicle": {"batteryCapacityKwh": 42, "efficiencyKmPerKwh": 1000 / 150,
                    "maxChargingPowerKw": 60, "connectorType": "CCS2"},
        "simulationInference": {"vehicleId": "tata-nexon-ev-45-india", "rain": False,
                                "ambientC": 30, "payloadKg": 100, "hvacKw": 0.97},
    }


class Predictor:
    metadata = MODEL_METADATA

    def __init__(self):
        self.calls = []

    def predict(self, target, rows):
        row, = rows
        self.calls.append((target, row))
        return [{
            "synthetic_drive_minutes": lambda: row["provider_minutes"] * (1.2 if row["hour_ist"] >= 17 else 1),
            "synthetic_required_pack_kwh": lambda: row["distance_km"] * 0.15,
            "synthetic_available_probability": lambda: 0.2 if row["arrival_hour_ist"] >= 17 else 0.8,
            "synthetic_free_plugs": lambda: 0 if row["arrival_hour_ist"] >= 17 else 1,
            "synthetic_occupied_plugs": lambda: row["listed_ccs2_plugs"] - 0.5,
            "synthetic_wait_minutes": lambda: 20 if row["arrival_hour_ist"] >= 17 else 3,
            "synthetic_active_charge_minutes": lambda: 25,
            "synthetic_tariff_paise_per_kwh": lambda: 19,
            "synthetic_bill_paise": lambda: 300 if row["station_id"] == "bee-bpcl-balugaon" else 100,
        }[target]()]


def mock_road(a, b, _hour):
    metrics = {
        (ORIGIN["lat"], VIA["lat"]): (112.22, 4951 / 60),
        (VIA["lat"], DESTINATION["lat"]): (79.63, 3627.9 / 60),
        (ORIGIN["lat"], ALTERNATE["lat"]): (43.96, 1950.7 / 60),
        (ALTERNATE["lat"], DESTINATION["lat"]): (153.32, 6547.3 / 60),
    }
    km, raw = metrics.get((a["lat"], b["lat"]), (192, 150))
    return dict(distanceKm=km, durationMinutes=raw, providerDriveMinutes=raw, geometry=[a, b], source="osrm")


@pytest.fixture
def service(monkeypatch):
    predictor = Predictor()
    load = Mock(return_value=(predictor, "c" * 64))
    cache = Mock()
    roads = Mock(side_effect=mock_road)
    stations = [
        _station("bee-bpcl-balugaon", **VIA),
        _station("statiq-4164", **ALTERNATE),
    ]
    monkeypatch.setenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE", "1")
    monkeypatch.setenv("VOLTPATH_SIMULATION_BUNDLE", "/trusted/immutable-release")
    monkeypatch.setattr(timeline, "get_bundle", load)
    monkeypatch.setattr(routing, "route_segment", roads)
    monkeypatch.setattr(routing_service, "cache", cache)
    monkeypatch.setattr(routing_service, "get_dataset_metadata", lambda: {"catalogSha256": "a", "isSynthetic": False})
    monkeypatch.setattr(routing_service, "resolve_candidate_stations", lambda _: stations)
    monkeypatch.setattr(routing_service, "build_forecast_resolver", lambda *_: (
        lambda site, offset: dict(_forecast(site), predictedPricePerKwh=10 if site == stations[0]["id"] else 80)
    ))
    return SimpleNamespace(predictor=predictor, load=load, cache=cache, roads=roads, stations=stations)


def execute(payload=None):
    return routing_service.route_recommend(TripRequest.model_validate(payload or request_payload()))


def test_gated_simulation_reranks_with_coherent_timestamps_and_raw_eta(service, monkeypatch):
    morning = execute(request_payload() | {"energySpread": 0})
    road_calls = service.roads.call_count
    evening = execute(request_payload("2026-11-29T18:00:00+05:30") | {"energySpread": 0})

    assert road_calls == service.roads.call_count - road_calls
    assert morning["prediction"]["basis"] in {"simulation_bundle", "mixed"}
    assert evening["prediction"]["basis"] in {"simulation_bundle", "mixed"}
    assert morning["prediction"]["bundleSha256"] == "c" * 64
    a, b = morning["bestRoute"], evening["bestRoute"]
    assert a["stops"][0]["station"]["id"] == "statiq-4164"
    assert morning["alternatives"][0]["stops"][0]["station"]["id"] == "bee-bpcl-balugaon"
    for route in (a, b):
        assert route["providerDriveMinutes"] == pytest.approx(
            sum(leg["providerDriveMinutes"] for leg in route["roadLegs"])
        )
    assert b["totalDriveMinutes"] > a["totalDriveMinutes"]
    assert (a["totalWaitMinutes"], b["totalWaitMinutes"]) == (3, 20)
    assert b["stops"][0]["forecast"]["availablePorts"] == 0
    assert b["stops"][0]["forecast"]["predictedAvailabilityProbability"] == 0.2
    for route in (a, b):
        first, second = route["roadLegs"]
        stop, = route["stops"]
        assert first["expectedArrivalAt"] == stop["expectedArrivalAt"] == stop["forecast"]["timestamp"]
        assert second["expectedDepartureAt"] == stop["expectedDepartureAt"]
        assert second["expectedArrivalAt"] == route["expectedArrivalAt"]
        assert datetime.fromisoformat(route["expectedArrivalAt"]).utcoffset().total_seconds() == 19800
        assert route["minimumArrivalSoc"] >= 15
        assert abs(stop["chargedEnergyKwh"] - (stop["departureSoc"] - stop["arrivalSoc"]) * 42 / 100) < 0.01
        assert stop["chargingMinutes"] + 0.01 >= stop["chargedEnergyKwh"] / stop["chargingPowerKw"] * 60
        assert 2 <= route["simulationTimelinePasses"] <= 3
    assert ("synthetic_wait_minutes", 5) in [(target, row.get("arrival_hour_ist")) for target, row in service.predictor.calls]
    assert ("synthetic_wait_minutes", 18) in [(target, row.get("arrival_hour_ist")) for target, row in service.predictor.calls]
    service.cache.get_json.assert_not_called()
    service.cache.set_json.assert_not_called()

    utc = execute(request_payload("2026-11-28T23:30:00Z") | {"energySpread": 0})
    for utc_leg, india_leg in zip(utc["bestRoute"]["roadLegs"], a["roadLegs"], strict=True):
        # Equivalent departure instants produce identical estimates computed at different times.
        assert utc_leg | {"energyEstimateKwh": utc_leg["energyEstimateKwh"] | {
            "as_of": india_leg["energyEstimateKwh"]["as_of"],
        }} == india_leg

    monkeypatch.delenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE")
    fallback = execute()
    assert fallback["prediction"]["reason"] == "disabled"
    assert fallback["bestRoute"]["stops"][0]["station"]["id"] == "bee-bpcl-balugaon"
    assert fallback["bestRoute"]["expectedArrivalAt"]


@pytest.mark.parametrize(("update", "message"), [
    ({"planningMode": "normal"}, "baseline demo"),
    ({"simulationScenario": "price_surge"}, "baseline demo"),
    ({"departureTime": "2026-11-29T05:00:00"}, "with a timezone"),
    ({"departureTime": "9999-11-29T05:00:00Z"}, "supported date range"),
    ({"departureTime": "tomorrow"}, "requires date and time"),
    ({"simulateAcUsage": True}, "explicit HVAC"),
    ({"simulationInference": request_payload()["simulationInference"] | {"ambientC": 50}}, "less than or equal"),
])
def test_request_rejects_invalid_scope_time_and_range(update, message):
    with pytest.raises(ValidationError, match=message):
        execute(request_payload() | update)


@pytest.mark.parametrize(("change", "reason"), [
    ("missing_path", "bundle_unavailable"),
    ("corrupt_bundle", "bundle_unavailable"),
    ("unsupported_vehicle", "unsupported_vehicle_or_assumptions"),
    ("unsupported_hvac", "unsupported_vehicle_or_assumptions"),
    ("unsupported_road", "unsupported_road_leg"),
    ("unsupported_station", "unsupported_station"),
    ("predict_failure", "prediction_unavailable"),
    ("nonfinite", "invalid_prediction"),
    ("reserve", "simulation_reserve"),
    ("deadline", "deadline"),
    ("nonconvergence", "nonconvergence"),
])
def test_fallbacks_are_atomic_and_labeled(service, monkeypatch, change, reason):
    payload = request_payload()
    if change == "missing_path":
        monkeypatch.delenv("VOLTPATH_SIMULATION_BUNDLE")
    elif change == "corrupt_bundle":
        service.load.side_effect = inference.InferenceFallback(reason)
    elif change == "unsupported_vehicle":
        payload["vehicle"]["batteryCapacityKwh"] = 75
    elif change == "unsupported_hvac":
        payload["simulationInference"]["hvacKw"] = 2
    elif change == "unsupported_road":
        service.roads.side_effect = lambda *args: dict(mock_road(*args), source="mapbox")
    elif change == "unsupported_station":
        vehicle, _, edges = inference._references()
        monkeypatch.setattr(inference, "_references", lambda: (vehicle, {}, edges))
    elif change == "predict_failure":
        service.predictor.predict = Mock(side_effect=ValueError("out of domain"))
    elif change == "nonfinite":
        service.predictor.predict = Mock(return_value=[float("nan")])
    elif change == "reserve":
        payload["destination"] = VIA
        # The 18 kWh point leaves 16.64%, but the 19.8 kWh upper bound leaves 12.36%.
        payload["startingSoc"] = 59.5
        service.stations.clear()
        predict = service.predictor.predict
        service.predictor.predict = lambda target, rows: [18] if target == "synthetic_required_pack_kwh" else predict(target, rows)
    elif change == "deadline":
        monkeypatch.setattr(timeline, "INFERENCE_BUDGET_SECONDS", 0)
    elif change == "nonconvergence":
        compatible = Mock(return_value=False)
        monkeypatch.setattr(timeline, "_compatible", compatible)
    response = execute(payload)
    assert response["prediction"] == {
        "schemaVersion": 1, "simulationOnly": True, "basis": "deterministic_demo", "reason": reason,
        "requestedInputs": payload["simulationInference"],
    }
    assert response["bestRoute"]["feasible"]
    routes = [response["bestRoute"], *response["alternatives"]]
    for route in routes:
        assert route["prediction"]["basis"] == "deterministic_demo"
        assert route["prediction"]["reason"] == reason
        assert "simulationTimelinePasses" not in route
    if change == "nonconvergence":
        assert compatible.call_count == (timeline.MAX_PASSES - 1) * len(routes)
    service.cache.set_json.assert_not_called()


def test_infeasible_candidate_cannot_be_revived(service):
    payload = request_payload() | {"startingSoc": 16}
    response = execute(payload)
    assert response["feasible"] is False
    assert response["prediction"]["reason"] == "no_feasible_candidates"
    assert response["bestRoute"]["prediction"]["reason"] == "no_feasible_candidates"
    assert "simulationTimelinePasses" not in response["bestRoute"]
    service.load.assert_not_called()


def test_disabled_normal_inference_does_not_load_or_leak_estimates(service, monkeypatch):
    monkeypatch.setenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE", "0")
    monkeypatch.setenv("VOLTPATH_SIMULATION_FROZEN_ROADS", "1")
    service.cache.get_json.return_value = None
    payload = request_payload() | {"planningMode": "normal", "simulationInference": None}
    response = execute(payload)
    assert response["prediction"]["reason"] == "disabled"
    assert response["prediction"]["fallbackBasis"] == "deterministic_planner"
    assert "frozenRoadScenario" not in response
    assert response["bestRoute"]["totalChargingCost"] is None
    assert response["bestRoute"]["totalWaitMinutes"] is None
    assert "expectedArrivalAt" not in response["bestRoute"]
    service.load.assert_not_called()
    service.cache.get_json.assert_called_once()


def test_bundle_loader_contract_cache_and_timeout(monkeypatch):
    load_bundle = Mock(return_value=Predictor())
    imports = Mock(return_value=SimpleNamespace(load_bundle=load_bundle))
    monkeypatch.setattr(inference, "import_module", imports)
    monkeypatch.setattr(inference, "_loading", None)
    path = "/trusted/release"
    first = inference.get_bundle(path, monotonic() + 1)
    assert first == inference.get_bundle(path, monotonic() + 1)
    load_bundle.assert_called_once()
    imports.assert_called_once_with("services.ai.simulation.inference")

    pending = Future()
    monkeypatch.setattr(inference, "_loading", (path, pending))
    with pytest.raises(inference.InferenceFallback, match="deadline"):
        inference.get_bundle(path, monotonic())
    pending.set_exception(ValueError("bad hash"))
    with pytest.raises(inference.InferenceFallback, match="bundle_unavailable"):
        inference.get_bundle(path, monotonic() + 1)


def test_bundle_rejects_wrong_scope_or_unavailable_module(monkeypatch):
    metadata = deepcopy(MODEL_METADATA) | {"simulation_only": False}
    monkeypatch.setattr(inference, "_loading", None)
    monkeypatch.setattr(inference, "import_module", lambda _: SimpleNamespace(
        load_bundle=lambda _: SimpleNamespace(metadata=metadata)
    ))
    with pytest.raises(inference.InferenceFallback, match="bundle_unavailable"):
        inference.get_bundle("/trusted/wrong-scope", monotonic() + 1)
    monkeypatch.setattr(inference, "import_module", Mock(side_effect=ModuleNotFoundError))
    with pytest.raises(inference.InferenceFallback, match="bundle_unavailable"):
        inference.get_bundle("/trusted/missing-module", monotonic() + 1)


def test_gateway_envelope_preserves_prediction_without_logging_demo(service, monkeypatch):
    log = Mock()
    monkeypatch.setattr(gateway, "log_recommendation", log)
    monkeypatch.setattr(gateway, "call_service", lambda *args, payload, **kwargs: execute(payload))
    response = gateway.route_recommend(TripRequest.model_validate(request_payload()))
    body = json.loads(response.body)
    assert response.status_code == 200
    assert body["success"] is True
    assert body["data"]["prediction"]["basis"] == "simulation_bundle"
    route = body["data"]["bestRoute"]
    assert route["feasible"] is True
    assert route["energyEstimateKwh"]["high"] > route["energyEstimateKwh"]["value"]
    assert "recommendationId" not in body["data"]
    log.assert_not_called()


def test_underprediction_cannot_lower_charging_below_physics_reserve(service):
    predict = service.predictor.predict
    def underpredict(target, rows):
        if target == "synthetic_required_pack_kwh":
            return [1]
        if target == "synthetic_drive_minutes":
            return [0.9 * rows[0]["provider_minutes"]]
        return predict(target, rows)

    service.predictor.predict = underpredict
    response = execute()
    assert response["prediction"]["energyBasis"] == "max_simulation_and_physics_floor"
    route = response["bestRoute"]
    first, last = route["roadLegs"]
    stop, = route["stops"]
    assert last["modelEnergyKwh"] == 1
    assert last["energyKwh"] == last["physicsEnergyFloorKwh"] > 23
    assert stop["departureSoc"] > 66
    assert last["energyEstimateKwh"]["high"] == pytest.approx(1.10 * last["physicsEnergyFloorKwh"])
    arrival_using_physics = stop["departureSoc"] - 100 * last["energyEstimateKwh"]["high"] / 42
    assert arrival_using_physics >= 15
    assert route["finalSoc"] == pytest.approx(arrival_using_physics, abs=0.01)
    assert first["durationMinutes"] < first["providerDriveMinutes"]
    assert first["energyKwh"] == pytest.approx(
        first["distanceKm"] / (1000 / 150) + 0.97 * first["providerDriveMinutes"] / 60,
    )


def assert_mixed_reference_routes(response):
    summary = response["prediction"]
    assert summary["basis"] == "mixed"
    assert summary["modeledRouteCount"] == summary["fallbackRouteCount"] == 1
    assert "bundleSha256" not in summary
    routes = {route["stops"][0]["station"]["id"]: route
              for route in [response["bestRoute"], *response["alternatives"]]}
    fallback = routes["bee-bpcl-balugaon"]
    assert fallback["prediction"]["reason"] == "unsupported_road_leg"
    assert fallback["expectedArrivalAt"]
    assert "simulationTimelinePasses" not in fallback
    assert all("modelEnergyKwh" not in leg for leg in fallback["roadLegs"])
    modeled = routes["statiq-4164"]
    assert modeled["prediction"]["basis"] == "simulation_bundle"
    assert all("modelEnergyKwh" in leg for leg in modeled["roadLegs"])


@pytest.mark.parametrize(("distance_delta", "raw_minutes_delta"), [(0.01, 0), (0, 1.1 / 60)])
def test_reference_distance_and_eta_reject_outside_rounding(service, distance_delta, raw_minutes_delta):
    def shifted(a, b, hour):
        road = mock_road(a, b, hour)
        if a["lat"] == ORIGIN["lat"] and b["lat"] == VIA["lat"]:
            road["distanceKm"] += distance_delta
            road["providerDriveMinutes"] += raw_minutes_delta
        return road

    service.roads.side_effect = shifted
    response = execute()
    assert_mixed_reference_routes(response)


def test_all_deterministic_routes_preserve_distinct_fallback_reasons(service, monkeypatch):
    def shifted(a, b, hour):
        road = mock_road(a, b, hour)
        if (a["lat"], b["lat"]) == (ORIGIN["lat"], VIA["lat"]):
            road["distanceKm"] += 0.01
        return road

    service.roads.side_effect = shifted
    vehicle, stations, edges = inference._references()
    known_stations = {station_id: station for station_id, station in stations.items() if station_id != "statiq-4164"}
    monkeypatch.setattr(inference, "_references", lambda: (vehicle, known_stations, edges))

    response = execute()
    assert response["prediction"]["basis"] == "deterministic_demo"
    assert response["prediction"]["reason"] == "candidate_fallbacks"
    routes = [response["bestRoute"], *response["alternatives"]]
    assert {route["prediction"]["reason"] for route in routes} == {"unsupported_road_leg", "unsupported_station"}
    assert all("simulationTimelinePasses" not in route for route in routes)


def test_reference_model_uses_canonical_values_and_keeps_provider_facts(service):
    def rounded_road(a, b, hour):
        road = mock_road(a, b, hour)
        if (a["lat"], b["lat"]) == (ORIGIN["lat"], VIA["lat"]):
            road["providerDriveMinutes"] += 0.9 / 60
        return road

    service.roads.side_effect = rounded_road
    response = execute()
    assert response["prediction"]["basis"] == "simulation_bundle"
    leg = response["alternatives"][0]["roadLegs"][0]
    assert leg["distanceKm"] == 112.22
    assert leg["providerDriveMinutes"] == pytest.approx(4951.9 / 60)
    assert any(row["distance_km"] == 112.2245 and row["provider_minutes"] == pytest.approx(4951 / 60)
               for target, row in service.predictor.calls if target == "synthetic_drive_minutes")


def test_reviewed_catalog_alias_uses_frozen_station_and_preserves_response_id(service):
    service.stations[0] = get_station("ocm-479129").to_dict()
    response = execute()
    assert response["prediction"]["basis"] == "simulation_bundle"
    stop, = response["alternatives"][0]["stops"]
    assert stop["station"]["id"] == stop["forecast"]["stationId"] == "ocm-479129"
    assert any(row["station_id"] == "bee-bpcl-balugaon"
               for target, row in service.predictor.calls if target == "synthetic_available_probability")


@pytest.mark.parametrize(("enabled", "path", "failure"), [
    ("0", "/trusted/release", None),
    ("1", "", "bundle_unavailable"),
    ("1", "/trusted/release", "bundle_unavailable"),
    ("1", "/trusted/release", "deadline"),
])
def test_simulation_startup_retains_deterministic_service(monkeypatch, caplog, enabled, path, failure):
    monkeypatch.setenv("VOLTPATH_ENABLE_SIMULATION_INFERENCE", enabled)
    monkeypatch.setenv("VOLTPATH_SIMULATION_BUNDLE", path)
    load = Mock(side_effect=inference.InferenceFallback(failure)) if failure else Mock()
    monkeypatch.setattr(routing_service, "get_bundle", load)

    async def startup():
        async with routing_service.app.router.lifespan_context(routing_service.app):
            pass

    asyncio.run(startup())
    if enabled == "1" and path:
        load.assert_called_once()
        assert load.call_args.args[0] == path
    else:
        load.assert_not_called()
    if failure:
        assert f"Simulation bundle startup check: {failure}" in caplog.messages


def test_verified_bundle_startup_ranking_and_scope(service, monkeypatch):
    import os

    path = os.getenv("VOLTPATH_VERIFIED_BUNDLE")
    if not path:
        pytest.skip("VOLTPATH_VERIFIED_BUNDLE is required for the real-bundle smoke test")
    monkeypatch.setenv("VOLTPATH_SIMULATION_BUNDLE", path)
    monkeypatch.setattr(inference, "_loading", None)
    monkeypatch.setattr(timeline, "get_bundle", inference.get_bundle)

    async def startup():
        async with routing_service.app.router.lifespan_context(routing_service.app):
            assert inference._loading[0] == path
            assert inference._loading[1].done()

    asyncio.run(startup())
    predictor, digest = inference._loading[1].result()
    assert predictor is inference.get_bundle(path, monotonic() + 1)[0]

    best = []
    for hour in (5, 18):
        response = execute(request_payload(f"2026-11-29T{hour:02d}:00:00+05:30") | {"energySpread": 0})
        assert response["prediction"]["basis"] == "simulation_bundle", response["prediction"]
        assert response["prediction"]["bundleSha256"] == digest
        best.append(response["bestRoute"])
        routes = [response["bestRoute"], *response["alternatives"]]
        assert len(routes) == 2
        assert routes[0]["totalChargingCost"] <= routes[1]["totalChargingCost"]
        for route in routes:
            assert route["providerDriveMinutes"] == sum(leg["providerDriveMinutes"] for leg in route["roadLegs"])
            assert route["minimumArrivalSoc"] >= 15
            assert 2 <= route["simulationTimelinePasses"] <= 3
            assert all(leg["energyKwh"] == max(leg["modelEnergyKwh"], leg["physicsEnergyFloorKwh"])
                       for leg in route["roadLegs"])
            for stop in route["stops"]:
                assert stop["forecast"]["timestamp"] == stop["expectedArrivalAt"]
                assert 0 <= stop["forecast"]["predictedAvailabilityProbability"] <= 1
                assert stop["forecast"]["predictedOccupiedPorts"] >= 0
                assert stop["forecast"]["modelWaitMinutes"] == 0
                assert stop["waitMinutes"] > 0
                assert stop["forecast"]["waitEstimateBasis"] == "deterministic_demo_baseline_stop"
                assert 15 <= stop["arrivalSoc"] < stop["departureSoc"] <= 80
                assert stop["chargingMinutes"] + 0.02 >= stop["chargedEnergyKwh"] / stop["chargingPowerKw"] * 60
                assert 0 < stop["pricePerKwh"] < 100
                assert 0 < stop["chargingCost"] < 1000
    assert best[0]["totalDriveMinutes"] != best[1]["totalDriveMinutes"]
    assert best[0]["stops"][0]["forecast"]["predictedAvailabilityProbability"] != (
        best[1]["stops"][0]["forecast"]["predictedAvailabilityProbability"]
    )

    def unsupported(a, b, hour):
        leg = mock_road(a, b, hour)
        if (a["lat"], b["lat"]) == (ORIGIN["lat"], VIA["lat"]):
            leg["distanceKm"] += 0.01
        return leg

    service.roads.side_effect = unsupported
    fallback = execute(request_payload() | {"energySpread": 0})
    assert_mixed_reference_routes(fallback)
    assert inference.get_bundle(path, monotonic() + 1)[0] is predictor
