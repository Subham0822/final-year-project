"""The synthetic residual must preserve a conservative battery envelope."""

from time import monotonic

from services.ai.simulation.hybrid_energy import load
from services.platform.inference import DEFAULT_BUNDLE_PATH, SimulationInference, get_bundle
from services.platform.predictors import DriveTimePredictor, EnergyPredictor
from services.platform.models import TripRequest
from services.platform.routing import recommend_route
from services.platform.timeline import evaluate_candidates
from functools import partial


def request():
    return TripRequest.model_validate({
        "origin": {"lat": 18.5, "lng": 73}, "destination": {"lat": 18.6, "lng": 74},
        "departureTime": "2026-11-29T09:00:00+05:30", "startingSoc": 90,
        "reserveSoc": 15, "energySpread": 0, "planningMode": "demo",
        "vehicle": {"batteryCapacityKwh": 52, "efficiencyKmPerKwh": 5,
                    "maxChargingPowerKw": 95, "connectorType": "CCS2"},
        "simulationInference": {"vehicleId": "tata-nexon-ev-45-india", "rain": False,
                                "ambientC": 30, "payloadKg": 150, "hvacKw": 1.05},
    })


def row():
    return {"road_provider": "osrm", "distance_km": 100, "provider_minutes": 90,
            "vehicle_id": "tata-nexon-ev-45-india", "nominal_wh_per_km": 200, "hour_ist": 9,
            "weekend": False, "rain_scenario": False, "ambient_c": 30,
            "payload_kg": 150, "hvac_kw": 1.05}


def test_hybrid_estimate_has_floor_and_calibrated_upper_reserve():
    bundle = get_bundle(DEFAULT_BUNDLE_PATH, monotonic() + 5)[0]
    inference = SimulationInference(bundle, request(), monotonic() + 5)
    drive = DriveTimePredictor(inference).predict(row())
    energy = EnergyPredictor(inference, request()).predict(row() | {"physics_floor_kwh": 23})
    assert drive.value > 0 and drive.source == "ridge_simulated"
    assert energy.source == "hybrid_simulated"
    assert energy.value >= 23 and energy.low >= 0
    assert energy.high >= energy.value * 1.10
    assert load().card["calibrationRelativeError90"] > 0


def test_bad_hybrid_release_falls_back_to_regional_ridge(monkeypatch):
    from services.platform import predictors

    def unavailable():
        raise ValueError("release unavailable")

    monkeypatch.setattr(predictors, "load_hybrid", unavailable)
    bundle = get_bundle(DEFAULT_BUNDLE_PATH, monotonic() + 5)[0]
    inference = SimulationInference(bundle, request(), monotonic() + 5)
    energy = EnergyPredictor(inference, request()).predict(row() | {"physics_floor_kwh": 23})
    assert energy.source == "ridge_simulated"
    assert energy.value >= 23


def test_simulation_route_exposes_hybrid_card_and_uses_high_energy_for_soc():
    trip = request()

    def road(start, end, hour):
        return {"source": "osrm", "distanceKm": 100, "durationMinutes": 90,
                "providerDriveMinutes": 90, "geometry": [start, end]}

    response = recommend_route(
        trip, [], road_resolver=road,
        evaluate_simulation=partial(evaluate_candidates, bundle_path=DEFAULT_BUNDLE_PATH, enabled=True),
    )
    route = response["bestRoute"]
    assert route["prediction"]["basis"] == "simulation_bundle", route["prediction"]
    assert route["prediction"]["energyModel"] == "hybrid_simulated"
    assert route["prediction"]["energyModelCard"]["simulationOnly"] is True
    comparison = route["modelComparison"]
    assert comparison["evidence"] == "synthetic_model_scenario"
    assert comparison["scope"] == "selected_road_legs"
    assert comparison["physicsEnergyKwh"] > 0
    assert comparison["regionalRidgeEnergyKwh"] > 0
    assert comparison["hybridResidualEnergyKwh"] > 0
    assert comparison["providerDriveMinutes"] == 90
    assert abs(comparison["ridgeDriveMinutes"] - route["totalDriveMinutes"]) < 1
    assert route["roadLegs"][0]["energyEstimateKwh"]["high"] >= 1.10 * route["roadLegs"][0]["energyKwh"]
    assert route["finalSoc"] == round(trip.startingSoc - 100 *
        route["roadLegs"][0]["energyEstimateKwh"]["high"] / trip.vehicle.batteryCapacityKwh, 2)
