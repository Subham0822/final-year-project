"""Normal serving must preserve directed graph context at the GNN boundary."""
from types import SimpleNamespace

import pytest
import torch

from services.ai.deep_routes import planner, runtime


def request():
    return SimpleNamespace(departureTime="2026-12-11T12:30:00Z")


def roads():
    a, b, c = dict(lat=12, lng=77), dict(lat=12.5, lng=77.5), dict(lat=13, lng=78)
    def leg(minutes):
        return dict(distanceKm=40, providerDriveMinutes=minutes, durationMinutes=999)
    # Branches and reverse edges belong to the same graph, in caller order.
    return [(a, b, leg(30)), (b.copy(), c, leg(40)), (b, a, leg(35)), (a, c, leg(50))]


def test_entire_graph_reaches_real_gnn_once_with_nonzero_directed_adjacency(monkeypatch):
    model = planner.planner_models(request())
    gnn, _ = runtime.load_models(runtime.ARTIFACTS)
    batches = []
    original = gnn.forward
    def forward(features, adjacency):
        batches.append((features.clone(), adjacency.clone()))
        return original(features, adjacency)
    monkeypatch.setattr(gnn, "forward", forward)
    calls = []
    predict = planner.predict_segments
    def capture(segments, **context):
        calls.append(segments)
        return predict(segments, **context)
    monkeypatch.setattr(planner, "predict_segments", capture)
    supplied = roads()
    results = model.predict_roads(supplied)
    assert len(calls) == len(batches) == 1
    assert len(calls[0]) == len(results) == 4
    assert len({s["id"] for s in calls[0]}) == 4
    assert calls[0][0]["end"] == calls[0][1]["start"]
    assert [s["providerMinutes"] for s in calls[0]] == [30, 40, 35, 50]
    features, adjacency = batches[0]
    assert features.shape[:2] == (1, 4)
    assert torch.count_nonzero(adjacency) > 0
    assert adjacency[1, 0] == 1  # A->B supplies context for B->C.
    assert adjacency[2, 0] == 0  # Immediate reverse B->A excludes A->B.
    expected = predict(calls[0], hour=18, weekend=False, rain=False,
                       ambient_c=30, wind_kmh=0, payload_kg=150)
    assert [r["energyKwh"] for r in results] == [r["predictedEnergyKwh"] for r in expected]
    assert all(r["source"] == "gnn_synthetic" for r in results)


def test_stable_coordinate_ids_and_distinct_parallel_edges(monkeypatch):
    model = planner.planner_models(request())
    original = planner.predict_segments
    batches = []
    def capture(segments, **context):
        batches.append(segments)
        return original(segments, **context)
    monkeypatch.setattr(planner, "predict_segments", capture)
    supplied = roads()
    model.predict_roads(supplied + [supplied[0]])
    model.predict_roads(list(reversed(supplied)))
    assert batches[0][0]["start"] == batches[1][-1]["start"]
    assert batches[0][0]["end"] == batches[1][-1]["end"]
    assert batches[0][0]["id"] != batches[0][-1]["id"]


@pytest.mark.parametrize("stage", ["construct", "predict"])
def test_unavailable_models_fail_explicitly(monkeypatch, stage):
    model = planner.planner_models(request()) if stage == "predict" else None
    def unavailable(*args, **kwargs):
        raise runtime.ModelUnavailableError("Trained GNN+LSTM release unavailable")
    monkeypatch.setattr(planner if stage == "construct" else runtime, "load_models", unavailable)
    with pytest.raises(runtime.ModelUnavailableError, match="unavailable"):
        model.predict_roads(roads()) if model else planner.planner_models(request())


@pytest.mark.parametrize("bad", [[], [None], [(None, None)], roads() * 129])
def test_invalid_batch_is_rejected(bad):
    with pytest.raises(runtime.ModelInputError):
        planner.planner_models(request()).predict_roads(bad)


@pytest.mark.parametrize("field,value", [("providerDriveMinutes", None),
    ("providerDriveMinutes", float("nan")), ("distanceKm", -1)])
def test_invalid_provider_inputs_fail_without_using_adjusted_eta(field, value):
    supplied = roads()
    supplied[0][2][field] = value
    with pytest.raises(runtime.ModelInputError):
        planner.planner_models(request()).predict_roads(supplied)


@pytest.mark.parametrize("value", [None, float("nan"), 91, True])
def test_invalid_coordinates_fail(value):
    supplied = roads()
    supplied[0][0]["lat"] = value
    with pytest.raises(runtime.ModelInputError, match="coordinate"):
        planner.planner_models(request()).predict_roads(supplied)


@pytest.mark.parametrize("failure", ["short", "order", "nan", "zero", "provenance"])
def test_invalid_model_batch_cannot_be_returned(monkeypatch, failure):
    model = planner.planner_models(request())
    original = planner.predict_segments
    def broken(segments, **context):
        predictions = original(segments, **context)
        if failure == "short":
            return predictions[:-1]
        if failure == "order":
            return list(reversed(predictions))
        if failure == "provenance":
            predictions[0]["predictionSource"] = "physics"
        else:
            predictions[0]["predictedEnergyKwh"] = float("nan") if failure == "nan" else 0
        return predictions
    monkeypatch.setattr(planner, "predict_segments", broken)
    with pytest.raises(runtime.ModelUnavailableError, match="GNN returned"):
        model.predict_roads(roads())
