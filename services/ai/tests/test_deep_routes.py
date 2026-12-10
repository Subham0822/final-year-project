import json
from pathlib import Path

from services.ai.deep_routes.data import ROOT, graph, paths, weather_history
from services.ai.deep_routes.explain import explain
from services.ai.deep_routes.infer import recommend
from services.ai.deep_routes.api import ResearchRouteInput, forecast_weather, run_research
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


def test_explanation_falls_back_when_llm_changes_selected_route():
    routes = [{"id": "selected", "distanceKm": 9, "predictedDriveMinutes": 10,
               "predictedEnergyKwh": 2, "chargingStops": []},
              {"id": "other", "distanceKm": 11, "predictedDriveMinutes": 12,
               "predictedEnergyKwh": 3, "chargingStops": [1]}]

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self, *_):
            return json.dumps({"output": [{"type": "message", "content": [{"type": "output_text",
                "text": json.dumps({"route_id": "other", "reason_codes": ["shortest_distance"]})}]}]}).encode()

    result = explain(routes, api_key="test", model="test", urlopen_fn=lambda *_args, **_kwargs: Response())
    assert result["routeId"] == "selected"
    assert result["source"] == "verified_template"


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
