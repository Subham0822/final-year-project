import json
import importlib
from pathlib import Path

from services.ai.deep_routes.data import ROOT, graph, paths, weather_history
from services.ai.deep_routes.explain import explain
from services.ai.deep_routes.infer import recommend
from services.ai.deep_routes.api import ResearchRouteInput, forecast_weather, run_research
from services.ai.deep_routes.multi_data import SPLITS, load_corridors, sample
from services.ai.deep_routes.data import route_observation
from datetime import datetime, timezone
from pydantic import ValidationError
import pytest


def test_real_weather_source_and_temporal_split():
    records = weather_history()
    assert len(records) >= 8700
    assert {row["month"] for row in records if row["month"] <= 8}.isdisjoint(
        {row["month"] for row in records if row["month"] >= 9})
    raw = json.loads((ROOT / "data/india-weather-openmeteo-2025.json").read_text())
    assert len(raw["points"]) == 3
    assert all(point["request_url"].startswith("https://archive-api.open-meteo.com/")
               and point["response_sha256"] for point in raw["points"].values())


def test_two_stage_inference_lists_feasible_alternatives():
    edges, _, _, _ = graph()
    assert len(paths(edges)) == 2
    directory = ROOT / "reports/deep-routes-v1"
    result = recommend(directory, hour=18, rain=True, ambient_c=30, wind_kmh=10,
                       starting_soc=80, time_weight=0.5, wait_weight=0.2, cost_weight=0.3)
    assert len(result["routes"]) >= 2
    assert result["bestRoute"] == result["routes"][0]
    assert len({row["id"] for row in result["routes"]}) == len(result["routes"])
    assert all(row["feasible"] and row["chargingStops"] for row in result["routes"])
    assert all(row["waitCostBasis"] == "synthetic_assumptions" and row["modeledWaitMinutes"] >= 0
               and row["modeledChargingCostInr"] >= 0 for row in result["routes"])
    assert result["explanation"]["routeId"] == result["bestRoute"]["id"]


def test_gemini_explanation_uses_only_verified_reasons():
    routes = [{"id": "selected", "distanceKm": 9, "predictedDriveMinutes": 10,
               "predictedEnergyKwh": 2, "chargingStops": []},
              {"id": "other", "distanceKm": 11, "predictedDriveMinutes": 12,
               "predictedEnergyKwh": 3, "chargingStops": [1]}]

    requests = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self, *_):
            return json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts":
                [{"text": json.dumps({"reason_codes": ["shortest_distance"]})}]}}]}).encode()

    def open_gemini(request, **_kwargs):
        requests.append(request)
        return Response()

    result = explain(routes, api_key="test", model="gemini-3.5-flash-lite", urlopen_fn=open_gemini)
    assert result["routeId"] == "selected"
    assert result["source"] == "gemini_selected_verified_reasons"
    assert result["reasonCodes"] == ["shortest_distance"]
    assert "shortest distance" in result["summary"]
    assert requests[0].full_url.endswith("/models/gemini-3.5-flash-lite:generateContent")
    assert requests[0].headers["X-goog-api-key"] == "test"
    assert '"selected"' not in requests[0].data.decode()


def test_gemini_explanation_falls_back_on_unsupported_reason():
    routes = [{"id": "selected", "distanceKm": 9, "predictedDriveMinutes": 10,
               "predictedEnergyKwh": 2, "chargingStops": []},
              {"id": "other", "distanceKm": 11, "predictedDriveMinutes": 12,
               "predictedEnergyKwh": 3, "chargingStops": [1]}]

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, *_):
            return json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts":
                [{"text": json.dumps({"reason_codes": ["lowest_cost"]})}]}}]}).encode()

    result = explain(routes, api_key="test", model="test", urlopen_fn=lambda *_args, **_kwargs: Response())
    assert result["routeId"] == "selected"
    assert result["source"] == "verified_template"


def test_gemini_key_can_load_from_project_env(tmp_path, monkeypatch):
    module = importlib.import_module("services.ai.deep_routes.explain")
    project_env = tmp_path / ".env"
    project_env.write_text("GEMINI_API_KEY=local-test-key\n")
    monkeypatch.setattr(module, "PROJECT_ENV", project_env)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    routes = [{"id": "selected", "distanceKm": 9, "predictedDriveMinutes": 10,
               "predictedEnergyKwh": 2, "chargingStops": []}]

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, *_):
            return json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts":
                [{"text": json.dumps({"reason_codes": ["shortest_distance"]})}]}}]}).encode()

    seen = []
    def open_gemini(request, **_kwargs):
        seen.append(request.headers["X-goog-api-key"])
        return Response()

    result = module.explain(routes, urlopen_fn=open_gemini)
    assert seen == ["local-test-key"]
    assert result["source"] == "gemini_selected_verified_reasons"


