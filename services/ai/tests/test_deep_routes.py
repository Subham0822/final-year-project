import json
import importlib
from pathlib import Path

from services.ai.deep_routes.data import ROOT, graph, paths, weather_history
from services.ai.deep_routes.explain import explain, explain_planner_response, _valid_prose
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


def _explanation_routes():
    return [{"id": "selected", "label": "Path 1", "waypoints": ["A", "B"],
             "distanceKm": 9, "predictedDriveMinutes": 10, "predictedEnergyKwh": 2,
             "modeledWaitMinutes": 4, "modeledChargingCostInr": 80,
             "modeledTotalMinutes": 20, "chargingStops": [], "chargeTargetSoc": 80,
             "selectorScore": 0.9},
            {"id": "other", "label": "Path 2", "waypoints": ["A", "C", "B"],
             "distanceKm": 11, "predictedDriveMinutes": 12, "predictedEnergyKwh": 3,
             "modeledWaitMinutes": 2, "modeledChargingCostInr": 60,
             "modeledTotalMinutes": 25, "chargingStops": [1], "chargeTargetSoc": 65,
             "selectorScore": 0.5},
            {"id": "third", "label": "Path 3", "waypoints": ["A", "D", "B"],
             "distanceKm": 13, "predictedDriveMinutes": 14, "predictedEnergyKwh": 4,
             "modeledWaitMinutes": 6, "modeledChargingCostInr": 90,
             "modeledTotalMinutes": 30, "chargingStops": [1, 2], "chargeTargetSoc": 95,
             "selectorScore": 0.2}]


def test_gemini_explanation_compares_all_routes_and_writes_prose():
    routes = _explanation_routes()

    requests = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self, *_):
            return json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts":
                [{"text": json.dumps({"fact_ids": ["r2_total_minutes_lower", "r2_charging_cost_inr_higher"]})}]}}]}).encode()

    def open_gemini(request, **_kwargs):
        requests.append(request)
        return Response()

    result = explain(routes, api_key="test", model="gemini-3.5-flash-lite", urlopen_fn=open_gemini)
    assert result["routeId"] == "selected"
    assert result["source"] == "gemini_route_comparison"
    assert "Route 2" in result["summary"] and "5 min less total trip time" in result["summary"]
    assert "tradeoff" in result["summary"].lower() and "₹20" in result["summary"]
    assert len({claim["metric"] for claim in result["comparisons"]}) == len(result["comparisons"])
    assert requests[0].full_url.endswith("/models/gemini-3.5-flash-lite:generateContent")
    assert requests[0].headers["X-goog-api-key"] == "test"
    sent = json.loads(requests[0].data)
    prompt = sent["contents"][0]["parts"][0]["text"]
    assert all(f'"route_rank":{rank}' in prompt for rank in (1, 2, 3))
    assert '"charging_cost_inr":80' in prompt and '"charging_cost_inr":60' in prompt


def test_gemini_explanation_falls_back_on_false_comparison():
    routes = _explanation_routes()

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, *_):
            return json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts":
                [{"text": json.dumps({"fact_ids": ["r2_charging_cost_inr_lower"]})}]}}]}).encode()

    result = explain(routes, api_key="test", model="test", urlopen_fn=lambda *_args, **_kwargs: Response())
    assert result["routeId"] == "selected"
    assert result["source"] == "verified_local_comparison"
    assert "5 min less total trip time" in result["summary"]


def test_gemini_explanation_retries_a_temporary_google_error():
    from urllib.error import HTTPError

    attempts = []

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, *_):
            return json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts":
                [{"text": json.dumps({"fact_ids": ["r2_total_minutes_lower"]})}]}}]}).encode()

    def open_gemini(request, **_kwargs):
        attempts.append(request)
        if len(attempts) == 1:
            raise HTTPError(request.full_url, 503, "Service Unavailable", {}, None)
        return Response()

    result = explain(_explanation_routes(), api_key="test", model="test", urlopen_fn=open_gemini)
    assert len(attempts) == 2
    assert result["source"] == "gemini_route_comparison"
    assert "5 min less total trip time" in result["summary"]


def test_regular_planner_routes_reach_gemini_with_entered_trip():
    result = {"bestRoute": {"id": "direct", "label": "Direct Route", "feasible": True,
              "totalDistanceKm": 190, "totalDriveMinutes": 170, "totalTravelMinutes": 175,
              "totalWaitMinutes": 0, "totalChargingCost": 0,
              "energyEstimateKwh": {"value": 29}, "stops": [], "weightedScore": 88},
              "alternatives": [{"id": "stop", "label": "One-stop Route", "feasible": True,
              "totalDistanceKm": 200, "totalDriveMinutes": 180, "totalTravelMinutes": 210,
              "totalWaitMinutes": 5, "totalChargingCost": 200,
              "energyEstimateKwh": {"value": 31},
              "stops": [{"station": {"name": "Durgapur charger"}}], "weightedScore": 72}],
              "optimization": {"preferences": {"time": 0.5, "cost": 0.3}}}
    sent = []

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, *_):
            return json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts":
                [{"text": json.dumps({"fact_ids": ["r2_total_minutes_lower", "r2_charging_cost_inr_lower"],
                                       "summary": "The selected route is quicker and costs less to charge than the alternative."})}]}}]}).encode()

    def open_gemini(request, **_kwargs):
        sent.append(json.loads(request.data)["contents"][0]["parts"][0]["text"])
        return Response()

    explanation = explain_planner_response(result, origin_label="Kolkata",
                                          destination_label="Durgapur", mode="balanced",
                                          api_key="test", urlopen_fn=open_gemini)
    assert explanation["routeId"] == "direct"
    assert explanation["source"] == "gemini_route_comparison"
    assert explanation["summary"] == "The selected route is quicker and costs less to charge than the alternative."
    assert all(name in sent[0] for name in ("Kolkata", "Durgapur", "Durgapur charger"))
    assert '"route_rank":1' in sent[0] and '"route_rank":2' in sent[0]
    assert "Write a natural, plain-English summary" in sent[0]
    fallback = explain_planner_response(result, origin_label="Kolkata",
                                        destination_label="Durgapur", mode="balanced", api_key="")
    assert fallback["source"] == "verified_local_comparison"
    assert "35 min less total trip time" in fallback["summary"]


