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
                 "maxChargingPowerKw": 200, "connectorType": "CCS2"}) | updates)


def road(start, end, hour):
    return dict(source="osrm", distanceKm=25, durationMinutes=30,
                providerDriveMinutes=28, geometry=[start, end])


class Models:
    def __init__(self, energy=5):
        self.energy = energy
        self.legs = []
        self.batches = []
        self.candidates = []

    def predict_roads(self, roads):
        self.batches.append(deepcopy(roads))
        self.legs.extend(deepcopy(roads))
        return [dict(durationMinutes=43, energyKwh=self.energy, source="gnn_synthetic") for _ in roads]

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


def test_slow_road_discovery_keeps_verified_neural_route(monkeypatch):
    original_discovery = routing.candidate_road_graph
    graph_complete = False

    def discover(*args):
        nonlocal graph_complete
        graph = original_discovery(*args)
        graph_complete = True
        return graph

    monkeypatch.setattr(routing, "candidate_road_graph", discover)
    monkeypatch.setattr(routing, "monotonic", lambda: 100 if graph_complete else 0)
    result = routing.recommend_route(trip(), [], road_resolver=road, models=Models())
    assert result["feasible"] and len(result["routes"]) == 1
    assert result["bestRoute"]["energyEstimateKwh"]["source"] == "gnn_synthetic"


def test_long_trip_verifies_forward_charger_chain_before_deadline(monkeypatch):
    from services.platform.tests.test_ev_offline_regression import _station
    stations = [_station(f"corridor-{i}", lat=12 + i, lng=77.6) for i in range(1, 8)]
    stations += [_station(f"distractor-{i}", lat=30 + i, lng=90) for i in range(2)]
    checked = []

    def provider(start, end, hour):
        checked.append((start, end))
        return road(start, end, hour)

    class ChainModels(Models):
        def predict_roads(self, roads):
            return [dict(durationMinutes=43,
                         energyKwh=18 if end["lat"] - start["lat"] <= 1.1 else 100,
                         source="gnn_synthetic") for start, end, _ in roads]

    # The direct road is checked first to locate the real corridor.
    monkeypatch.setattr(routing, "monotonic", lambda: 100 if len(checked) >= 9 else 0)
    result = routing.recommend_route(
        trip(origin={"lat": 12, "lng": 77.6}, destination={"lat": 20, "lng": 77.6}),
        stations, road_resolver=provider, models=ChainModels())
    assert len(checked) == 9
    assert result["feasible"] and len(result["bestRoute"]["stops"]) >= 2


def test_long_charger_desert_uses_verified_detour_chain():
    from services.platform.domain import haversine_distance_km
    from services.platform.repository import list_stations

    origin = {"lat": 30.7333, "lng": 76.7794}
    destination = {"lat": 20.2961, "lng": 85.8245}

    def provider(start, end, hour):
        distance = haversine_distance_km(start, end) * 1.15
        return dict(source="osrm", distanceKm=distance, durationMinutes=distance,
                    providerDriveMinutes=distance, geometry=[start, end])

    class DistanceModels(Models):
        def predict_roads(self, roads):
            return [dict(durationMinutes=leg["distanceKm"],
                         energyKwh=leg["distanceKm"] / 6.5,
                         source="gnn_synthetic") for _, _, leg in roads]

    result = routing.recommend_route(
        trip(origin=origin, destination=destination), list_stations("CCS2"),
        road_resolver=provider, models=DistanceModels())
    assert result["feasible"]
    assert len(result["bestRoute"]["stops"]) >= 2
    assert all(leg["energyEstimateKwh"]["source"] == "gnn_synthetic"
               for leg in result["bestRoute"]["roadLegs"])


def test_gnn_infeasible_has_no_old_preview_and_no_selector():
    model = Models(100)
    result = routing.recommend_route(trip(), [], road_resolver=road, models=model)
    assert result["bestRoute"] is None and result["routes"] == []
    assert result["feasible"] is False and not model.candidates


