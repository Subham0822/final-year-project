"""Serving contract tests using the actual pinned GNN and LSTM weights."""
import copy
import json

import pytest
import torch

from services.ai.deep_routes import runtime


def roads():
    return [dict(id="leg-x", start="new-origin", end="new-stop", distanceKm=75,
                 providerMinutes=65, ports=4, powerKw=120),
            dict(id="leg-y", start="new-stop", end="new-destination", distanceKm=40,
                 providerMinutes=38, ports=0, powerKw=0)]


def predict(segments=None, **kwargs):
    return runtime.predict_segments(roads() if segments is None else segments,
                                   hour=18, weekend=False, rain=False,
                                   ambient_c=28, wind_kmh=12, **kwargs)


def candidates():
    predicted = predict()
    steps = [dict(**{k: v for k, v in prediction.items() if k.startswith("predicted")},
                  distanceKm=road["distanceKm"], ports=road["ports"], powerKw=road["powerKw"],
                  waitMinutes=0, pricePerKwh=0, chargeKwh=0, chargeMinutes=0, chargeTargetSoc=.8)
             for road, prediction in zip(roads(), predicted)]
    slower = copy.deepcopy(steps)
    slower[0]["predictedDriveMinutes"] += 60
    return [dict(id="new-route", feasible=True, segments=steps),
            dict(id="alternate-route", feasible=True, segments=slower)]


def rank(rows=None, **kwargs):
    return runtime.rank_candidates(candidates() if rows is None else rows,
                                   hour=18, rain=False, time_weight=.5,
                                   wait_weight=.2, cost_weight=.3, **kwargs)


def test_arbitrary_node_ids_and_ordered_candidates_use_real_models():
    predictions = predict()
    assert [p["id"] for p in predictions] == ["leg-x", "leg-y"]
    assert all(p["predictionSource"] == "trained_gnn" and p["predictedEnergyKwh"] > 0 for p in predictions)
    result = rank()
    assert result["model"] == "trained_gnn+lstm"
    assert result["evidence"] == "synthetic_training_only"
    assert {r["id"] for r in result["rankedCandidates"]} == {"new-route", "alternate-route"}
    assert result["bestRouteId"] == result["rankedCandidates"][0]["id"]
    # Prediction is invariant to node names; there is no named corridor dispatch.
    renamed = roads()
    for row in renamed:
        row["start"] = "other-" + row["start"]
        row["end"] = "other-" + row["end"]
    assert predict(renamed) == predictions


def test_model_weights_actually_determine_prediction_and_selection(monkeypatch):
    import torch
    gnn, lstm = runtime.load_models()
    class ChangedGNN:
        def __call__(self, features, adjacency):
            return torch.ones((*features.shape[:2], 2)) * .5
    class ChangedLSTM:
        def __call__(self, sequence, lengths, context):
            return torch.tensor([[10., -10.]])
    monkeypatch.setattr(runtime, "load_models", lambda *_: (ChangedGNN(), lstm))
    assert predict()[0]["predictedEnergyKwh"] == 17.5
    rows = candidates()
    monkeypatch.setattr(runtime, "load_models", lambda *_: (gnn, ChangedLSTM()))
    assert rank(rows)["bestRouteId"] == "alternate-route"


def test_safety_veto_is_preserved_and_empty_pool_has_no_winner():
    rows = candidates()
    rows[0]["feasible"] = False
    assert rank(rows)["bestRouteId"] == "alternate-route"
    rows[1]["feasible"] = False
    assert rank(rows)["bestRouteId"] is None
    assert rank([])["rankedCandidates"] == []
    del rows[0]["feasible"]
    with pytest.raises(runtime.ModelInputError, match="feasible"):
        rank(rows)


def test_missing_or_corrupt_models_fail_without_legacy_output(tmp_path):
    with pytest.raises(runtime.ModelUnavailableError):
        predict(artifact_dir=tmp_path)
    with pytest.raises(runtime.ModelUnavailableError):
        rank([], artifact_dir=tmp_path)
    (tmp_path / "runtime-manifest.json").write_text(json.dumps({
        "selector": "lstm", "labelSource": "synthetic_simulation",
        "sha256": {"candidate-gnn.pt": "incorrect"}}))
    (tmp_path / "candidate-gnn.pt").write_bytes(b"bad")
    with pytest.raises(runtime.ModelUnavailableError, match="checksum"):
        predict(artifact_dir=tmp_path)


@pytest.mark.parametrize("field,value", [("distanceKm", 0), ("providerMinutes", float("nan")),
    ("ports", 1.5), ("powerKw", -1), ("distanceKm", 2001)])
def test_invalid_graph_inputs_fail(field, value):
    rows = roads()
    rows[0][field] = value
    with pytest.raises(runtime.ModelInputError):
        predict(rows)


def test_limits_missing_features_and_duplicate_ids():
    with pytest.raises(runtime.ModelInputError):
        predict([])
    with pytest.raises(runtime.ModelInputError):
        predict(roads() * 257)
    with pytest.raises(runtime.ModelInputError, match="unique"):
        predict(roads() + roads())
    rows = candidates()
    del rows[0]["segments"][0]["waitMinutes"]
    with pytest.raises(runtime.ModelInputError, match="waitMinutes"):
        rank(rows)
    rows = candidates()
    rows[0]["segments"] *= 33
    with pytest.raises(runtime.ModelInputError, match="64"):
        rank(rows)
    with pytest.raises(runtime.ModelInputError, match="64"):
        rank([{}] * 65)


def planner_request():
    from types import SimpleNamespace
    return SimpleNamespace(departureTime="2026-12-11T12:30:00Z", preferences=None,
        mode="balanced", vehicle=SimpleNamespace(connectorType="CCS2"))