def test_scoped_research_api_and_input_validation():
    with pytest.raises(ValidationError):
        ResearchRouteInput(hour=24)
    with pytest.raises(ValidationError):
        ResearchRouteInput(hour=18, timeWeight=0, waitWeight=0, costWeight=0)
    with pytest.raises(ValidationError):
        ResearchRouteInput(hour=18, startingSoc=50)
    result = run_research(ResearchRouteInput(hour=18))
    assert result["scope"] == "frozen_bengaluru_bhubaneswar_research"
    assert result["bestRoute"] == result["routes"][0]


def test_forecast_weather_uses_departure_hour_in_india_time():
    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, *_):
            return json.dumps([{"hourly": {"time": ["2026-12-11T06:00"],
                "temperature_2m": [temperature], "rain": [rain],
                "wind_speed_10m": [wind]}} for temperature, rain, wind in
                ((26, 0, 8), (30, 0.3, 10), (28, 0, 12))]).encode()

    result = forecast_weather("2026-12-11T00:30:00Z", urlopen_fn=lambda *_args, **_kw: Response(),
                              now=datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc))
    assert result["hour"] == 6
    assert result["rain"] is True
    assert result["ambientC"] == 28
    assert result["windKmh"] == 10


def test_multi_corridor_forecast_uses_its_own_points():
    requested = []

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, *_):
            return json.dumps([{"hourly": {"time": ["2026-12-11T06:00"],
                "temperature_2m": [28], "rain": [0], "wind_speed_10m": [10]}}
                for _ in range(3)]).encode()

    def open_weather(url, **_kwargs):
        requested.append(url)
        return Response()

    result = forecast_weather("2026-12-11T00:30:00Z", corridor_id="chennai-madurai",
                              urlopen_fn=open_weather,
                              now=datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc))
    assert result["hour"] == 6
    assert "13.0827" in requested[0] and "9.9252" in requested[0]


def test_multi_corridor_release_uses_disjoint_roads_and_lists_candidates():
    corridors = load_corridors()
    assert len(corridors) == 7
    assert set(SPLITS["train"]).isdisjoint(SPLITS["validation"])
    assert set(SPLITS["train"]).isdisjoint(SPLITS["test"])
    assert set(SPLITS["validation"]).isdisjoint(SPLITS["test"])
    report = json.loads((ROOT / "reports/deep-routes-multi-v1/report.json").read_text())
    assert report["selectedOnValidation"] == "lstm"
    assert report["labelSource"] == "synthetic_simulation"
    assert report["edgeScores"]["chennai-coimbatore"]["gnnMaeMinutes"] < report["edgeScores"]["chennai-coimbatore"]["providerMaeMinutes"]
    assert report["edgeScores"]["chennai-coimbatore"]["gnnMaeKwh"] < report["edgeScores"]["chennai-coimbatore"]["nominalMaeKwh"]
    for corridor_id in corridors:
        result = run_research(ResearchRouteInput(corridorId=corridor_id, hour=18, startingSoc=80))
        assert result["scope"] == "frozen_multi_corridor_research"
        assert result["model"].endswith("LSTM")
        assert result["bestRoute"] == result["routes"][0]
        assert len(result["routes"]) >= 2
        assert all(route["waitCostBasis"] == "synthetic_assumptions" for route in result["routes"])


def test_unknown_corridor_rejected_without_model_prediction():
    with pytest.raises(ValueError, match="Unsupported deep route corridor"):
        run_research(ResearchRouteInput(corridorId="unknown-corridor", hour=18))


def test_multi_corridor_charging_respects_generic_vehicle_power():
    corridor = load_corridors()["bengaluru-chennai"]
    context, _, outcomes = sample(corridor, 20261211, "train")
    context["starting_soc"] = 65
    slow = route_observation(corridor.paths[0], corridor.edges, corridor.equipment,
                             context, outcomes, outcomes, 0, .8, vehicle_charge_kw=60)
    generic = route_observation(corridor.paths[0], corridor.edges, corridor.equipment,
                                context, outcomes, outcomes, 0, .8, vehicle_charge_kw=200)
    assert generic[0][:, 12].sum() < slow[0][:, 12].sum()
