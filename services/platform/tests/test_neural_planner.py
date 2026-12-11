"""Normal planning must never silently revert to old prediction or selection."""
from copy import deepcopy
from io import BytesIO
from urllib.error import HTTPError

import pytest
from fastapi import HTTPException

from services.platform import routing
from services.platform.models import TripRequest
from services.routing_service import main as service
from services.api_gateway import main as gateway


def trip(**updates):
    return TripRequest.model_validate(dict(
        origin={"lat": 12.9, "lng": 77.6}, destination={"lat": 13.0, "lng": 77.8},
        departureTime="2026-12-11T18:00:00+05:30", startingSoc=90, reserveSoc=10,
        vehicle={"batteryCapacityKwh": 75, "efficiencyKmPerKwh": 6.5,
                 "maxChargingPowerKw": 200, "connectorType": "CCS2"}, **updates))


def road(start, end, hour):
    return dict(source="osrm", distanceKm=25, durationMinutes=30,
                providerDriveMinutes=28, geometry=[start, end])


class Models:
    def __init__(self, energy=5):
        self.energy = energy
        self.legs = []
        self.candidates = []

    def predict_leg(self, start, end, leg):
        self.legs.append((start, end, deepcopy(leg)))
        return dict(durationMinutes=43, energyKwh=self.energy, source="gnn_synthetic")

    def select_routes(self, candidates):
        self.candidates = deepcopy(candidates)
        return list(reversed(candidates)), {"selector": "lstm", "syntheticLabels": True}


def test_gnn_outcomes_are_used_before_reserve_without_physics(monkeypatch):
    monkeypatch.setattr(routing, "physics_energy", lambda *_: pytest.fail("Old energy called"))
    model = Models()
    result = routing.recommend_route(trip(), [], road_resolver=road, models=model)
    route = result["bestRoute"]
    assert route["totalDriveMinutes"] == 43
    assert route["providerDriveMinutes"] == 28
    assert route["energyEstimateKwh"]["value"] == 5
    assert route["energyEstimateKwh"]["source"] == "gnn_synthetic"
    assert route["finalSoc"] == pytest.approx(90 - 100 * 5.5 / 75, abs=.01)
    assert route["score"] is None and route["weightedScore"] is None
    assert result["optimization"]["strategy"] == "gnn-lstm"
    assert result["prediction"]["selectorModel"] == "LSTM"


def test_gnn_infeasible_has_no_old_preview_and_no_selector():
    model = Models(100)
    result = routing.recommend_route(trip(), [], road_resolver=road, models=model)
    assert result["bestRoute"] is None and result["routes"] == []
    assert result["feasible"] is False and not model.candidates


def test_lstm_order_survives_all_modes_and_preserves_all_candidates():
    for mode in ("balanced", "cheapest", "fastest"):
        request = trip(mode=mode)
        routes = []
        for i in range(7):
            route = routing.route_option(request, f"Route {i}", [{"lat": 12, "lng": 77}], [], 25, 25, 30+i, "osrm", neural=True)
            route.update(feasible=True, drivingEnergyKwh=5, score=-i)
            routes.append(route)
        ordered = Models().select_routes(routes)[0]
        final = routing.finalize_routes(ordered, request, model_order=True)
        result = routing.build_success_response(request, final, 25, "osrm")
        assert [r["id"] for r in result["routes"]] == [r["id"] for r in reversed(routes)]
        assert len(result["alternatives"]) == 6
        assert result["bestRoute"]["routeCategory"] == "recommended"
        assert all(r["weightedScore"] is None for r in final)


@pytest.mark.parametrize("failure", [ImportError("missing"), RuntimeError("inference failed"), ValueError("invalid checkpoint")])
def test_normal_model_failure_is_explicit_and_cannot_use_cache_or_old_bundle(monkeypatch, failure):
    monkeypatch.setattr(service, "get_dataset_metadata", lambda: {"isSynthetic": False, "catalogSha256": "x"})
    monkeypatch.setattr(service, "resolve_candidate_stations", lambda _: [])
    monkeypatch.setattr(service.cache, "get_json", lambda _: pytest.fail("Legacy cache read"))
    monkeypatch.setattr(service, "_recommend_legacy_simulation", lambda *_ , **kw: pytest.fail("Old simulation used"))
    monkeypatch.setattr(service, "recommend_route", lambda *_ , **kw: pytest.fail("Fallback route used"))
    def fail(_):
        raise failure
    monkeypatch.setattr(service, "planner_models", fail)
    for request in (trip(), trip(syntheticWaitPrice=True)):
        with pytest.raises(HTTPException) as caught:
            service.route_recommend(request)
        assert caught.value.status_code == 503
        assert "GNN/LSTM" in caught.value.detail


def test_invalid_prediction_fails_instead_of_physics(monkeypatch):
    model = Models(float("nan"))
    with pytest.raises(ValueError, match="GNN returned invalid"):
        routing.recommend_route(trip(), [], road_resolver=road, models=model)


def test_selector_cannot_drop_candidate():
    model = Models()
    model.select_routes = lambda _: ([], {})
    with pytest.raises(ValueError, match="every feasible candidate"):
        routing.recommend_route(trip(), [], road_resolver=road, models=model)


def test_gateway_retains_explicit_model_unavailability(monkeypatch):
    def fail(*args, **kwargs):
        raise HTTPError("http://local/route/recommend", 503, "unavailable", {},
                        BytesIO(b'{"detail":"GNN/LSTM route models are unavailable"}'))
    monkeypatch.setattr(gateway, "fetch_json", fail)
    with pytest.raises(HTTPException, match="GNN/LSTM") as caught:
        gateway.call_service("routing-service", "http://local/route/recommend")
    assert caught.value.status_code == 503


def test_real_adapter_with_charging_uses_deep_runtime_and_visible_defaults(monkeypatch):
    from services.platform.tests.test_ev_offline_regression import _station
    from services.ai.deep_routes.planner import planner_models
    station = _station("new-charger", lat=12.95)
    station["coordinates"] = {"lat": 12.95, "lng": 77.7}
    station["sourcePortCount"] = 2
    def provider(start, end, hour):
        direct = start["lat"] == 12.9 and end["lat"] == 13.0
        return dict(source="osrm", distanceKm=500 if direct else 150,
                    durationMinutes=400 if direct else 130, providerDriveMinutes=400 if direct else 130,
                    geometry=[start, end])
    monkeypatch.setattr(service, "get_dataset_metadata", lambda: {"isSynthetic": False, "catalogSha256": "x"})
    monkeypatch.setattr(service, "resolve_candidate_stations", lambda _: [station])
    monkeypatch.setattr(routing, "route_segment", provider)
    monkeypatch.setattr(service, "planner_models", planner_models)
    monkeypatch.setattr(routing, "physics_energy", lambda *_: pytest.fail("Old energy used"))
    result = service.route_recommend(trip().model_copy(update={"startingSoc": 65}))
    route = result["bestRoute"]
    assert route and route["stops"]
    assert result["prediction"]["selectorModel"] == "LSTM"
    assert route["roadProvenance"]["etaBasis"] == "gnn_synthetic"
    assert route["minimumArrivalSoc"] >= 10
    assert route["stops"][0]["waitBasis"] == "planner_assumption"
    assert route["stops"][0]["waitMinutes"] == 10
    assert result["assumptions"]["modelPlanningDefaults"] == {
        "assumedWaitMinutesPerStop": 10, "assumedPriceInrPerKwh": 20}
    assert isinstance(route["selectorScore"], float)