def test_gemini_route_summary_rejects_unsupported_traffic_and_false_cost_claims():
    routes = _explanation_routes()
    claims = [{"metric": "total_minutes", "relation": "lower", "route_rank": 2},
              {"metric": "charging_cost_inr", "relation": "higher", "route_rank": 2}]
    assert _valid_prose("The selected route is quicker, although it costs more to charge.", claims, routes)
    assert _valid_prose("The selected route has a shorter overall travel time, although it costs more to charge.", claims, routes)
    assert not _valid_prose("The selected route avoids live traffic and is quicker.", claims, routes)
    assert not _valid_prose("The selected route is quicker and costs less to charge.", claims, routes)
    assert not _valid_prose("The selected route is quicker, with a trade-off in charging cost.",
                            [{"metric": "total_minutes", "relation": "lower", "route_rank": 2}], routes)
    assert not _valid_prose("The selected route saves total time and driving time.",
                            [{"metric": "total_minutes", "relation": "lower", "route_rank": 2},
                             {"metric": "drive_minutes", "relation": "lower", "route_rank": 2}], routes)
    routes[1]["modeledChargingCostInr"] = routes[0]["modeledChargingCostInr"]
    routes[1]["modeledWaitMinutes"] = routes[0]["modeledWaitMinutes"]
    assert not _valid_prose("The selected route is quicker and uses less energy.",
                            [{"metric": "total_minutes", "relation": "lower", "route_rank": 2},
                             {"metric": "energy_kwh", "relation": "lower", "route_rank": 2}], routes)
    assert _valid_prose("The selected route is quicker and needs fewer charging stops.",
                        [{"metric": "total_minutes", "relation": "lower", "route_rank": 2},
                         {"metric": "stop_count", "relation": "lower", "route_rank": 2}], routes)


def test_repeated_stop_suggestions_become_distinct_numeric_comparisons():
    routes = _explanation_routes()

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, *_):
            return json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts":
                [{"text": json.dumps({"fact_ids": ["r2_stop_count_lower", "r3_stop_count_lower"]})}]}}]}).encode()

    result = explain(routes, api_key="test", model="test", urlopen_fn=lambda *_args, **_kwargs: Response())
    assert result["source"] == "verified_local_comparison"
    assert result["summary"].count("charging stops") <= 1
    assert "5 min less total trip time" in result["summary"]
    assert len({claim["metric"] for claim in result["comparisons"]}) == len(result["comparisons"])


def test_comparison_starts_with_the_next_ranked_route():
    routes = _explanation_routes()
    routes[1]["modeledChargingCostInr"] = routes[0]["modeledChargingCostInr"]
    routes[1]["modeledWaitMinutes"] = routes[0]["modeledWaitMinutes"]
    result = explain(routes, api_key="")
    assert [(claim["route_rank"], claim["metric"]) for claim in result["comparisons"][:2]] == [
        (2, "total_minutes"), (2, "energy_kwh")]
    assert "Route 3" in result["summary"]


def test_comparison_difference_matches_displayed_values():
    routes = _explanation_routes()
    routes[0]["predictedEnergyKwh"] = 29.62
    routes[1]["predictedEnergyKwh"] = 32.49
    routes[2]["predictedEnergyKwh"] = 34
    result = explain(routes, api_key="")
    assert "2.87 kWh less driving energy" in result["summary"]
    assert "Route 1: 29.62 kWh; Route 2: 32.49 kWh" in result["summary"]


def test_gemini_key_can_load_from_project_env(tmp_path, monkeypatch):
    module = importlib.import_module("services.ai.deep_routes.explain")
    project_env = tmp_path / ".env"
    project_env.write_text("GEMINI_API_KEY=local-test-key\n")
    monkeypatch.setattr(module, "PROJECT_ENV", project_env)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    routes = _explanation_routes()

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, *_):
            return json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts":
                [{"text": json.dumps({"fact_ids": ["r2_total_minutes_lower", "r2_charging_cost_inr_higher"]})}]}}]}).encode()

    seen = []
    def open_gemini(request, **_kwargs):
        seen.append(request.headers["X-goog-api-key"])
        return Response()

    result = module.explain(routes, urlopen_fn=open_gemini)
    assert seen == ["local-test-key"]
    assert result["source"] == "gemini_route_comparison"


def test_scoped_research_api_and_input_validation():
    with pytest.raises(ValidationError):
        ResearchRouteInput(hour=24)
    with pytest.raises(ValidationError):
        ResearchRouteInput(hour=18, timeWeight=0, waitWeight=0, costWeight=0)
    with pytest.raises(ValidationError):
        ResearchRouteInput(hour=18, startingSoc=50)
    with pytest.raises(ValueError, match="Choose a supported trip"):
        run_research(ResearchRouteInput(hour=18))
    result = run_research(ResearchRouteInput(corridorId="bengaluru-bhubaneswar", hour=18))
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

    result = forecast_weather("2026-12-11T00:30:00Z", corridor_id="bengaluru-bhubaneswar",
                              urlopen_fn=lambda *_args, **_kw: Response(),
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