@pytest.mark.parametrize("origin,destination", [
    ({"lat": 12.9716, "lng": 77.5946}, {"lat": 20.2961, "lng": 85.8245}),
    ({"lat": 19.0760, "lng": 72.8777}, {"lat": 18.5204, "lng": 73.8567}),
    ({"lat": 28.6139, "lng": 77.2090}, {"lat": 26.9124, "lng": 75.7873}),
])
def test_city_pairs_batch_whole_graph_before_feasibility_and_keep_low_soc_veto(monkeypatch, origin, destination):
    from services.platform.tests.test_ev_offline_regression import _station
    points = [origin, *[{key: origin[key] + (destination[key] - origin[key]) * fraction
                         for key in origin} for fraction in (1/3, 2/3)], destination]
    stations = [_station(f"charger-{i}", **points[i]) for i in (1, 2)]
    incompatible = _station("wrong-connector", **points[1], connector="CHAdeMO")
    stations.append(incompatible)
    batches = []

    class GraphModels(Models):
        def predict_roads(self, roads):
            # Every provider edge must exist before energy feasibility begins.
            assert len(checked) == 7
            assert len(roads) == 7
            batches.append(deepcopy(roads))
            return [dict(durationMinutes=41, energyKwh=8 if points.index(end) == points.index(start)+1 else 100,
                         source="gnn_synthetic") for start, end, leg in roads]

    def provider(start, end, hour):
        checked.append((start, end))
        return road(start, end, hour)

    monkeypatch.setattr(routing, "physics_energy", lambda *_: pytest.fail("Old energy called"))
    monkeypatch.setattr(routing, "usable_range_km", lambda *_: pytest.fail("Physics range pruned graph"))
    original_estimate = routing.energy_estimate
    def estimate(*args, **kwargs):
        assert batches
        return original_estimate(*args, **kwargs)
    monkeypatch.setattr(routing, "energy_estimate", estimate)
    for starting_soc in (25, 18):
        checked = []
        model = GraphModels()
        result = routing.recommend_route(trip(origin=origin, destination=destination, startingSoc=starting_soc),
                                         stations, road_resolver=provider, models=model)
        if starting_soc == 25:
            assert result["feasible"]
            assert [s["station"]["id"] for s in result["bestRoute"]["stops"]] == ["charger-1", "charger-2"]
            assert result["bestRoute"]["minimumArrivalSoc"] >= 10
            assert len(model.candidates) == 1
        else:
            assert result["routes"] == [] and not result["feasible"]
            assert not model.candidates
    assert batches[0] == batches[1]  # Discovery is independent of starting battery.


def test_all_discovered_feasible_chains_reach_lstm_including_extra_stop():
    from services.platform.tests.test_ev_offline_regression import _station
    stations = [_station("a", lat=12.93, lng=77.66), _station("b", lat=12.97, lng=77.73)]
    model = Models()
    result = routing.recommend_route(trip(), stations, road_resolver=road, models=model)
    assert len(model.batches) == 1 and len(model.batches[0]) == 7
    assert len(model.candidates) == len(result["routes"]) == 5
    assert [r["id"] for r in result["routes"]] == [r["id"] for r in reversed(model.candidates)]
    assert sorted(len(r["stops"]) for r in result["routes"]) == [0, 1, 1, 2, 2]


def test_graph_road_budget_does_not_block_feasibility_of_collected_edges(monkeypatch):
    from services.platform.tests.test_ev_offline_regression import _station
    monkeypatch.setattr(routing, "MAX_ROAD_CHECKS", 3)
    stations = [_station("a", lat=12.93, lng=77.66), _station("b", lat=12.97, lng=77.73)]
    model = Models()
    result = routing.recommend_route(trip(), stations, road_resolver=road, models=model)
    assert result["feasible"]
    assert result["candidateSearch"]["limitReached"]
    assert result["candidateSearch"]["roadChecks"] == 3
    assert len(model.batches[0]) == 3


def test_dense_origin_catalog_still_discovers_downstream_graph_once():
    from services.platform.tests.test_ev_offline_regression import _station
    stations = [_station(f"city-{i}", lat=12.9+i/10000, lng=77.6) for i in range(20)]
    stations += [_station(f"corridor-{i}", lat=12.9+i, lng=77.6) for i in range(1, 8)]
    model = Models(100)
    result = routing.recommend_route(trip(destination={"lat": 20.9, "lng": 77.6}),
                                     stations, road_resolver=road, models=model)
    assert len(model.batches) == 1
    batch = model.batches[0]
    assert len(batch) <= routing.MAX_ROAD_CHECKS
    assert any(start["lat"] >= 18.9 for start, end, leg in batch)
    assert result["candidateSearch"]["limitReached"]
    assert not result["feasible"] and result["routes"] == []


def test_selector_capacity_is_disclosed_search_bound_without_dropping_feasible_candidates():
    from services.platform.tests.test_ev_offline_regression import _station
    stations = [_station(f"charger-{i}", lat=12.9+i/1000, lng=77.6) for i in range(1, 8)]
    model = Models(.1)
    result = routing.recommend_route(trip(), stations, road_resolver=road, models=model)
    assert len(model.candidates) == len(result["routes"]) == 64
    assert result["candidateSearch"]["candidateLimit"] == 64
    assert result["candidateSearch"]["limitReached"]
    assert {r["id"] for r in model.candidates} == {r["id"] for r in result["routes"]}