def test_planner_adapter_uses_raw_eta_and_discloses_scenario(monkeypatch):
    from services.ai.deep_routes import planner
    model = planner.planner_models(planner_request())
    point, other = dict(lat=10, lng=70), dict(lat=11, lng=71)
    raw = dict(distanceKm=80, durationMinutes=999, providerDriveMinutes=70)
    predicted = model.predict_leg(point, other, raw)
    assert predicted["source"] == "gnn_synthetic"
    assert predicted["durationMinutes"] < 120
    assert model.departure.hour == 18
    assert predicted["assumptions"]["weatherSource"] == "explicit_generic_scenario_not_forecast"
    del raw["providerDriveMinutes"]
    with pytest.raises(runtime.ModelInputError, match="Raw provider"):
        model.predict_leg(point, other, raw)


def test_planner_adapter_ranks_with_disclosed_unknown_charging_scenario():
    from services.ai.deep_routes.planner import planner_models
    model = planner_models(planner_request())
    leg = dict(distanceKm=80, durationMinutes=70, energyKwh=12)
    direct = dict(id="direct", feasible=True, roadLegs=[leg], stops=[])
    stop = dict(chargedEnergyKwh=10, chargingMinutes=6, chargingCost=200,
                chargingPowerKw=100, departureSoc=80, waitMinutes=4,
                station=dict(sourcePortCount=4))
    charging = dict(id="charging", feasible=True, roadLegs=[leg, leg], stops=[stop])
    ordered, metadata = model.select_routes([direct, charging])
    assert {r["id"] for r in ordered} == {"direct", "charging"}
    assert all("selectorScore" in r for r in ordered)
    assert metadata["status"] == "available"
    stop["waitMinutes"] = None
    stop["chargingCost"] = None
    ordered, metadata = model.select_routes([charging])
    assert ordered[0]["stops"][0]["waitMinutes"] is None
    assert ordered[0]["stops"][0]["chargingCost"] is None
    assert metadata["assumptions"]["missingWaitMinutesPerStop"] == 10
    assert metadata["assumptions"]["missingPriceInrPerKwh"] == 20


def test_actual_planner_uses_adapter_without_legacy_energy_or_ranking(monkeypatch):
    from services.ai.deep_routes.planner import planner_models
    from services.platform import routing
    from services.platform.models import TripRequest
    request = TripRequest(origin=dict(lat=12, lng=77), destination=dict(lat=12.5, lng=77.5),
        departureTime="2026-12-11T12:30:00Z", startingSoc=90, reserveSoc=15,
        vehicle=dict(batteryCapacityKwh=75, efficiencyKmPerKwh=6.5,
                     maxChargingPowerKw=150, connectorType="CCS2"))
    def legacy_forbidden(*args, **kwargs):
        raise AssertionError("Legacy energy or weighted score executed")
    monkeypatch.setattr(routing, "physics_energy", legacy_forbidden)
    def road(start, end, hour):
        return dict(distanceKm=80, durationMinutes=999, providerDriveMinutes=70,
                    source="osrm", geometry=[start, end])
    result = routing.recommend_route(request, [], models=planner_models(request), road_resolver=road)
    assert result["bestRoute"]["energyEstimateKwh"]["source"] == "gnn_synthetic"
    assert result["bestRoute"]["totalDriveMinutes"] < 120
    assert result["prediction"]["basis"] == "gnn_lstm"
    assert result["bestRoute"]["weightedScore"] is None
    assert result["bestRoute"]["finalSoc"] >= 15


def test_normal_multi_edge_candidate_uses_one_connected_real_gnn_batch(monkeypatch):
    from services.ai.deep_routes import planner
    from services.platform import routing
    from services.platform.models import TripRequest
    from services.platform.tests.test_ev_offline_regression import _station

    origin = dict(lat=12, lng=77)
    middle = dict(lat=12.25, lng=77.25)
    destination = dict(lat=12.5, lng=77.5)
    request = TripRequest(origin=origin, destination=destination,
        departureTime="2026-12-11T12:30:00Z", startingSoc=90, reserveSoc=15,
        vehicle=dict(batteryCapacityKwh=75, efficiencyKmPerKwh=6.5,
                     maxChargingPowerKw=150, connectorType="CCS2"))
    station = _station("middle", **middle)
    monkeypatch.setattr(routing, "physics_energy", lambda *_: pytest.fail("Legacy physics used"))
    gnn, _ = runtime.load_models(runtime.ARTIFACTS)
    adjacencies = []
    original_forward = gnn.forward
    def forward(features, adjacency):
        adjacencies.append(adjacency.clone())
        return original_forward(features, adjacency)
    monkeypatch.setattr(gnn, "forward", forward)
    batches = []
    original_predict = planner.predict_segments
    def predict(segments, **context):
        batches.append(segments)
        return original_predict(segments, **context)
    monkeypatch.setattr(planner, "predict_segments", predict)
    def road(start, end, hour):
        distance = 40 if start == middle or end == middle else 80
        return dict(source="osrm", distanceKm=distance, durationMinutes=999,
                    providerDriveMinutes=distance, geometry=[start, end])

    result = routing.recommend_route(request, [station], road_resolver=road,
                                     models=planner.planner_models(request))
    assert len(batches) == len(adjacencies) == 1
    assert len(batches[0]) >= 3
    assert torch.count_nonzero(adjacencies[0]) > 0
    assert any(len(route["roadLegs"]) > 1 for route in result["routes"])
    assert all(leg["energyEstimateKwh"]["source"] == "gnn_synthetic"
               for route in result["routes"] for leg in route["roadLegs"])
    assert result["prediction"]["basis"] == "gnn_lstm"