def test_unverified_roads_never_enter_model_graph_or_preview():
    model = Models()
    def unavailable(start, end, hour):
        return dict(road(start, end, hour), source="heuristic")
    result = routing.recommend_route(trip(), [], road_resolver=unavailable, models=model)
    assert not model.batches and not model.candidates
    assert result["routes"] == [] and result["bestRoute"] is None
    assert result["blockingGap"]["code"] == "provider_unavailable"
    assert result["routeSource"] == "unavailable"


@pytest.mark.parametrize("failure", [RuntimeError("graph inference failed"), ValueError("bad graph")])
def test_graph_failure_is_503_in_normal_service_without_selector_or_fallback(monkeypatch, failure):
    model = Models()
    def fail(roads):
        raise failure
    model.predict_roads = fail
    monkeypatch.setattr(service, "get_dataset_metadata", lambda: {"isSynthetic": False, "catalogSha256": "x"})
    monkeypatch.setattr(service, "resolve_candidate_stations", lambda _: [])
    monkeypatch.setattr(service, "planner_models", lambda _: model)
    monkeypatch.setattr(routing, "route_segment", road)
    monkeypatch.setattr(routing, "physics_energy", lambda *_: pytest.fail("Old energy called"))
    with pytest.raises(HTTPException) as caught:
        service.route_recommend(trip())
    assert caught.value.status_code == 503 and not model.candidates


@pytest.mark.parametrize("predictions", [[], [None], [dict(durationMinutes=0, energyKwh=5, source="gnn_synthetic")]])
def test_incomplete_or_invalid_graph_predictions_are_rejected(predictions):
    model = Models()
    model.predict_roads = lambda _: predictions
    with pytest.raises((ValueError, TypeError)):
        routing.recommend_route(trip(), [], road_resolver=road, models=model)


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


@pytest.mark.parametrize("origin,destination", [
    ({"lat": 12.9, "lng": 77.6}, {"lat": 13.0, "lng": 77.8}),
    ({"lat": 19.0760, "lng": 72.8777}, {"lat": 18.5204, "lng": 73.8567}),
    ({"lat": 28.6139, "lng": 77.2090}, {"lat": 26.9124, "lng": 75.7873}),
])
def test_real_adapter_with_charging_uses_deep_runtime_and_visible_defaults(monkeypatch, origin, destination):
    from services.platform.tests.test_ev_offline_regression import _station
    from services.ai.deep_routes.planner import planner_models
    station = _station("new-charger", lat=12.95)
    station["coordinates"] = {key: (origin[key] + destination[key])/2 for key in origin}
    station["sourcePortCount"] = 2
    def provider(start, end, hour):
        direct = all(start[key] == origin[key] and end[key] == destination[key] for key in origin)
        return dict(source="osrm", distanceKm=500 if direct else 150,
                    durationMinutes=400 if direct else 130, providerDriveMinutes=400 if direct else 130,
                    geometry=[start, end])
    monkeypatch.setattr(service, "get_dataset_metadata", lambda: {"isSynthetic": False, "catalogSha256": "x"})
    monkeypatch.setattr(service, "resolve_candidate_stations", lambda _: [station])
    monkeypatch.setattr(routing, "route_segment", provider)
    monkeypatch.setattr(service, "planner_models", planner_models)
    monkeypatch.setattr(routing, "physics_energy", lambda *_: pytest.fail("Old energy used"))
    result = service.route_recommend(trip(origin=origin, destination=destination, startingSoc=65))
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


def test_oversized_direct_provider_leg_does_not_block_valid_charger_path(monkeypatch):
    from services.platform.tests.test_ev_offline_regression import _station
    from services.ai.deep_routes.planner import planner_models

    origin = {"lat": 12.9, "lng": 77.6}
    destination = {"lat": 15.9, "lng": 77.6}
    station = _station("middle-charger", lat=14.4, lng=77.6)
    station["sourcePortCount"] = 2

    def provider(start, end, hour):
        direct = start == origin and end == destination
        return dict(source="osrm", distanceKm=2001 if direct else 150,
                    durationMinutes=3100 if direct else 130,
                    providerDriveMinutes=3100 if direct else 130,
                    geometry=[start, end])

    monkeypatch.setattr(service, "get_dataset_metadata", lambda: {"isSynthetic": False, "catalogSha256": "x"})
    monkeypatch.setattr(service, "resolve_candidate_stations", lambda _: [station])
    monkeypatch.setattr(routing, "route_segment", provider)
    monkeypatch.setattr(service, "planner_models", planner_models)
    result = service.route_recommend(trip(origin=origin, destination=destination, startingSoc=90))
    assert result["feasible"]
    assert result["bestRoute"]["stops"]
    assert result["bestRoute"]["roadProvenance"]["etaBasis"] == "gnn_synthetic"
